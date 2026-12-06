"""
Comprehensive unit & integration tests for the Xypher Fynox-style Premium system:
  - utils/premium_db.py
  - utils/premium_tasks.py
  - cogs/commands/premium.py
  - cogs/xypher/premium.py
"""

from __future__ import annotations

import asyncio
import importlib.util
import sqlite3
import sys
import types
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import discord
from discord.ext import commands
import pytest

ROOT = Path(__file__).resolve().parents[1]
BOT_DIR = ROOT / "bot"


def _ensure_bot_imports():
    """Load real bot/utils modules cleanly without triggering utils/__init__.py paginators."""
    if str(BOT_DIR) not in sys.path:
        sys.path.insert(0, str(BOT_DIR))

    if "utils" not in sys.modules:
        utils_pkg = types.ModuleType("utils")
        utils_pkg.__path__ = [str(BOT_DIR / "utils")]
        sys.modules["utils"] = utils_pkg

    for name, rel in [
        ("utils.config", BOT_DIR / "utils" / "config.py"),
        ("utils.emoji", BOT_DIR / "utils" / "emoji.py"),
        ("utils.premium_db", BOT_DIR / "utils" / "premium_db.py"),
        ("utils.premium_tasks", BOT_DIR / "utils" / "premium_tasks.py"),
    ]:
        if name not in sys.modules:
            spec = importlib.util.spec_from_file_location(name, rel)
            mod = importlib.util.module_from_spec(spec)
            sys.modules[name] = mod
            spec.loader.exec_module(mod)

    if "cogs_premium_test" not in sys.modules:
        spec = importlib.util.spec_from_file_location(
            "cogs_premium_test", BOT_DIR / "cogs" / "commands" / "premium.py"
        )
        mod = importlib.util.module_from_spec(spec)
        sys.modules["cogs_premium_test"] = mod
        spec.loader.exec_module(mod)

    return (
        sys.modules["utils.config"],
        sys.modules["utils.premium_db"],
        sys.modules["utils.premium_tasks"],
        sys.modules["cogs_premium_test"],
    )


def test_application_emoji_markup_uses_discord_animation_metadata():
    _ensure_bot_imports()
    import utils.sync_emojis as sync_emojis

    static_emoji = {"id": "2001", "name": "premium", "animated": False}
    animated_emoji = {"id": "2002", "name": "ArrowRed", "animated": True}
    assert sync_emojis._app_emoji_markup(static_emoji, "premium", True) == "<:premium:2001>"
    assert sync_emojis._app_emoji_markup(animated_emoji, "ArrowRed", False) == "<a:ArrowRed:2002>"


def test_missing_legacy_emoji_assets_use_hosted_custom_fallbacks():
    from utils import emoji

    assert emoji.BUG_HUNTER_LVL2 == emoji.BUG_HUNTER
    assert emoji.ERROR == emoji.CROSS
    assert emoji.PARTNER_BADGE == emoji.HANDSHAKE


def test_parse_duration_and_code_hashing():
    _, pdb, _, _ = _ensure_bot_imports()

    assert pdb.parse_duration("12h") == (12 * 3600, None)
    assert pdb.parse_duration("30d") == (30 * 86400, None)
    assert pdb.parse_duration("3mo") == (90 * 86400, None)
    assert pdb.parse_duration("1y") == (365 * 86400, None)
    assert pdb.parse_duration("permanent") == (None, None)
    assert pdb.parse_duration("badtime")[1] is not None

    code = pdb.generate_code()
    assert len(code) == 19
    assert code.count("-") == 3
    digits = pdb.normalize_code(code)
    assert digits is not None and len(digits) == 16 and digits.isdigit()
    assert pdb.hash_code(code) == pdb.hash_code(digits)
    assert code not in pdb.hash_code(code)


def test_code_lifecycle_atomic_redeem_and_rate_limit(tmp_path):
    _, pdb, _, _ = _ensure_bot_imports()

    async def _run():
        db = pdb.PremiumDatabase(db_path=str(tmp_path / "premium.db"))
        await db.initialize()

        created = await db.create_code(created_by=1, created_for=100, duration_seconds=30 * 86400)
        plain_code = created["code"]

        # Verify raw code is NEVER stored in SQLite
        conn = sqlite3.connect(db.db_path)
        raw_dump = str(conn.execute("SELECT * FROM premium_codes").fetchall())
        conn.close()
        assert plain_code not in raw_dump
        assert plain_code.replace("-", "") not in raw_dump

        # Redeem succeeds once
        r1 = await db.redeem_code(100, plain_code)
        assert r1["ok"] is True
        assert r1["duration_label"] == "30d"
        assert pdb.format_duration_label(90 * 86400) == "3mo"

        # Double-redeem rejected atomically
        r2 = await db.redeem_code(101, plain_code)
        assert r2["ok"] is False
        assert r2["error_type"] == "already_redeemed"

        # 5 wrong attempts trigger 10-minute cooldown
        for i in range(4):
            bad = await db.redeem_code(200, "0000-0000-0000-0000")
            assert bad["ok"] is False
            assert bad["error_type"] == "invalid_code"

        fifth = await db.redeem_code(200, "0000-0000-0000-0000")
        assert fifth["ok"] is False
        assert fifth["error_type"] == "cooldown"

        sixth = await db.redeem_code(200, plain_code)
        assert sixth["ok"] is False
        assert sixth["error_type"] == "cooldown"
        assert sixth["retry_after"] > 0

    asyncio.run(_run())


