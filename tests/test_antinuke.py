"""Tests for Antinuke delegation, premium controls, and hybrid slash command paths."""

from __future__ import annotations

import importlib.util
import sys
import types
from pathlib import Path

import pytest
from discord.ext import commands

from utils.antinuke_config import (
    ANTINUKE_PROTECTIONS,
    AntinukeAccess,
    ServerPremiumRequired,
)


class FakePremiumDatabase:
    def __init__(self) -> None:
        self.active_guilds: set[int] = set()
        self.checked_guilds: list[int | None] = []

    async def is_guild_premium(self, guild_id: int | None) -> bool:
        self.checked_guilds.append(guild_id)
        return guild_id in self.active_guilds


@pytest.mark.asyncio
async def test_extraos_grants_and_revokes_configuration_without_legacy_immunity(tmp_path):
    premium_db = FakePremiumDatabase()
    access = AntinukeAccess(str(tmp_path / "anti.db"), premium_db=premium_db)
    guild_id, owner_id, delegate_id = 8101, 8102, 8103

    assert await access.has_config_access(guild_id, owner_id, owner_id) is True
    assert await access.has_config_access(guild_id, delegate_id, owner_id) is False

    assert await access.grant_extraos(guild_id, delegate_id, granted_by=owner_id) is True
    assert await access.grant_extraos(guild_id, delegate_id, granted_by=owner_id) is False
    assert await access.has_config_access(guild_id, delegate_id, owner_id) is True
    assert await access.list_extraos(guild_id) == [delegate_id]

    # Existing listener immunity is deliberately tied to `extraowners`, not ExtraOS.
    import aiosqlite

    async with aiosqlite.connect(access.db_path) as db:
        async with db.execute(
            "SELECT owner_id FROM extraowners WHERE guild_id = ?",
            (guild_id,),
        ) as cursor:
            assert await cursor.fetchone() is None

    assert await access.revoke_extraos(guild_id, delegate_id) is True
    assert await access.revoke_extraos(guild_id, delegate_id) is False
    assert await access.has_config_access(guild_id, delegate_id, owner_id) is False


@pytest.mark.asyncio
async def test_legacy_extraowner_access_is_preserved(tmp_path):
    access = AntinukeAccess(str(tmp_path / "anti.db"), premium_db=FakePremiumDatabase())
    guild_id, owner_id, legacy_owner_id = 8201, 8202, 8203
    await access.initialize()

    import aiosqlite

    async with aiosqlite.connect(access.db_path) as db:
        await db.execute(
            "INSERT INTO extraowners (guild_id, owner_id) VALUES (?, ?)",
            (guild_id, legacy_owner_id),
        )
        await db.commit()

    assert await access.has_config_access(guild_id, legacy_owner_id, owner_id) is True


@pytest.mark.asyncio
async def test_advanced_protection_toggles_require_active_server_premium(tmp_path):
    premium_db = FakePremiumDatabase()
    access = AntinukeAccess(str(tmp_path / "anti.db"), premium_db=premium_db)
    guild_id = 8301
    protection = "anti_webhook_create"

    # No custom settings means core enforcement stays default-on for free guilds.
    assert await access.is_protection_enabled(guild_id, protection) is True
    assert all((await access.protection_states(guild_id)).values())

    with pytest.raises(ServerPremiumRequired):
        await access.set_protection_enabled(guild_id, protection, False, updated_by=99)

    premium_db.active_guilds.add(guild_id)
    await access.set_protection_enabled(guild_id, protection, False, updated_by=99)
    assert await access.is_protection_enabled(guild_id, protection) is False
    assert (await access.protection_states(guild_id))[protection] is False

    # Expiry suspends stored advanced choices; default protections fail safe to on.
    premium_db.active_guilds.remove(guild_id)
    assert await access.is_protection_enabled(guild_id, protection) is True
    assert (await access.protection_states(guild_id))[protection] is True

    # Reactivating the guild entitlement restores its saved premium customization.
    premium_db.active_guilds.add(guild_id)
    assert await access.is_protection_enabled(guild_id, protection) is False
    assert set(ANTINUKE_PROTECTIONS).issubset(await access.protection_states(guild_id))



