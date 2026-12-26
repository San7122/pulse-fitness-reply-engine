"""Tokenisation and normalisation shared by retrieval and extraction."""
from __future__ import annotations

import re

from .concepts import CONCEPTS, STOPWORDS

_DEVA_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")


def ascii_digits(text: str) -> str:
    """Convert Devanagari digits to ASCII digits."""
    return text.translate(_DEVA_DIGITS)


# \w alone splits Devanagari combining marks; include the block.
_TOKEN = re.compile(r"[\w\u0900-\u097F]+", re.UNICODE)


def raw_tokens(text: str) -> list[str]:
    """Lowercased word tokens, script preserved."""
    return _TOKEN.findall(ascii_digits(text).lower())


def concepts(text: str) -> list[str]:
    """Tokenise and map surface forms to canonical concepts, dropping stopwords."""
    out = []
    for tok in raw_tokens(text):
        canon = CONCEPTS.get(tok, tok)
        if canon in STOPWORDS or tok in STOPWORDS:
            continue
        out.append(canon)
    return out