def test_slot_activation_stacking_and_expiry_promotion(tmp_path):
    _, pdb, ptasks, _ = _ensure_bot_imports()

    async def _run():
        db = pdb.PremiumDatabase(db_path=str(tmp_path / "premium.db"))
        await db.initialize()

        # Grant two 10-day slots to user 42
        g1 = await db.grant_slot(42, 10 * 86400)
        g2 = await db.grant_slot(42, 20 * 86400)

        # Activate slot 1 on guild 999
        a1 = await db.activate_slot(42, 999, slot_id=g1["slot_id"])
        assert a1["ok"] is True
        assert a1["stacked"] is False
        assert await db.is_guild_premium(999) is True

        # Cannot reuse the same slot on a second guild
        reuse = await db.activate_slot(42, 888, slot_id=g1["slot_id"])
        assert reuse["ok"] is False
        assert reuse["error_type"] == "no_unused_slot"
        assert await db.is_guild_premium(888) is False

        # Activate slot 2 on guild 999 -> stacks seamlessly after slot 1's end
        a2 = await db.activate_slot(42, 999, slot_id=g2["slot_id"])
        assert a2["ok"] is True
        assert a2["stacked"] is True
        assert a2["start_ts"] == a1["expires_at"]
        assert a2["expires_at"] == a1["expires_at"] + 20 * 86400

        # Simulate time advancing past slot 1 end -> stacked plan promotes cleanly!
        promo_out = await db.process_expirations(current_ts=a1["expires_at"] + 1)
        assert promo_out["expired_guilds"] == []
        assert len(promo_out["promoted_guilds"]) == 1
        assert promo_out["promoted_guilds"][0]["guild_id"] == 999

        # Set a custom bot profile, then expire past slot 2 end -> full expiry & reset!
        await db.update_bot_profile(999, nickname="Xypher VIP", avatar_set=True, banner_set=False)

        fake_bot = MagicMock()
        fake_bot.http = MagicMock()
        fake_bot.http.request = AsyncMock(return_value={})
        fake_owner = MagicMock()
        fake_owner.send = AsyncMock()
        fake_guild = MagicMock()
        fake_guild.name = "Test Guild"
        fake_guild.owner = fake_owner
        fake_bot.get_guild = MagicMock(return_value=fake_guild)
        fake_bot.get_channel = MagicMock(return_value=None)

        # Force process_expirations timestamp to after slot 2 end
        orig_proc = db.process_expirations

        async def _expired_now():
            return await orig_proc(current_ts=a2["expires_at"] + 10)

        db.process_expirations = _expired_now
        runner = ptasks.PremiumExpiryRunner(fake_bot, db)
        outcome = await runner.run_once()
        assert 999 in outcome["expired_guilds"]
        assert await db.is_guild_premium(999) is False
        # Profile PATCH reset was issued and owner was DM'd
        fake_bot.http.request.assert_awaited_once()
        fake_owner.send.assert_awaited_once()
        prof_after = await db.get_bot_profile(999)
        assert prof_after["nickname"] is None and prof_after["avatar_set"] is False

    asyncio.run(_run())


