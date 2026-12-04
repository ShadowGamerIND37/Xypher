# ╔══════════════════════════════════════════════════════════════════╗
# ║   Xypher No-Prefix (NP) System — Automated Tests                 ║
# ║   © 2026 ShadowGamerIND — MIT License                            ║
# ╚══════════════════════════════════════════════════════════════════╝

from __future__ import annotations

import importlib.util
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import aiosqlite
import discord
import pytest


def _load_np_module():
    np_path = Path(__file__).resolve().parent.parent / "bot" / "cogs" / "commands" / "np.py"
    spec = importlib.util.spec_from_file_location("xypher_np_test_mod", np_path)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod


def _make_fake_user(uid: int, name: str = "TestUser"):
    return SimpleNamespace(
        id=uid,
        name=name,
        display_name=name,
        mention=f"<@{uid}>",
        display_avatar=SimpleNamespace(url="https://cdn.discordapp.com/embed/avatars/0.png"),
        avatar=None,
        default_avatar=SimpleNamespace(url="https://cdn.discordapp.com/embed/avatars/0.png"),
        send=AsyncMock(),
    )


def _make_fake_bot(db_path: str, owner_id: int = 999):
    from core.xypher import xypher

    bot = SimpleNamespace(
        _np_cache={},
        _np_cache_loaded=False,
        _np_db_path=db_path,
        user=SimpleNamespace(id=123456789),
        get_guild=lambda gid: None,
        get_channel=lambda cid: None,
        get_user=lambda uid: None,
        is_owner=AsyncMock(side_effect=lambda u: u.id == owner_id),
        get_command=lambda name: object() if name in ("avatar", "np", "ping") else None,
    )
    bot._parse_np_expiry = xypher._parse_np_expiry
    bot.refresh_np_cache = lambda db_path=db_path: xypher.refresh_np_cache(bot, db_path=db_path)
    bot.has_no_prefix = lambda uid: xypher.has_no_prefix(bot, uid)
    return bot


def test_parse_duration_and_expiry_iso():
    np_mod = _load_np_module()

    tier, delta, err = np_mod.parse_duration("10m")
    assert err is None and tier == "10M" and delta == timedelta(minutes=10)

    tier, delta, err = np_mod.parse_duration("1m")
    assert err is None and tier == "1M" and delta == timedelta(days=30)

    tier, delta, err = np_mod.parse_duration("15m")
    assert err is None and delta == timedelta(minutes=15)

    tier, delta, err = np_mod.parse_duration("7d")
    assert err is None and delta == timedelta(days=7)

    tier, delta, err = np_mod.parse_duration("lifetime")
    assert err is None and tier == "LIFETIME" and delta is None

    tier, delta, err = np_mod.parse_duration("perm")
    assert err is None and tier == "LIFETIME" and delta is None

    _, _, err = np_mod.parse_duration("notaduration")
    assert err is not None

    # Naive ISO timestamp normalized to UTC
    dt = np_mod.parse_expiry_iso("2030-01-01T12:00:00")
    assert dt is not None and dt.tzinfo == timezone.utc
    assert np_mod.parse_expiry_iso(None) is None
    assert np_mod.parse_expiry_iso("Null") is None


