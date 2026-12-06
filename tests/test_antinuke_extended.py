"""Regression coverage for the 34 additional Antinuke protections."""

from __future__ import annotations

import importlib.util
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import aiosqlite
import discord
import pytest

from utils.antinuke_config import (
    ANTINUKE_ADVANCED_PROTECTIONS,
    ANTINUKE_CORE_PROTECTIONS,
    ANTINUKE_PROTECTIONS,
    DEFAULT_PREMIUM_PROTECTION_STATES,
)


BOT_DIR = Path(__file__).resolve().parents[1] / "bot"


ADDED_PROTECTIONS = {
    "anti_raid",
    "anti_message_spam",
    "anti_mention_spam",
    "anti_links",
    "anti_invites",
    "anti_emoji_delete",
    "anti_sticker_delete",
    "anti_dangerous_role_grant",
    "anti_permission_escalation",
    "anti_unban",
    "anti_voice_move",
    "anti_voice_disconnect",
    "anti_emoji_create",
    "anti_emoji_update",
    "anti_sticker_create",
    "anti_sticker_update",
    "anti_invite_create",
    "anti_invite_delete",
    "anti_thread_create",
    "anti_thread_delete",
    "anti_stage_change",
    "anti_event_change",
    "anti_automod_tamper",
    "anti_permission_overwrite",
    "anti_mass_delete",
    "anti_vanity_change",
    "anti_onboarding_change",
    "anti_soundboard",
    "anti_role_ping",
    "anti_external_app",
    "anti_alt",
    "anti_webhook_spam",
    "anti_log_tamper",
    "auto_recovery",
}


EXISTING_PROTECTIONS = {
    "anti_ban",
    "anti_kick",
    "anti_bot_add",
    "anti_channel_create",
    "anti_channel_delete",
    "anti_channel_update",
    "anti_everyone",
    "anti_role_create",
    "anti_role_delete",
    "anti_role_update",
    "anti_member_update",
    "anti_guild_update",
    "anti_integration",
    "anti_webhook_create",
    "anti_webhook_delete",
    "anti_webhook_update",
    "anti_prune",
}


EXPECTED_DEFAULT_ON = {
    "anti_ban",
    "anti_kick",
    "anti_bot_add",
    "anti_channel_delete",
    "anti_channel_create",
    "anti_role_delete",
    "anti_role_create",
    "anti_webhook_create",
    "anti_message_spam",
    "anti_mention_spam",
    "anti_emoji_delete",
    "anti_prune",
    "anti_sticker_delete",
    "anti_dangerous_role_grant",
    "anti_permission_escalation",
    "anti_emoji_create",
    "anti_emoji_update",
    "anti_sticker_create",
    "anti_sticker_update",
    "anti_webhook_update",
    "anti_webhook_delete",
    "anti_integration",
    "anti_mass_delete",
    "anti_vanity_change",
    "anti_external_app",
    "anti_webhook_spam",
    "anti_log_tamper",
    "auto_recovery",
}


