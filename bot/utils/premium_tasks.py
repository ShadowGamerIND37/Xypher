# ╔══════════════════════════════════════════════════════════════════╗
# ║                                                                  ║
# ║   ░█▀▀░█▀█░█▀▄░█▀▀░█░█   ░█▀▄░█▀▀░█░█░█▀▀                     ║
# ║   ░█░░░█░█░█░█░█▀▀░▄▀▄   ░█░█░█▀▀░▀▄▀░▀▀█                     ║
# ║   ░▀▀▀░▀▀▀░▀▀░░▀▀▀░▀░▀   ░▀▀░░▀▀▀░░▀░░▀▀▀                     ║
# ║                                                                  ║
# ║            © 2026 ShadowGamerIND — All Rights Reserved              ║
# ║                                                                  ║
# ║   discord  ──  https://discord.gg/shadowgamerind                      ║
# ║   youtube  ──  https://youtube.com/@ShadowGamerIND                   ║
# ║   github   ──  https://github.com/ShadowGamerIND                        ║
# ║                                                                  ║
# ╚══════════════════════════════════════════════════════════════════╝

"""
Xypher Premium Background Expiry Loop, Per-Server Bot Profile PATCH Helper,
and Audit Logging Utilities.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional, Tuple

import discord
from discord.ext import tasks
from discord.http import Route

from utils.config import (
    BRAND_COLOR,
    EMOJI_ARROW,
    EMOJI_LOGO,
    LOG_CHANNEL_ID,
    SUPPORT_URL,
    VERSION,
)
from utils.emoji import (
    DISABLE,
    ENABLE,
    INFO,
    PREMIUM as EMOJI_PREMIUM,
    STAR,
    TICK,
    WARNING,
    ZBOT,
    ZROCKET,
)
from utils.premium_db import PremiumDatabase, get_premium_db

logger = logging.getLogger("xypher.premium.tasks")


def build_premium_embed(
    title: str,
    description: str = "",
    *,
    color: int = BRAND_COLOR,
    footer_extra: Optional[str] = None,
    include_support_line: bool = True,
) -> discord.Embed:
    """Standard Fynox-inspired Xypher Premium embed layout."""
    desc = description
    if include_support_line:
        support_line = f"\n{EMOJI_ARROW} Need help? Join the [Support Server]({SUPPORT_URL})"
        desc = f"{desc}\n{support_line}" if desc else support_line.lstrip("\n")

    embed = discord.Embed(
        title=f"{EMOJI_LOGO} **{title}**",
        description=desc,
        color=color,
    )
    footer_text = footer_extra if footer_extra else f"Xypher v{VERSION} • Premium"
    embed.set_footer(text=footer_text)
    return embed


def build_perk_limit_embed(feature_label: str, free_limit: Any, premium_limit: Any) -> discord.Embed:
    """Friendly limit-reached embed shown when a free-tier cap is hit."""
    desc = (
        f"{WARNING} This server has reached the free limit for **{feature_label}**.\n"
        "────────────────────────\n"
        f"{EMOJI_ARROW} **Free Limit:** {DISABLE} `{free_limit}`\n"
        f"{EMOJI_ARROW} **[Premium]({SUPPORT_URL}) Limit:** {ENABLE} `{premium_limit}`\n"
        f"{EMOJI_ARROW} {ZROCKET} Upgrade with [Premium]({SUPPORT_URL}) in the [Support Server]({SUPPORT_URL}) for more room!"
    )
    return build_premium_embed("Premium Required", desc, color=0xFEE75C)


async def patch_guild_bot_member(
    bot: discord.Client,
    guild_id: int,
    *,
    nick: Any = ...,
    avatar_data_uri: Any = ...,
    banner_data_uri: Any = ...,
) -> Tuple[bool, Optional[str]]:
    """
    Apply per-server bot profile changes via Discord REST:
      PATCH /guilds/{guild_id}/members/@me
    Supports nick, avatar (data URI or None), and banner (data URI or None).
    """
    payload: Dict[str, Any] = {}
    if nick is not ...:
        payload["nick"] = nick
    if avatar_data_uri is not ...:
        payload["avatar"] = avatar_data_uri
    if banner_data_uri is not ...:
        payload["banner"] = banner_data_uri
    if not payload:
        return True, None

    route = Route("PATCH", "/guilds/{guild_id}/members/@me", guild_id=guild_id)
    try:
        await bot.http.request(route, json=payload)
        return True, None
    except discord.Forbidden:
        return False, "I lack permission to update my server profile (check **Change Nickname** / Discord per-server profile support)."
    except discord.HTTPException as exc:
        return False, f"Discord rejected the profile update: `{exc.text or exc}`"
    except Exception as exc:
        logger.warning("Unexpected error patching guild member profile (%s): %s", guild_id, exc)
        return False, f"Unexpected error updating profile: `{exc}`"


async def reset_guild_bot_profile(
    bot: discord.Client,
    guild_id: int,
    db: Optional[PremiumDatabase] = None,
) -> bool:
    """Reset the bot's per-server nickname, avatar, and banner back to defaults."""
    store = db or get_premium_db()
    prof = await store.get_bot_profile(guild_id)
    if prof["nickname"] is not None or prof["avatar_set"] or prof["banner_set"]:
        ok, err = await patch_guild_bot_member(
            bot,
            guild_id,
            nick=None,
            avatar_data_uri=None,
            banner_data_uri=None,
        )
        if not ok:
            logger.debug("Could not reset guild bot profile for %s: %s", guild_id, err)
        await store.reset_bot_profile_record(guild_id)
        return ok
    await store.reset_bot_profile_record(guild_id)
    return True