@pytest.mark.asyncio
async def test_no_prefix_grant_cache_live_expiry_revoke_and_reset(tmp_path: Path):
    np_mod = _load_np_module()
    db_path = str(tmp_path / "np.db")

    # Stub bot with live xypher NP methods (no jishaku needed)
    class MinimalBot:
        def __init__(self):
            self._np_cache = {}
            self._np_cache_loaded = False
            self._np_db_path = db_path
            self.user = SimpleNamespace(id=1000)

        def get_guild(self, gid):
            return None

        def get_channel(self, cid):
            return None

        def get_user(self, uid):
            return None

        async def is_owner(self, user):
            return user.id == 999

        async def refresh_np_cache(self, db_path: str = db_path):
            cache = {}
            now = datetime.now(timezone.utc)
            async with aiosqlite.connect(db_path) as db:
                async with db.execute("SELECT id, expiry_time FROM np") as cur:
                    for uid, raw_exp in await cur.fetchall():
                        exp_dt = np_mod.parse_expiry_iso(raw_exp)
                        if exp_dt is None or exp_dt > now:
                            cache[int(uid)] = exp_dt
            self._np_cache = cache
            self._np_cache_loaded = True
            return cache

        async def has_no_prefix(self, uid: int) -> bool:
            if not self._np_cache_loaded:
                await self.refresh_np_cache()
            if uid not in self._np_cache:
                return False
            exp_dt = self._np_cache[uid]
            if exp_dt is not None and exp_dt <= datetime.now(timezone.utc):
                self._np_cache.pop(uid, None)
                return False
            return True

    bot = MinimalBot()
    cog = np_mod.NoPrefix(bot, db_path=db_path)
    await cog.setup_database()
    await cog.sync_bot_cache()

    u1 = _make_fake_user(101, "Alice")
    u2 = _make_fake_user(202, "Bob")
    actor = _make_fake_user(999, "Owner")

    # Initially not in NP
    assert await cog.is_user_in_np(u1.id) is False
    assert await bot.has_no_prefix(u1.id) is False

    # Grant lifetime NP -> active immediately in DB and bot cache
    exp1 = await cog.grant_no_prefix(u1, duration=None, actor=actor, tier="LIFETIME", send_log=False)
    assert exp1 is None
    assert await cog.is_user_in_np(u1.id) is True
    assert await bot.has_no_prefix(u1.id) is True

    # Grant timed NP -> active immediately
    exp2 = await cog.grant_no_prefix(u2, duration=timedelta(days=7), actor=actor, tier="1W", send_log=False)
    assert exp2 is not None and exp2 > datetime.now(timezone.utc)
    assert await bot.has_no_prefix(u2.id) is True

    # Updating an existing NP user works via INSERT OR REPLACE (no IntegrityError)
    new_exp2 = await cog.grant_no_prefix(u2, duration=timedelta(days=30), actor=actor, tier="1M", send_log=False)
    assert new_exp2 is not None and new_exp2 > exp2

    # Simulate an expired NP user -> immediately denied & auto-purged
    expired_iso = (datetime.now(timezone.utc) - timedelta(seconds=5)).isoformat()
    async with aiosqlite.connect(db_path) as db:
        await db.execute("INSERT OR REPLACE INTO np (id, expiry_time) VALUES (?, ?)", (303, expired_iso))
        await db.commit()
    active_303, _ = await cog.get_user_np_status(303)
    assert active_303 is False
    assert await bot.has_no_prefix(303) is False

    # Live staff check via DB works immediately without restart
    assert await cog.is_staff_member(555) is False
    async with aiosqlite.connect(db_path) as db:
        await db.execute("INSERT INTO staff (id) VALUES (?)", (555,))
        await db.commit()
    assert await cog.is_staff_member(555) is True

    # is_owner_or_staff allows owner (999) and live staff (555), denies regular user (777)
    ctx_owner = SimpleNamespace(author=_make_fake_user(999), bot=bot, cog=cog)
    ctx_staff = SimpleNamespace(author=_make_fake_user(555), bot=bot, cog=cog)
    ctx_user = SimpleNamespace(author=_make_fake_user(777), bot=bot, cog=cog)
    assert await np_mod.is_owner_or_staff(ctx_owner) is True
    assert await np_mod.is_owner_or_staff(ctx_staff) is True
    assert await np_mod.is_owner_or_staff(ctx_user) is False

    # Revoke single user -> immediately removed from cache & DB
    assert await cog.revoke_no_prefix(u2, actor=actor, send_log=False) is True
    assert await cog.revoke_no_prefix(u2, actor=actor, send_log=False) is False
    assert await bot.has_no_prefix(u2.id) is False
    assert await bot.has_no_prefix(u1.id) is True

    # Reset all -> clears remaining users and cache
    removed_count = await cog.reset_all_no_prefix(actor=actor)
    assert removed_count == 1
    assert await bot.has_no_prefix(u1.id) is False

    # Interactive Views instantiate cleanly with expected components
    tview = np_mod.TimeSelectView(cog, u1, actor)
    assert len(tview.children) == 1
    assert isinstance(tview.children[0], discord.ui.Select)
    assert len(tview.children[0].options) >= 9

    rview = np_mod.ResetConfirmView(cog, actor)
    labels = {c.label for c in rview.children}
    assert labels == {"Confirm Reset", "Cancel"}


def test_no_prefix_cog_commands_and_aliases_clean():
    np_mod = _load_np_module()
    subcommands = {cmd.name for cmd in np_mod.NoPrefix._np.commands}
    assert {"add", "remove", "list", "status", "reset"}.issubset(subcommands)
    assert "noprefix" in np_mod.NoPrefix._np.aliases
    autonp_subs = {cmd.name for cmd in np_mod.NoPrefix.autonp_guild.commands}
    assert {"add", "remove", "list"}.issubset(autonp_subs)
