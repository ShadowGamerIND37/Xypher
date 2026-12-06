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


def test_help_category_examples_use_active_prefix_and_keep_slash_only_commands():
    from utils.help_formatting import format_help_command_examples

    formatted = format_help_command_examples(
        "`status` · `>counting enable` · `/ticket setup` · `/imagine`",
        "?",
        command_lookup=lambda command: command == "ticket setup",
    )

    assert formatted == "`?status` · `?counting enable` · `?ticket setup` · `/imagine`"


def test_owner_help_category_shows_prefix_examples_and_full_guide():
    path = BOT_DIR / "cogs" / "xypher" / "owner.py"
    spec = importlib.util.spec_from_file_location("xypher_owner_help_category_test", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    category = module._owner(SimpleNamespace())
    _, label, description = category.help_custom()
    entries = category.help_entries("!")
    rendered = "\n".join(f"{name}: {value}" for name, value in entries)

    assert label == "Owner Commands"
    assert "Bot-owner" in description
    assert "`!help owner-tools`" in rendered
    assert "`!np add guild <user> [duration]`" in rendered
    assert "`!namestyle font" in rendered
    assert "Bot Owner only" in rendered


def test_main_help_menu_displays_owner_category(monkeypatch):
    fake_tools = types.ModuleType("utils.Tools")
    monkeypatch.setitem(sys.modules, "utils.Tools", fake_tools)

    help_path = BOT_DIR / "utils" / "help.py"
    help_spec = importlib.util.spec_from_file_location("xypher_help_view_test", help_path)
    assert help_spec is not None and help_spec.loader is not None
    help_module = importlib.util.module_from_spec(help_spec)
    help_spec.loader.exec_module(help_module)

    owner_path = BOT_DIR / "cogs" / "xypher" / "owner.py"
    owner_spec = importlib.util.spec_from_file_location("xypher_owner_help_menu_test", owner_path)
    assert owner_spec is not None and owner_spec.loader is not None
    owner_module = importlib.util.module_from_spec(owner_spec)
    owner_spec.loader.exec_module(owner_module)

    category = owner_module._owner(SimpleNamespace())
    context = SimpleNamespace(
        author=SimpleNamespace(display_name="New member"),
        prefix="?",
        bot=SimpleNamespace(get_command=lambda _name: None),
    )
    home = SimpleNamespace(_title="Help", _description="Prefix example: ?avatar", _fields=[])
    view = help_module.View(mapping={category: []}, ctx=context, homeembed=home, ui=2)

    assert "Owner Commands" in {option.label for option in view.options}
    owner_page = view.pages[view.find_index_from_select("Owner Commands")]
    assert "Prefix commands start with `?`" in owner_page["description"]
    assert "`?help owner-tools`" in str(owner_page["fields"])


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
