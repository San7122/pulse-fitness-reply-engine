"""Language/script detection: character counting plus marker words.

This is a counting problem, not a modelling problem — the baseline spent a
provider call on it. ``LanguageMode`` is a ``str`` enum so values serialise
to the same JSON strings as before (``"en"``, ``"ne_deva"``, ...).
"""
from __future__ import annotations

import re
from enum import Enum

from .text import raw_tokens


class LanguageMode(str, Enum):
    EN = "en"
    NE_DEVA = "ne_deva"
    NE_LATIN = "ne_latin"
    MIXED = "mixed"


_ROMAN_MARKERS = {
    "kati", "cha", "chha", "chhaina", "milcha", "milchha", "parcha",
    "parchha", "mero", "naam", "tapain", "tapai", "sakha", "shakha",
    "khulcha", "aaitabar", "baje", "mahina", "chahanchu", "chahanchhu",
    "ho", "ra", "ma", "ko", "lai", "bata", "pani", "ki", "bhane", "ghar",
    "dinus", "sanga", "bhaneko", "sune", "thiye", "garna", "chalauna",
    "liyekochu", "samaya", "mulya", "shulka", "bhuktani", "kistabandi",
    "nau", "aath", "char", "panch", "sat", "sadasyata",
}
_ENGLISH_MARKERS = {
    "the", "is", "are", "how", "what", "can", "do", "does", "i", "my",
    "you", "please", "much", "there", "have", "want", "join", "branch",
    "monthly", "membership", "price", "cost", "call", "name", "number",
}


def detect_mode(message: str) -> LanguageMode:
    """Classify a message into a language mode by script + marker words."""
    deva = len(re.findall(r"[ऀ-ॿ]", message))
    latin = len(re.findall(r"[A-Za-z]", message))
    if deva and latin:
        # Code-switched: reply in the dominant script.
        if deva >= latin * 0.5:
            return LanguageMode.NE_DEVA
        return LanguageMode.MIXED
    if deva:
        return LanguageMode.NE_DEVA
    toks = set(raw_tokens(message))
    roman = len(toks & _ROMAN_MARKERS)
    english = len(toks & _ENGLISH_MARKERS)
    if roman >= 2 or (roman >= 1 and english == 0):
        return LanguageMode.NE_LATIN
    return LanguageMode.EN


def reply_script(mode: str) -> str:
    """Script a reply in this mode should use: latin or devanagari."""
    return "devanagari" if mode == LanguageMode.NE_DEVA else "latin"
