"""Knowledge-base chunking, BM25 retrieval and KB fact parsing.

Chunking is heading-aware and table rows become individual chunks carrying
their header, so the 3,000-character pricing table retrieves by row rather
than by luck. Prices and amenity facts are parsed out of the KB at index
time: templates are parameterised by these values, never by literals copied
into code, so a KB edit cannot silently desync a reply from its source.
"""
from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass, field
from typing import TypedDict

from .config import KB_DIR
from .text import concepts


class Pricing(TypedDict, total=False):
    """Membership prices parsed from kb/04 (see parse_pricing)."""
    plans: dict[str, dict[str, str]]
    surcharge: str
    registration: str
    student_discount: str


class PersonalTraining(TypedDict):
    single: str
    ten: str
    twenty: str


@dataclass
class Chunk:
    doc: str
    heading: str
    text: str           # display text (what an extractive answer may quote)
    tokens: list[str] = field(default_factory=list)


def load_chunks() -> list[Chunk]:
    """Split every KB document into searchable chunks (tables row-wise)."""
    if not KB_DIR.is_dir():
        raise RuntimeError(f"knowledge-base directory missing: {KB_DIR}")
    chunks: list[Chunk] = []
    for path in sorted(KB_DIR.glob("*.md")):
        heading = ""
        table_header = ""
        for line in path.read_text(encoding="utf-8").splitlines():
            s = line.strip()
            if not s:
                continue
            if s.startswith("#"):
                heading = s.lstrip("# ").strip()
                table_header = ""
                continue
            if s.startswith("|"):
                cells = [c.strip() for c in s.strip("|").split("|")]
                if all(set(c) <= set("-: ") for c in cells):
                    continue
                if not table_header:
                    table_header = " | ".join(cells)
                    continue
                # One chunk per table row, with header + section as context.
                text = f"{heading}: " + ", ".join(
                    f"{h} {c}" for h, c in zip(table_header.split(" | "), cells, strict=False) if c)
                chunks.append(Chunk(path.name, heading, text))
                continue
            table_header = ""
            body = s.lstrip("- ").strip()
            # Split long paragraphs into sentences; keep bullets whole.
            parts = re.split(r"(?<=[.!?।])\s+", body) if len(body) > 220 else [body]
            for part in parts:
                if len(part) >= 3:  # keep short bullets like "- eSewa"
                    chunks.append(Chunk(path.name, heading, part))
    for ch in chunks:
        ch.tokens = concepts(ch.heading + " " + ch.text)
    return chunks


class BM25:
    def __init__(self, chunks: list[Chunk], k1: float = 1.5, b: float = 0.75):
        self.chunks = chunks
        self.k1, self.b = k1, b
        self.n = len(chunks)
        self.avgdl = sum(len(c.tokens) for c in chunks) / max(1, self.n)
        df = Counter()
        for c in chunks:
            df.update(set(c.tokens))
        self.idf = {t: math.log(1 + (self.n - d + 0.5) / (d + 0.5))
                    for t, d in df.items()}
        self.vocab = set(df)

    def search(self, query_tokens: list[str], top_k: int = 6) -> list[tuple[float, Chunk]]:
        """Return the top-k chunks for concept tokens, best score first."""
        scores: dict[int, float] = {}
        for tok in set(query_tokens):
            if tok not in self.idf:
                continue
            for i, ch in enumerate(self.chunks):
                tf = ch.tokens.count(tok)
                if not tf:
                    continue
                dl = len(ch.tokens) or 1
                denom = tf + self.k1 * (1 - self.b + self.b * dl / self.avgdl)
                scores[i] = scores.get(i, 0.0) + self.idf[tok] * tf * (self.k1 + 1) / denom
        ranked = sorted(scores.items(), key=lambda kv: -kv[1])
        return [(s, self.chunks[i]) for i, s in ranked[:top_k]]


# ---------------------------------------------------------------------------
# KB fact parsing (values the templates are parameterised by)
# ---------------------------------------------------------------------------

def _read(doc: str) -> str:
    path = KB_DIR / doc
    if not path.is_file():
        raise RuntimeError(f"knowledge-base document missing: {path}")
    return path.read_text(encoding="utf-8")


def parse_pricing() -> Pricing:
    """Parse membership prices from kb/04 at index time — never hardcoded."""
    text = _read("04-membership-pricing.md")
    plans = {}
    for plan in ("Basic", "Plus", "Premium"):
        m = re.search(rf"\|\s*{plan}\s*\|[^|]*\|\s*([\d,]+)\s*\|\s*([\d,]+)\s*\|"
                      rf"\s*([\d,]+)\s*\|\s*([\d,]+)", text)
        if m:
            plans[plan] = {"monthly": m.group(1), "3m": m.group(2),
                           "6m": m.group(3), "12m": m.group(4)}
    surcharge = re.search(r"Jhamsikhel\*\* costs an extra \*\*NPR ([\d,]+)", text)
    reg = re.search(r"Registration fee\s*\|\s*([\d,]+)", text)
    student = re.search(r"Student\s*\|\s*(\d+%)", text)
    missing = [name for name, m in (("surcharge", surcharge),
                                    ("registration", reg),
                                    ("student_discount", student)) if not m]
    missing += [plan for plan in ("Basic", "Plus", "Premium")
                if plan not in plans]
    if missing:
        # Fail loudly: a KB edit that breaks parsing must never silently
        # stale a price in a customer reply.
        raise RuntimeError(
            f"kb/04-membership-pricing.md: could not parse {missing}")
    return {"plans": plans, "surcharge": surcharge.group(1),
            "registration": reg.group(1),
            "student_discount": student.group(1)}


def parse_pt() -> PersonalTraining:
    """Parse personal-training prices from kb/11 at index time."""
    text = _read("11-personal-training.md")
    single = re.search(r"Single session\s*\|\s*([\d,]+)", text)
    ten = re.search(r"10-session package\s*\|\s*([\d,]+)", text)
    twenty = re.search(r"20-session package\s*\|\s*([\d,]+)", text)
    if not (single and ten and twenty):
        raise RuntimeError(
            "kb/11-personal-training.md: could not parse PT prices")
    return {"single": single.group(1), "ten": ten.group(1),
            "twenty": twenty.group(1)}


def parse_amenity(facility: str) -> dict[str, str]:
    """Parse per-branch availability for one facility from kb/19."""
    text = _read("19-amenities.md")
    m = re.search(rf"\|\s*{re.escape(facility)}\s*\|\s*([^|]+)\|\s*([^|]+)\|\s*([^|]+)\|", text)
    if not m:
        return {}
    return {"Thamel": m.group(1).strip(), "Baluwatar": m.group(2).strip(),
            "Jhamsikhel": m.group(3).strip()}


PRICING = parse_pricing()
PT = parse_pt()
SAUNA = parse_amenity("Sauna")