def test_server_vs_user_premium_perks_and_noprefix(tmp_path):
    _, pdb, _, _ = _ensure_bot_imports()

    async def _run():
        db = pdb.PremiumDatabase(db_path=str(tmp_path / "premium.db"))
        await db.initialize()

        # Free defaults
        assert await db.get_limit(111, "ticket_categories") == 10
        assert await db.get_limit(111, "review_chars", user_id=555) == 525
        assert await db.get_limit(111, "music_filters", user_id=555) is False
        assert await db.is_user_noprefix_enabled(555) is False

        # Grant personal User Premium to user 555
        await db.add_user_premium(555, 30 * 86400, granted_by=1)
        assert await db.is_user_premium(555) is True
        assert await db.is_user_noprefix_enabled(555) is True
        # User Premium does NOT upgrade guild 111
        assert await db.is_guild_premium(111) is False
        assert await db.get_limit(111, "ticket_categories", user_id=555) == 10
        assert await db.get_limit(111, "bot_profile", user_id=555) is False
        # Personal perks DO unlock anywhere for user 555!
        assert await db.get_limit(111, "review_chars", user_id=555) == 1050
        assert await db.get_limit(111, "music_queue_size", user_id=555) == 250
        assert await db.get_limit(111, "music_filters", user_id=555) is True
        assert await db.get_limit(111, "music_playlists", user_id=555) is True

        # Toggle no-prefix off/on
        assert await db.set_user_noprefix(555, False) is True
        assert await db.is_user_noprefix_enabled(555) is False
        assert await db.set_user_noprefix(555, True) is True
        assert await db.is_user_noprefix_enabled(555) is True

        # Direct code add to guild upgrades server perks
        c = await db.create_code(1, None, None)  # permanent
        res = await db.add_code_to_guild(777, 111, c["code"])
        assert res["ok"] is True
        assert res["expires_at"] is None
        assert await db.get_limit(111, "ticket_categories") == 25
        assert await db.get_limit(111, "ticket_panel_chars") == 4000
        assert await db.get_limit(111, "staff_pings") == 5
        assert await db.get_limit(111, "bot_profile") is True
        assert await db.get_limit(111, "welcome_images") is True

        # remove_user_all removes user premium + slots cleanly
        rem_u = await db.remove_user_all(555)
        assert rem_u["ok"] is True
        assert rem_u["removed_user_premium"] is True
        assert await db.is_user_premium(555) is False

        # remove_guild removes guild premium cleanly
        rem_g = await db.remove_guild(111)
        assert rem_g["ok"] is True
        assert await db.is_guild_premium(111) is False

    asyncio.run(_run())


