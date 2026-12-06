"""Pure formatting helpers for guild information cards."""

from __future__ import annotations

from typing import Iterable


TEXT_DISPLAY_LIMIT = 3500


def format_guild_features(features: Iterable[str], marker: str) -> str:
    """Render every Discord guild feature and include an accurate total."""
    labels = [str(feature).replace("_", " ").title() for feature in features]
    if not labels:
        return ""

    lines = "\n".join(f"{marker}>: {label}" for label in labels)
    return f"\n\n**__Server Features ({len(labels)})__**\n{lines}"


def split_text_for_displays(text: str, limit: int = TEXT_DISPLAY_LIMIT) -> list[str]:
    """Split text at line boundaries into safe Text Display component sizes."""
    if limit < 1:
        raise ValueError("Text Display limit must be positive")
    if not text:
        return []

    chunks: list[str] = []
    current = ""
    for line in text.splitlines(keepends=True):
        while len(line) > limit:
            if current:
                chunks.append(current)
                current = ""
            chunks.append(line[:limit])
            line = line[limit:]

        if len(current) + len(line) > limit:
            if current:
                chunks.append(current)
            current = line
        else:
            current += line

    if current:
        chunks.append(current)
    return chunks
