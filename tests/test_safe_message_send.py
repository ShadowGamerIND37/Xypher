from __future__ import annotations

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import discord
import pytest

from utils.safe_message_send import is_unknown_message_reference, send_reply_with_fallback


def _http_error(code: int, details: str) -> discord.HTTPException:
    response = SimpleNamespace(status=400, reason="Bad Request")
    return discord.HTTPException(
        response,
        {"code": code, "message": details},
    )


def test_unknown_reply_reference_falls_back_to_regular_channel_send():
    async def _run():
        channel = SimpleNamespace(send=AsyncMock(return_value="posted"))
        reply_to = SimpleNamespace(
            id=123,
            reply=AsyncMock(
                side_effect=_http_error(
                    50035,
                    "Invalid Form Body\nIn message_reference: Unknown message",
                )
            ),
        )

        result = await send_reply_with_fallback(
            channel,
            reply_to=reply_to,
            content="AI response",
            mention_author=True,
            allowed_mentions="mentions",
        )

        assert result == "posted"
        reply_to.reply.assert_awaited_once_with(
            "AI response",
            mention_author=True,
            allowed_mentions="mentions",
        )
        channel.send.assert_awaited_once_with(
            "AI response",
            allowed_mentions="mentions",
        )

    asyncio.run(_run())


def test_only_unknown_message_reference_errors_are_retried():
    async def _run():
        channel = SimpleNamespace(send=AsyncMock())
        invalid_payload = _http_error(50035, "Invalid Form Body\nIn content: too long")
        reply_to = SimpleNamespace(id=456, reply=AsyncMock(side_effect=invalid_payload))

        assert not is_unknown_message_reference(invalid_payload)
        with pytest.raises(discord.HTTPException):
            await send_reply_with_fallback(
                channel,
                reply_to=reply_to,
                content="AI response",
            )
        channel.send.assert_not_awaited()

    asyncio.run(_run())