def test_premium_cog_registration_slash_budget_and_help_menu(tmp_path):
    _, pdb, _, pmod = _ensure_bot_imports()

    async def _run():
        intents = discord.Intents.none()
        bot = commands.Bot(command_prefix=">", intents=intents)
        db = pdb.PremiumDatabase(db_path=str(tmp_path / "premium.db"))
        cog = pmod.Premium(bot, db=db)
        # This registration test does not start a live gateway client.
        cog.expiry_runner.start = lambda: None
        await bot.add_cog(cog)

        # Must use ONLY 1 top-level slash command (/premium)
        top_slash = bot.tree.get_commands()
        assert len(top_slash) == 1
        assert top_slash[0].name == "premium"

        # Prefix group + all expected subcommands exist
        prem_grp = bot.get_command("premium")
        assert prem_grp is not None
        assert "prem" in prem_grp.aliases
        sub_names = {c.name for c in prem_grp.commands}
        expected_subs = {
            "perks",
            "redeem",
            "activate",
            "check",
            "profile",
            "add",
            "create",
            "grant",
            "guilds",
            "users",
            "remove",
            "noprefix",
            "help",
        }
        assert expected_subs.issubset(sub_names)

        # `premium activate` MUST have alias "active" and ZERO code parameters!
        act_cmd = prem_grp.get_command("activate")
        assert act_cmd is not None
        assert "active" in act_cmd.aliases
        slash_by_name = {c.name: c for c in top_slash[0].commands}
        assert "activate" in slash_by_name
        assert [p.name for p in slash_by_name["activate"].parameters] == []

        # `premium add` MUST NOT ask for a `code` parameter (users redeem first with /premium redeem!)
        assert [p.name for p in slash_by_name["add"].parameters] == ["user", "duration"]
        assert "check" in slash_by_name

        # `premium profile` is available as BOTH `/premium profile` AND `>premium profile`!
        slash_sub_names = set(slash_by_name.keys())
        assert "profile" in slash_sub_names
        assert "status" in slash_sub_names  # fallback="status"
        assert "perks" in slash_sub_names
        assert "redeem" in slash_sub_names
        assert "activate" in slash_sub_names
        assert "check" in slash_sub_names
        assert "add" in slash_sub_names
        assert "create" in slash_sub_names
        assert "grant" in slash_sub_names
        assert "guilds" in slash_sub_names
        assert "users" in slash_sub_names
        assert "remove" in slash_sub_names

        # BotProfileView & its modals instantiate cleanly with custom emojis
        fake_guild_prof = MagicMock(id=999, name="Profile Guild")
        fake_guild_prof.me = MagicMock(nick=None, display_avatar=None)
        prof_view = pmod.BotProfileView(bot, db, author_id=42, guild=fake_guild_prof)
        prof_embed = await prof_view.build_embed()
        assert "Bot Profile" in (prof_embed.title or "")
        assert "Server Premium" in (prof_embed.description or "")
        assert "Not active" in (prof_embed.description or "")
        assert prof_view.nick_btn.disabled is True
        assert prof_view.avatar_btn.disabled is True
        assert prof_view.banner_btn.disabled is True
        assert prof_view.nick_btn.emoji.is_custom_emoji()
        assert prof_view.avatar_btn.emoji.is_custom_emoji()
        assert prof_view.banner_btn.emoji.is_custom_emoji()
        assert isinstance(pmod.BotNicknameModal(prof_view), discord.ui.Modal)
        assert isinstance(pmod.BotImageModal(prof_view, "avatar"), discord.ui.Modal)
        assert isinstance(pmod.BotImageModal(prof_view, "banner"), discord.ui.Modal)

        # Activating a redeemed slot should unlock the profile controls and
        # make the active Server Premium state visible on the same panel.
        profile_slot = await db.grant_slot(42, 3600)
        profile_activation = await db.activate_slot(42, 999, slot_id=profile_slot["slot_id"])
        assert profile_activation["ok"] is True
        prof_embed = await prof_view.build_embed()
        assert "Active until" in (prof_embed.description or "")
        assert prof_view.nick_btn.disabled is False
        assert prof_view.avatar_btn.disabled is False
        assert prof_view.banner_btn.disabled is False

        # Verify broken :zArrow: ID is completely gone and replaced by working ARROWRED custom emoji
        cfg, _, _, _ = _ensure_bot_imports()
        import utils.emoji as uemoji
        assert cfg.EMOJI_ARROW == uemoji.ARROWRED
        assert cfg.EMOJI_LOGO == uemoji.PREMIUM
        assert cfg.EMOJI_ARROW == "<a:ArrowRed:1448951520077811806>"
        assert uemoji.ZARROW == uemoji.ARROWRED
        assert "1448951532837015643" not in cfg.EMOJI_ARROW
        assert "1448951532837015643" not in uemoji.ZARROW

        # Help select menu has exact Fynox command order
        assert pmod.PREMIUM_HELP_ORDER == [
            "premium",
            "perks",
            "profile",
            "activate",
            "redeem",
            "add",
            "create",
            "grant",
            "guilds",
            "users",
            "remove",
        ]
        help_view = pmod.PremiumHelpView(author_id=12345)
        embed = help_view.build_command_embed("remove")
        assert "Usage:" in embed.description
        assert "Aliases:" in embed.description
        assert "Required Permission:" in embed.description
        assert "Examples" in embed.description
        assert "Premium category" in embed.footer.text

        # Interactive Activate / NoSlot / Status views instantiate cleanly with custom emojis
        fake_user = MagicMock(id=42)
        fake_guild = MagicMock(id=999, name="Test Server")
        no_slot_v = pmod.NoSlotActionView(bot, db, 42, fake_guild)
        assert all(
            (getattr(c, "emoji", None) is not None and c.emoji.is_custom_emoji())
            for c in no_slot_v.children
        )
        act_v = pmod.ActivateConfirmView(
            bot,
            db,
            fake_user,
            fake_guild,
            unused_slots=[
                {"id": 1, "duration_seconds": 30 * 86400, "source": "code"},
                {"id": 2, "duration_seconds": None, "source": "grant"},
            ],
            gstatus={"active": False, "current_end": None},
            ustatus={"user_premium": None},
        )
        act_embed = act_v.build_embed()
        assert "Your User Premium" in act_embed.description
        assert "Unused Server Slots" in act_embed.description
        assert "Selected Slot" in act_embed.description

        # Verify ALL Premium files use custom Discord emojis (zero plain Unicode emojis)
        import re
        unicode_emoji_re = re.compile(
            r"[\U0001F300-\U0001FAFF\u2600-\u26FF\u2700-\u27BF]"
        )
        for rel in [
            BOT_DIR / "cogs" / "commands" / "premium.py",
            BOT_DIR / "cogs" / "xypher" / "premium.py",
            BOT_DIR / "utils" / "premium_tasks.py",
        ]:
            text = rel.read_text(encoding="utf-8")
            assert not unicode_emoji_re.findall(text), f"Plain Unicode emoji found in {rel}"

        # Every button and select option in Premium views uses a custom Discord emoji
        for opt in help_view.children[1].options:
            assert opt.emoji is not None and opt.emoji.is_custom_emoji()
        assert help_view.categories_btn.emoji is not None and help_view.categories_btn.emoji.is_custom_emoji()

        perks_view = pmod.PerksPaginationView(author_id=12345)
        assert perks_view.prev_btn.emoji.is_custom_emoji()
        assert perks_view.next_btn.emoji.is_custom_emoji()

        await bot.close()

    asyncio.run(_run())