async def send_premium_log(
    bot: discord.Client,
    title: str,
    lines: List[str],
    *,
    color: int = BRAND_COLOR,
) -> None:
    """Log manual and automated Premium events to LOG_CHANNEL_ID if configured."""
    if not LOG_CHANNEL_ID:
        return
    try:
        channel = bot.get_channel(LOG_CHANNEL_ID)
        if channel is None:
            channel = await bot.fetch_channel(LOG_CHANNEL_ID)
        if not isinstance(channel, discord.abc.Messageable):
            return
        desc = "────────────────────────\n" + "\n".join(lines)
        embed = build_premium_embed(title, desc, color=color, include_support_line=False)
        await channel.send(embed=embed)
    except (discord.Forbidden, discord.HTTPException):
        return
    except Exception as exc:
        logger.debug("Premium log send skipped: %s", exc)


class PremiumExpiryRunner:
    """Background 60-second loop handling expirations, legacy queued-plan promotion, and DMs."""

    def __init__(self, bot: discord.Client, db: Optional[PremiumDatabase] = None) -> None:
        self.bot = bot
        self.db = db or get_premium_db()

    def start(self) -> None:
        if not self.expiry_loop.is_running():
            self.expiry_loop.start()

    def stop(self) -> None:
        if self.expiry_loop.is_running():
            self.expiry_loop.cancel()

    async def run_once(self) -> Dict[str, Any]:
        """Execute a single expiry sweep (also callable directly in tests)."""
        outcome = await self.db.process_expirations()

        # 1) Servers whose Premium fully ended -> reset bot profile, DM owner, log
        for gid in outcome["expired_guilds"]:
            await reset_guild_bot_profile(self.bot, gid, db=self.db)
            guild = self.bot.get_guild(gid)
            gname = guild.name if guild else f"Guild {gid}"
            if guild and guild.owner:
                try:
                    dm_embed = build_premium_embed(
                        "Your Premium Expired",
                        f"{WARNING} Server [Premium]({SUPPORT_URL}) for **{gname}** has expired.\n"
                        "────────────────────────\n"
                        f"{EMOJI_ARROW} {ZBOT} Your data is safe; limits have returned to the free tier and the bot's custom server profile was reset.\n"
                        f"{EMOJI_ARROW} {ZROCKET} You can now activate an unused slot with `/premium activate`.",
                        color=0xED4245,
                    )
                    await guild.owner.send(embed=dm_embed)
                except (discord.Forbidden, discord.HTTPException):
                    pass
            await send_premium_log(
                self.bot,
                "Server Premium Expired",
                [
                    f"{EMOJI_ARROW} **Server:** `{gname}` (`{gid}`)",
                    f"{EMOJI_ARROW} **Action:** {ZBOT} Reverted to free limits & reset bot server profile.",
                ],
                color=0xED4245,
            )

        # 2) Servers whose stacked plan promoted
        for promo in outcome["promoted_guilds"]:
            gid = promo["guild_id"]
            guild = self.bot.get_guild(gid)
            gname = guild.name if guild else f"Guild {gid}"
            end_str = "Permanent" if promo["new_end"] is None else f"<t:{promo['new_end']}:F>"
            await send_premium_log(
                self.bot,
                "Stacked Premium Plan Promoted",
                [
                    f"{EMOJI_ARROW} **Server:** `{gname}` (`{gid}`)",
                    f"{EMOJI_ARROW} **Active Until:** {TICK} {end_str}",
                    f"{EMOJI_ARROW} **Remaining Plans:** `{promo['remaining_plans']}`",
                ],
                color=0x57F287,
            )

        # 3) Users whose personal User Premium expired
        for uid in outcome["expired_users"]:
            user = self.bot.get_user(uid)
            if user is None:
                try:
                    user = await self.bot.fetch_user(uid)
                except Exception:
                    user = None
            if user is not None:
                try:
                    dm_embed = build_premium_embed(
                        "Your Premium Expired",
                        f"{WARNING} Your personal [Premium]({SUPPORT_URL}) has expired.\n"
                        "────────────────────────\n"
                        f"{EMOJI_ARROW} {INFO} Personal perks (no-prefix mode, music playlists/filters, larger queue & review length) have returned to standard limits.",
                        color=0xED4245,
                    )
                    await user.send(embed=dm_embed)
                except (discord.Forbidden, discord.HTTPException):
                    pass
            await send_premium_log(
                self.bot,
                "User Premium Expired",
                [
                    f"{EMOJI_ARROW} **User:** `{user}` (`{uid}`)",
                    f"{EMOJI_ARROW} **Scope:** {STAR} Personal User Premium",
                ],
                color=0xED4245,
            )

        return outcome

    @tasks.loop(seconds=60)
    async def expiry_loop(self) -> None:
        try:
            await self.run_once()
        except Exception as exc:
            logger.exception("Error in PremiumExpiryRunner loop: %s", exc)

    @expiry_loop.before_loop
    async def _before_expiry_loop(self) -> None:
        await self.bot.wait_until_ready()
