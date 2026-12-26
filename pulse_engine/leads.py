"""Deterministic lead extraction — precision first.

A wrong phone number is worse than a missing one, so every candidate must
pass the tenant profile's validation rules (10 digits, 97/98 prefix, not
one of the business's own numbers). That validator is what stops an order
id such as ``7781920334`` becoming a lead; no model at temperature 0.7 can
offer that guarantee.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from .config import PROFILE
from .text import ascii_digits, raw_tokens

BUSINESS_NUMBERS = {re.sub(r"\D", "", n) for n in PROFILE["business_contact_numbers"]}

_NUMBER_WORDS = {
    # romanized Nepali / Hindi / English digit words
    "sunya": "0", "shunya": "0", "shunnya": "0", "zero": "0",
    "ek": "1", "one": "1", "dui": "2", "do": "2",
    "two": "2", "tin": "3", "teen": "3", "three": "3", "char": "4",
    "four": "4", "panch": "5", "paanch": "5", "five": "5", "chha": "6",
    "chhe": "6", "six": "6", "sat": "7", "saat": "7", "seven": "7",
    "aath": "8", "eight": "8", "nau": "9", "nine": "9",
    # Devanagari digit words
    "शून्य": "0", "एक": "1", "दुई": "2", "तीन": "3", "चार": "4", "पाँच": "5",
    "छ": "6", "सात": "7", "आठ": "8", "नौ": "9",
}


def _valid_mobile(digits: str) -> bool:
    """Nepali mobile: 10 digits starting 97 or 98 (business_profile.json)."""
    return len(digits) == 10 and digits[:2] in ("97", "98") \
        and digits not in BUSINESS_NUMBERS


def extract_phone(message: str) -> str | None:
    """Extract a validated Nepali mobile (97/98, 10 digits) or None."""
    text = ascii_digits(message)
    # 1) Digit sequences, allowing spaces/dashes/dots/emoji between digits.
    #    Emoji and other symbols are stripped first so "98📱41..." still joins.
    cleaned = re.sub(r"[^\d\s\-.]", " ", text)
    for m in re.finditer(r"\d+(?:[\s\-.]+\d+)*", cleaned):
        groups = re.findall(r"\d+", m.group(0))
        # Candidates must align to digit-group boundaries, so
        # "98-41-22-33-44 after 5pm" yields the mobile and stops before
        # the trailing 5, while an order id is never harvested.
        for start in range(len(groups)):
            digits = ""
            for group in groups[start:]:
                digits += group
                if len(digits) == 10 and _valid_mobile(digits):
                    return digits
                # Country/trunk prefixes: +977 98XXXXXXXX, 098XXXXXXXX.
                if len(digits) == 13 and digits.startswith("977") \
                        and _valid_mobile(digits[3:]):
                    return digits[3:]
                if len(digits) == 11 and digits.startswith("0") \
                        and _valid_mobile(digits[1:]):
                    return digits[1:]
                if len(digits) > 13:
                    break
    # 2) Spelled-out digit words (romanized or Devanagari), runs of >= 7.
    toks = raw_tokens(message)
    run: list[str] = []
    runs: list[list[str]] = []
    for tok in [*toks, ""]:
        if tok in _NUMBER_WORDS:
            run.append(_NUMBER_WORDS[tok])
        else:
            if len(run) >= 7:
                runs.append(run)
            run = []
    for run in runs:
        digits = "".join(run)
        if _valid_mobile(digits):
            return digits
    return None


_BRANCH_VARIANTS = {
    "Thamel": ["thamel", "thamell", "थमेल", "थामेल", "ठमेल"],
    "Baluwatar": ["baluwatar", "baluwataar", "बालुवाटार"],
    "Jhamsikhel": ["jhamsikhel", "jhamshikhel", "jhamsikhelma", "झम्सिखेल"],
}


def extract_branch(message: str) -> str | None:
    """Extract the named branch (Thamel/Baluwatar/Jhamsikhel) or None."""
    low = " " + ascii_digits(message).lower() + " "
    found: list[tuple[int, str]] = []
    for branch, variants in _BRANCH_VARIANTS.items():
        for v in variants:
            idx = low.find(v)
            if idx >= 0:
                found.append((idx, branch))
                break
    if not found:
        return None
    found.sort()
    return found[0][1]


_NAME_STOP = {
    "looking", "interested", "from", "a", "an", "the", "here", "calling",
    "writing", "currently", "not", "sure", "wondering", "trying", "going",
    "planning", "hoping", "asking", "checking", "new", "old",
}


def extract_name(message: str) -> str | None:
    """Extract a self-introduced customer name or None."""
    # Devanagari: मेरो नाम X हो / म X हुँ
    m = re.search(r"मेरो नाम\s+([ऀ-ॿ]+(?:\s+[ऀ-ॿ]+){0,2}?)\s*(?:हो|।|\.|,|$)", message)
    if m:
        name = m.group(1).strip()
        # Trim trailing non-name words the greedy match may have swallowed.
        name = re.sub(r"\s+(हो|छ|छु)$", "", name)
        if name:
            return name
    # Romanized: mero naam X ho
    m = re.search(r"\bmero\s+naam\s+([A-Za-z]+(?:\s+[A-Za-z]+){0,2}?)\s*(?:ho\b|\.|,|$)",
                  message, re.IGNORECASE)
    if m:
        return m.group(1).strip().title()
    # English: my name is X / I am X / I'm X / this is X
    # Case-insensitive trigger, but the name itself must be capitalised.
    m = re.search(r"\b(?i:my name is|i am|i'm|this is)\s+"
                  r"([A-Z][a-z]+(?:\s+[A-Z][a-z]+){0,2})", message)
    if m and m.group(1).split()[0].lower() not in _NAME_STOP:
        return m.group(1).strip()
    # "I'm Prakash." style already covered; "Call me ... I'm Prakash" covered.
    # Trailing signature: "- Prakash" / "— Prakash"
    m = re.search(r"[-—]\s*([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)\s*$", message.strip())
    if m and m.group(1).split()[0].lower() not in _NAME_STOP:
        return m.group(1).strip()
    return None


@dataclass(frozen=True)
class LeadFields:
    """Captured lead details; ``None`` means genuinely absent, never guessed."""

    name: str | None = None
    phone: str | None = None
    preferred_branch: str | None = None

    def as_dict(self) -> dict[str, str | None]:
        """Lead fields as a plain dict for JSON output."""
        return {"name": self.name, "phone": self.phone,
                "preferred_branch": self.preferred_branch}


def extract_lead(message: str) -> LeadFields:
    """Extract lead fields from the customer's message only.

    Bot history is deliberately never mined: it contains the business's own
    contact numbers, and harvesting those as leads is the echo trap.
    """
    return LeadFields(name=extract_name(message),
                      phone=extract_phone(message),
                      preferred_branch=extract_branch(message))
