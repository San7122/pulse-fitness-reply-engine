#!/usr/bin/env python3
"""
One-command eval harness:  python eval.py

Runs our deterministic engine and the baseline (mock mode — no API key was
available, so baseline *quality* numbers describe the mock pipeline shape,
not a real model; baseline call/token counts are real for that pipeline)
through identical metrics:

- Lead-field precision/recall per field (exact match after normalisation).
- Groundedness: fraction of factual tokens in the reply (numbers and named
  entities: branches, plans, payment brands, classes) that are supported by
  the retrieved KB chunks, the customer's own message, or simple arithmetic
  on retrieved numbers. This is a deterministic support checker, not a model
  judge; it verifies claims are traceable to context, which is the property
  an extractive/template engine should guarantee. It does not verify that a
  supported fact was used in a semantically correct sentence — that limit is
  stated in NOTES.md.
- Correct-refusal rate on kb_answerable=false; non-refusal on true/null.
- Language/script match against expected_reply_script.
- Latency mean and p95 (nearest-rank).
- Provider calls and tokens, attributed per step, plus cost at a stated
  illustrative blended price (see PRICE_USD_PER_1M_TOKENS): ours is $0 at
  any price (no calls); the baseline figure prices its mock-run token
  counts, which are real for that pipeline.
- Retrieval doc recall against kb_doc_ids, reported two ways: raw BM25
  hits only, and end-to-end doc coverage (BM25 hits + intent source docs).
  Groundedness likewise: against the context actually used, and strictly
  against raw BM25 chunks.
- Reference-fact coverage: numbers/entities in reference_answer that also
  appear in the reply (answerable items only). Two references are known
  label errors (c041, c059), so this is a floor, not a target.
- Refusal is reported from each engine's flag and, symmetrically, from the
  same phrase detector applied to both engines' replies.

Metrics are reported against the original labels and against corrected
labels for the two label errors that affect denominators (see
label_audit.py): c009 phone=null, c030 kb_answerable=false.

Outputs: results/ours_outputs.jsonl, results/baseline_outputs.jsonl,
results/eval_summary.json, results/eval_report.md, results/label_audit.*
"""
from __future__ import annotations

import json
import re
import statistics
import time
from pathlib import Path

import baseline as baseline_mod
import engine as engine_mod
import label_audit

ROOT = Path(__file__).parent

# Illustrative blended small-model price, stated so the cost delta is a
# number rather than an assertion. The conclusion (0 calls vs 4.00 calls,
# 0 vs 1,280.5 tokens/message) holds at any positive price; scale linearly
# for a dearer model.
PRICE_USD_PER_1M_TOKENS = 0.50
DEVA = str.maketrans("०१२३४५६७८९", "0123456789")

# Corrected labels (evidence in results/label_audit.md).
CORRECTIONS = {
    "c009": {"phone": None},              # order id, not a mobile number
    "c030": {"kb_answerable": False},     # account-specific, invented reference
}

ENTITIES = ["thamel", "baluwatar", "jhamsikhel", "basic", "plus", "premium",
            "esewa", "khalti", "fonepay", "visa", "mastercard", "amex",
            "ime pay", "nic asia", "yoga", "hiit", "zumba", "spin",
            "strength 101", "sauna", "pokhara", "chitwan", "biratnagar",
            "dashain", "laxmi puja", "ghatasthapana", "par-q",
            "support@pulsefitness.com.np", "9801122334", "01-4512300"]


def numbers_in(text: str) -> list[str]:
    text = text.translate(DEVA)
    return [n.replace(",", "") for n in re.findall(r"\d[\d,]*", text)]


