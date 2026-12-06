"""Tests for the bare-bot-mention welcome panel."""

from __future__ import annotations

import importlib.util
import sys
import types
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import discord
import pytest

ROOT = Path(__file__).resolve().parents[1]
BOT_DIR = ROOT / "bot"
if str(BOT_DIR) not in sys.path:
    sys.path.insert(0, str(BOT_DIR))

# The shared test suite installs a safe `utils` package shim. The mention cog's
# legacy blacklist helper module has import-time dependencies, so briefly stub
# those imports while loading the cog without polluting other tests.
_MISSING = object()
utils_package = sys.modules["utils"]
previous_get_config = getattr(utils_package, "getConfig", _MISSING)
previous_tools = sys.modules.get("utils.Tools")

async def _unused_get_config(_guild_id):
    return {"prefix": ">"}

async def _unused_get_ignore_data(_guild_id):
    return {"user": set(), "channel": set()}

if previous_get_config is _MISSING:
    utils_package.getConfig = _unused_get_config
if previous_tools is None or not hasattr(previous_tools, "get_ignore_data"):
    tools_stub = types.ModuleType("utils.Tools")
    tools_stub.get_ignore_data = _unused_get_ignore_data
    sys.modules["utils.Tools"] = tools_stub

try:
    spec = importlib.util.spec_from_file_location(
        "xypher_mention_test", BOT_DIR / "cogs" / "events" / "mention.py"
    )
    assert spec is not None and spec.loader is not None
    mention_mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mention_mod
    spec.loader.exec_module(mention_mod)
finally:
    if previous_get_config is _MISSING:
        del utils_package.getConfig
    else:
        utils_package.getConfig = previous_get_config
    if previous_tools is None:
        sys.modules.pop("utils.Tools", None)
    else:
        sys.modules["utils.Tools"] = previous_tools


class FakeChannel:
    def __init__(self) -> None:
        self.id = 321
        self.sent: list[dict] = []

    async def send(self, **kwargs) -> None:
        self.sent.append(kwargs)


class FakeGuild:
    id = 789

    def __init__(self) -> None:
        self.owner = SimpleNamespace(name="owner", display_name="Server Owner")

    def get_member(self, user_id: int):
        return self.owner if user_id == 456 else None


class FakeBot:
    def __init__(self) -> None:
        self.user = SimpleNamespace(id=999, name="Xypher", display_name="Xypher")
        self.owner_ids = {456}

    def get_user(self, user_id: int):
        return None


@pytest.mark.asyncio
async def test_bare_mention_sends_custom_emoji_profile_and_live_prefix(monkeypatch):
    bot = FakeBot()
    guild = FakeGuild()
    channel = FakeChannel()
    message = SimpleNamespace(
        author=SimpleNamespace(id=123, bot=False),
        guild=guild,
        channel=channel,
        mentions=[bot.user],
        content=f"<@{bot.user.id}>",
    )
    cog = mention_mod.Mention(bot)
    cog.is_blacklisted = AsyncMock(return_value=False)
    monkeypatch.setattr(
        mention_mod,
        "get_ignore_data",
        AsyncMock(return_value={"user": set(), "channel": set()}),
    )
    monkeypatch.setattr(
        mention_mod,
        "getConfig",
        AsyncMock(return_value={"prefix": "?"}),
    )

    await cog.on_message(message)

    assert len(channel.sent) == 1
    sent = channel.sent[0]
    assert isinstance(sent["view"], mention_mod.MentionWelcomeView)
    assert sent["allowed_mentions"].to_dict() == discord.AllowedMentions.none().to_dict()
    assert len(sent["view"].to_components()) == 2

    container = sent["view"].children[0]
    text = "\n".join(
        item.content
        for item in container.children
        if isinstance(item, discord.ui.TextDisplay)
    )
    assert "Xypher" in text
    assert "Owner:** Server Owner" in text
    assert "Server Prefix:** `?`" in text
    assert "Default Prefixes:** `-`, `>`, `!`, `?`" in text
    assert "accepted in servers and DMs" in text
    assert "Mention Prefix" in text
    assert "setprefix" not in text.lower()

    buttons = sent["view"].children[1].children
    assert [button.label for button in buttons] == ["Invite Xypher", "Support Server"]
    assert buttons[0].url == mention_mod.INVITE_URL
    assert buttons[1].url == mention_mod.SUPPORT_SERVER_URL


@pytest.mark.asyncio
async def test_mention_with_extra_text_does_not_send_the_bare_ping_panel(monkeypatch):
    bot = FakeBot()
    channel = FakeChannel()
    message = SimpleNamespace(
        author=SimpleNamespace(id=123, bot=False),
        guild=FakeGuild(),
        channel=channel,
        mentions=[bot.user],
        content=f"<@{bot.user.id}> help me",
    )
    cog = mention_mod.Mention(bot)
    cog.is_blacklisted = AsyncMock(return_value=False)
    monkeypatch.setattr(
        mention_mod,
        "get_ignore_data",
        AsyncMock(return_value={"user": set(), "channel": set()}),
    )
    config_mock = AsyncMock(return_value={"prefix": "?"})
    monkeypatch.setattr(mention_mod, "getConfig", config_mock)

    await cog.on_message(message)

    assert channel.sent == []
    config_mock.assert_not_awaited()