def _load_extended_module():
    spec = importlib.util.spec_from_file_location(
        "antinuke_extended_test_module",
        BOT_DIR / "cogs" / "antinuke" / "extended.py",
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_antinuke_catalog_has_exact_51_protections_and_screenshot_grouping():
    assert len(ADDED_PROTECTIONS) == 34
    assert set(ANTINUKE_PROTECTIONS) == EXISTING_PROTECTIONS | ADDED_PROTECTIONS
    assert len(ANTINUKE_PROTECTIONS) == 51
    assert len(ANTINUKE_CORE_PROTECTIONS) == 21
    assert len(ANTINUKE_ADVANCED_PROTECTIONS) == 30
    assert set(ANTINUKE_CORE_PROTECTIONS).isdisjoint(ANTINUKE_ADVANCED_PROTECTIONS)

    assert ANTINUKE_CORE_PROTECTIONS["anti_guild_update"] == "Anti Server Update"
    assert ANTINUKE_ADVANCED_PROTECTIONS["anti_everyone"] == "Anti Everyone/Here Ping"


def test_server_premium_default_states_match_28_of_51_reference():
    assert set(DEFAULT_PREMIUM_PROTECTION_STATES) == set(ANTINUKE_PROTECTIONS)
    assert {key for key, enabled in DEFAULT_PREMIUM_PROTECTION_STATES.items() if enabled} == EXPECTED_DEFAULT_ON
    assert sum(DEFAULT_PREMIUM_PROTECTION_STATES.values()) == 28


def test_extended_cog_registers_event_hooks_for_the_added_protections():
    module = _load_extended_module()
    listener_names = {name for name, _ in module.AntinukeExtended.__cog_listeners__}

    assert set(module._WHITELIST_COLUMNS) == ADDED_PROTECTIONS - {"auto_recovery"}
    assert module._WHITELIST_COLUMNS["anti_links"] == "msgfilter"
    assert module._WHITELIST_COLUMNS["anti_voice_move"] == "voice"

    assert {
        "on_message",
        "on_member_join",
        "on_member_unban",
        "on_voice_state_update",
        "on_member_update",
        "on_guild_role_update",
        "on_guild_emojis_update",
        "on_guild_stickers_update",
        "on_invite_create",
        "on_invite_delete",
        "on_thread_create",
        "on_thread_delete",
        "on_stage_instance_create",
        "on_stage_instance_update",
        "on_stage_instance_delete",
        "on_scheduled_event_create",
        "on_scheduled_event_update",
        "on_scheduled_event_delete",
        "on_automod_rule_create",
        "on_automod_rule_update",
        "on_automod_rule_delete",
        "on_guild_channel_create",
        "on_guild_channel_update",
        "on_guild_channel_delete",
        "on_guild_update",
        "on_bulk_message_delete",
        "on_raw_app_command_permissions_update",
        "on_soundboard_sound_create",
        "on_soundboard_sound_update",
        "on_soundboard_sound_delete",
        "on_webhooks_update",
    }.issubset(listener_names)


def test_legacy_core_ban_reasons_map_to_antinuke_protection_names():
    module = _load_extended_module()
    assert module.AntinukeExtended._legacy_protection_from_ban_reason(
        "Member Ban | Unwhitelisted User"
    ) == "anti_ban"
    assert module.AntinukeExtended._legacy_protection_from_ban_reason(
        "Member Role Update with Dangerous Permissions | Unwhitelisted User"
    ) == "anti_dangerous_role_grant"
    assert module.AntinukeExtended._legacy_protection_from_ban_reason(
        "Webhook Create | Unwhitelisted User"
    ) == "anti_webhook_create"
    assert module.AntinukeExtended._legacy_protection_from_ban_reason(
        "Manual moderation ban"
    ) is None
    assert module.AntinukeExtended._legacy_protection_from_ban_reason(
        "Antinuke: unauthorized channel update"
    ) is None


def test_audit_target_matching_requires_the_requested_object_or_channel():
    module = _load_extended_module()
    matching = SimpleNamespace(
        target=SimpleNamespace(id=42),
        extra=SimpleNamespace(channel=SimpleNamespace(id=84)),
    )
    other = SimpleNamespace(
        target=SimpleNamespace(id=43),
        extra=SimpleNamespace(channel=SimpleNamespace(id=85)),
    )

    assert module.AntinukeExtended._entry_matches(matching, target_id=42)
    assert module.AntinukeExtended._entry_matches(matching, target_id=None, target_channel_id=84)
    assert not module.AntinukeExtended._entry_matches(other, target_id=42)
    assert not module.AntinukeExtended._entry_matches(other, target_id=None, target_channel_id=84)
    assert not module.AntinukeExtended._entry_matches(
        matching,
        target_id=42,
        target_channel_id=84,
        matcher=lambda entry: False,
    )


def test_dangerous_permission_detection_only_flags_newly_granted_permissions():
    module = _load_extended_module()
    before = discord.Permissions.none()
    after = discord.Permissions.none()
    after.manage_roles = True

    assert module.AntinukeExtended._dangerous_permission_added(before, after)
    assert not module.AntinukeExtended._dangerous_permission_added(after, after)
    assert not module.AntinukeExtended._dangerous_permission_added(before, discord.Permissions.none())


class FakeProtectionAccess:
    def __init__(self, db_path: str, enabled: dict[str, bool]) -> None:
        self.db_path = db_path
        self.enabled = enabled

    async def is_protection_enabled(self, guild_id: int, protection_key: str) -> bool:
        return self.enabled.get(protection_key, False)

    async def protection_states(self, guild_id: int) -> dict[str, bool]:
        return self.enabled


class FakeGuild:
    id = 91001
    owner_id = 91002


class FakeBot:
    user = SimpleNamespace(id=91003)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("delete_error", "expected_outcome", "unexpected_outcome"),
    [
        (None, "message was deleted", "could not be deleted"),
        (
            discord.Forbidden(
                SimpleNamespace(status=403, reason="Forbidden"),
                "missing Manage Messages permission",
            ),
            "Discord denied message deletion",
            "message was deleted",
        ),
    ],
)
async def test_filter_message_alert_reports_actual_delete_result(
    monkeypatch,
    delete_error,
    expected_outcome,
    unexpected_outcome,
):
    module = _load_extended_module()
    alert = AsyncMock()
    monkeypatch.setattr(module, "send_antinuke_alert", alert)
    message = SimpleNamespace(
        id=91004,
        jump_url="https://discord.com/channels/91001/91005/91004",
        channel=SimpleNamespace(mention="<#91005>"),
        guild=FakeGuild(),
        author=SimpleNamespace(id=91006),
        delete=AsyncMock(),
    )
    if delete_error is not None:
        message.delete.side_effect = delete_error
    cog = module.AntinukeExtended(FakeBot(), FakeProtectionAccess("unused.db", {}))

    await cog._filter_message(
        message,
        "unauthorized link",
        False,
        protection="anti_links",
    )

    message.delete.assert_awaited_once_with()
    alert.assert_awaited_once()
    reported_reason = alert.await_args.args[4]
    assert expected_outcome in reported_reason
    assert unexpected_outcome not in reported_reason
    assert alert.await_args.kwargs["target"] is message