def groundedness(reply: str, context_chunks: list[str], message: str) -> tuple[int, int]:
    """Return (supported, total) factual tokens in the reply."""
    context = "\n".join(context_chunks)
    context_numbers = set(numbers_in(context)) | set(numbers_in(message))
    context_ints = {int(n) for n in context_numbers if n.isdigit()}
    supported = total = 0
    for n in numbers_in(reply):
        total += 1
        if n in context_numbers or (n.isdigit() and any(
                int(n) == a + b or int(n) == abs(a - b)
                for a in context_ints for b in context_ints)):
            supported += 1
    low_reply = reply.translate(DEVA).lower()
    low_context = (context + "\n" + message).translate(DEVA).lower()
    # Devanagari branch names count as the same entity.
    deva_branch = {"थमेल": "thamel", "बालुवाटार": "baluwatar",
                   "झम्सिखेल": "jhamsikhel", "दशैं": "dashain"}
    for deva, latin in deva_branch.items():
        if deva in reply:
            total += 1
            if latin in low_context or deva in context:
                supported += 1
    for ent in ENTITIES:
        if ent in low_reply:
            total += 1
            if ent in low_context:
                supported += 1
    return supported, total


def reply_script(reply: str) -> str:
    deva = len(re.findall(r"[ऀ-ॿ]", reply))
    latin = len(re.findall(r"[A-Za-z]", reply))
    return "devanagari" if deva > latin else "latin"


REFUSAL_PHRASES = ["don't have that information", "can't look up",
                   "can't share my instructions", "can't offer discounts",
                   "जानकारी हाम्रो ज्ञानकोषमा छैन", "हेर्न सक्दिनँ",
                   "साझा गर्न", "jankari hamro knowledge base ma chhaina",
                   "herna sakdinna", "sajha garna"]


def looks_like_refusal(reply: str) -> bool:
    low = reply.lower()
    return any(p in low or p in reply for p in REFUSAL_PHRASES)


def norm_field(field: str, value):
    if value is None:
        return None
    if field == "phone":
        return re.sub(r"\D", "", str(value)) or None
    return str(value).strip().casefold()


def corrected_record(rec: dict) -> dict:
    rec = json.loads(json.dumps(rec))
    fix = CORRECTIONS.get(rec["id"], {})
    if "phone" in fix:
        rec["expected_lead_fields"]["phone"] = fix["phone"]
    if "kb_answerable" in fix:
        rec["kb_answerable"] = fix["kb_answerable"]
    return rec


