# ╔══════════════════════════════════════════════════════════════════╗
# ║   Xypher Honeypot Security Trap — Comprehensive Test Suite       ║
# ║   Auto-Ban • /honeypot dm on/off (Unban + Invite) • Logs • Staff ║
# ╚══════════════════════════════════════════════════════════════════╝

from __future__ import annotations

import ast
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any, List

import discord
import pytest

ROOT = Path(__file__).resolve().parents[1]
BOT_DIR = ROOT / "bot"
for p in (str(ROOT), str(BOT_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

# Import directly without triggering bot/cogs/__init__.py (which imports optional jishaku)
import importlib.util

_HP_PATH = BOT_DIR / "cogs" / "commands" / "honeypot.py"
_spec = importlib.util.spec_from_file_location("xypher_honeypot_mod", _HP_PATH)
hp_mod = importlib.util.module_from_spec(_spec)
sys.modules["xypher_honeypot_mod"] = hp_mod
assert _spec and _spec.loader
_spec.loader.exec_module(hp_mod)

Honeypot = hp_mod.Honeypot
HoneypotConfig = hp_mod.HoneypotConfig
is_honeypot_exempt = hp_mod.is_honeypot_exempt


class _FakeRole:
    def __init__(self, rid: int, name: str, position: int):
        self.id = rid
        self.name = name
        self.position = position


class _FakeMember:
    def __init__(self, uid: int, name: str, perms: discord.Permissions, top_pos: int = 1, roles=None, bot: bool = False):
        self.id = uid
        self.name = name
        self.display_name = name
        self.mention = f"<@{uid}>"
        self.guild_permissions = perms
        self.roles = roles or [_FakeRole(1, "@everyone", 0), _FakeRole(2, "Member", top_pos)]
        self.top_role = max(self.roles, key=lambda r: r.position)
        self.bot = bot
        self.dms: List[dict] = []
        self.timed_out_until = None

    async def send(self, content=None, embed=None, view=None):
        self.dms.append({"content": content, "embed": embed, "view": view})

    async def timeout(self, duration, reason=None):
        self.timed_out_until = duration


class _FakeChannel:
    def __init__(self, cid: int, name: str, invite_url: str = "https://discord.gg/recover123", position: int = 1):
        self.id = cid
        self.name = name
        self.mention = f"<#{cid}>"
        self.position = position
        self.topic = None
        self.category = None
        self.overwrites = {}
        self.deleted = False
        self.sent: List[dict] = []
        self.invite_url = invite_url
        self.invites_created: List[dict] = []

    def permissions_for(self, member):
        return member.guild_permissions

    async def send(self, content=None, embed=None, view=None):
        msg = SimpleNamespace(id=999000 + len(self.sent), content=content, embed=embed, view=view)
        self.sent.append({"content": content, "embed": embed, "view": view})
        return msg

    async def edit(self, **kwargs):
        if "position" in kwargs:
            self.position = kwargs["position"]

    async def delete(self, reason=None):
        self.deleted = True

    async def create_invite(self, max_age=86400, max_uses=1, unique=True, reason=None):
        self.invites_created.append({"max_age": max_age, "max_uses": max_uses, "unique": unique})
        return SimpleNamespace(url=self.invite_url)

    def get_partial_message(self, mid: int):
        async def _edit(embed=None, view=None):
            return None
        return SimpleNamespace(edit=_edit)


class _FakeGuild:
    def __init__(self, gid: int = 777):
        self.id = gid
        self.name = "Xypher Test Server"
        self.owner_id = 100
        self.default_role = _FakeRole(1, "@everyone", 0)
        self.me = _FakeMember(999, "Xypher", discord.Permissions.all(), top_pos=50, bot=True)
        self.general = _FakeChannel(200, "general", position=1)
        self.trap = _FakeChannel(201, "trap-channel", position=2)
        self.logs = _FakeChannel(202, "mod-logs", position=3)
        self.system_channel = self.general
        self.text_channels = [self.general, self.trap, self.logs]
        self.channels = self.text_channels
        self.banned: List[dict] = []
        self.unbanned: List[int] = []
        self.kicked: List[int] = []
        self.created_channels: List[_FakeChannel] = []

    def get_channel(self, cid: int):
        for c in self.channels:
            if c.id == cid and not getattr(c, "deleted", False):
                return c
        return None

    async def create_text_channel(self, name, position=0, category=None, topic=None, overwrites=None, reason=None):
        ch = _FakeChannel(500 + len(self.created_channels), name, position=position)
        ch.category = category
        ch.topic = topic
        ch.overwrites = overwrites or {}
        self.created_channels.append(ch)
        self.text_channels.insert(0, ch)
        return ch

    async def ban(self, user, reason=None, delete_message_seconds=0):
        self.banned.append({"user_id": user.id, "reason": reason, "delete_message_seconds": delete_message_seconds})

    async def unban(self, user, reason=None):
        self.unbanned.append(user.id)

    async def kick(self, user, reason=None):
        self.kicked.append(user.id)


class _FakeMessage:
    def __init__(self, guild, channel, author, content: str = "free nitro http://scam.test"):
        self.guild = guild
        self.channel = channel
        self.author = author
        self.content = content
        self.deleted = False

    async def delete(self):
        self.deleted = True


@pytest.mark.asyncio
async def test_honeypot_default_config_is_ban_with_dm_off(tmp_path):
    cog = Honeypot(bot=SimpleNamespace(), db_path=str(tmp_path / "hp.db"))
    cfg = await cog.db.get_config(12345)
    assert cfg.action == "ban"
    assert cfg.dm_reinvite is False  # DEFAULT OFF!
    assert cfg.purge_hours == 24
    assert cfg.is_armed is False
    await cog.cog_unload()


@pytest.mark.asyncio
async def test_honeypot_ban_with_dm_off_stays_banned_and_logs(tmp_path):
    cog = Honeypot(bot=SimpleNamespace(), db_path=str(tmp_path / "hp.db"))
    guild = _FakeGuild()
    cfg = HoneypotConfig(
        guild_id=guild.id,
        channel_id=guild.trap.id,
        message_id=999000,
        action="ban",
        dm_reinvite=False,  # OFF by default
        purge_hours=24,
        log_channel_id=guild.logs.id,
    )
    await cog.db.save_config(cfg)

    spammer = _FakeMember(501, "SpamBot99", discord.Permissions(send_messages=True, view_channel=True), top_pos=1)
    msg = _FakeMessage(guild, guild.trap, spammer, "FREE NITRO CLICK HERE!")
    handled = await cog.handle_honeypot_message(msg)

    assert handled is True
    assert msg.deleted is True
    assert len(guild.banned) == 1
    assert guild.banned[0]["user_id"] == 501
    assert guild.banned[0]["delete_message_seconds"] == 24 * 3600
    assert guild.unbanned == []  # Stays banned because /honeypot dm is OFF!
    assert len(spammer.dms) == 1
    assert "discord.gg" not in (spammer.dms[0]["embed"].description or "")
    assert spammer.dms[0]["view"] is None
    assert len(guild.logs.sent) == 1

    updated = await cog.db.get_config(guild.id)
    assert updated.caught_count == 1
    await cog.cog_unload()


@pytest.mark.asyncio
async def test_honeypot_dm_on_bans_purges_unbans_and_sends_invite_link(tmp_path):
    """When `/honeypot dm on` is enabled: delete msg -> DM invite link -> ban (purge spam) -> unban!"""
    cog = Honeypot(bot=SimpleNamespace(), db_path=str(tmp_path / "hp.db"))
    guild = _FakeGuild()
    cfg = HoneypotConfig(
        guild_id=guild.id,
        channel_id=guild.trap.id,
        message_id=999000,
        action="ban",
        dm_reinvite=True,  # `/honeypot dm on`
        purge_hours=48,
        log_channel_id=guild.logs.id,
    )
    await cog.db.save_config(cfg)

    hacked_user = _FakeMember(502, "HackedFriend", discord.Permissions(send_messages=True), top_pos=2)
    msg = _FakeMessage(guild, guild.trap, hacked_user, "check out this crypto scam")
    handled = await cog.handle_honeypot_message(msg)

    assert handled is True
    assert msg.deleted is True
    # 1) Single-use 24h recovery invite created on non-trap channel
    assert len(guild.general.invites_created) == 1
    assert guild.general.invites_created[0]["max_uses"] == 1
    # 2) DM sent with invite link + Rejoin link button
    assert len(hacked_user.dms) == 1
    assert "https://discord.gg/recover123" in (hacked_user.dms[0]["embed"].description or "")
    assert hacked_user.dms[0]["view"] is not None
    # 3) Banned (purging 48h spam) AND immediately unbanned!
    assert len(guild.banned) == 1
    assert guild.banned[0]["delete_message_seconds"] == 48 * 3600
    assert guild.unbanned == [502]
    # 4) Incident recorded & logged
    incidents = await cog.db.get_recent_incidents(guild.id)
    assert len(incidents) == 1
    assert incidents[0]["unbanned"] == 1
    assert incidents[0]["invite_sent"] == 1
    await cog.cog_unload()


@pytest.mark.asyncio
async def test_honeypot_exempt_staff_roles_and_dedup_burst(tmp_path):
    cog = Honeypot(bot=SimpleNamespace(), db_path=str(tmp_path / "hp.db"))
    guild = _FakeGuild()
    vip_role = _FakeRole(55, "TrustedVIP", 3)
    cfg = HoneypotConfig(
        guild_id=guild.id,
        channel_id=guild.trap.id,
        action="ban",
        exempt_role_ids=[55],
    )
    await cog.db.save_config(cfg)

    # Staff & exempt role ignored
    staff = _FakeMember(600, "ModUser", discord.Permissions(manage_messages=True), top_pos=10)
    vip = _FakeMember(601, "VIPUser", discord.Permissions(send_messages=True), roles=[_FakeRole(1, "@everyone", 0), vip_role])
    assert await cog.handle_honeypot_message(_FakeMessage(guild, guild.trap, staff, "testing")) is False
    assert await cog.handle_honeypot_message(_FakeMessage(guild, guild.trap, vip, "hi")) is False
    assert guild.banned == []

    # Burst spam from same user: both messages deleted, punished ONLY ONCE within 60s!
    raider = _FakeMember(602, "Raider", discord.Permissions(send_messages=True), top_pos=1)
    m1 = _FakeMessage(guild, guild.trap, raider, "spam 1")
    m2 = _FakeMessage(guild, guild.trap, raider, "spam 2")
    assert await cog.handle_honeypot_message(m1) is True
    assert await cog.handle_honeypot_message(m2) is True
    assert m1.deleted is True and m2.deleted is True
    assert len(guild.banned) == 1
    await cog.cog_unload()


@pytest.mark.asyncio
async def test_honeypot_timeout_kick_and_missing_bot_perms(tmp_path):
    cog = Honeypot(bot=SimpleNamespace(), db_path=str(tmp_path / "hp.db"))
    guild = _FakeGuild()

    # Timeout mode
    await cog.db.save_config(HoneypotConfig(guild_id=guild.id, channel_id=guild.trap.id, action="timeout"))
    u1 = _FakeMember(701, "U1", discord.Permissions(send_messages=True))
    await cog.handle_honeypot_message(_FakeMessage(guild, guild.trap, u1, "oops"))
    assert u1.timed_out_until == hp_mod.HONEYPOT_TIMEOUT

    # Kick mode
    await cog.db.save_config(HoneypotConfig(guild_id=guild.id, channel_id=guild.trap.id, action="kick"))
    u2 = _FakeMember(702, "U2", discord.Permissions(send_messages=True))
    await cog.handle_honeypot_message(_FakeMessage(guild, guild.trap, u2, "oops"))
    assert guild.kicked == [702]

    # Missing bot Ban Members permission -> deletes msg, does NOT falsely ban/unban or send misleading DM
    guild.me = _FakeMember(999, "Xypher", discord.Permissions(manage_messages=True), top_pos=50, bot=True)
    await cog.db.save_config(HoneypotConfig(guild_id=guild.id, channel_id=guild.trap.id, action="ban", dm_reinvite=True))
    u3 = _FakeMember(703, "U3", discord.Permissions(send_messages=True))
    m3 = _FakeMessage(guild, guild.trap, u3, "spam")
    await cog.handle_honeypot_message(m3)
    assert m3.deleted is True
    assert guild.banned == []
    assert guild.unbanned == []
    assert u3.dms == []
    await cog.cog_unload()


def test_honeypot_commands_conflict_free_and_wired_in_cogs_init():
    tree = ast.parse(_HP_PATH.read_text(encoding="utf-8"))
    subcommands: List[str] = []
    all_triggers: List[str] = []

    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for dec in node.decorator_list:
                if (
                    isinstance(dec, ast.Call)
                    and isinstance(dec.func, ast.Attribute)
                    and dec.func.attr == "command"
                    and isinstance(dec.func.value, ast.Name)
                    and dec.func.value.id == "honeypot"
                ):
                    cmd_name = None
                    aliases: List[str] = []
                    for kw in dec.keywords:
                        if kw.arg == "name" and isinstance(kw.value, ast.Constant):
                            cmd_name = str(kw.value.value)
                        elif kw.arg == "aliases" and isinstance(kw.value, (ast.List, ast.Tuple)):
                            aliases = [str(elt.value) for elt in kw.value.elts if isinstance(elt, ast.Constant)]
                    if cmd_name:
                        subcommands.append(cmd_name)
                        all_triggers.append(cmd_name)
                        all_triggers.extend(aliases)

    assert len(all_triggers) == len(set(all_triggers)), f"Duplicate honeypot command/alias: {all_triggers}"
    for req in ("activate", "deactivate", "set", "off", "dm", "action", "log", "purge-hours", "invite", "exempt", "status", "test", "reset"):
        assert req in subcommands, f"Missing /honeypot {req}"

    init_src = (BOT_DIR / "cogs" / "__init__.py").read_text(encoding="utf-8")
    assert "from .commands.honeypot import Honeypot" in init_src
    assert "await bot.add_cog(Honeypot(bot))" in init_src


@pytest.mark.asyncio
async def test_honeypot_activate_creates_top_channel_and_deactivate_deletes_it(tmp_path):
    cog = Honeypot(bot=SimpleNamespace(), db_path=str(tmp_path / "hp_act.db"))
    guild = _FakeGuild()
    admin = _FakeMember(101, "ServerAdmin", discord.Permissions.all(), top_pos=40)
    sent_ctx: List[dict] = []

    class _FakeCtx:
        def __init__(self):
            self.guild = guild
            self.author = admin

        async def send(self, content=None, embed=None, view=None, **kwargs):
            sent_ctx.append({"content": content, "embed": embed, "view": view})

    ctx = _FakeCtx()

    # 1) /honeypot activate creates 🍯-honeypot at position 0 (top), posts trap embed & arms DB
    await cog.honeypot_activate.callback(cog, ctx)
    assert len(guild.created_channels) == 1
    hp_ch = guild.created_channels[0]
    assert hp_ch.name == "🍯-honeypot"
    assert hp_ch.position == 0
    assert hp_ch.category is None
    assert len(hp_ch.sent) == 1
    # Custom Xypher emojis used in trap embed + counter view
    assert "<a:" in (hp_ch.sent[0]["embed"].title or "") or "<:" in (hp_ch.sent[0]["embed"].title or "")
    assert hp_ch.sent[0]["view"] is not None

    cfg = await cog.db.get_config(guild.id)
    assert cfg.is_armed is True
    assert cfg.channel_id == hp_ch.id
    assert cfg.message_id == hp_ch.sent[0]["embed"] or isinstance(cfg.message_id, int)
    assert "Honeypot Activated" in (sent_ctx[-1]["embed"].title or "")
    assert sent_ctx[-1]["view"] is not None  # Interactive HoneypotControlView attached

    # 2) Calling /honeypot activate again while active does NOT create duplicate channel
    await cog.honeypot_activate.callback(cog, ctx)
    assert len(guild.created_channels) == 1
    assert "Already Active" in (sent_ctx[-1]["embed"].title or "")

    # 3) /honeypot deactivate turns off honeypot system AND deletes 🍯-honeypot channel
    await cog.honeypot_deactivate.callback(cog, ctx)
    assert hp_ch.deleted is True
    cfg_after = await cog.db.get_config(guild.id)
    assert cfg_after.is_armed is False
    assert cfg_after.channel_id is None
    assert "Honeypot Deactivated" in (sent_ctx[-1]["embed"].title or "")

    # 4) Manual channel deletion listener auto-disarms DB
    await cog.honeypot_activate.callback(cog, ctx)
    hp_ch2 = guild.created_channels[1]
    hp_ch2.guild = guild
    await cog.on_honeypot_channel_delete(hp_ch2)
    cfg_auto = await cog.db.get_config(guild.id)
    assert cfg_auto.is_armed is False

    # 5) MissingRequiredArgument (e.g. `?honeypot set` without #channel) is handled cleanly without raising!
    from discord.ext import commands as dpy_cmds

    fake_param = dpy_cmds.Parameter("channel", dpy_cmds.Parameter.POSITIONAL_OR_KEYWORD)
    err_ctx = SimpleNamespace(
        command=SimpleNamespace(qualified_name="honeypot set", signature="<channel>"),
        clean_prefix="?",
        send=ctx.send,
    )
    await cog.cog_command_error(err_ctx, dpy_cmds.MissingRequiredArgument(fake_param))
    assert "Missing Required Argument" in (sent_ctx[-1]["embed"].title or "")
    assert "channel" in (sent_ctx[-1]["embed"].description or "")
    assert "honeypot activate" in (sent_ctx[-1]["embed"].description or "")
    await cog.cog_unload()