@pytest.mark.asyncio
async def test_filter_message_reports_missing_manage_messages_permission(monkeypatch):
    module = _load_extended_module()
    alert = AsyncMock()
    monkeypatch.setattr(module, "send_antinuke_alert", alert)
    bot_member = SimpleNamespace(id=91007)
    channel = SimpleNamespace(
        id=91008,
        mention="<#91008>",
        permissions_for=lambda _: SimpleNamespace(manage_messages=False),
    )
    guild = SimpleNamespace(id=FakeGuild.id, me=bot_member)
    message = SimpleNamespace(
        id=91009,
        channel=channel,
        guild=guild,
        author=SimpleNamespace(id=91010),
        delete=AsyncMock(),
    )
    cog = module.AntinukeExtended(FakeBot(), FakeProtectionAccess("unused.db", {}))

    await cog._filter_message(message, "unauthorized link", False, protection="anti_links")

    message.delete.assert_not_awaited()
    reported_reason = alert.await_args.args[4]
    assert "lacks Manage Messages" in reported_reason
    assert "<#91008>" in reported_reason
    assert "remains visible" in reported_reason


@pytest.mark.asyncio
async def test_anti_links_deletes_untrusted_message(tmp_path):
    db_path = str(tmp_path / "anti.db")
    async with aiosqlite.connect(db_path) as db:
        await db.execute("CREATE TABLE antinuke (guild_id INTEGER PRIMARY KEY, status BOOLEAN)")
        await db.execute("INSERT INTO antinuke VALUES (?, 1)", (FakeGuild.id,))
        await db.execute("CREATE TABLE extraowners (guild_id INTEGER, owner_id INTEGER)")
        await db.execute(
            "CREATE TABLE whitelisted_users (guild_id INTEGER, user_id INTEGER, msgfilter BOOLEAN DEFAULT 0)"
        )
        await db.commit()

    module = _load_extended_module()
    enabled = {"anti_links": True, "anti_role_ping": True}
    cog = module.AntinukeExtended(FakeBot(), FakeProtectionAccess(db_path, enabled))
    author = SimpleNamespace(id=91004, bot=False)
    message = SimpleNamespace(
        guild=FakeGuild(),
        channel=SimpleNamespace(id=91011, mention="<#91011>"),
        author=author,
        content="Read example.test/path",
        mentions=[],
        role_mentions=[],
        delete=AsyncMock(),
    )

    await cog.on_message(message)

    message.delete.assert_awaited_once()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("msgfilter", "meneve", "should_delete"),
    [(1, 0, True), (0, 1, False)],
)
async def test_anti_role_ping_uses_mention_whitelist_category(
    tmp_path,
    msgfilter,
    meneve,
    should_delete,
):
    db_path = str(tmp_path / "anti.db")
    user_id = 91504
    async with aiosqlite.connect(db_path) as db:
        await db.execute("CREATE TABLE antinuke (guild_id INTEGER PRIMARY KEY, status BOOLEAN)")
        await db.execute("INSERT INTO antinuke VALUES (?, 1)", (FakeGuild.id,))
        await db.execute("CREATE TABLE extraowners (guild_id INTEGER, owner_id INTEGER)")
        await db.execute(
            "CREATE TABLE whitelisted_users (guild_id INTEGER, user_id INTEGER, msgfilter BOOLEAN, meneve BOOLEAN)"
        )
        await db.execute(
            "INSERT INTO whitelisted_users VALUES (?, ?, ?, ?)",
            (FakeGuild.id, user_id, msgfilter, meneve),
        )
        await db.commit()

    module = _load_extended_module()
    access = FakeProtectionAccess(db_path, {"anti_role_ping": True})
    cog = module.AntinukeExtended(FakeBot(), access)
    message = SimpleNamespace(
        guild=FakeGuild(),
        channel=SimpleNamespace(id=91505, mention="<#91505>"),
        author=SimpleNamespace(id=user_id, bot=False),
        content="",
        mentions=[],
        role_mentions=[SimpleNamespace(members=[]) for _ in range(3)],
        delete=AsyncMock(),
    )

    await cog.on_message(message)

    assert message.delete.await_count == int(should_delete)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("event_kind", "audit_action"),
    [
        ("move", discord.AuditLogAction.member_move),
        ("disconnect", discord.AuditLogAction.member_disconnect),
    ],
)
async def test_voice_protections_match_audit_entries_without_target_ids(
    tmp_path,
    event_kind,
    audit_action,
):
    db_path = str(tmp_path / "anti.db")
    async with aiosqlite.connect(db_path) as db:
        await db.execute("CREATE TABLE antinuke (guild_id INTEGER PRIMARY KEY, status BOOLEAN)")
        await db.execute("INSERT INTO antinuke VALUES (?, 1)", (FakeGuild.id,))
        await db.execute("CREATE TABLE extraowners (guild_id INTEGER, owner_id INTEGER)")
        await db.execute(
            "CREATE TABLE whitelisted_users (guild_id INTEGER, user_id INTEGER, voice BOOLEAN DEFAULT 0)"
        )
        await db.commit()

    module = _load_extended_module()
    guild = FakeGuild()
    executor_id = 92500
    destination = SimpleNamespace(id=93002) if event_kind == "move" else None
    entry = SimpleNamespace(
        id=93003,
        action=audit_action,
        created_at=datetime.now(timezone.utc),
        target=None,
        extra=(
            SimpleNamespace(channel=destination)
            if event_kind == "move"
            else SimpleNamespace(count=1)
        ),
        user=SimpleNamespace(id=executor_id),
    )

    async def audit_logs(**kwargs):
        yield entry

    guild.audit_logs = audit_logs
    guild.ban = AsyncMock()
    cog = module.AntinukeExtended(
        FakeBot(),
        FakeProtectionAccess(
            db_path,
            {"anti_voice_move": True, "anti_voice_disconnect": True},
        ),
    )
    member = SimpleNamespace(id=93001, guild=guild, move_to=AsyncMock())
    before = SimpleNamespace(channel=SimpleNamespace(id=93000))
    after = SimpleNamespace(channel=destination)

    await cog.on_voice_state_update(member, before, after)

    guild.ban.assert_awaited_once_with(
        entry.user,
        reason="Antinuke: unauthorized anti voice " + event_kind,
    )
    member.move_to.assert_awaited_once_with(
        before.channel,
        reason="Antinuke: restore unauthorized voice move",
    )