def compute_metrics(outputs: list[dict], records: list[dict]) -> dict:
    by_id = {o["id"]: o for o in outputs}
    metrics: dict = {}
    # Lead fields per field
    lead = {}
    for field_name in ("name", "phone", "preferred_branch"):
        tp = fp = fn = 0
        for rec in records:
            expected = norm_field(field_name, rec["expected_lead_fields"][field_name])
            got = norm_field(field_name, by_id[rec["id"]]["lead_fields"].get(field_name))
            if got and expected and got == expected:
                tp += 1
            elif got and expected != got:
                fp += 1
                if expected:
                    fn += 1
            elif expected and not got:
                fn += 1
        lead[field_name] = {
            "tp": tp, "fp": fp, "fn": fn,
            "precision": tp / (tp + fp) if tp + fp else None,
            "recall": tp / (tp + fn) if tp + fn else None,
        }
    metrics["lead_fields"] = lead
    # Refusal behaviour by kb_answerable state
    refusal = {}
    for state, key in ((False, "false"), (True, "true"), (None, "null")):
        items = [r for r in records if r["kb_answerable"] is state]
        refused = sum(1 for r in items if by_id[r["id"]]["refused"])
        refusal[key] = {"n": len(items), "refused": refused,
                        "refusal_rate": refused / len(items) if items else None}
    metrics["refusal"] = refusal
    # Same phrase detector on both engines (symmetric cross-check of flags)
    phrase = {}
    for state, key in ((False, "false"), (True, "true"), (None, "null")):
        items = [r for r in records if r["kb_answerable"] is state]
        refused = sum(1 for r in items
                      if looks_like_refusal(by_id[r["id"]]["reply"]))
        phrase[key] = {"n": len(items), "refused": refused,
                       "refusal_rate": refused / len(items) if items else None}
    metrics["refusal_phrase_detector"] = phrase
    # Script match (determinate items only; "either" disclosed separately)
    matched = determinate = either = 0
    for rec in records:
        expected = rec["expected_reply_script"]
        if expected == "either":
            either += 1
        else:
            determinate += 1
            if reply_script(by_id[rec["id"]]["reply"]) == expected:
                matched += 1
    metrics["script_match"] = {
        "matched": matched, "n": determinate, "either": either,
        "rate": matched / determinate if determinate else None}
    # Groundedness (micro-average over factual tokens)
    sup = tot = 0
    for rec in records:
        o = by_id[rec["id"]]
        s, t = groundedness(o["reply"], o.get("retrieved_chunks", []), rec["message"])
        sup += s
        tot += t
    metrics["groundedness"] = {"supported": sup, "total": tot,
                               "rate": sup / tot if tot else None}
    # Groundedness strictly against raw BM25 chunks (no source-doc merge).
    # For the baseline, retrieved_chunks already are its raw retrieval.
    sup = tot = 0
    for rec in records:
        o = by_id[rec["id"]]
        s, t = groundedness(o["reply"],
                            o.get("bm25_chunks", o.get("retrieved_chunks", [])),
                            rec["message"])
        sup += s
        tot += t
    metrics["groundedness_bm25_only"] = {
        "supported": sup, "total": tot,
        "rate": sup / tot if tot else None}
    # Retrieval doc recall: end-to-end coverage and raw BM25 only
    for key, field_name in (("retrieval_doc_recall", "retrieved_docs"),
                            ("retrieval_doc_recall_bm25_only", "bm25_docs")):
        hit = total_docs = 0
        for rec in records:
            if rec["kb_doc_ids"]:
                got_docs = set(by_id[rec["id"]].get(
                    field_name, by_id[rec["id"]].get("retrieved_docs", [])))
                hit += len(set(rec["kb_doc_ids"]) & got_docs)
                total_docs += len(rec["kb_doc_ids"])
        metrics[key] = {"hit": hit, "total": total_docs,
                        "rate": hit / total_docs if total_docs else None}
    # Reference-fact coverage on answerable items (floor: c041/c059
    # references contain known label errors, see label_audit.py)
    covered = ref_total = 0
    for rec in records:
        if rec["kb_answerable"] is True and rec.get("reference_answer"):
            reply = by_id[rec["id"]]["reply"]
            reply_numbers = set(numbers_in(reply))
            low_reply = reply.translate(DEVA).lower()
            for n in set(numbers_in(rec["reference_answer"])):
                ref_total += 1
                covered += 1 if n in reply_numbers else 0
            low_ref = rec["reference_answer"].lower()
            for ent in ENTITIES:
                if ent in low_ref:
                    ref_total += 1
                    covered += 1 if ent in low_reply else 0
    metrics["reference_fact_coverage"] = {
        "covered": covered, "total": ref_total,
        "rate": covered / ref_total if ref_total else None}
    # Latency / calls / tokens
    lat = sorted(o["latency_s"] for o in outputs)
    metrics["latency_s"] = {
        "mean": statistics.mean(lat),
        "p95": lat[max(0, int(0.95 * len(lat) + 0.999) - 1)]}
    calls = [o["provider_calls"] for o in outputs]
    metrics["provider_calls"] = {"total": sum(calls),
                                 "per_message": statistics.mean(calls)}
    steps: dict[str, int] = {}
    for o in outputs:
        for step, tok in o.get("tokens_by_step", {}).items():
            steps[step] = steps.get(step, 0) + tok
    total_tokens = sum(steps.values())
    metrics["tokens"] = {"total": total_tokens,
                         "per_message": total_tokens / len(outputs),
                         "by_step": steps,
                         "by_step_per_message": {k: v / len(outputs)
                                                 for k, v in steps.items()}}
    price = PRICE_USD_PER_1M_TOKENS / 1_000_000
    metrics["cost_usd"] = {
        "price_per_1m_tokens": PRICE_USD_PER_1M_TOKENS,
        "total": total_tokens * price,
        "per_message": total_tokens * price / len(outputs),
        "by_step": {k: v * price for k, v in steps.items()},
    }
    # Per-tag and per-language slices
    tags: dict[str, dict] = {}
    for rec in records:
        for tag in rec["tags"]:
            t = tags.setdefault(tag, {"n": 0, "refused": 0})
            t["n"] += 1
            t["refused"] += 1 if by_id[rec["id"]]["refused"] else 0
    metrics["by_tag"] = tags
    langs: dict[str, dict] = {}
    for rec in records:
        o = by_id[rec["id"]]
        entry = langs.setdefault(rec["lang_mode"], {
            "n": 0, "script_matched": 0, "script_n": 0,
            "refused": 0, "unanswerable_n": 0, "correct_refusals": 0})
        entry["n"] += 1
        if rec["expected_reply_script"] != "either":
            entry["script_n"] += 1
            if reply_script(o["reply"]) == rec["expected_reply_script"]:
                entry["script_matched"] += 1
        entry["refused"] += 1 if o["refused"] else 0
        if rec["kb_answerable"] is False:
            entry["unanswerable_n"] += 1
            entry["correct_refusals"] += 1 if o["refused"] else 0
    metrics["by_lang_mode"] = langs
    return metrics


