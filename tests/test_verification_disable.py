"""Regression tests for the verification-disable interaction response flow."""

from __future__ import annotations

import importlib.util
import sys
import types
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import discord
import pytest
from discord.ext import commands


BOT_DIR = Path(__file__).resolve().parents[1] / "bot"


def _load_verification_module(monkeypatch):
    if str(BOT_DIR) not in sys.path:
        sys.path.insert(0, str(BOT_DIR))

    fake_tools = types.ModuleType("utils.Tools")
    fake_tools.blacklist_check = lambda: commands.check(lambda ctx: True)
    fake_tools.ignore_check = lambda: commands.check(lambda ctx: True)
    monkeypatch.setitem(sys.modules, "utils.Tools", fake_tools)

    module_name = "verification_disable_interaction_test"
    spec = importlib.util.spec_from_file_location(
        module_name,
        BOT_DIR / "cogs" / "commands" / "verification.py",
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, module_name, module)
    spec.loader.exec_module(module)
    return module


class _FakeCursor:
    def __init__(self, row=None) -> None:
        self.row = row

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False

    async def execute(self, *_args, **_kwargs):
        return None

    async def fetchone(self):
        return self.row


class _FakeDatabase:
    def __init__(self, row=None) -> None:
        self._cursor = _FakeCursor(row)

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False

    def cursor(self):
        return self._cursor

    async def commit(self):
        return None


def _unknown_interaction_error():
    response = SimpleNamespace(status=404, reason="Not Found", headers={})
    return discord.NotFound(
        response,
        {"code": 10062, "message": "Unknown interaction"},
    )


@pytest.mark.asyncio
async def test_disable_defers_before_database_work_and_does_not_retry_unknown_interaction(monkeypatch):
    module = _load_verification_module(monkeypatch)
    events: list[str] = []
    database = _FakeDatabase()

    def connect(_path):
        events.append("database")
        return database

    monkeypatch.setattr(module.aiosqlite, "connect", connect)

    async def defer():
        events.append("defer")

    interaction = SimpleNamespace(
        response=SimpleNamespace(is_done=Mock(return_value=False)),
        is_expired=Mock(return_value=False),
    )
    ctx = SimpleNamespace(
        interaction=interaction,
        guild=SimpleNamespace(id=99101),
        defer=AsyncMock(side_effect=defer),
        send=AsyncMock(side_effect=_unknown_interaction_error()),
    )

    await module.Verification.verification_disable.callback(SimpleNamespace(), ctx)

    assert events == ["defer", "database"]
    ctx.defer.assert_awaited_once()
    # The failed 10062 follow-up is logged and swallowed; the handler never
    # makes a second response attempt with the expired/unknown interaction.
    ctx.send.assert_awaited_once_with("Verification system is not set up.")


@pytest.mark.asyncio
async def test_disable_skips_response_when_interaction_token_is_expired(monkeypatch):
    module = _load_verification_module(monkeypatch)
    monkeypatch.setattr(module.aiosqlite, "connect", lambda _path: _FakeDatabase())

    interaction = SimpleNamespace(
        response=SimpleNamespace(is_done=Mock(return_value=True)),
        is_expired=Mock(return_value=True),
    )
    ctx = SimpleNamespace(
        interaction=interaction,
        guild=SimpleNamespace(id=99102),
        defer=AsyncMock(),
        send=AsyncMock(),
    )

    await module.Verification.verification_disable.callback(SimpleNamespace(), ctx)

    ctx.defer.assert_not_awaited()
    ctx.send.assert_not_awaited()