@pytest.mark.asyncio
async def test_anti_raid_kicks_joiners_after_burst_threshold(tmp_path):
    db_path = str(tmp_path / "anti.db")
    async with aiosqlite.connect(db_path) as db:
        await db.execute("CREATE TABLE antinuke (guild_id INTEGER PRIMARY KEY, status BOOLEAN)")
        await db.execute("INSERT INTO antinuke VALUES (?, 1)", (FakeGuild.id,))
        await db.execute("CREATE TABLE extraowners (guild_id INTEGER, owner_id INTEGER)")
        await db.execute(
            "CREATE TABLE whitelisted_users (guild_id INTEGER, user_id INTEGER, kick BOOLEAN DEFAULT 0)"
        )
        await db.commit()

    module = _load_extended_module()
    cog = module.AntinukeExtended(FakeBot(), FakeProtectionAccess(db_path, {"anti_raid": True}))

    class FakeMember:
        def __init__(self, member_id: int) -> None:
            self.guild = FakeGuild()
            self.id = member_id
            self.created_at = datetime.now(timezone.utc) - timedelta(days=30)
            self.kick = AsyncMock()

    members = [FakeMember(92000 + index) for index in range(8)]
    for member in members:
        await cog.on_member_join(member)

    assert all(member.kick.await_count == 1 for member in members[-1:])
    assert sum(member.kick.await_count for member in members) == 1
