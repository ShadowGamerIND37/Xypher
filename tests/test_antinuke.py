"""Tests for Antinuke delegation, premium controls, and hybrid slash command paths."""

from __future__ import annotations

import asyncio
import importlib.util
import sys
import types
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from discord.ext import commands

from utils.antinuke_alerts import send_antinuke_alert
from utils.antinuke_config import (
    ANTINUKE_ADVANCED_PROTECTIONS,
    ANTINUKE_CORE_PROTECTIONS,
    ANTINUKE_PROTECTIONS,
    DEFAULT_PREMIUM_PROTECTION_STATES,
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
async def test_shared_antinuke_and_block_connections_are_reused_and_closed(tmp_path, monkeypatch):
    import utils.antinuke_config as antinuke_config

    monkeypatch.setattr(
        antinuke_config,
        "DEFAULT_BLOCK_DB_PATH",
        str(tmp_path / "block.db"),
    )
    access = AntinukeAccess(str(tmp_path / "anti.db"), premium_db=FakePremiumDatabase())
    guild_id = 8190

    async with access.connection() as db:
        antinuke_thread = db._thread
        await db.execute("INSERT INTO antinuke (guild_id, status) VALUES (?, 1)", (guild_id,))
        await db.execute(
            "INSERT INTO whitelisted_users (guild_id, user_id, rlup) VALUES (?, ?, 1)",
            (guild_id, 8191),
        )
        await db.execute(
            "INSERT INTO extraowners (guild_id, owner_id) VALUES (?, ?)",
            (guild_id, 8192),
        )
        await db.commit()

    async with access.connection() as db:
        assert db._thread is antinuke_thread

    async with access.block_connection() as db:
        block_thread = db._thread
        await db.execute("CREATE TABLE guild_blacklist (guild_id TEXT PRIMARY KEY)")
        await db.execute("INSERT INTO guild_blacklist (guild_id) VALUES (?)", (str(guild_id),))
        await db.commit()

    async with access.block_connection() as db:
        assert db._thread is block_thread

    assert await access.is_antinuke_enabled(guild_id) is True
    assert await access.is_guild_blacklisted(guild_id) is True
    assert await access.is_executor_exempt(guild_id, 8191, "rlup") is True
    assert await access.is_executor_exempt(guild_id, 8192, "rlup") is True

    await access.close()
    assert access._db is None
    assert access._block_db is None
    # aiosqlite signals its worker thread to stop while resolving close(); wait
    # for the worker to finish before asserting its final liveness state.
    await asyncio.to_thread(antinuke_thread.join, 1)
    await asyncio.to_thread(block_thread.join, 1)
    assert not antinuke_thread.is_alive()
    assert not block_thread.is_alive()


@pytest.mark.asyncio
async def test_role_update_listener_uses_shared_blacklist_status_and_exemption_helpers(monkeypatch):
    fake_pytz = types.ModuleType("pytz")
    fake_pytz.utc = None
    monkeypatch.setitem(sys.modules, "pytz", fake_pytz)
    bot_dir = Path(__file__).resolve().parents[1] / "bot"
    spec = importlib.util.spec_from_file_location(
        "role_update_shared_access_test",
        bot_dir / "cogs" / "antinuke" / "antirlup.py",
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    guild_id, owner_id, bot_id, executor_id = 8193, 8194, 8195, 8196
    module.is_antinuke_guild_blacklisted = AsyncMock(return_value=False)
    module.is_antinuke_enabled = AsyncMock(return_value=True)
    module.is_antinuke_protection_enabled = AsyncMock(return_value=True)
    module.is_antinuke_executor_exempt = AsyncMock(return_value=True)

    executor = SimpleNamespace(id=executor_id)
    guild = SimpleNamespace(id=guild_id, owner_id=owner_id)
    bot = SimpleNamespace(user=SimpleNamespace(id=bot_id))
    cog = module.AntiRoleUpdate(bot)
    cog.can_fetch_audit = lambda *args, **kwargs: True
    cog.fetch_audit_logs = AsyncMock(return_value=SimpleNamespace(user=executor))
    cog.ban_executor_and_revert_role_update = AsyncMock()

    await cog.on_guild_role_update(
        SimpleNamespace(guild=guild, id=55),
        SimpleNamespace(),
    )

    module.is_antinuke_guild_blacklisted.assert_awaited_once_with(guild_id)
    module.is_antinuke_enabled.assert_awaited_once_with(guild_id)
    module.is_antinuke_protection_enabled.assert_awaited_once_with(guild_id, "anti_role_update")
    module.is_antinuke_executor_exempt.assert_awaited_once_with(guild_id, executor_id, "rlup")
    cog.ban_executor_and_revert_role_update.assert_not_awaited()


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
    await access.close()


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
    await access.close()


@pytest.mark.asyncio
async def test_whitelist_migration_preserves_all_categories_once(tmp_path):
    import aiosqlite

    db_path = str(tmp_path / "anti.db")
    old_flags = (
        "ban", "kick", "prune", "botadd", "serverup", "memup", "chcr", "chdl",
        "chup", "rlcr", "rlup", "rldl", "meneve", "mngweb", "mngstemo",
    )
    old_schema = ", ".join(f"{column} BOOLEAN DEFAULT FALSE" for column in old_flags)
    async with aiosqlite.connect(db_path) as db:
        await db.execute(
            f"CREATE TABLE whitelisted_users (guild_id INTEGER, user_id INTEGER, {old_schema}, "
            "PRIMARY KEY (guild_id, user_id))"
        )
        placeholders = ", ".join("?" for _ in range(len(old_flags) + 2))
        await db.execute(
            f"INSERT INTO whitelisted_users VALUES ({placeholders})",
            (1, 101, *([True] * len(old_flags))),
        )
        await db.execute(
            f"INSERT INTO whitelisted_users VALUES ({placeholders})",
            (1, 102, *([True] * (len(old_flags) - 1) + [False])),
        )
        await db.commit()

    access = AntinukeAccess(db_path, premium_db=FakePremiumDatabase())
    await access.initialize()
    async with aiosqlite.connect(db_path) as db:
        async with db.execute(
            "SELECT user_id, msgfilter, voice FROM whitelisted_users ORDER BY user_id"
        ) as cursor:
            assert await cursor.fetchall() == [(101, 1, 1), (102, 0, 0)]
        await db.execute(
            "UPDATE whitelisted_users SET msgfilter = 0, voice = 0 WHERE user_id = 101"
        )
        await db.commit()

    # Restarting setup must not turn a later explicit opt-out back on.
    restarted_access = AntinukeAccess(db_path, premium_db=FakePremiumDatabase())
    await restarted_access.initialize()
    async with aiosqlite.connect(db_path) as db:
        async with db.execute(
            "SELECT msgfilter, voice FROM whitelisted_users WHERE user_id = 101"
        ) as cursor:
            assert await cursor.fetchone() == (0, 0)
    await access.close()
    await restarted_access.close()


@pytest.mark.asyncio
async def test_new_premium_guild_uses_the_screenshot_28_of_51_defaults(tmp_path):
    premium_db = FakePremiumDatabase()
    guild_id = 8251
    premium_db.active_guilds.add(guild_id)
    access = AntinukeAccess(str(tmp_path / "anti.db"), premium_db=premium_db)

    states = await access.protection_states(guild_id)

    assert len(states) == 51
    assert sum(states.values()) == 28
    assert states["anti_raid"] is False
    assert states["anti_message_spam"] is True
    assert states["anti_everyone"] is False
    assert await access.is_protection_enabled(guild_id, "anti_raid") is False
    assert await access.is_protection_enabled(guild_id, "anti_message_spam") is True
    await access.close()


@pytest.mark.asyncio
async def test_antinuke_alert_delivery_uses_configured_destinations():
    channel = SimpleNamespace(send=AsyncMock())
    owner = SimpleNamespace(send=AsyncMock())
    guild = SimpleNamespace(
        id=8348,
        name="Alert Test Guild",
        owner_id=8349,
        owner=owner,
        get_channel=lambda channel_id: channel if channel_id == 8350 else None,
    )
    access = SimpleNamespace(
        get_antinuke_alert_settings=AsyncMock(return_value=(8350, True)),
    )

    await send_antinuke_alert(
        SimpleNamespace(),
        guild,
        "anti_links",
        SimpleNamespace(id=8351, mention="<@8351>", display_name="Example Actor"),
        "unauthorized link; message was deleted.",
        target=SimpleNamespace(
            id=8352,
            jump_url="https://discord.com/channels/8348/8353/8352",
            channel=SimpleNamespace(mention="<#8353>"),
        ),
        access=access,
    )

    access.get_antinuke_alert_settings.assert_awaited_once_with(guild.id)
    channel.send.assert_awaited_once()
    owner.send.assert_awaited_once()
    import discord

    view = channel.send.await_args.kwargs["view"]
    assert isinstance(view, discord.ui.LayoutView)
    assert view.has_components_v2() is True
    text = "\n".join(item.content for item in view.walk_children() if isinstance(item, discord.ui.TextDisplay))
    assert "Antinuke Alert · Alert Test Guild" in text
    assert "Anti Links" in text
    assert "<@8351>" in text
    assert "[View message](https://discord.com/channels/8348/8353/8352) in <#8353> (`8352`)" in text


@pytest.mark.asyncio
async def test_antinuke_alert_settings_persist_independently(tmp_path):
    db_path = str(tmp_path / "anti.db")
    access = AntinukeAccess(db_path, premium_db=FakePremiumDatabase())
    guild_id = 8350

    assert await access.get_antinuke_alert_settings(guild_id) == (None, False)
    await access.set_antinuke_log_channel(guild_id, 8351)
    await access.set_antinuke_owner_notifications(guild_id, True)
    assert await access.get_antinuke_alert_settings(guild_id) == (8351, True)
    await access.close()

    restarted = AntinukeAccess(db_path, premium_db=FakePremiumDatabase())
    assert await restarted.get_antinuke_alert_settings(guild_id) == (8351, True)
    await restarted.set_antinuke_log_channel(guild_id, None)
    assert await restarted.get_antinuke_alert_settings(guild_id) == (None, True)
    await restarted.set_antinuke_owner_notifications(guild_id, False)
    assert await restarted.get_antinuke_alert_settings(guild_id) == (None, False)
    await restarted.close()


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
    access.invalidate_premium_cache(guild_id)
    assert await access.is_protection_enabled(guild_id, protection) is True
    assert (await access.protection_states(guild_id))[protection] is True

    # Reactivating the guild entitlement restores its saved premium customization.
    premium_db.active_guilds.add(guild_id)
    access.invalidate_premium_cache(guild_id)
    assert await access.is_protection_enabled(guild_id, protection) is False
    assert set(ANTINUKE_PROTECTIONS).issubset(await access.protection_states(guild_id))
    await access.close()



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
        assert root.get_command("logs") is not None
        assert root.get_command("notify") is not None
        extraos = root.get_command("extraos")
        assert isinstance(extraos, commands.HybridGroup)
        assert extraos.get_command("add") is not None
        assert extraos.get_command("remove") is not None

        app_children = {command.name: command for command in root.app_command.commands}
        assert {"status", "help", "extraos", "enable", "disable", "protections", "protection", "logs", "notify"}.issubset(app_children)
        assert {command.name for command in app_children["extraos"].commands} == {"add", "remove"}
        logs = app_children["logs"]
        notify = app_children["notify"]
        assert 1 <= len(logs.description) <= 100
        assert 1 <= len(notify.description) <= 100
        assert logs.parameters[0].required is False
        assert 1 <= len(logs.parameters[0].description) <= 100
        assert 1 <= len(notify.parameters[0].description) <= 100
        protection = app_children["protection"]
        assert 1 <= len(protection.description) <= 100
        assert protection.parameters[0].autocomplete is True
        assert protection.parameters[0].choices == []
        assert all(1 <= len(parameter.description) <= 100 for parameter in protection.parameters)
        suggestions = asyncio.run(module._protection_autocomplete(None, "anti_invite"))
        assert {choice.value for choice in suggestions} == {
            "anti_invites",
            "anti_invite_create",
            "anti_invite_delete",
        }
        assert len(asyncio.run(module._protection_autocomplete(None, ""))) == 25
        assert "auto_recovery" in {
            choice.value
            for choice in asyncio.run(module._protection_autocomplete(None, "auto recovery"))
        }
        assert module._resolve_protection_key("anti_links") == "anti_links"
        assert module._resolve_protection_key("Anti Links") == "anti_links"
        assert module._resolve_protection_key(" anti-links ") == "anti_links"
        assert module._resolve_protection_key("not a protection") is None

        async def verify_label_value() -> None:
            fake_access = SimpleNamespace(set_protection_enabled=AsyncMock())
            cog = module.Antinuke(SimpleNamespace(), access=fake_access)
            cog._require_config_access = AsyncMock(return_value=True)
            cog._require_server_premium = AsyncMock(return_value=True)
            cog._status_enabled = AsyncMock(return_value=True)
            ctx = SimpleNamespace(
                guild=SimpleNamespace(id=777),
                author=SimpleNamespace(id=778),
                send=AsyncMock(),
            )
            await module.Antinuke.set_protection.callback(
                cog,
                ctx,
                protection="Anti Links",
                enabled=True,
            )
            fake_access.set_protection_enabled.assert_awaited_once_with(777, "anti_links", True, 778)
            ctx.send.assert_awaited_once()

        asyncio.run(verify_label_value())

        async def verify_alert_commands() -> None:
            fake_access = SimpleNamespace(
                set_antinuke_log_channel=AsyncMock(),
                set_antinuke_owner_notifications=AsyncMock(),
            )
            cog = module.Antinuke(SimpleNamespace(user=None), access=fake_access)
            cog._require_config_access = AsyncMock(return_value=True)
            guild = SimpleNamespace(id=779, me=SimpleNamespace(id=782), get_member=lambda _: None)
            ctx = SimpleNamespace(
                guild=guild,
                author=SimpleNamespace(id=780),
                send=AsyncMock(),
            )
            channel = SimpleNamespace(
                guild=guild,
                id=781,
                mention="#security-logs",
                permissions_for=lambda _: SimpleNamespace(
                    view_channel=True,
                    send_messages=True,
                    embed_links=True,
                ),
            )
            await module.Antinuke.antinuke_logs.callback(cog, ctx, channel=channel)
            fake_access.set_antinuke_log_channel.assert_awaited_once_with(779, 781)
            await module.Antinuke.antinuke_logs.callback(cog, ctx, channel=None)
            fake_access.set_antinuke_log_channel.assert_awaited_with(779, None)
            await module.Antinuke.antinuke_notify.callback(cog, ctx, enabled=True)
            fake_access.set_antinuke_owner_notifications.assert_awaited_once_with(779, True)
            assert ctx.send.await_count == 3

        asyncio.run(verify_alert_commands())
        for key in ANTINUKE_PROTECTIONS:
            assert key in {
                choice.value
                for choice in asyncio.run(module._protection_autocomplete(None, key))
            }
        default_states = {key: True for key in ANTINUKE_PROTECTIONS}
        core_text = module.Antinuke._protection_lines(ANTINUKE_CORE_PROTECTIONS, default_states)
        advanced_text = module.Antinuke._protection_lines(ANTINUKE_ADVANCED_PROTECTIONS, default_states)
        assert "Anti Raid" in core_text and "Anti Permission Escalation" in core_text
        assert "Anti Unban" in advanced_text and "Anti AutoMod Tamper" in advanced_text
    finally:
        sys.modules.pop(module_name, None)
        if old_module is not None:
            sys.modules[module_name] = old_module
        if old_tools is None:
            sys.modules.pop("utils.Tools", None)
        else:
            sys.modules["utils.Tools"] = old_tools


@pytest.mark.asyncio
async def test_antinuke_status_component_fits_all_51_labels(monkeypatch, tmp_path):
    bot_dir = Path(__file__).resolve().parents[1] / "bot"
    if str(bot_dir) not in sys.path:
        sys.path.insert(0, str(bot_dir))

    fake_tools = types.ModuleType("utils.Tools")
    fake_tools.blacklist_check = lambda: commands.check(lambda ctx: True)
    fake_tools.ignore_check = lambda: commands.check(lambda ctx: True)
    old_tools = sys.modules.get("utils.Tools")
    module_name = "antinuke_status_component_test"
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

        premium_db = FakePremiumDatabase()
        guild_id = 8501
        owner_id = 8502
        premium_db.active_guilds.add(guild_id)
        access = AntinukeAccess(str(tmp_path / "anti.db"), premium_db=premium_db)
        cog = module.Antinuke(SimpleNamespace(), access)
        await cog.initialize_db()
        assert cog.db is not None
        await cog.db.execute(
            "INSERT INTO antinuke (guild_id, status) VALUES (?, 1)",
            (guild_id,),
        )
        await cog.db.commit()

        ctx = SimpleNamespace(
            guild=SimpleNamespace(id=guild_id, owner_id=owner_id, name="Status Test"),
            author=SimpleNamespace(id=owner_id),
            send=AsyncMock(),
        )
        await cog._send_status(ctx)

        view = ctx.send.await_args.kwargs["view"]
        description = view.children[0].children[2].content
        assert len(description) <= 4000
        assert "**Core**" in description and "**Advanced**" in description
        assert all(f"**{label}:**" in description for label in ANTINUKE_PROTECTIONS.values())

        # The detailed free-guild view used to create too many top-level
        # Component V2 children. Render the entire list in one text display.
        premium_db.active_guilds.discard(guild_id)
        access._premium_cache.clear()
        await type(cog).protections.callback(cog, ctx)
        protection_view = ctx.send.await_args.kwargs["view"]
        protection_content = protection_view.children[0].children[2].content
        assert len(protection_view.children[0].children) == 3
        assert len(protection_content) <= 4000
        assert "Premium controls locked" in protection_content
        assert all(f"**{label}:**" in protection_content for label in ANTINUKE_PROTECTIONS.values())

        await cog.cog_unload()
        await access.close()
    finally:
        sys.modules.pop(module_name, None)
        if old_module is not None:
            sys.modules[module_name] = old_module
        if old_tools is None:
            sys.modules.pop("utils.Tools", None)
        else:
            sys.modules["utils.Tools"] = old_tools
