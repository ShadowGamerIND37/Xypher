"""Small, deterministic intent checks shared by tool routing and reports."""

from __future__ import annotations

import re


_ROLE_MOVE_ACTION_RE = re.compile(r"\b(?:move|put|place|reorder|reposition|rank|set)\b", re.IGNORECASE)
_ROLE_MOVE_RELATION_RE = re.compile(
    r"\b(?:above|below|under|underneath|beneath|over|higher(?:\s+than)?|lower(?:\s+than)?|"
    r"before|after|position|rank)\b",
    re.IGNORECASE,
)
_ROLE_REFERENCE_RE = re.compile(r"\broles?\b|<@&\d+>|(?<!\w)@[\w-]+", re.IGNORECASE)
_ROLE_MOVE_ADVICE_RE = re.compile(
    r"\bhow\s+(?:do|can|could|would|should)\s+i\b|\bshould\s+(?:i|we)\b|\bcan\s+i\b",
    re.IGNORECASE,
)


def is_role_reorder_request(instruction: str) -> bool:
    """Return true for explicit role hierarchy change requests, not general questions."""
    text = (instruction or "").strip()
    if not text or _ROLE_MOVE_ADVICE_RE.search(text):
        return False
    return bool(
        _ROLE_MOVE_ACTION_RE.search(text)
        and _ROLE_MOVE_RELATION_RE.search(text)
        and _ROLE_REFERENCE_RE.search(text)
    )
