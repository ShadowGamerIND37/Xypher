"""Small pure formatting helpers shared by help output and its unit tests."""

from __future__ import annotations

import re
from typing import Any, Callable, Optional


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


def format_help_command_examples(
    text: str,
    prefix: Optional[str] = None,
    command_lookup: Optional[Callable[[str], Any]] = None,
) -> str:
    """Render documented command tokens with the active prefix, preserving slash-only examples."""
    active_prefix = prefix or ">"

    def format_token(match: re.Match[str]) -> str:
        command = match.group(1).strip()
        if not command:
            return match.group(0)

        # Replace the hard-coded default-prefix examples in legacy category cogs.
        if command.startswith(">"):
            command = command[1:].lstrip()
        elif command.startswith("/"):
            prefix_command = command[1:].strip()
            if command_lookup is None or not command_lookup(prefix_command):
                return match.group(0)
            command = prefix_command

        return f"`{active_prefix}{command}`"

    return re.sub(r"`([^`]+)`", format_token, text)
