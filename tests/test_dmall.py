# ╔══════════════════════════════════════════════════════════════════╗
# ║   Xypher Bot-Owner Global /dmall — Automated Test Suite          ║
# ║   Owner-Only Guard • Cross-Server Dedup • Pacing • Safety Stops  ║
# ╚══════════════════════════════════════════════════════════════════╝

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any, List

import discord
import pytest
from unittest.mock import AsyncMock

ROOT = Path(__file__).resolve().parents[1]
BOT_DIR = ROOT / "bot"
for p in (str(ROOT), str(BOT_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

_DMALL_PATH = BOT_DIR / "cogs" / "commands" / "dmall.py"
_spec = importlib.util.spec_from_file_location("xypher_dmall_mod", _DMALL_PATH)
dm_mod = importlib.util.module_from_spec(_spec)
sys.modules["xypher_dmall_mod"] = dm_mod
assert _spec and _spec.loader
_spec.loader.exec_module(dm_mod)

DMAll = dm_mod.DMAll
collect_global_recipients = dm_mod.collect_global_recipients
is_bot_owner = dm_mod.is_bot_owner


def _view_text(view: discord.ui.LayoutView) -> str:
    return "\n".join(
        item.content
        for item in view.walk_children()
        if isinstance(item, discord.ui.TextDisplay)
    )


class _FakeUser:
    def __init__(self, uid: int, name: str, bot: bool = False, fail_exc: Exception | None = None):
        self.id = uid
        self.name = name
        self.bot = bot
        self.fail_exc = fail_exc
        self.received: List[Any] = []

    async def send(self, view=None, content=None):
        if self.fail_exc is not None:
            raise self.fail_exc
        self.received.append({"view": view, "content": content})


class _FakeProgressMessage:
    def __init__(self):
        self.edits: List[dict] = []

    async def edit(self, view=None):
        self.edits.append({"view": view})


class _FakeChannel:
    def __init__(self):
        self.sent: List[dict] = []
        self.progress = _FakeProgressMessage()

    async def send(self, view=None, content=None):
        self.sent.append({"view": view, "content": content})
        return self.progress


class _FakeBot:
    def __init__(self, guilds, owner_ids=()):
        self.guilds = guilds
        self.user = SimpleNamespace(id=999999)
        self._owner_ids = set(owner_ids)

    async def is_owner(self, user):
        return getattr(user, "id", None) in self._owner_ids


def _make_discord_error(cls, status: int, code: int):
    resp = SimpleNamespace(status=status, reason="Error")
    return cls(resp, {"code": code, "message": f"Discord error {code}"})


def _interaction(user, channel=None):
    return SimpleNamespace(
        user=user,
        channel=channel,
        response=SimpleNamespace(edit_message=AsyncMock(), send_message=AsyncMock()),
        followup=SimpleNamespace(send=AsyncMock()),
    )


@pytest.mark.asyncio
async def test_is_bot_owner_strictly_rejects_non_owners(monkeypatch):
    monkeypatch.setattr(dm_mod, "OWNER_IDS", [111])
    bot = _FakeBot(guilds=[], owner_ids={222})

    assert await is_bot_owner(bot, _FakeUser(111, "EnvOwner")) is True
    assert await is_bot_owner(bot, _FakeUser(222, "AppOwner")) is True
    # Even a server admin who is NOT a bot owner must be rejected!
    non_owner_admin = _FakeUser(333, "GuildAdmin")
    non_owner_admin.guild_permissions = discord.Permissions.all()
    assert await is_bot_owner(bot, non_owner_admin) is False


def test_collect_global_recipients_deduplicates_across_all_servers():
    u1 = _FakeUser(1, "Alice")
    u2 = _FakeUser(2, "Bob")
    u3 = _FakeUser(3, "Charlie")
    bot_member = _FakeUser(4, "SomeBot", bot=True)
    owner = _FakeUser(111, "Owner")

    # Alice (u1) is in BOTH Guild A and Guild B -> must appear ONLY ONCE!
    g1 = SimpleNamespace(id=10, members=[u1, u2, bot_member, owner])
    g2 = SimpleNamespace(id=20, members=[u1, u3, bot_member])
    bot = _FakeBot(guilds=[g1, g2])

    recipients, gcount = collect_global_recipients(bot, exclude_user_id=111)
    ids = [r.id for r in recipients]
    assert gcount == 2
    assert ids == [1, 2, 3]

    # Single-guild filter still works if owner specifies guild_id
    r_one, g_one = collect_global_recipients(bot, exclude_user_id=111, guild_id=20)
    assert g_one == 1
    assert [r.id for r in r_one] == [1, 3]


@pytest.mark.asyncio
async def test_run_global_dm_all_sends_counts_closed_dms_and_stops_cleanly():
    closed_err = _make_discord_error(discord.Forbidden, 403, 50007)
    u1 = _FakeUser(1, "Alice")
    u2 = _FakeUser(2, "ClosedDM", fail_exc=closed_err)
    u3 = _FakeUser(3, "Charlie")

    bot = _FakeBot(guilds=[SimpleNamespace(id=10, members=[u1, u2, u3])])
    cog = DMAll(bot, delay_seconds=0.0)
    ch = _FakeChannel()

    stats = await cog.run_global_dm_all(ch, [u1, u2, u3], guild_count=2, text="Hello everyone!")
    assert stats["total"] == 3
    assert stats["sent"] == 2
    assert stats["closed"] == 1
    assert stats["failed"] == 0
    assert stats["aborted"] == ""
    assert len(u1.received) == 1
    assert len(u3.received) == 1
    assert cog.is_running is False


@pytest.mark.asyncio
async def test_run_global_dm_all_aborts_on_40003_and_consecutive_failures():
    err_40003 = _make_discord_error(discord.HTTPException, 429, 40003)
    u1 = _FakeUser(1, "A", fail_exc=err_40003)
    u2 = _FakeUser(2, "B")

    cog = DMAll(_FakeBot(guilds=[]), delay_seconds=0.0)
    stats = await cog.run_global_dm_all(_FakeChannel(), [u1, u2], guild_count=1, text="Test")
    assert "40003" in stats["aborted"]
    assert len(u2.received) == 0  # Halted immediately before messaging u2

    # 5 consecutive failures circuit breaker
    err_500 = _make_discord_error(discord.HTTPException, 500, 0)
    bad_users = [_FakeUser(i, f"U{i}", fail_exc=err_500) for i in range(7)]
    stats2 = await cog.run_global_dm_all(_FakeChannel(), bad_users, guild_count=1, text="Test")
    assert stats2["failed"] == 5
    assert "5 consecutive" in stats2["aborted"]


@pytest.mark.asyncio
async def test_dmall_command_blocks_non_owner_and_allows_owner(monkeypatch):
    monkeypatch.setattr(dm_mod, "OWNER_IDS", [111])
    u1 = _FakeUser(1, "Alice")
    u2 = _FakeUser(2, "Bob")
    bot = _FakeBot(guilds=[SimpleNamespace(id=10, members=[u1]), SimpleNamespace(id=20, members=[u2])], owner_ids={111})
    cog = DMAll(bot, delay_seconds=0.0)

    replies: List[dict] = []

    class _FakeCtx:
        def __init__(self, author):
            self.author = author

        async def reply(self, content=None, view=None, **kwargs):
            replies.append({"content": content, "view": view, **kwargs})

    # Non-owner blocked with clear message
    await cog.dm_all_command.callback(cog, _FakeCtx(_FakeUser(999, "RandomAdmin")), message="Hi all")
    assert len(replies) == 1
    assert replies[0]["view"].has_components_v2()
    assert "Bot Owner Only" in _view_text(replies[0]["view"])

    # Bot owner receives confirmation view spanning ALL 2 servers / 2 unique users
    await cog.dm_all_command.callback(cog, _FakeCtx(_FakeUser(111, "RealOwner")), message="Important update!")
    assert len(replies) == 2
    assert replies[1]["view"].has_components_v2()
    assert "Confirm Global DM Broadcast" in _view_text(replies[1]["view"])
    assert "ALL 2 server(s)" in _view_text(replies[1]["view"])
    assert replies[1]["view"].broadcast_buttons
    assert all(replies[index].get("embed") is None for index in range(2))


def test_dmall_wired_in_cogs_init():
    init_src = (BOT_DIR / "cogs" / "__init__.py").read_text(encoding="utf-8")
    assert "from .commands.dmall import DMAll" in init_src
    assert "await bot.add_cog(DMAll(bot))" in init_src


@pytest.mark.asyncio
async def test_dmall_custom_title_banner_views_and_stats_owner_only(monkeypatch):
    monkeypatch.setattr(dm_mod, "OWNER_IDS", [111])
    u1 = _FakeUser(1, "Alice")
    u2 = _FakeUser(2, "Bob")
    # Alice is in both servers -> 1 duplicate prevented
    g1 = SimpleNamespace(id=10, members=[u1, u2])
    g2 = SimpleNamespace(id=20, members=[u1])
    bot = _FakeBot(guilds=[g1, g2], owner_ids={111})
    cog = DMAll(bot, delay_seconds=0.0)

    replies: List[dict] = []

    class _FakeCtx:
        def __init__(self, author):
            self.author = author

        async def reply(self, content=None, view=None, **kwargs):
            replies.append({"content": content, "view": view, **kwargs})

    # Custom title & banner image on /dmall
    await cog.dm_all_command.callback(
        cog,
        _FakeCtx(_FakeUser(111, "Owner")),
        message="Big Xypher v5 release!",
        title="Xypher Major Update",
        image_url="https://example.com/banner.png",
    )
    confirm_view = replies[-1]["view"]
    confirm_text = _view_text(confirm_view)
    assert confirm_view.has_components_v2()
    assert "<a:" in confirm_text or "<:" in confirm_text
    assert "Xypher Major Update" in confirm_text
    assert confirm_view._thumbnail_url == "https://example.com/banner.png"
    btn_labels = [c.label for c in confirm_view.broadcast_buttons]
    assert "Send to All Users" in btn_labels
    assert "Test DM Myself" in btn_labels
    assert "Cancel" in btn_labels

    # Stop view has Pause + Stop Broadcast buttons with custom emojis
    stop_view = dm_mod.DMAllStopView(cog).build(dm_mod.build_dm_all_progress_embed(
        "Sending", total=2, sent=0, closed=0, failed=0, guild_count=2
    ))
    stop_labels = [c.label for c in stop_view.broadcast_buttons]
    assert stop_view.has_components_v2()
    assert "Pause" in stop_labels and "Stop Broadcast" in stop_labels
    for btn in stop_view.broadcast_buttons:
        assert btn.emoji is not None and btn.emoji.id is not None

    # /dmallstats blocks non-owner & shows dedup stats to Bot Owner
    await cog.dm_all_stats_command.callback(cog, _FakeCtx(_FakeUser(999, "Admin")))
    assert replies[-1]["view"].has_components_v2()
    assert "Bot Owner Only" in _view_text(replies[-1]["view"])

    await cog.dm_all_stats_command.callback(cog, _FakeCtx(_FakeUser(111, "Owner")))
    stats_view = replies[-1]["view"]
    assert stats_view.has_components_v2()
    stats_text = _view_text(stats_view)
    assert "Global DM Reach Dashboard" in stats_text
    assert "**2**" in stats_text  # 2 servers / 2 unique users
    assert "**1**" in stats_text  # 1 duplicate prevented


@pytest.mark.asyncio
async def test_dmall_v2_control_callbacks_send_and_update_v2_layouts(monkeypatch):
    monkeypatch.setattr(dm_mod, "OWNER_IDS", [111])
    owner = _FakeUser(111, "Owner")
    recipient = _FakeUser(222, "Recipient")
    bot = _FakeBot(guilds=[], owner_ids={111})
    cog = DMAll(bot, delay_seconds=0.0)

    progress_controls = dm_mod.DMAllStopView(cog)
    progress_view = progress_controls.build(
        dm_mod.build_dm_all_progress_embed("Sending", 1, 0, 0, 0, 1)
    )
    pause_interaction = _interaction(owner)
    pause_button = progress_view.broadcast_buttons[0]
    await pause_button.callback(pause_interaction)
    assert cog.is_paused is True
    assert pause_button.label == "Resume"
    assert pause_interaction.response.edit_message.await_args.kwargs["view"].has_components_v2()
    assert pause_interaction.followup.send.await_args.kwargs["view"].has_components_v2()

    stop_interaction = _interaction(owner)
    await progress_view.broadcast_buttons[1].callback(stop_interaction)
    assert cog.stop_requested is True
    assert stop_interaction.response.send_message.await_args.kwargs["view"].has_components_v2()

    confirm_controls = dm_mod.DMAllConfirmView(cog, owner.id, [recipient], 1, "Hello")
    confirm_view = confirm_controls.build(dm_mod.build_broadcast_dm_embed("Hello"))
    test_interaction = _interaction(owner)
    await confirm_view.broadcast_buttons[1].callback(test_interaction)
    assert owner.received[-1]["view"].has_components_v2()
    assert test_interaction.response.send_message.await_args.kwargs["view"].has_components_v2()

    channel = _FakeChannel()
    send_interaction = _interaction(owner, channel=channel)
    await confirm_view.broadcast_buttons[0].callback(send_interaction)
    assert send_interaction.response.edit_message.await_args.kwargs["view"].has_components_v2()
    assert send_interaction.response.edit_message.await_args.kwargs["embed"] is None
    assert cog._active_task is not None
    result = await cog._active_task
    assert result["sent"] == 1
    assert recipient.received[0]["view"].has_components_v2()
    assert channel.sent[0]["view"].has_components_v2()
    assert channel.progress.edits[-1]["view"].has_components_v2()
