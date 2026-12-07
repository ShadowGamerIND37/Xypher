"""Regression tests for unban races against concurrent moderators."""

from __future__ import annotations

import importlib.util
import sys
import types
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import discord
import pytest
from discord.ext import commands


BOT_DIR = Path(__file__).resolve().parents[1] / "bot"


def _load_unban_module(monkeypatch):
    if str(BOT_DIR) not in sys.path:
        sys.path.insert(0, str(BOT_DIR))

    fake_tools = types.ModuleType("utils.Tools")
    fake_tools.blacklist_check = lambda: commands.check(lambda ctx: True)
    fake_tools.ignore_check = lambda: commands.check(lambda ctx: True)
    monkeypatch.setitem(sys.modules, "utils.Tools", fake_tools)

    module_name = "unban_command_race_test"
    spec = importlib.util.spec_from_file_location(
        module_name,
        BOT_DIR / "cogs" / "moderation" / "unban.py",
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    return module


def _not_found_unknown_ban() -> discord.NotFound:
    response = SimpleNamespace(status=404, reason="Not Found")
    return discord.NotFound(response, {"code": 10026, "message": "Unknown Ban"})


def _context(guild):
    avatar = SimpleNamespace(url="https://cdn.example/avatar.png")
    user = SimpleNamespace(
        id=73001,
        name="Target User",
        avatar=None,
        default_avatar=avatar,
        send=AsyncMock(),
    )
    moderator = SimpleNamespace(
        id=73002,
        avatar=None,
        default_avatar=avatar,
        display_avatar=avatar,
    )
    ctx = SimpleNamespace(guild=guild, author=moderator, send=AsyncMock())
    return ctx, user


@pytest.mark.asyncio
async def test_unban_reports_unknown_ban_from_initial_lookup(monkeypatch):
    module = _load_unban_module(monkeypatch)
    guild = SimpleNamespace(
        name="Test Guild",
        fetch_ban=AsyncMock(side_effect=_not_found_unknown_ban()),
        unban=AsyncMock(),
    )
    ctx, user = _context(guild)
    cog = module.Unban(SimpleNamespace())

    await module.Unban.unban.callback(cog, ctx, user, reason="test")

    guild.fetch_ban.assert_awaited_once_with(user)
    guild.unban.assert_not_awaited()
    user.send.assert_not_awaited()
    view = ctx.send.await_args.kwargs["view"]
    assert view.has_components_v2()
    description = "\n".join(
        item.content for item in view.walk_children() if isinstance(item, discord.ui.TextDisplay)
    )
    assert "not currently banned" in description.lower()


@pytest.mark.asyncio
async def test_unban_handles_race_when_another_moderator_unbans_first(monkeypatch):
    module = _load_unban_module(monkeypatch)
    guild = SimpleNamespace(
        name="Test Guild",
        fetch_ban=AsyncMock(return_value=SimpleNamespace(user=SimpleNamespace(id=73001))),
        unban=AsyncMock(side_effect=_not_found_unknown_ban()),
    )
    ctx, user = _context(guild)
    cog = module.Unban(SimpleNamespace())

    await module.Unban.unban.callback(cog, ctx, user, reason="test")

    guild.fetch_ban.assert_awaited_once_with(user)
    guild.unban.assert_awaited_once()
    user.send.assert_not_awaited()
    view = ctx.send.await_args.kwargs["view"]
    assert view.has_components_v2()
    description = "\n".join(
        item.content for item in view.walk_children() if isinstance(item, discord.ui.TextDisplay)
    )
    assert "no longer banned" in description.lower()
    assert "another moderator" in description.lower()