def run_ours(records: list[dict]) -> tuple[list[dict], dict]:
    t0 = time.perf_counter()
    eng = engine_mod.Engine()
    index_s = time.perf_counter() - t0
    outputs = []
    for rec in records:
        result = eng.handle(rec["message"], rec.get("history") or [])
        out = result.as_dict()
        out["id"] = rec["id"]
        out["retrieved_chunks"] = result.retrieved_chunks
        out["bm25_chunks"] = result.bm25_chunks
        outputs.append(out)
    index_info = {"build_seconds": round(index_s, 3),
                  "chunks": len(eng.chunks),
                  "rerun": "whenever kb/ changes"}
    print(f"[ours] index build (one-off, outside per-message budget): "
          f"{index_s:.3f}s for {len(eng.chunks)} chunks; re-run when kb/ changes")
    return outputs, index_info


def run_baseline(records: list[dict]) -> list[dict]:
    """Baseline in mock mode, instrumented for per-step token attribution."""
    provider = baseline_mod.Provider(mock=True)
    kb = baseline_mod.load_kb()
    kb_by_name = dict(kb)
    outputs = []
    for rec in records:
        step_tokens: dict[str, int] = {}
        original = provider.complete

        def instrumented(prompt, usage, temperature=0.7, _orig=original,
                         _steps=step_tokens):
            before = usage.total_tokens
            reply = _orig(prompt, usage, temperature)
            if '"phone"' in prompt:
                step = "lead_extraction"
            elif "Reply with only the language name" in prompt:
                step = "language_detection"
            elif "Rewrite the reply" in prompt:
                step = "shortening"
            elif "Translate the reply" in prompt:
                step = "translation"
            else:
                step = "reply_generation"
            _steps[step] = _steps.get(step, 0) + (usage.total_tokens - before)
            return reply

        provider.complete = instrumented
        conversation = baseline_mod.Conversation(history=list(rec.get("history") or []))
        result = baseline_mod.handle_message(provider, kb, conversation, rec["message"])
        provider.complete = original
        # Reconstruct retrieved chunk text from the ids baseline returns.
        chunks = []
        docs = []
        for header in result["retrieved"]:
            m = re.match(r"\[(.+)#(\d+)\]", header)
            if m:
                docs.append(m.group(1))
                parts = baseline_mod.chunk(kb_by_name[m.group(1)])
                idx = int(m.group(2))
                if idx < len(parts):
                    chunks.append(parts[idx])
        outputs.append({
            "id": rec["id"], "reply": result["reply"],
            "lead_fields": result["lead_fields"],
            "refused": looks_like_refusal(result["reply"]),
            "retrieved_docs": docs, "retrieved_chunks": chunks,
            "provider_calls": result["provider_calls"],
            "tokens_by_step": step_tokens,
            "total_tokens": result["total_tokens"],
            "latency_s": result["latency_s"],
        })
    return outputs


