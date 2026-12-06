"""Safe Discord message/reply helpers for replies whose source can disappear."""

from __future__ import annotations

import logging
from typing import Any

import discord


logger = logging.getLogger(__name__)


def is_unknown_message_reference(error: BaseException) -> bool:
    """Return whether Discord rejected only the reply reference as missing."""
    if not isinstance(error, discord.HTTPException):
        return False

    if isinstance(error, discord.NotFound) and getattr(error, "code", None) == 10008:
        return True

    if getattr(error, "code", None) != 50035:
        return False

    details = f"{getattr(error, 'text', '')} {error}".casefold()
    return "message_reference" in details and "unknown message" in details


async def send_reply_with_fallback(
    channel: Any,
    *,
    reply_to: Any = None,
    content: str | None = None,
    mention_author: bool = True,
    **kwargs: Any,
) -> Any:
    """Reply to a message, falling back to a regular channel send if it was deleted."""
    if reply_to is not None:
        try:
            return await reply_to.reply(
                content,
                mention_author=mention_author,
                **kwargs,
            )
        except discord.HTTPException as exc:
            if not is_unknown_message_reference(exc):
                raise
            logger.info(
                "Reply source %s is no longer available; sending without a reference.",
                getattr(reply_to, "id", "unknown"),
            )

    return await channel.send(content, **kwargs)
