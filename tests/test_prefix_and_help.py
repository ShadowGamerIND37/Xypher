"""Regression tests for canonical command help and the guild prefix command."""

from __future__ import annotations

import asyncio
import importlib.util
import inspect
import sys
import types
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import discord
import pytest
from discord.ext import commands

ROOT = Path(__file__).resolve().parents[1]
BOT_DIR = ROOT / "bot"


def _load_setprefix_module():
    path = BOT_DIR / "cogs" / "commands" / "setprefix.py"
    spec = importlib.util.spec_from_file_location("xypher_setprefix_test", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _load_extraowner_module(monkeypatch):
    fake_tools = types.ModuleType("utils.Tools")
    fake_tools.blacklist_check = lambda: commands.check(lambda ctx: True)
    fake_tools.ignore_check = lambda: commands.check(lambda ctx: True)
    monkeypatch.setitem(sys.modules, "utils.Tools", fake_tools)
    path = BOT_DIR / "cogs" / "commands" / "extraown.py"
    spec = importlib.util.spec_from_file_location("xypher_extraowner_help_test", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_help_usage_includes_canonical_command_and_signature():
    from utils.help_formatting import format_command_title, format_command_usage

    alias_invocation = SimpleNamespace(
        name="owner",
        qualified_name="extraowner",
        signature="[option] [user]",
    )
    assert format_command_title(alias_invocation) == "Extraowner Command"
    assert format_command_usage(alias_invocation, ">") == ">extraowner [option] [user]"
    assert format_command_usage(SimpleNamespace(qualified_name="ping", signature=""), "!") == "!ping"
    assert format_command_usage(SimpleNamespace(name="help", signature="[command]"), None) == ">help [command]"


def test_four_builtin_prefixes_are_kept_with_a_server_custom_prefix():
    from utils.prefixes import DEFAULT_PREFIXES, get_prefixes

    assert DEFAULT_PREFIXES == ("-", ">", "!", "?")
    assert len(get_prefixes(">")) == 4
    assert set(get_prefixes("xy")) == {"xy", *DEFAULT_PREFIXES}


def test_extraowner_alias_has_actionable_help_and_correct_signature(monkeypatch):
    module = _load_extraowner_module(monkeypatch)
    command = module.Extraowner.extraowner

    assert command.name == "extraowner"
    assert "owner" in command.aliases
    assert command.signature == "[option] [user]"
    assert "extraowner set @user" in command.help
    assert "extraowner view" in command.help
    assert "extraowner reset" in command.help


def test_setprefix_validation_and_administrator_requirement():
    module = _load_setprefix_module()

    assert module.validate_prefix("?") == ("?", None)
    assert module.validate_prefix("xy") == ("xy", None)
    assert module.validate_prefix("  !  ") == ("!", None)
    assert module.validate_prefix("") == (None, "The prefix cannot be empty.")
    assert module.validate_prefix("two words")[0] is None
    assert module.validate_prefix("123456")[0] is None

    command = module.SetPrefix.setprefix
    assert command.name == "setprefix"
    assert "Administrator required" in command.help
    assert command.checks

    async def check_permissions() -> None:
        ctx = SimpleNamespace(
            guild=SimpleNamespace(id=1),
            author=SimpleNamespace(guild_permissions=discord.Permissions(administrator=True)),
        )
        for check in command.checks:
            result = check(ctx)
            if inspect.isawaitable(result):
                result = await result
            assert result is True

        non_admin = SimpleNamespace(
            guild=SimpleNamespace(id=1),
            author=SimpleNamespace(guild_permissions=discord.Permissions.none()),
        )
        with pytest.raises(commands.MissingPermissions):
            for check in command.checks:
                result = check(non_admin)
                if inspect.isawaitable(result):
                    await result

    asyncio.run(check_permissions())


def test_setprefix_persists_config_and_rejects_invalid_values(monkeypatch):
    module = _load_setprefix_module()
    cog = module.SetPrefix(SimpleNamespace())
    ctx = SimpleNamespace(
        guild=SimpleNamespace(id=90210, name="Prefix Test"),
        send=AsyncMock(),
    )
    load = AsyncMock(return_value={"prefix": ">"})
    store = AsyncMock()
    monkeypatch.setattr(module, "load_prefix_config", load)
    monkeypatch.setattr(module, "store_prefix_config", store)

    async def run():
        await module.SetPrefix.setprefix.callback(cog, ctx, prefix="?")
        assert load.await_args.args == (90210,)
        assert store.await_args.args == (90210, "?")
        assert ctx.send.await_count == 1

        ctx.send.reset_mock()
        store.reset_mock()
        await module.SetPrefix.setprefix.callback(cog, ctx, prefix="invalid prefix")
        assert store.await_count == 0
        assert ctx.send.await_count == 1

    asyncio.run(run())