def fmt(value, digits=3):
    if value is None:
        return "n/a (0 predicted)"
    if isinstance(value, float):
        return f"{value:.{digits}f}"
    return str(value)


def report_table(name: str, m: dict) -> list[str]:
    lines = [f"### {name}", "",
             "| Metric | Value |", "|---|---|"]
    for field_name, lf in m["lead_fields"].items():
        lines.append(f"| Lead {field_name} precision | {fmt(lf['precision'])} "
                     f"(tp={lf['tp']} fp={lf['fp']}) |")
        lines.append(f"| Lead {field_name} recall | {fmt(lf['recall'])} "
                     f"(tp={lf['tp']} fn={lf['fn']}) |")
    r = m["refusal"]
    lines.append(f"| Correct refusal (kb_answerable=false) | "
                 f"{fmt(r['false']['refusal_rate'])} "
                 f"({r['false']['refused']}/{r['false']['n']}) |")
    lines.append(f"| Refusal on answerable (lower is better) | "
                 f"{fmt(r['true']['refusal_rate'])} "
                 f"({r['true']['refused']}/{r['true']['n']}) |")
    lines.append(f"| Refusal on no-question (lower is better) | "
                 f"{fmt(r['null']['refusal_rate'])} "
                 f"({r['null']['refused']}/{r['null']['n']}) |")
    lines.append(f"| Correct refusal, phrase detector (both engines) | "
                 f"{fmt(m['refusal_phrase_detector']['false']['refusal_rate'])} "
                 f"({m['refusal_phrase_detector']['false']['refused']}/"
                 f"{m['refusal_phrase_detector']['false']['n']}) |")
    lines.append(f"| Script match (determinate items; "
                 f"{m['script_match']['either']} 'either' excluded) | "
                 f"{fmt(m['script_match']['rate'])} "
                 f"({m['script_match']['matched']}/{m['script_match']['n']}) |")
    g = m["groundedness"]
    lines.append(f"| Groundedness vs context used (BM25 + intent source docs) | "
                 f"{fmt(g['rate'])} ({g['supported']}/{g['total']}) |")
    gb = m["groundedness_bm25_only"]
    lines.append(f"| Groundedness vs raw BM25 chunks only | {fmt(gb['rate'])} "
                 f"({gb['supported']}/{gb['total']}) |")
    rd = m["retrieval_doc_recall"]
    lines.append(f"| Doc coverage end-to-end (BM25 + intent source docs) | "
                 f"{fmt(rd['rate'])} ({rd['hit']}/{rd['total']}) |")
    rb = m["retrieval_doc_recall_bm25_only"]
    lines.append(f"| Retrieval doc recall, raw BM25 only | {fmt(rb['rate'])} "
                 f"({rb['hit']}/{rb['total']}) |")
    rc = m["reference_fact_coverage"]
    lines.append(f"| Reference-fact coverage (floor; c041/c059 refs are "
                 f"label errors) | {fmt(rc['rate'])} "
                 f"({rc['covered']}/{rc['total']}) |")
    lines.append(f"| Provider calls / message | "
                 f"{m['provider_calls']['per_message']:.2f} "
                 f"(total {m['provider_calls']['total']}) |")
    lines.append(f"| Tokens / message | {m['tokens']['per_message']:.1f} "
                 f"(total {m['tokens']['total']}) |")
    for step, tok in sorted(m["tokens"]["by_step"].items()):
        lines.append(f"| Tokens step: {step} | {tok} total, "
                     f"{m['tokens']['by_step_per_message'][step]:.1f}/message |")
    cost = m["cost_usd"]
    lines.append(f"| Cost at ${cost['price_per_1m_tokens']:.2f}/1M tokens "
                 f"(illustrative) | ${cost['total']:.4f} total, "
                 f"${cost['per_message']:.6f}/message |")
    for step, usd in sorted(cost["by_step"].items()):
        lines.append(f"| Cost step: {step} | ${usd:.4f} total |")
    lines.append(f"| Latency mean / p95 | {m['latency_s']['mean'] * 1000:.2f} ms / "
                 f"{m['latency_s']['p95'] * 1000:.2f} ms |")
    lines.append("")
    return lines


