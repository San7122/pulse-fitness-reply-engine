"""Regenerate demo/index.html with replies taken from the real engine.

The demo is a presentation layer only: every bot reply embedded in the page
is produced here by calling ``pulse_engine.handle_message`` at generation
time, so the page can never show a reply the engine would not give.
Run from the repository root:  python demo/generate_demo.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from pulse_engine import handle_message  # noqa: E402

EXAMPLE_MESSAGES = [
    "What is the monthly price of Premium at Jhamsikhel?",
    "sauna thamel ma cha ki chhaina?",
    "थामेलमा पार्किङ छ?",
    "मूल्य कति छ?",
    "What is the wifi password?",
    "mero naam Sita ho, number 9841234567, Baluwatar branch man paryo",
    "free trial cha?",
    "What time do you open on Saturday?",
]

MODE_LABELS = {
    "LanguageMode.EN": "English",
    "LanguageMode.NE_DEVA": "Nepali (Devanagari)",
    "LanguageMode.NE_LATIN": "Romanized Nepali",
}


def build_examples() -> list[dict]:
    examples = []
    for message in EXAMPLE_MESSAGES:
        result = handle_message(message)
        examples.append(
            {
                "message": message,
                "reply": result.reply,
                "lead_fields": {
                    "name": result.lead_fields.name,
                    "phone": result.lead_fields.phone,
                    "preferred_branch": result.lead_fields.preferred_branch,
                },
                "refused": result.refused,
                "mode": MODE_LABELS[str(result.mode)],
                "provider_calls": result.provider_calls,
            }
        )
    return examples


def main() -> None:
    template = (Path(__file__).parent / "template.html").read_text(encoding="utf-8")
    examples_json = json.dumps(build_examples(), ensure_ascii=False, indent=2)
    html = template.replace("__EXAMPLES_JSON__", examples_json)
    out = Path(__file__).parent / "index.html"
    out.write_text(html, encoding="utf-8")
    print(f"wrote {out} with {len(EXAMPLE_MESSAGES)} engine-generated examples")


if __name__ == "__main__":
    main()
