"""Small pure formatting helpers shared by help output and its unit tests."""

from __future__ import annotations

from typing import Any, Optional


def format_command_title(command: Any) -> str:
    """Build a non-empty help heading from the canonical command name."""
    command_name = getattr(command, "qualified_name", "") or getattr(command, "name", "")
    return f"{str(command_name).title()} Command" if command_name else "Command Help"


def format_command_usage(command: Any, prefix: Optional[str] = None) -> str:
    """Return the canonical prefix invocation, including its command/group name."""
    command_name = getattr(command, "qualified_name", "") or getattr(command, "name", "")
    signature = str(getattr(command, "signature", "") or "").strip()
    invocation = f"{prefix or '>'}{command_name}".rstrip()
    return f"{invocation} {signature}" if signature else invocation
