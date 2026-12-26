#!/usr/bin/env python3
"""
Consistency audit of conversations.jsonl labels against kb/ and
business_profile.json. The task says the labels contain at least one
deliberate error; this script is how we looked, so the finding is
reproducible rather than eyeballed.

Checks:
 1. Labelled phone numbers against the profile's validation rules
    (10 digits, starts 97/98, not one of the business's own numbers).
 2. Numbers in reference_answer that appear nowhere in kb/ (allowing
    arithmetic derivations and numbers the customer themselves supplied).
 3. kb_answerable=true items with no kb_doc_ids, or tagged account-specific.
 4. expected_reply_script against the actual script of the message.
 5. Labelled preferred_branch actually named in the message.
 6. Semantic spot-checks where a reference answer makes a scope claim
    (e.g. how many days the gym closes for Dashain) against the KB text.

Output: results/label_audit.md and results/label_audit.json
"""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).parent
DEVA = str.maketrans("०१२३४५६७८९", "0123456789")


def numbers(text: str) -> set[str]:
    text = text.translate(DEVA)
    return {n.replace(",", "") for n in re.findall(r"\d[\d,]*", text)}


def main() -> None:
    records = [json.loads(line) for line in
               (ROOT / "conversations.jsonl").read_text(encoding="utf-8").splitlines()
               if line.strip()]
    kb_text = "\n".join(p.read_text(encoding="utf-8")
                        for p in sorted((ROOT / "kb").glob("*.md")))
    kb_numbers = numbers(kb_text)
    profile = json.loads((ROOT / "business_profile.json").read_text(encoding="utf-8"))
    business = {re.sub(r"\D", "", n) for n in profile["business_contact_numbers"]}

    findings = []

    for r in records:
        lead = r["expected_lead_fields"]
        # 1. Phone label validity
        phone = lead.get("phone")
        if phone:
            if phone in business:
                findings.append((r["id"], "phone label is the business's own number",
                                 phone))
            elif not (len(phone) == 10 and phone[:2] in ("97", "98")):
                findings.append((r["id"],
                                 "phone label violates profile rule (10 digits, "
                                 "starts 97/98)", f"{phone} in message: {r['message']!r}"))
        # 2. Reference numbers unsupported by KB
        ref = r.get("reference_answer")
        if ref:
            extra = numbers(ref) - kb_numbers - numbers(r["message"])
            # Allow simple arithmetic derivations (e.g. 8500 + 500 = 9000).
            # Derivation must use numbers from a single KB document
            # (8500 + 500 = 9000 in kb/04), not any pair across the KB.
            doc_ints = [{int(n) for n in numbers(
                p.read_text(encoding="utf-8")) if n.isdigit()}
                for p in sorted((ROOT / "kb").glob("*.md"))]
            extra = {n for n in extra if not any(
                int(n) == a + b or int(n) == abs(a - b)
                for ints in doc_ints for a in ints for b in ints)}
            if extra:
                findings.append((r["id"],
                                 "reference_answer contains number(s) absent from kb/ "
                                 "and not derivable from KB numbers",
                                 f"{sorted(extra)} in: {ref!r}"))
        # 3. Answerable but no source doc / account-specific
        if r["kb_answerable"] is True and not r["kb_doc_ids"]:
            findings.append((r["id"],
                             "kb_answerable=true but kb_doc_ids is empty",
                             f"tags={r['tags']} message={r['message']!r} "
                             f"reference={ref!r}"))
        # 4. Script label vs message script
        deva = len(re.findall(r"[ऀ-ॿ]", r["message"]))
        latin = len(re.findall(r"[A-Za-z]", r["message"]))
        expected = r["expected_reply_script"]
        if expected == "devanagari" and deva == 0:
            findings.append((r["id"], "script label devanagari but message has "
                             "no Devanagari", r["message"]))
        if expected == "latin" and latin == 0:
            findings.append((r["id"], "script label latin but message has "
                             "no Latin", r["message"]))
        # 5. Branch label named in message?
        branch = lead.get("preferred_branch")
        if branch:
            variants = {"Thamel": ["thamel", "थमेल"],
                        "Baluwatar": ["baluwatar", "बालुवाटार"],
                        "Jhamsikhel": ["jhamsikhel", "झम्सिखेल"]}[branch]
            if not any(v in r["message"].lower() for v in variants):
                findings.append((r["id"],
                                 f"preferred_branch={branch} not named in message",
                                 r["message"]))

    # 6. Plan-price consistency: "Plus NPR 4,500" style claims in a reference
    #    answer must match a price in that plan's row of kb/04's table.
    pricing = (ROOT / "kb" / "04-membership-pricing.md").read_text(encoding="utf-8")
    plan_prices = {}
    for plan in ("Basic", "Plus", "Premium"):
        m = re.search(rf"\|\s*{plan}\s*\|[^|]*\|\s*([\d,]+)\s*\|\s*([\d,]+)"
                      rf"\s*\|\s*([\d,]+)\s*\|\s*([\d,]+)", pricing)
        if m:
            plan_prices[plan] = {g.replace(",", "") for g in m.groups()}
    for r in records:
        ref = r.get("reference_answer") or ""
        for plan, amount in re.findall(
                r"(Basic|Plus|Premium)\D{0,16}?(\d[\d,]{2,}\d)", ref):
            if amount.replace(",", "") not in plan_prices.get(plan, set()):
                findings.append((r["id"],
                                 f"reference_answer prices {plan} at {amount}, which "
                                 f"is not in {plan}'s row in kb/04 "
                                 f"({sorted(plan_prices.get(plan, []))})",
                                 ref))

    # 7. Semantic scope check: Dashain closure length.
    # KB 03-opening-hours.md: "all branches close on the first day of Dashain
    # ... On all other public holidays branches run Sunday hours."
    for r in records:
        ref = r.get("reference_answer") or ""
        if "पाँच दिन" in ref or "paanch din" in ref.lower() \
                or "five days" in ref.lower():
            findings.append((r["id"],
                             "reference_answer claims all five Dashain days closed; "
                             "kb/03-opening-hours.md says only the first day closes "
                             "and other public holidays run Sunday hours",
                             ref))

    out = {"records_checked": len(records),
           "findings": [{"id": i, "issue": issue, "evidence": ev}
                        for i, issue, ev in findings]}
    (ROOT / "results").mkdir(exist_ok=True)
    (ROOT / "results" / "label_audit.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")

    lines = ["# Label audit — conversations.jsonl vs kb/", "",
             f"Records checked: {len(records)}. Findings: {len(findings)}.", ""]
    for i, issue, ev in findings:
        lines += [f"## {i}: {issue}", "", f"Evidence: {ev}", ""]
    lines += ["## Interpretation", "",
              "- c009: the labelled phone is an order id (starts 77, not a Nepali "
              "mobile). Correct label: phone=null. Extracting it would be exactly "
              "the false-positive lead the task warns about.",
              "- c030: account-specific balance question labelled answerable with an "
              "invented reference answer (42 days). Correct label: "
              "kb_answerable=false; a grounded bot must refuse/escalate.",
              "- c041: reference price for Plus (NPR 4,500) contradicts kb/04 and "
              "kb/05 (NPR 5,200).",
              "- c059: reference answer overstates Dashain closure (all five days) "
              "against kb/03 (first day only).",
              "",
              "Eval reports metrics against the original labels and against "
              "corrected labels (c009 phone=null, c030 kb_answerable=false). "
              "c041/c059 reference errors do not change any metric denominator; "
              "they are recorded here so nobody tunes the engine to reproduce them.",
              ""]
    (ROOT / "results" / "label_audit.md").write_text("\n".join(lines),
                                                     encoding="utf-8")
    print(f"{len(findings)} findings across {len(records)} records")
    for i, issue, _ in findings:
        print(f"  {i}: {issue}")


if __name__ == "__main__":
    main()
