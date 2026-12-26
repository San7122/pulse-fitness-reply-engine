"""Filesystem layout and tenant profile loading.

Kept separate so every other module receives paths/profile from one place
and a missing or malformed profile fails loudly at import, not mid-reply.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
KB_DIR = ROOT / "kb"
PROFILE_PATH = ROOT / "business_profile.json"


def _load_profile() -> dict[str, Any]:
    try:
        return json.loads(PROFILE_PATH.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise RuntimeError(f"business profile not found: {PROFILE_PATH}") from exc
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"business profile is not valid JSON: {exc}") from exc


PROFILE: dict[str, Any] = _load_profile()
