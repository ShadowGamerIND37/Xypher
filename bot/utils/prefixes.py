"""Default text prefixes accepted alongside each guild's configured prefix."""

from __future__ import annotations

from typing import Optional

DEFAULT_PREFIXES: tuple[str, ...] = ("-", ">", "!", "?")


def get_prefixes(primary: Optional[str] = None) -> tuple[str, ...]:
    """Return the guild's configured prefix followed by the four built-in defaults."""
    candidates = ((str(primary),) if primary else ()) + DEFAULT_PREFIXES
    return tuple(dict.fromkeys(prefix for prefix in candidates if prefix))