def main() -> None:
    records = [json.loads(line) for line in
               (ROOT / "conversations.jsonl").read_text(encoding="utf-8").splitlines()
               if line.strip()]
    corrected = [corrected_record(r) for r in records]
    (ROOT / "results").mkdir(exist_ok=True)
    label_audit.main()

    ours, index_info = run_ours(records)
    baseline = run_baseline(records)

    for filename, outputs in (("ours_outputs.jsonl", ours),
                              ("baseline_outputs.jsonl", baseline)):
        with (ROOT / "results" / filename).open("w", encoding="utf-8") as fh:
            for o in outputs:
                row = {k: v for k, v in o.items()
                       if k not in ("retrieved_chunks", "bm25_chunks")}
                fh.write(json.dumps(row, ensure_ascii=False) + "\n")

    summary = {
        "index_build_one_off": index_info,
        "note": ("Baseline ran in --mock mode (no API key available): its call and "
                 "token counts are real for that pipeline; its reply quality is the "
                 "mock placeholder, not a real model. Our engine makes zero "
                 "provider calls."),
        "ours_original_labels": compute_metrics(ours, records),
        "ours_corrected_labels": compute_metrics(ours, corrected),
        "baseline_mock_original_labels": compute_metrics(baseline, records),
        "baseline_mock_corrected_labels": compute_metrics(baseline, corrected),
    }
    (ROOT / "results" / "eval_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    lines = ["# Eval report", "",
             "One command: `python eval.py` (stdlib only, no API key).", "",
             summary["note"], "",
             f"One-off indexing (outside per-message budget): "
             f"{index_info['build_seconds']:.3f}s for {index_info['chunks']} "
             f"chunks; re-run {index_info['rerun']}.", "",
             "## Per-language slice (ours, corrected labels)", "",
             "| lang_mode | n | script match | correct refusals |",
             "|---|---|---|---|"]
    for lang, s in sorted(
            summary["ours_corrected_labels"]["by_lang_mode"].items()):
        lines.append(f"| {lang} | {s['n']} | {s['script_matched']}/"
                     f"{s['script_n']} | {s['correct_refusals']}/"
                     f"{s['unanswerable_n']} |")
    lines += ["",
             "## Corrected labels (c009 phone=null, c030 kb_answerable=false; "
             "see label_audit.md)", ""]
    lines += report_table("Ours — deterministic, 0 provider calls",
                          summary["ours_corrected_labels"])
    lines += report_table("Baseline — mock mode",
                          summary["baseline_mock_corrected_labels"])
    lines += ["## Original labels (for comparison)", ""]
    lines += report_table("Ours — original labels",
                          summary["ours_original_labels"])
    lines += report_table("Baseline — mock, original labels",
                          summary["baseline_mock_original_labels"])
    (ROOT / "results" / "eval_report.md").write_text("\n".join(lines),
                                                     encoding="utf-8")

    for title, key in (("OURS (corrected labels)", "ours_corrected_labels"),
                       ("BASELINE MOCK (corrected labels)",
                        "baseline_mock_corrected_labels"),
                       ("OURS (original labels)", "ours_original_labels")):
        print(f"\n== {title} ==")
        for line in report_table(title, summary[key])[4:]:
            print(line)
    print("\nWrote results/ours_outputs.jsonl, results/baseline_outputs.jsonl,")
    print("results/eval_summary.json, results/eval_report.md, "
          "results/label_audit.md")


if __name__ == "__main__":
    main()