def test_antinuke_help_matches_whitelist_support_and_scan_scope():
    bot_dir = Path(__file__).resolve().parents[1] / "bot"
    spec = importlib.util.spec_from_file_location(
        "antinuke_help_test", bot_dir / "cogs" / "commands" / "antinuke_help.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    assert "role whitelisting is not supported" in module.ANTINUKE_HELP_DOCS["whitelist"]["description"]
    assert "separate from Automod" in module.ANTINUKE_HELP_DOCS["whitelist"]["description"]
    overview = module.ANTINUKE_HELP_DOCS["overview"]["description"]
    assert "risk scan is not implemented" in overview.lower()
    assert "free for every guild" in overview
    assert "keeps those free core protections" in overview
    assert "Individual User Premium does not count" in overview
    assert "Server Premium keeps those core features" in module.ANTINUKE_HELP_DOCS["protections"]["description"]
    assert "risk scan is not implemented" in module.ANTINUKE_HELP_DOCS["setup"]["description"].lower()
    assert "risks" not in module.ANTINUKE_HELP_ORDER
    view = module.AntinukeHelpView(author_id=123, prefix="!")
    assert len(view.children) == 1
    assert len(view.children[0].children) <= 10
    assert "`!antinuke`" in view.children[0].children[4].content


def test_whitelist_hybrid_slash_descriptions_fit_discord_limits(monkeypatch):
    bot_dir = Path(__file__).resolve().parents[1] / "bot"
    if str(bot_dir) not in sys.path:
        sys.path.insert(0, str(bot_dir))

    fake_tools = types.ModuleType("utils.Tools")
    fake_tools.blacklist_check = lambda: commands.check(lambda ctx: True)
    fake_tools.ignore_check = lambda: commands.check(lambda ctx: True)
    old_tools = sys.modules.get("utils.Tools")
    loaded_modules: list[tuple[str, types.ModuleType | None]] = []
    try:
        monkeypatch.setitem(sys.modules, "utils.Tools", fake_tools)
        command_specs = (
            ("whitelist_slash_descriptions_test", "anti_wl.py", "Whitelist", ("whitelist", "whitelisted", "whitelistreset")),
            ("unwhitelist_slash_description_test", "anti_unwl.py", "Unwhitelist", ("unwhitelist",)),
        )
        descriptions = []
        for module_name, filename, cog_name, command_names in command_specs:
            old_module = sys.modules.get(module_name)
            loaded_modules.append((module_name, old_module))
            spec = importlib.util.spec_from_file_location(
                module_name,
                bot_dir / "cogs" / "commands" / filename,
            )
            assert spec is not None and spec.loader is not None
            module = importlib.util.module_from_spec(spec)
            sys.modules[module_name] = module
            spec.loader.exec_module(module)
            cog_type = getattr(module, cog_name)
            descriptions.extend(
                getattr(cog_type, command_name).app_command.description
                for command_name in command_names
            )

        assert len(descriptions) == 4
        assert all(description and len(description) <= 100 for description in descriptions)
    finally:
        for module_name, old_module in loaded_modules:
            sys.modules.pop(module_name, None)
            if old_module is not None:
                sys.modules[module_name] = old_module
        if old_tools is None:
            sys.modules.pop("utils.Tools", None)
        else:
            sys.modules["utils.Tools"] = old_tools


def test_hybrid_antinuke_exposes_nested_extraos_slash_paths(monkeypatch):
    bot_dir = Path(__file__).resolve().parents[1] / "bot"
    if str(bot_dir) not in sys.path:
        sys.path.insert(0, str(bot_dir))

    # Load the command module directly: importing cogs.commands normally also
    # initializes the production bot package and its optional runtime extensions.
    fake_tools = types.ModuleType("utils.Tools")
    fake_tools.blacklist_check = lambda: commands.check(lambda ctx: True)
    fake_tools.ignore_check = lambda: commands.check(lambda ctx: True)
    old_tools = sys.modules.get("utils.Tools")
    module_name = "antinuke_command_structure_test"
    old_module = sys.modules.get(module_name)
    try:
        monkeypatch.setitem(sys.modules, "utils.Tools", fake_tools)
        spec = importlib.util.spec_from_file_location(
            module_name,
            bot_dir / "cogs" / "commands" / "antinuke.py",
        )
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules[module_name] = module
        spec.loader.exec_module(module)

        root = module.Antinuke.antinuke
        assert isinstance(root, commands.HybridGroup)
        assert root.get_command("help") is not None
        assert root.get_command("enable") is not None
        assert root.get_command("disable") is not None
        assert root.get_command("protections") is not None
        assert root.get_command("protection") is not None
        extraos = root.get_command("extraos")
        assert isinstance(extraos, commands.HybridGroup)
        assert extraos.get_command("add") is not None
        assert extraos.get_command("remove") is not None

        app_children = {command.name: command for command in root.app_command.commands}
        assert {"status", "help", "extraos", "enable", "disable", "protections", "protection"}.issubset(app_children)
        assert {command.name for command in app_children["extraos"].commands} == {"add", "remove"}
        protection = app_children["protection"]
        assert {choice.value for choice in protection.parameters[0].choices} == set(ANTINUKE_PROTECTIONS)
    finally:
        sys.modules.pop(module_name, None)
        if old_module is not None:
            sys.modules[module_name] = old_module
        if old_tools is None:
            sys.modules.pop("utils.Tools", None)
        else:
            sys.modules["utils.Tools"] = old_tools
