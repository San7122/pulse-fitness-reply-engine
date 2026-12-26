#!/usr/bin/env python3
"""CLI entry point and backwards-compatible facade.

The implementation lives in the :mod:`pulse_engine` package (see README
for the module map); this file exists so ``python engine.py "<message>"``
and ``import engine`` keep working exactly as before.

Design in one paragraph: zero provider calls. Lead extraction is regex +
validation, language/script detection is character counting plus a
romanized Nepali marker list, retrieval is BM25 over heading-aware KB
chunks with a hand-built transliteration/synonym concept map (English /
Devanagari / romanized Nepali surface forms -> one canonical token), and
answers are composed from KB facts: table values parsed out of the KB at
index time and extractive sentences from retrieved chunks, rendered
through trilingual templates for the intents where the KB has no document
in the customer's script. When retrieval confidence is low, or the
question's salient terms have no support anywhere in the KB, the engine
refuses and escalates instead of improvising.

Stdlib only. Python 3.10+.
"""
from __future__ import annotations

import json
import sys

from pulse_engine import Engine, LanguageMode, LeadFields, Result, handle_message
from pulse_engine.kb import BM25, Chunk, load_chunks
from pulse_engine.language import detect_mode, reply_script
from pulse_engine.leads import extract_branch, extract_lead, extract_name, extract_phone
from pulse_engine.text import ascii_digits, concepts, raw_tokens

__all__ = [
    "BM25", "Chunk", "Engine", "LanguageMode", "LeadFields", "Result",
    "ascii_digits", "concepts", "detect_mode", "extract_branch",
    "extract_lead", "extract_name", "extract_phone", "handle_message",
    "load_chunks", "raw_tokens", "reply_script",
]


def main(argv: list[str] | None = None) -> int:
    """Print the engine result for one message as JSON."""
    message = " ".join(argv if argv is not None else sys.argv[1:]) \
        or "sauna thamel ma cha ki chhaina?"
    print(json.dumps(handle_message(message).as_dict(),
                     ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
