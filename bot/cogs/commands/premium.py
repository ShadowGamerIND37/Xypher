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
Xypher Premium Cog — Full Fynox-style Server Premium & User Premium system.

Commands (single hybrid group `/premium` = 1 top-level slash command):
  Everyone:
    - premium / prem (/premium status)
    - premium perks (perk, benefits, features)
    - premium redeem <code> (claim)
    - premium activate (apply, use)
    - premium help
  Manage Server:
    - premium profile (botprofile, customize, appearance)  [SLASH + PREFIX]
    - premium add <user> <duration> (Bot Owner only)
  Bot Owner (BOT_OWNER_IDS):
    - premium add <user> <duration>
    - premium create <user> <duration> (generate, gen)
    - premium grant <user> <duration> (give)
    - premium guilds (servers, pguilds)
    - premium users (members, pusers)
    - premium remove <user_or_server_id> (revoke, take)
  User Premium:
    - premium noprefix <on|off>  (plus `>noprefix on/off` hook in np.py)
"""

from __future__ import annotations

import asyncio
import base64
import math
import re
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse

import aiohttp
import discord
from discord import app_commands
from discord.ext import commands

from utils.config import (
    BOT_OWNER_IDS,
    BRAND_COLOR,
    EMOJI_ARROW,
    EMOJI_LOGO,
    PERKS,
    SUPPORT_URL,
    VERSION,
)
from utils.emoji import (
    BLACKCROWN,
    CAST,
    CHECKMARK,
    CROSS,
    DELETE_ALT1,
    DISABLE,
    EMOTE,
    ENABLE,
    HOME,
    INFO,
    LOCK,
    MESSAGE,
    MUSIC,
    NEXT_ALT1,
    NITRO_BOOST,
    PREMIUM as EMOJI_PREMIUM,
    STAR,
    TADAA,
    THUNDER,
    TICKET,
    TIMER,
    WARNING,
    XYPHER_CODE,
    XYPHER_GLOBAL,
    ZAI,
    ZBACK,
    ZBOT,
    ZPEOPLE,
    ZPLUS,
    ZROCKET,
    ZSETTINGS,
    ZWRENCH,
)
from utils.premium_db import (
    PremiumDatabase,
    format_duration_label,
    get_premium_db,
    normalize_code,
    parse_duration,
)
from utils.premium_tasks import (
    PremiumExpiryRunner,
    build_premium_embed,
    patch_guild_bot_member,
    reset_guild_bot_profile,
    send_premium_log,
)

# Max image download size for bot avatar/banner updates (8 MB Discord cap)
MAX_IMAGE_BYTES = 8 * 1024 * 1024
ALLOWED_IMAGE_MIMES = {"image/png", "image/jpeg", "image/jpg", "image/gif", "image/webp"}
SUCCESS_COLOR = 0x57F287
ERROR_COLOR = 0xED4245
WARN_COLOR = 0xFEE75C


# ---------------------------------------------------------------------------
# Help Command Documentation (exact Fynox detail structure & select menu order)
# ---------------------------------------------------------------------------

PREMIUM_HELP_ORDER = [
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

PREMIUM_HELP_DOCS: Dict[str, Dict[str, Any]] = {
    "premium": {
        "title": "premium",
        "short": "View your slots and this server's Premium status.",
        "description": "View your Premium slots, active servers, existing queued plans, personal Premium status, and this server's Premium status.",
        "usage": "`>premium` or `/premium status`",
        "aliases": "`prem`",
        "permission": "None",
        "examples": ["`>premium`", "`/premium status`"],
    },
    "perks": {
        "title": "premium perks",
        "short": "See what Server & User Premium unlocks, including advanced Antinuke controls.",
        "description": "View free vs Premium limits and compare Server Premium with personal User Premium. Active Server Premium also unlocks per-protection Antinuke customization for that guild; core Antinuke remains free.",
        "usage": "`>premium perks` or `/premium perks`",
        "aliases": "`perk`, `benefits`, `features`",
        "permission": "None",
        "examples": ["`>premium perks`", "`/premium perks`"],
    },
    "profile": {
        "title": "premium profile",
        "short": "Check Server Premium status and manage the bot's server profile.",
        "description": (
            "Shows whether this server's Premium is active, then lets you manage Xypher's per-server nickname, avatar, and banner via modals & reset controls.\n"
            "Works as both `/premium profile` and `>premium profile`. Editing requires active Server Premium; resetting to default is always free."
        ),
        "usage": "`/premium profile` or `>premium profile`",
        "aliases": "`botprofile`, `customize`, `appearance`",
        "permission": "`Manage Server`",
        "examples": ["`/premium profile`", "`>premium profile`", "`>prem customize`"],
    },
    "activate": {
        "title": "premium activate",
        "short": "Activate a redeemed slot on this server (no code needed).",
        "description": (
            "Activate one of your **already redeemed** Server Premium slots on this server (no code required!).\n"
            "You must redeem your 16-digit code first with `/premium redeem <code>`. A guild can have only one active Server Premium plan at a time; wait for it to expire before activating another slot there."
        ),
        "usage": "`>premium activate` or `/premium activate`",
        "aliases": "`active`, `apply`, `use`",
        "permission": "None (requires a redeemed unused slot)",
        "examples": ["`>premium activate`", "`>premium active`", "`/premium activate`"],
    },
    "redeem": {
        "title": "premium redeem",
        "short": "Step 1: Redeem a 16-digit code into an unused slot.",
        "description": (
            "Redeem a 16-digit Server Premium code into an unused slot on your account.\n"
            "Required before running `/premium activate` in a server. Your prefix message is deleted immediately for privacy."
        ),
        "usage": "`>premium redeem <code>` or `/premium redeem <code>`",
        "aliases": "`claim`",
        "permission": "None",
        "examples": ["`>premium redeem 1234-5678-9012-3456`", "`/premium redeem code:1234-5678-9012-3456`"],
    },
    "add": {
        "title": "premium add",
        "short": "Grant personal User Premium to a user (Bot Owner).",
        "description": (
            "**Bot Owner:** Grant personal User Premium to a user across all servers (never creates a server slot).\n"
            "To upgrade a server with a code, users must redeem it via `/premium redeem <code>` and then run `/premium activate`."
        ),
        "usage": "`>premium add <user> <duration>` or `/premium add`",
        "aliases": "None",
        "permission": "`Bot Owner`",
        "examples": [
            "`>premium add @User 30d`",
            "`/premium add user:@User duration:permanent`",
        ],
    },
    "create": {
        "title": "premium create",
        "short": "Generate a 16-digit Server Premium code and DM it.",
        "description": "Generate a cryptographic 16-digit Server Premium code and DM it directly to the recipient. Never posted publicly.",
        "usage": "`>premium create <user> <duration>` or `/premium create`",
        "aliases": "`generate`, `gen`",
        "permission": "`Bot Owner`",
        "examples": ["`>premium create @User 3mo`", "`/premium create user:@User duration:1y`"],
    },
    "grant": {
        "title": "premium grant",
        "short": "Give a Server Premium slot directly to a user.",
        "description": "Grant a Server Premium slot directly to a user without generating a code. For personal premium, use `premium add @user`.",
        "usage": "`>premium grant <user> <duration>` or `/premium grant`",
        "aliases": "`give`",
        "permission": "`Bot Owner`",
        "examples": ["`>premium grant @User 30d`", "`/premium grant user:@User duration:permanent`"],
    },
    "guilds": {
        "title": "premium guilds",
        "short": "List all servers with active Premium.",
        "description": "Browse a paginated list of every server currently powered by Xypher Server Premium.",
        "usage": "`>premium guilds` or `/premium guilds`",
        "aliases": "`servers`, `pguilds`",
        "permission": "`Bot Owner`",
        "examples": ["`>premium guilds`", "`/premium guilds`"],
    },
    "users": {
        "title": "premium users",
        "short": "List all users holding Premium slots or personal Premium.",
        "description": "Browse a paginated list of every user holding unused/active/stacked slots or personal User Premium.",
        "usage": "`>premium users` or `/premium users`",
        "aliases": "`members`, `pusers`",
        "permission": "`Bot Owner`",
        "examples": ["`>premium users`", "`/premium users`"],
    },
    "remove": {
        "title": "premium remove",
        "short": "Remove all of a user's Premium or a server's Premium.",
        "description": (
            "Remove all Premium slots and personal Premium from a user, or remove Premium from a server by ID.\n"
            "Ask for confirmation before applying; automatically resets bot server profiles if a server loses Premium."
        ),
        "usage": "`>premium remove <user or server ID>` or `/premium remove <target>`",
        "aliases": "`revoke`, `take`",
        "permission": "`Bot Owner`",
        "examples": ["`>premium remove @User`", "`>premium remove 123456789012345678`"],
    },
}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _is_bot_owner(user_id: int) -> bool:
    return int(user_id) in set(BOT_OWNER_IDS)


def _error_embed(title: str, reason: str) -> discord.Embed:
    desc = f"{CROSS} {reason}\n────────────────────────"
    return build_premium_embed(title, desc, color=ERROR_COLOR)


def _success_embed(title: str, body: str) -> discord.Embed:
    return build_premium_embed(title, body, color=SUCCESS_COLOR)


async def _send_reply(
    ctx: commands.Context,
    *,
    embed: discord.Embed,
    view: Optional[discord.ui.View] = None,
    ephemeral: bool = False,
) -> discord.Message:
    kwargs: Dict[str, Any] = {"embed": embed}
    if view is not None:
        kwargs["view"] = view
    if ctx.interaction is not None:
        kwargs["ephemeral"] = ephemeral
    return await ctx.send(**kwargs)


async def _try_delete_message(msg: Optional[discord.Message]) -> None:
    if msg is None:
        return
    try:
        await msg.delete()
    except (discord.Forbidden, discord.HTTPException):
        pass


async def _download_image_as_data_uri(url: str) -> Tuple[Optional[str], Optional[str]]:
    """
    Validate and download a direct PNG/JPG/GIF/WebP image URL, returning
    ('data:<mime>;base64,<b64>', None) or (None, friendly_error_message).
    """
    parsed = urlparse((url or "").strip())
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return None, "Please provide a valid `http://` or `https://` direct image link (PNG, JPG, GIF, or WebP)."

    timeout = aiohttp.ClientTimeout(total=15)
    try:
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.get(url.strip(), allow_redirects=True) as resp:
                if resp.status != 200:
                    return None, f"Could not download that image (HTTP `{resp.status}`). Make sure it is a direct public image URL."
                ctype = (resp.headers.get("Content-Type") or "").split(";")[0].strip().lower()
                if ctype == "image/jpg":
                    ctype = "image/jpeg"
                if ctype not in ALLOWED_IMAGE_MIMES:
                    return (
                        None,
                        f"That link returned `{ctype or 'unknown'}`, not an image. Use a direct **PNG, JPG, GIF, or WebP** link.",
                    )
                clen = resp.headers.get("Content-Length")
                if clen and clen.isdigit() and int(clen) > MAX_IMAGE_BYTES:
                    return None, "That image is larger than **8 MB**. Please choose a smaller image."
                data = await resp.read()
                if len(data) == 0:
                    return None, "The image file was empty. Please provide a valid image link."
                if len(data) > MAX_IMAGE_BYTES:
                    return None, "That image is larger than **8 MB**. Please choose a smaller image."
                encoded = base64.b64encode(data).decode("ascii")
                return f"data:{ctype};base64,{encoded}", None
    except asyncio.TimeoutError:
        return None, "Timed out downloading that image. Please check the URL and try again."
    except aiohttp.ClientError:
        return None, "Could not reach that image URL. Double-check the link and try again."


def _format_expiry(ts: Optional[int], style: str = "F") -> str:
    if ts is None:
        return "**Permanent**"
    return f"<t:{int(ts)}:{style}>"


def _server_already_premium_embed(current_end: Optional[int]) -> discord.Embed:
    if current_end is None:
        reason = (
            "This server has permanent Server Premium. Your unused slot is unchanged; "
            "activate it on another server without active Server Premium."
        )
    else:
        reason = (
            f"This server already has active Server Premium until {_format_expiry(current_end, 'F')}. "
            "Only one active plan is allowed per server. Your unused slot is unchanged; "
            "activate it here after this plan expires or use it on another eligible server."
        )
    return _error_embed("Server Premium Already Active", reason)


# ---------------------------------------------------------------------------
# Interactive Views (Strict Author-Locked interaction_check + Timeouts)
# ---------------------------------------------------------------------------


class AuthorLockedView(discord.ui.View):
    """Base View ensuring only the command invoker can click buttons or menus."""

    def __init__(self, author_id: int, timeout: Optional[float] = 60.0) -> None:
        super().__init__(timeout=timeout)
        self.author_id = int(author_id)
        self.message: Optional[discord.Message] = None

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.author_id:
            await interaction.response.send_message(
                embed=_error_embed("Not Your Menu", "Only the person who ran this command can use these controls."),
                ephemeral=True,
            )
            return False
        return True

    async def on_timeout(self) -> None:
        for item in self.children:
            if isinstance(item, (discord.ui.Button, discord.ui.Select)):
                item.disabled = True
        if self.message is not None:
            try:
                await self.message.edit(view=self)
            except (discord.Forbidden, discord.HTTPException):
                pass


class PerksPaginationView(AuthorLockedView):
    """Two-page Fynox-style Perks showcase: Page 1 Server Perks table, Page 2 Server vs User Premium."""

    def __init__(self, author_id: int) -> None:
        super().__init__(author_id=author_id, timeout=120.0)
        self.page = 0
        self._sync_buttons()

    def _sync_buttons(self) -> None:
        self.prev_btn.disabled = self.page == 0
        self.next_btn.disabled = self.page == 1

    def build_embed(self) -> discord.Embed:
        if self.page == 0:
            p = PERKS
            desc = (
                f"Upgrade your server with [Premium]({SUPPORT_URL}) to unlock higher limits & exclusive customization.\n"
                "────────────────────────\n"
                f"{TICKET} **Tickets & Support**\n"
                f"{EMOJI_ARROW} **Ticket Panel Description:** `{p['ticket_panel_chars'][0]:,}` → **`{p['ticket_panel_chars'][1]:,}`** chars\n"
                f"{EMOJI_ARROW} **Ticket Categories:** `{p['ticket_categories'][0]}` → **`{p['ticket_categories'][1]}`**\n"
                f"{EMOJI_ARROW} **Staff Ping Roles:** `{p['staff_pings'][0]}` → **`{p['staff_pings'][1]}`**\n"
                f"{EMOJI_ARROW} **Custom Ticket Channel Names:** {DISABLE} Free → {ENABLE} **Premium**\n"
                f"{EMOJI_ARROW} **Claim / Unclaim Tickets:** {DISABLE} Free → {ENABLE} **Premium**\n"
                f"{EMOJI_ARROW} **Close Ticket DM Summary:** {DISABLE} Free → {ENABLE} **Premium**\n\n"
                f"{ZSETTINGS} **Server Security**\n"
                f"{EMOJI_ARROW} **Advanced Antinuke Protection Controls:** {DISABLE} Free → {ENABLE} **Server Premium**\n\n"
                f"{ZSETTINGS} **Reminders, AI, Reviews & Customization**\n"
                f"{EMOJI_ARROW} {TIMER} **Reminders per User:** `{p['reminders_per_user'][0]}` → **`{p['reminders_per_user'][1]}`**\n"
                f"{EMOJI_ARROW} {TIMER} **Reminder Horizon:** `{p['reminder_days'][0]}` days → **`{p['reminder_days'][1]}`** days\n"
                f"{EMOJI_ARROW} {ZAI} **AI Assistant Requests/Day:** `{p['ai_requests_per_day'][0]}` → **`{p['ai_requests_per_day'][1]:,}`**\n"
                f"{EMOJI_ARROW} {ZAI} **AI Bulk Member Actions:** `{p['ai_bulk_members'][0]}` → **`{p['ai_bulk_members'][1]:,}`**\n"
                f"{EMOJI_ARROW} {MESSAGE} **Review / Feedback Length:** `{p['review_chars'][0]}` → **`{p['review_chars'][1]:,}`** chars\n"
                f"{EMOJI_ARROW} {EMOTE} **Welcome / Leave Custom Images:** {DISABLE} Free → {ENABLE} **Premium**\n"
                f"{EMOJI_ARROW} {ZBOT} **Custom Bot Profile (Nick/Avatar/Banner):** {DISABLE} Free → {ENABLE} **Premium**"
            )
            return build_premium_embed(
                "Premium Perks",
                desc,
                footer_extra=f"Xypher v{VERSION} • Premium Perks (Page 1/2)",
            )

        desc = (
            f"Xypher offers **two separate [Premium]({SUPPORT_URL}) tiers** designed for communities and power users.\n"
            "────────────────────────\n"
            f"{EMOJI_PREMIUM} **Server Premium (16-digit Codes & Slots)**\n"
            f"{EMOJI_ARROW} {ZROCKET} **How it works:** 1 slot powers 1 server. Duration starts when activated (`>premium activate`).\n"
            f"{EMOJI_ARROW} {NITRO_BOOST} **One active plan per server:** Wait for the current Server Premium to expire before activating another slot on that guild.\n"
            f"{EMOJI_ARROW} {ZBOT} **Unlocks:** All server limits above + custom bot nickname, avatar & banner (`>premium profile`) + advanced Antinuke protection controls.\n"
            f"{EMOJI_ARROW} **Antinuke:** Core enable/disable is free; customizing individual protections requires active Server Premium for that guild.\n\n"
            f"{BLACKCROWN} **User Premium (Personal — All Servers)**\n"
            f"{EMOJI_ARROW} {STAR} **How it works:** Follows *you* across every server you share with Xypher (never upgrades a server or creates a slot).\n"
            f"{EMOJI_ARROW} {THUNDER} **No-Prefix Mode:** Toggle `>premium noprefix on/off` or `>noprefix on/off`.\n"
            f"{EMOJI_ARROW} {MUSIC} **Music Perks:** Personal playlists, advanced audio filters & **250**-track queue anywhere.\n"
            f"{EMOJI_ARROW} {MESSAGE} **Longer Reviews:** Up to **1,050**-character feedback reviews in any server."
        )
        return build_premium_embed(
            "Server vs User Premium",
            desc,
            footer_extra=f"Xypher v{VERSION} • Premium Perks (Page 2/2)",
        )

    @discord.ui.button(label="Previous", style=discord.ButtonStyle.secondary, emoji=ZBACK)
    async def prev_btn(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        self.page = max(0, self.page - 1)
        self._sync_buttons()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    @discord.ui.button(label="Next", style=discord.ButtonStyle.secondary, emoji=NEXT_ALT1)
    async def next_btn(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        self.page = min(1, self.page + 1)
        self._sync_buttons()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)


class RedeemCodeModal(discord.ui.Modal, title="Redeem Premium Code"):
    """Private modal for redeeming a 16-digit Server Premium code without exposing it in chat."""

    code_input = discord.ui.TextInput(
        label="16-Digit Server Premium Code",
        placeholder="XXXX-XXXX-XXXX-XXXX",
        style=discord.TextStyle.short,
        min_length=16,
        max_length=25,
        required=True,
    )

    def __init__(
        self,
        bot: commands.Bot,
        db: PremiumDatabase,
        guild: Optional[discord.Guild],
    ) -> None:
        super().__init__()
        self.bot = bot
        self.db = db
        self.guild = guild

    async def on_submit(self, interaction: discord.Interaction) -> None:
        res = await self.db.redeem_code(interaction.user.id, self.code_input.value.strip())
        if not res["ok"]:
            await interaction.response.send_message(
                embed=_error_embed("Could Not Redeem Code", res["message"]),
                ephemeral=True,
            )
            return

        active_guild_end: Optional[int] = None
        guild_is_active = False
        if self.guild is not None:
            guild_status = await self.db.get_guild_status(self.guild.id)
            guild_is_active = bool(guild_status["active"])
            if guild_is_active:
                active_guild_end = guild_status["current_end"]

        if guild_is_active:
            if active_guild_end is None:
                next_step = (
                    "This server has permanent Server Premium. Your slot is saved and can be activated "
                    "on another server without active Server Premium."
                )
            else:
                next_step = (
                    f"This server already has Server Premium active until {_format_expiry(active_guild_end, 'F')}. "
                    "Your slot is saved and can be activated here after it expires."
                )
            view: Optional[discord.ui.View] = None
        else:
            next_step = "Click **Activate Here** below or run `/premium activate` in a server without active Server Premium."
            view = None
            if self.guild is not None:
                view = PostRedeemActivateView(
                    self.bot,
                    self.db,
                    interaction.user,
                    self.guild,
                    slot_id=int(res["slot_id"]),
                    duration_label=res["duration_label"],
                )

        embed = _success_embed(
            "Code Redeemed!",
            f"{CHECKMARK} Your Server [Premium]({SUPPORT_URL}) code is now saved as an **unused slot** on your account!\n"
            "────────────────────────\n"
            f"{EMOJI_ARROW} **Slot ID:** `#{res['slot_id']}`\n"
            f"{EMOJI_ARROW} **Duration:** `{res['duration_label']}` (starts only when activated)\n"
            f"{EMOJI_ARROW} **Next Step:** {next_step}",
        )
        if view is not None:
            await interaction.response.send_message(embed=embed, view=view, ephemeral=True)
        else:
            await interaction.response.send_message(embed=embed, ephemeral=True)

        await send_premium_log(
            self.bot,
            "Code Redeemed (Modal)",
            [
                f"{EMOJI_ARROW} **User:** `{interaction.user}` (`{interaction.user.id}`)",
                f"{EMOJI_ARROW} **Slot ID:** `#{res['slot_id']}` | **Duration:** `{res['duration_label']}`",
            ],
            color=SUCCESS_COLOR,
        )


class PostRedeemActivateView(AuthorLockedView):
    """One-click 'Activate Here' button shown right after redeeming a code inside a server."""

    def __init__(
        self,
        bot: commands.Bot,
        db: PremiumDatabase,
        author: discord.abc.User,
        guild: discord.Guild,
        slot_id: int,
        duration_label: str,
    ) -> None:
        super().__init__(author_id=author.id, timeout=60.0)
        self.bot = bot
        self.db = db
        self.author = author
        self.guild = guild
        self.slot_id = slot_id
        self.duration_label = duration_label

    @discord.ui.button(label="Activate on This Server", style=discord.ButtonStyle.success, emoji=ZROCKET)
    async def activate_now_btn(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        for child in self.children:
            child.disabled = True
        res = await self.db.activate_slot(self.author.id, self.guild.id, slot_id=self.slot_id)
        if not res["ok"]:
            await interaction.response.edit_message(
                embed=_error_embed("Activation Failed", res["message"]),
                view=self,
            )
            self.stop()
            return

        exp_str = _format_expiry(res["expires_at"], "F")
        note = "Activated immediately on this server."
        embed = _success_embed(
            "Server Premium Activated!",
            f"{CHECKMARK} {note}\n"
            "────────────────────────\n"
            f"{EMOJI_ARROW} **Server:** `{self.guild.name}` (`{self.guild.id}`)\n"
            f"{EMOJI_ARROW} **Duration:** `{res['duration_label']}`\n"
            f"{EMOJI_ARROW} **Active Until:** {exp_str}",
        )
        await interaction.response.edit_message(embed=embed, view=self)
        self.stop()

        if self.guild.owner and self.guild.owner.id != self.author.id:
            try:
                owner_dm = build_premium_embed(
                    "Server Upgraded to Premium",
                    f"**{self.author}** activated [Premium]({SUPPORT_URL}) on **{self.guild.name}**!\n"
                    "────────────────────────\n"
                    f"{EMOJI_ARROW} **Duration:** `{res['duration_label']}`\n"
                    f"{EMOJI_ARROW} **Active Until:** {exp_str}",
                    color=SUCCESS_COLOR,
                )
                await self.guild.owner.send(embed=owner_dm)
            except (discord.Forbidden, discord.HTTPException):
                pass

        await send_premium_log(
            self.bot,
            "Slot Activated",
            [
                f"{EMOJI_ARROW} **User:** `{self.author}` (`{self.author.id}`)",
                f"{EMOJI_ARROW} **Server:** `{self.guild.name}` (`{self.guild.id}`)",
                f"{EMOJI_ARROW} **Duration:** `{res['duration_label']}` (Active)",
                f"{EMOJI_ARROW} **Until:** {exp_str}",
            ],
            color=SUCCESS_COLOR,
        )


class NoSlotActionView(AuthorLockedView):
    """Shown when a user runs `/premium activate` before redeeming a Server Premium code."""

    def __init__(
        self,
        bot: commands.Bot,
        db: PremiumDatabase,
        author_id: int,
        guild: Optional[discord.Guild],
    ) -> None:
        super().__init__(author_id=author_id, timeout=90.0)
        self.bot = bot
        self.db = db
        self.guild = guild
        self.add_item(
            discord.ui.Button(
                label="Support Server",
                style=discord.ButtonStyle.link,
                url=SUPPORT_URL,
                emoji=EMOJI_PREMIUM,
            )
        )

    @discord.ui.button(label="Redeem a Code", style=discord.ButtonStyle.primary, emoji=XYPHER_CODE)
    async def redeem_modal_btn(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        await interaction.response.send_modal(RedeemCodeModal(self.bot, self.db, self.guild))

    @discord.ui.button(label="View Perks", style=discord.ButtonStyle.secondary, emoji=STAR)
    async def view_perks_btn(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        view = PerksPaginationView(self.author_id)
        await interaction.response.edit_message(embed=view.build_embed(), view=view)


class StatusActionView(AuthorLockedView):
    """Interactive quick-action bar attached to `/premium` status card."""

    def __init__(
        self,
        bot: commands.Bot,
        db: PremiumDatabase,
        author: discord.abc.User,
        guild: Optional[discord.Guild],
        ustatus: Dict[str, Any],
        gstatus: Optional[Dict[str, Any]] = None,
    ) -> None:
        super().__init__(author_id=author.id, timeout=120.0)
        self.bot = bot
        self.db = db
        self.author = author
        self.guild = guild
        self.ustatus = ustatus
        self.gstatus = gstatus

        if not (
            guild is not None
            and len(ustatus["unused_slots"]) > 0
            and not (gstatus and gstatus.get("active"))
        ):
            self.activate_here_btn.disabled = True

        if not ustatus["user_premium"]:
            self.remove_item(self.toggle_np_btn)

        can_manage = (
            guild is not None
            and (
                (isinstance(author, discord.Member) and author.guild_permissions.manage_guild)
                or _is_bot_owner(author.id)
            )
        )
        if not can_manage:
            self.remove_item(self.bot_profile_btn)

        self.add_item(
            discord.ui.Button(
                label="Support Server",
                style=discord.ButtonStyle.link,
                url=SUPPORT_URL,
                emoji=EMOJI_PREMIUM,
                row=1,
            )
        )

    @discord.ui.button(label="Activate Here", style=discord.ButtonStyle.success, emoji=ZROCKET, row=0)
    async def activate_here_btn(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        if self.guild is None:
            await interaction.response.send_message(
                embed=_error_embed("Server Only", "Run `/premium activate` inside a server."),
                ephemeral=True,
            )
            return
        fresh_u = await self.db.get_user_status(self.author.id)
        if not fresh_u["unused_slots"]:
            await interaction.response.send_message(
                embed=_error_embed(
                    "Redeem a Code First",
                    f"You have `0` unused slots. Redeem a code first with `/premium redeem <code>`!",
                ),
                ephemeral=True,
            )
            return
        gstatus = await self.db.get_guild_status(self.guild.id)
        if gstatus["active"]:
            await interaction.response.send_message(
                embed=_server_already_premium_embed(gstatus["current_end"]),
                ephemeral=True,
            )
            return
        view = ActivateConfirmView(self.bot, self.db, self.author, self.guild, fresh_u["unused_slots"], gstatus, fresh_u)
        await interaction.response.edit_message(embed=view.build_embed(), view=view)
        view.message = self.message

    @discord.ui.button(label="Redeem Code", style=discord.ButtonStyle.primary, emoji=XYPHER_CODE, row=0)
    async def redeem_btn(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        await interaction.response.send_modal(RedeemCodeModal(self.bot, self.db, self.guild))

    @discord.ui.button(label="Toggle No-Prefix", style=discord.ButtonStyle.secondary, emoji=THUNDER, row=0)
    async def toggle_np_btn(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        fresh_u = await self.db.get_user_status(self.author.id)
        up = fresh_u["user_premium"]
        if not up:
            await interaction.response.send_message(
                embed=_error_embed("User Premium Required", "Your personal User Premium is no longer active."),
                ephemeral=True,
            )
            return
        new_state = not bool(up["noprefix_enabled"])
        await self.db.set_user_noprefix(self.author.id, new_state)
        state_txt = f"{ENABLE} **ENABLED**" if new_state else f"{DISABLE} **DISABLED**"
        await interaction.response.send_message(
            embed=_success_embed(
                "No-Prefix Updated",
                f"{CHECKMARK} Your personal No-Prefix mode is now {state_txt}.",
            ),
            ephemeral=True,
        )

    @discord.ui.button(label="Bot Profile", style=discord.ButtonStyle.secondary, emoji=ZBOT, row=1)
    async def bot_profile_btn(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        if self.guild is None:
            await interaction.response.send_message(
                embed=_error_embed("Server Only", "Use `/premium profile` inside a server."),
                ephemeral=True,
            )
            return
        view = BotProfileView(self.bot, self.db, self.author.id, self.guild)
        embed = await view.build_embed()
        await interaction.response.edit_message(embed=embed, view=view)
        view.message = self.message

    @discord.ui.button(label="View Perks", style=discord.ButtonStyle.secondary, emoji=STAR, row=1)
    async def perks_btn(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        view = PerksPaginationView(self.author.id)
        await interaction.response.edit_message(embed=view.build_embed(), view=view)
        view.message = self.message


class SlotPickerSelect(discord.ui.Select):
    """Select which unused Server Premium slot to activate when a user owns multiple slots."""

    def __init__(self, slots: List[Dict[str, Any]]) -> None:
        options = [
            discord.SelectOption(
                label=f"Slot #{s['id']} — {format_duration_label(s['duration_seconds'])}",
                value=str(s["id"]),
                description=f"Source: {s.get('source', 'code')} • Ready to activate",
                emoji=NITRO_BOOST,
                default=(idx == 0),
            )
            for idx, s in enumerate(slots[:25])
        ]
        super().__init__(
            placeholder="Choose which unused slot to activate...",
            min_values=1,
            max_values=1,
            options=options,
            row=0,
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        view: ActivateConfirmView = self.view  # type: ignore[assignment]
        chosen_id = int(self.values[0])
        for s in view.unused_slots:
            if int(s["id"]) == chosen_id:
                view.selected_slot = s
                break
        for opt in self.options:
            opt.default = opt.value == str(chosen_id)
        await interaction.response.edit_message(embed=view.build_embed(), view=view)


class ActivateConfirmView(AuthorLockedView):
    """Confirm / Cancel prompt (45s timeout) with optional multi-slot picker for activating Server Premium."""

    def __init__(
        self,
        bot: commands.Bot,
        db: PremiumDatabase,
        author: discord.abc.User,
        guild: discord.Guild,
        unused_slots: List[Dict[str, Any]],
        gstatus: Dict[str, Any],
        ustatus: Dict[str, Any],
    ) -> None:
        super().__init__(author_id=author.id, timeout=45.0)
        self.bot = bot
        self.db = db
        self.author = author
        self.guild = guild
        self.unused_slots = unused_slots
        self.selected_slot = unused_slots[0]
        self.gstatus = gstatus
        self.ustatus = ustatus
        if len(unused_slots) > 1:
            self.add_item(SlotPickerSelect(unused_slots))
        if gstatus.get("active"):
            self.confirm_btn.disabled = True

    def build_embed(self) -> discord.Embed:
        dur_label = format_duration_label(self.selected_slot["duration_seconds"])
        if self.gstatus["active"]:
            if self.gstatus["current_end"] is None:
                activation_note = "This server has permanent Premium; another slot cannot be activated here."
            else:
                activation_note = (
                    f"This server already has active Premium until {_format_expiry(self.gstatus['current_end'], 'F')}. "
                    "Another slot cannot be activated here until that plan expires."
                )
        else:
            activation_note = f"Your `{dur_label}` Server [Premium]({SUPPORT_URL}) timer will start immediately."
        up = self.ustatus.get("user_premium")
        up_line = (
            f"{ENABLE} Active until {_format_expiry(up['expires_at'], 'R')}"
            if up
            else f"{DISABLE} Not active"
        )
        return build_premium_embed(
            "Confirm Server Activation",
            f"Activate your redeemed slot **`#{self.selected_slot['id']}` (`{dur_label}`)** on **{self.guild.name}**?\n"
            "────────────────────────\n"
            f"{EMOJI_ARROW} **Server:** `{self.guild.name}` (`{self.guild.id}`)\n"
            f"{EMOJI_ARROW} **Server Status:** {ENABLE + ' Premium' if self.gstatus['active'] else DISABLE + ' Free'}\n"
            f"{EMOJI_ARROW} **Your User Premium:** {up_line}\n"
            f"{EMOJI_ARROW} **Unused Server Slots:** `{len(self.unused_slots)}` redeemed\n"
            f"{EMOJI_ARROW} **Selected Slot:** `#{self.selected_slot['id']}` (`{dur_label}`)\n"
            f"{EMOJI_ARROW} **Note:** {activation_note}",
        )

    @discord.ui.button(label="Confirm Activation", style=discord.ButtonStyle.success, emoji=CHECKMARK, row=1)
    async def confirm_btn(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        for child in self.children:
            child.disabled = True
        res = await self.db.activate_slot(self.author.id, self.guild.id, slot_id=int(self.selected_slot["id"]))
        if not res["ok"]:
            await interaction.response.edit_message(
                embed=_error_embed("Activation Failed", res["message"]),
                view=self,
            )
            self.stop()
            return

        exp_str = _format_expiry(res["expires_at"], "F")
        action_note = "Activated immediately on this server."
        embed = _success_embed(
            "Premium Activated!",
            f"{CHECKMARK} {action_note}\n"
            "────────────────────────\n"
            f"{EMOJI_ARROW} **Server:** `{self.guild.name}` (`{self.guild.id}`)\n"
            f"{EMOJI_ARROW} **Slot Used:** `#{res['slot_id']}` (`{res['duration_label']}`)\n"
            f"{EMOJI_ARROW} **Active Until:** {exp_str}",
        )
        await interaction.response.edit_message(embed=embed, view=self)
        self.stop()

        # Notify server owner via DM (silently catch Forbidden)
        if self.guild.owner and self.guild.owner.id != self.author.id:
            try:
                owner_dm = build_premium_embed(
                    "Server Upgraded to Premium",
                    f"**{self.author}** activated [Premium]({SUPPORT_URL}) on **{self.guild.name}**!\n"
                    "────────────────────────\n"
                    f"{EMOJI_ARROW} **Duration:** `{res['duration_label']}`\n"
                    f"{EMOJI_ARROW} **Active Until:** {exp_str}",
                    color=SUCCESS_COLOR,
                )
                await self.guild.owner.send(embed=owner_dm)
            except (discord.Forbidden, discord.HTTPException):
                pass

        await send_premium_log(
            self.bot,
            "Slot Activated",
            [
                f"{EMOJI_ARROW} **User:** `{self.author}` (`{self.author.id}`)",
                f"{EMOJI_ARROW} **Server:** `{self.guild.name}` (`{self.guild.id}`)",
                f"{EMOJI_ARROW} **Duration:** `{res['duration_label']}` (Active)",
                f"{EMOJI_ARROW} **Until:** {exp_str}",
            ],
            color=SUCCESS_COLOR,
        )

    @discord.ui.button(label="Cancel", style=discord.ButtonStyle.danger, emoji=CROSS, row=1)
    async def cancel_btn(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        for child in self.children:
            child.disabled = True
        await interaction.response.edit_message(
            embed=build_premium_embed(
                "Activation Cancelled",
                f"No slot was used. Your unused [Premium]({SUPPORT_URL}) slot is still saved on your account.",
                color=WARN_COLOR,
            ),
            view=self,
        )
        self.stop()


class RemoveConfirmView(AuthorLockedView):
    """Owner-only Confirm / Cancel prompt (30s timeout) for `premium remove`."""

    def __init__(
        self,
        bot: commands.Bot,
        db: PremiumDatabase,
        owner: discord.abc.User,
        target_kind: str,  # "guild" or "user"
        target_id: int,
        target_label: str,
    ) -> None:
        super().__init__(author_id=owner.id, timeout=30.0)
        self.bot = bot
        self.db = db
        self.owner = owner
        self.target_kind = target_kind
        self.target_id = target_id
        self.target_label = target_label

    @discord.ui.button(label="Confirm Removal", style=discord.ButtonStyle.danger, emoji=CHECKMARK)
    async def confirm_btn(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        for child in self.children:
            child.disabled = True
        await interaction.response.defer()

        if self.target_kind == "guild":
            res = await self.db.remove_guild(self.target_id)
            if not res["ok"]:
                await interaction.edit_original_response(
                    embed=_error_embed("Nothing Removed", res["message"]),
                    view=self,
                )
                self.stop()
                return
            await reset_guild_bot_profile(self.bot, self.target_id, db=self.db)
            embed = _success_embed(
                "Server Premium Removed",
                f"{CHECKMARK} Removed [Premium]({SUPPORT_URL}) from **{self.target_label}** (`{self.target_id}`).\n"
                "────────────────────────\n"
                f"{EMOJI_ARROW} Limits reverted to free tier and bot server profile was reset.",
            )
            await interaction.edit_original_response(embed=embed, view=self)
            await send_premium_log(
                self.bot,
                "Server Premium Revoked",
                [
                    f"{EMOJI_ARROW} **Owner:** `{self.owner}` (`{self.owner.id}`)",
                    f"{EMOJI_ARROW} **Server:** `{self.target_label}` (`{self.target_id}`)",
                ],
                color=ERROR_COLOR,
            )
        else:
            res = await self.db.remove_user_all(self.target_id)
            if not res["ok"]:
                await interaction.edit_original_response(
                    embed=_error_embed("Nothing Removed", res["message"]),
                    view=self,
                )
                self.stop()
                return
            for gid in res["lost_guilds"]:
                await reset_guild_bot_profile(self.bot, gid, db=self.db)
            embed = _success_embed(
                "User Premium Removed",
                f"{CHECKMARK} Revoked all [Premium]({SUPPORT_URL}) from **{self.target_label}** (`{self.target_id}`).\n"
                "────────────────────────\n"
                f"{EMOJI_ARROW} **Slots Revoked:** `{res['removed_slots']}`\n"
                f"{EMOJI_ARROW} **Personal Premium Removed:** `{'Yes' if res['removed_user_premium'] else 'No'}`\n"
                f"{EMOJI_ARROW} **Servers Affected:** `{len(res['lost_guilds'])}`",
            )
            await interaction.edit_original_response(embed=embed, view=self)
            await send_premium_log(
                self.bot,
                "User Premium Revoked",
                [
                    f"{EMOJI_ARROW} **Owner:** `{self.owner}` (`{self.owner.id}`)",
                    f"{EMOJI_ARROW} **User:** `{self.target_label}` (`{self.target_id}`)",
                    f"{EMOJI_ARROW} **Slots Revoked:** `{res['removed_slots']}` | **Personal:** `{res['removed_user_premium']}`",
                ],
                color=ERROR_COLOR,
            )
        self.stop()

    @discord.ui.button(label="Cancel", style=discord.ButtonStyle.secondary, emoji=CROSS)
    async def cancel_btn(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        for child in self.children:
            child.disabled = True
        await interaction.response.edit_message(
            embed=build_premium_embed("Removal Cancelled", "No changes were made.", color=WARN_COLOR),
            view=self,
        )
        self.stop()


class PaginatedListView(AuthorLockedView):
    """Generic 10-items-per-page Prev/Next paginator for `premium guilds` and `premium users`."""

    def __init__(
        self,
        author_id: int,
        title: str,
        items: List[str],
        per_page: int = 10,
    ) -> None:
        super().__init__(author_id=author_id, timeout=120.0)
        self.title = title
        self.items = items
        self.per_page = per_page
        self.page = 0
        self.total_pages = max(1, math.ceil(len(items) / per_page))
        self._sync_buttons()

    def _sync_buttons(self) -> None:
        self.prev_btn.disabled = self.page <= 0
        self.next_btn.disabled = self.page >= self.total_pages - 1

    def build_embed(self) -> discord.Embed:
        start = self.page * self.per_page
        chunk = self.items[start : start + self.per_page]
        body = (
            "────────────────────────\n" + "\n".join(chunk)
            if chunk
            else "────────────────────────\nNo entries found."
        )
        return build_premium_embed(
            self.title,
            body,
            footer_extra=f"Xypher v{VERSION} • Page {self.page + 1}/{self.total_pages} • Total: {len(self.items)}",
            include_support_line=False,
        )

    @discord.ui.button(label="Previous", style=discord.ButtonStyle.secondary, emoji=ZBACK)
    async def prev_btn(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        self.page = max(0, self.page - 1)
        self._sync_buttons()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    @discord.ui.button(label="Next", style=discord.ButtonStyle.secondary, emoji=NEXT_ALT1)
    async def next_btn(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        self.page = min(self.total_pages - 1, self.page + 1)
        self._sync_buttons()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)


class BotNicknameModal(discord.ui.Modal, title="Set Bot Server Nickname"):
    """Modal for updating the bot's per-server nickname."""

    nick_input = discord.ui.TextInput(
        label="New Server Nickname (1-32 characters)",
        placeholder="e.g. Xypher VIP",
        style=discord.TextStyle.short,
        min_length=1,
        max_length=32,
        required=True,
    )

    def __init__(self, view: "BotProfileView") -> None:
        super().__init__()
        self.profile_view = view

    async def on_submit(self, interaction: discord.Interaction) -> None:
        value = self.nick_input.value.strip()
        if not value or len(value) > 32:
            await interaction.response.send_message(
                embed=_error_embed("Invalid Nickname", "Discord nicknames must be **1–32 characters**."),
                ephemeral=True,
            )
            return
        await interaction.response.defer(ephemeral=True)
        ok, err = await patch_guild_bot_member(self.profile_view.bot, self.profile_view.guild.id, nick=value)
        if not ok:
            await interaction.followup.send(embed=_error_embed("Update Failed", err or "Failed."), ephemeral=True)
            return
        await self.profile_view.db.update_bot_profile(self.profile_view.guild.id, nickname=value)
        if self.profile_view.message:
            try:
                await self.profile_view.message.edit(
                    embed=await self.profile_view.build_embed(),
                    view=self.profile_view,
                )
            except (discord.Forbidden, discord.HTTPException):
                pass
        await interaction.followup.send(
            embed=_success_embed("Nickname Updated", f"{CHECKMARK} Bot server nickname set to `{value}`."),
            ephemeral=True,
        )


class BotImageModal(discord.ui.Modal):
    """Modal for updating the bot's per-server avatar or banner via direct image URL."""

    url_input = discord.ui.TextInput(
        label="Direct Image URL (PNG, JPG, GIF, WebP)",
        placeholder="https://example.com/image.png",
        style=discord.TextStyle.short,
        min_length=8,
        max_length=1000,
        required=True,
    )

    def __init__(self, view: "BotProfileView", kind: str) -> None:
        super().__init__(title=f"Set Bot Server {kind.title()}")
        self.profile_view = view
        self.kind = kind  # "avatar" or "banner"

    async def on_submit(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer(ephemeral=True)
        data_uri, err = await _download_image_as_data_uri(self.url_input.value.strip())
        if err or not data_uri:
            await interaction.followup.send(
                embed=_error_embed("Invalid Image URL", err or "Invalid image."),
                ephemeral=True,
            )
            return
        if self.kind == "avatar":
            ok, patch_err = await patch_guild_bot_member(
                self.profile_view.bot, self.profile_view.guild.id, avatar_data_uri=data_uri
            )
        else:
            ok, patch_err = await patch_guild_bot_member(
                self.profile_view.bot, self.profile_view.guild.id, banner_data_uri=data_uri
            )
        if not ok:
            await interaction.followup.send(
                embed=_error_embed("Update Failed", patch_err or "Failed."),
                ephemeral=True,
            )
            return
        if self.kind == "avatar":
            await self.profile_view.db.update_bot_profile(self.profile_view.guild.id, avatar_set=True)
        else:
            await self.profile_view.db.update_bot_profile(self.profile_view.guild.id, banner_set=True)
        if self.profile_view.message:
            try:
                await self.profile_view.message.edit(
                    embed=await self.profile_view.build_embed(),
                    view=self.profile_view,
                )
            except (discord.Forbidden, discord.HTTPException):
                pass
        await interaction.followup.send(
            embed=_success_embed(
                f"{self.kind.title()} Updated",
                f"{CHECKMARK} Per-server bot **{self.kind}** updated!",
            ),
            ephemeral=True,
        )


class BotProfileView(AuthorLockedView):
    """
    Fynox-style Bot Profile customization panel (works for BOTH `/premium profile` & `>premium profile`).
    Buttons: [Nickname] [Avatar] [Banner]
    Select:  Reset to default... (Nickname / Avatar / Banner / Everything)
    """

    def __init__(
        self,
        bot: commands.Bot,
        db: PremiumDatabase,
        author_id: int,
        guild: discord.Guild,
    ) -> None:
        super().__init__(author_id=author_id, timeout=180.0)
        self.bot = bot
        self.db = db
        self.guild = guild

    async def build_embed(self) -> discord.Embed:
        prof = await self.db.get_bot_profile(self.guild.id)
        guild_status = await self.db.get_guild_status(self.guild.id)
        premium_active = bool(guild_status["active"])
        # The UI mirrors the actual server entitlement. The callbacks also
        # re-check it to cover expiry while this menu is open.
        self.nick_btn.disabled = not premium_active
        self.avatar_btn.disabled = not premium_active
        self.banner_btn.disabled = not premium_active

        me = self.guild.me
        nick_display = prof["nickname"] or (me.nick if me and me.nick else None) or "`default`"
        if nick_display != "`default`":
            nick_display = f"`{nick_display}`"
        avatar_display = f"{ENABLE} `custom image`" if prof["avatar_set"] else "`default`"
        banner_display = f"{ENABLE} `custom image`" if prof["banner_set"] else "`default`"

        if premium_active:
            premium_line = (
                f"{ENABLE} **Server Premium:** Active until "
                f"{_format_expiry(guild_status['current_end'], 'F')}"
            )
            stacked = len(guild_status.get("stacked_plans", []))
            if stacked:
                premium_line += f" (`{stacked}` stacked plan{'s' if stacked != 1 else ''})"
            access_line = f"{EMOJI_ARROW} Premium profile edits are unlocked on this server."
        else:
            premium_line = f"{DISABLE} **Server Premium:** Not active"
            access_line = (
                f"{EMOJI_ARROW} Nickname, avatar, and banner edits need Server Premium. "
                "Redeem a code with `/premium redeem <code>`, then run `/premium activate`."
            )

        desc = (
            f"{ZBOT} Manage how **Xypher** looks in **{self.guild.name}**.\n"
            "────────────────────────\n"
            f"{EMOJI_ARROW} {premium_line}\n"
            f"{access_line}\n"
            f"{EMOJI_ARROW} {ZWRENCH} **Nickname:** {nick_display}\n"
            f"{EMOJI_ARROW} {EMOTE} **Avatar:** {avatar_display}\n"
            f"{EMOJI_ARROW} {CAST} **Banner:** {banner_display}\n"
            f"{EMOJI_ARROW} Resetting to default is always free using the menu below."
        )
        embed = build_premium_embed(
            "Bot Profile",
            desc,
            footer_extra=f"Xypher v{VERSION} • Only your server sees these changes",
            include_support_line=False,
        )
        if me and me.display_avatar:
            embed.set_thumbnail(url=me.display_avatar.url)
        return embed

    async def _require_server_premium(self, interaction: discord.Interaction) -> bool:
        if await self.db.is_guild_premium(self.guild.id):
            return True
        embed = build_premium_embed(
            "This Needs Premium",
            f"{WARNING} Customizing the bot's server profile requires Server [Premium]({SUPPORT_URL}).\n"
            "────────────────────────\n"
            f"{EMOJI_ARROW} **Resetting to default is always free** using the menu below.\n"
            f"{EMOJI_ARROW} Redeem a code with `/premium redeem <code>` and activate with `/premium activate`!",
            color=WARN_COLOR,
        )
        await interaction.response.send_message(embed=embed, ephemeral=True)
        return False

    @discord.ui.button(label="Nickname", style=discord.ButtonStyle.primary, emoji=ZWRENCH, row=0)
    async def nick_btn(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        if not await self._require_server_premium(interaction):
            return
        await interaction.response.send_modal(BotNicknameModal(self))

    @discord.ui.button(label="Avatar", style=discord.ButtonStyle.primary, emoji=EMOTE, row=0)
    async def avatar_btn(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        if not await self._require_server_premium(interaction):
            return
        await interaction.response.send_modal(BotImageModal(self, kind="avatar"))

    @discord.ui.button(label="Banner", style=discord.ButtonStyle.primary, emoji=CAST, row=0)
    async def banner_btn(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        if not await self._require_server_premium(interaction):
            return
        await interaction.response.send_modal(BotImageModal(self, kind="banner"))

    @discord.ui.select(
        placeholder="Reset to default...",
        min_values=1,
        max_values=1,
        row=1,
        options=[
            discord.SelectOption(label="Reset Nickname", value="nickname", description="Restore default bot nickname", emoji=ZWRENCH),
            discord.SelectOption(label="Reset Avatar", value="avatar", description="Restore default bot avatar", emoji=EMOTE),
            discord.SelectOption(label="Reset Banner", value="banner", description="Restore default bot banner", emoji=CAST),
            discord.SelectOption(label="Reset Everything", value="everything", description="Restore nickname, avatar, and banner", emoji=DELETE_ALT1),
        ],
    )
    async def reset_select(self, interaction: discord.Interaction, select: discord.ui.Select) -> None:
        # Resetting is ALWAYS free even without Premium!
        choice = select.values[0]
        await interaction.response.defer(ephemeral=True)
        if choice == "nickname":
            ok, err = await patch_guild_bot_member(self.bot, self.guild.id, nick=None)
            if ok:
                await self.db.update_bot_profile(self.guild.id, nickname=None)
        elif choice == "avatar":
            ok, err = await patch_guild_bot_member(self.bot, self.guild.id, avatar_data_uri=None)
            if ok:
                await self.db.update_bot_profile(self.guild.id, avatar_set=False)
        elif choice == "banner":
            ok, err = await patch_guild_bot_member(self.bot, self.guild.id, banner_data_uri=None)
            if ok:
                await self.db.update_bot_profile(self.guild.id, banner_set=False)
        else:
            ok, err = await patch_guild_bot_member(
                self.bot, self.guild.id, nick=None, avatar_data_uri=None, banner_data_uri=None
            )
            if ok:
                await self.db.reset_bot_profile_record(self.guild.id)

        if not ok:
            await interaction.followup.send(embed=_error_embed("Reset Failed", err or "Could not reset profile."), ephemeral=True)
            return

        if self.message:
            try:
                await self.message.edit(embed=await self.build_embed(), view=self)
            except (discord.Forbidden, discord.HTTPException):
                pass
        await interaction.followup.send(
            embed=_success_embed("Profile Reset", f"{CHECKMARK} Reset **{choice}** back to default."),
            ephemeral=True,
        )


PREMIUM_HELP_EMOJIS: Dict[str, str] = {
    "premium": EMOJI_PREMIUM,
    "perks": STAR,
    "profile": ZBOT,
    "activate": ZROCKET,
    "redeem": XYPHER_CODE,
    "add": ZPLUS,
    "create": TADAA,
    "grant": NITRO_BOOST,
    "guilds": XYPHER_GLOBAL,
    "users": ZPEOPLE,
    "remove": DELETE_ALT1,
}


class PremiumHelpSelect(discord.ui.Select):
    def __init__(self) -> None:
        options = [
            discord.SelectOption(
                label=PREMIUM_HELP_DOCS[key]["title"],
                value=key,
                description=PREMIUM_HELP_DOCS[key]["short"][:100],
                emoji=PREMIUM_HELP_EMOJIS[key],
            )
            for key in PREMIUM_HELP_ORDER
        ]
        super().__init__(placeholder="Select a command for details...", min_values=1, max_values=1, options=options)

    async def callback(self, interaction: discord.Interaction) -> None:
        view: PremiumHelpView = self.view  # type: ignore[assignment]
        key = self.values[0]
        await interaction.response.edit_message(embed=view.build_command_embed(key), view=view)


class PremiumHelpView(AuthorLockedView):
    """Fynox-style Premium category Help menu with command detail cards & [Categories] button."""

    def __init__(self, author_id: int) -> None:
        super().__init__(author_id=author_id, timeout=120.0)
        self.add_item(PremiumHelpSelect())

    def build_overview_embed(self) -> discord.Embed:
        lines = [
            f"{EMOJI_ARROW} {PREMIUM_HELP_EMOJIS[k]} **`{PREMIUM_HELP_DOCS[k]['title']}`** — {PREMIUM_HELP_DOCS[k]['short']}"
            for k in PREMIUM_HELP_ORDER
        ]
        desc = (
            f"Manage Server & User [Premium]({SUPPORT_URL}) slots, perks, and per-server customization.\n"
            "────────────────────────\n"
            + "\n".join(lines)
        )
        return build_premium_embed(
            "Premium Category",
            desc,
            footer_extra=f"Xypher v{VERSION} • Premium category",
        )

    def build_command_embed(self, key: str) -> discord.Embed:
        doc = PREMIUM_HELP_DOCS[key]
        examples_block = "\n".join(f"{EMOJI_ARROW} {ex}" for ex in doc["examples"])
        desc = (
            f"{doc['description']}\n"
            "────────────────────────\n"
            f"{EMOJI_ARROW} **Usage:** {doc['usage']}\n"
            f"{EMOJI_ARROW} **Aliases:** {doc['aliases']}\n"
            f"{EMOJI_ARROW} **Required Permission:** {doc['permission']}\n\n"
            f"**Examples**\n{examples_block}"
        )
        return build_premium_embed(
            doc["title"],
            desc,
            footer_extra=f"Xypher v{VERSION} • Premium category",
        )

    @discord.ui.button(label="Categories", style=discord.ButtonStyle.secondary, emoji=HOME, row=1)
    async def categories_btn(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        await interaction.response.edit_message(embed=self.build_overview_embed(), view=self)


# ---------------------------------------------------------------------------
# Main Premium Cog
# ---------------------------------------------------------------------------


class Premium(commands.Cog, name="Premium"):
    """Complete Server Premium & User Premium management for Xypher."""

    def __init__(self, bot: commands.Bot, db: Optional[PremiumDatabase] = None) -> None:
        self.bot = bot
        self.db = db or get_premium_db()
        self.expiry_runner = PremiumExpiryRunner(bot, self.db)

    async def cog_load(self) -> None:
        await self.db.initialize()
        self.expiry_runner.start()

    async def cog_unload(self) -> None:
        self.expiry_runner.stop()

    # =======================================================================
    # Single Hybrid Group `/premium` (uses ONLY 1 top-level slash command!)
    # =======================================================================

    @commands.hybrid_group(
        name="premium",
        aliases=["prem"],
        fallback="status",
        invoke_without_command=True,
        description="View your Premium slots and this server's Premium status.",
    )
    async def premium(self, ctx: commands.Context) -> None:
        """Show your slots, servers, personal User Premium, and current server status."""
        ustatus = await self.db.get_user_status(ctx.author.id)
        gstatus = await self.db.get_guild_status(ctx.guild.id) if ctx.guild else None

        lines: List[str] = []

        # 1) Current server status
        if ctx.guild and gstatus:
            if gstatus["active"]:
                end_text = _format_expiry(gstatus["current_end"], "F")
                stacked_n = len(gstatus["stacked_plans"])
                stack_note = f" (`+{stacked_n}` stacked)" if stacked_n else ""
                lines.append(f"{EMOJI_ARROW} **This Server ({ctx.guild.name}):** Active until {end_text}{stack_note}")
                for idx, sp in enumerate(gstatus["stacked_plans"], start=1):
                    lines.append(
                        f"　↳ Stacked #{idx}: starts <t:{int(sp['start'])}:R> → {_format_expiry(sp.get('end'), 'R')}"
                    )
            else:
                lines.append(f"{EMOJI_ARROW} **This Server ({ctx.guild.name}):** No [Premium]({SUPPORT_URL})")

        # 2) User's own Server Premium slots
        unused = ustatus["unused_slots"]
        active = ustatus["active_slots"]
        stacked = ustatus["stacked_slots"]
        lines.append("")
        lines.append(f"**Your Server Slots** (`{len(unused)}` unused • `{len(active)}` active • `{len(stacked)}` stacked)")
        if unused:
            dur_list = ", ".join(f"`{format_duration_label(s['duration_seconds'])}`" for s in unused[:6])
            lines.append(f"{EMOJI_ARROW} **Unused Slots:** {dur_list} — run `/premium activate` in a server!")
        for s in active[:5]:
            gid = s["guild_id"]
            g = self.bot.get_guild(gid) if gid else None
            gname = g.name if g else f"Server `{gid}`"
            lines.append(f"{EMOJI_ARROW} **Active on {gname}:** ends {_format_expiry(s['expires_at'], 'R')}")
        for s in stacked[:5]:
            gid = s["guild_id"]
            g = self.bot.get_guild(gid) if gid else None
            gname = g.name if g else f"Server `{gid}`"
            lines.append(
                f"{EMOJI_ARROW} **Stacked on {gname}:** starts <t:{int(s['activated_at'])}:R> → {_format_expiry(s['expires_at'], 'R')}"
            )
        if not unused and not active and not stacked:
            lines.append(f"{EMOJI_ARROW} You have no Server [Premium]({SUPPORT_URL}) slots yet.")

        # 3) Personal User Premium
        up = ustatus["user_premium"]
        lines.append("")
        if up:
            np_label = f"{ENABLE} ON" if up["noprefix_enabled"] else f"{DISABLE} OFF"
            lines.append(
                f"{BLACKCROWN} **Personal User Premium:** Active until {_format_expiry(up['expires_at'], 'F')} • No-Prefix: {np_label}"
            )
        else:
            lines.append(f"{EMOJI_ARROW} **Personal User Premium:** {DISABLE} Not active")

        embed = build_premium_embed(
            "Premium Status",
            "────────────────────────\n" + "\n".join(lines),
        )
        view = StatusActionView(self.bot, self.db, ctx.author, ctx.guild, ustatus, gstatus)
        msg = await _send_reply(ctx, embed=embed, view=view)
        view.message = msg

    # -----------------------------------------------------------------------
    # 2) premium perks
    # -----------------------------------------------------------------------

    @premium.command(
        name="perks",
        aliases=["perk", "benefits", "features"],
        description="See everything Server Premium and User Premium unlock.",
    )
    async def premium_perks(self, ctx: commands.Context) -> None:
        view = PerksPaginationView(ctx.author.id)
        msg = await _send_reply(ctx, embed=view.build_embed(), view=view)
        view.message = msg

    # -----------------------------------------------------------------------
    # 3) premium redeem <code>
    # -----------------------------------------------------------------------

    @premium.command(
        name="redeem",
        aliases=["claim"],
        description="Step 1: Redeem a 16-digit Server Premium code into an unused slot.",
    )
    @app_commands.describe(code="Your 16-digit Premium code (XXXX-XXXX-XXXX-XXXX)")
    async def premium_redeem(self, ctx: commands.Context, code: str) -> None:
        # Immediately delete prefix message so the secret code is never left in chat!
        if ctx.interaction is None:
            await _try_delete_message(ctx.message)

        res = await self.db.redeem_code(ctx.author.id, code)
        if not res["ok"]:
            await _send_reply(ctx, embed=_error_embed("Could Not Redeem Code", res["message"]), ephemeral=True)
            return

        guild_status = await self.db.get_guild_status(ctx.guild.id) if ctx.guild is not None else None
        if guild_status and guild_status["active"]:
            if guild_status["current_end"] is None:
                next_step = (
                    "This server has permanent Server Premium. Your slot is saved and can be activated "
                    "on another server without active Server Premium."
                )
            else:
                next_step = (
                    f"This server already has Server Premium active until "
                    f"{_format_expiry(guild_status['current_end'], 'F')}. Your slot is saved and can be activated here after it expires."
                )
            view = None
        else:
            next_step = "Click **Activate on This Server** below or run `/premium activate` in a server without active Server Premium."
            view = (
                PostRedeemActivateView(
                    self.bot,
                    self.db,
                    ctx.author,
                    ctx.guild,
                    slot_id=int(res["slot_id"]),
                    duration_label=res["duration_label"],
                )
                if ctx.guild is not None
                else None
            )

        embed = _success_embed(
            "Code Redeemed!",
            f"{CHECKMARK} Your Server [Premium]({SUPPORT_URL}) code is now saved as an **unused slot** on your account!\n"
            "────────────────────────\n"
            f"{EMOJI_ARROW} **Slot ID:** `#{res['slot_id']}`\n"
            f"{EMOJI_ARROW} **Duration:** `{res['duration_label']}` (starts when you activate it)\n"
            f"{EMOJI_ARROW} **Step 2:** {next_step}",
        )
        msg = await _send_reply(ctx, embed=embed, view=view, ephemeral=True)
        if view is not None:
            view.message = msg
        await send_premium_log(
            self.bot,
            "Code Redeemed",
            [
                f"{EMOJI_ARROW} **User:** `{ctx.author}` (`{ctx.author.id}`)",
                f"{EMOJI_ARROW} **Slot ID:** `#{res['slot_id']}` | **Duration:** `{res['duration_label']}`",
            ],
            color=SUCCESS_COLOR,
        )

    # -----------------------------------------------------------------------
    # 4) premium activate  (NO CODE REQUIRED — uses already redeemed slots!)
    # -----------------------------------------------------------------------

    @premium.command(
        name="activate",
        aliases=["active", "apply", "use"],
        description="Activate a redeemed slot when this server has no active Server Premium.",
    )
    async def premium_activate(self, ctx: commands.Context) -> None:
        if ctx.guild is None:
            await _send_reply(
                ctx,
                embed=_error_embed("Server Only", "Run `/premium activate` inside the server you want to upgrade."),
                ephemeral=True,
            )
            return

        gstatus = await self.db.get_guild_status(ctx.guild.id)
        if gstatus["active"]:
            await _send_reply(
                ctx,
                embed=_server_already_premium_embed(gstatus["current_end"]),
                ephemeral=True,
            )
            return

        ustatus = await self.db.get_user_status(ctx.author.id)
        if not ustatus["unused_slots"]:
            up = ustatus["user_premium"]
            up_line = (
                f"{ENABLE} **Active** until {_format_expiry(up['expires_at'], 'F')}"
                if up
                else f"{DISABLE} **Not active**"
            )
            srv_line = (
                f"{ENABLE} **Active** until {_format_expiry(gstatus['current_end'], 'F')}"
                if gstatus["active"]
                else f"{DISABLE} **No Server Premium**"
            )
            embed = build_premium_embed(
                "Redeem a Code First",
                f"{WARNING} You need to **redeem a Server Premium code first** before activating Server Premium!\n"
                "────────────────────────\n"
                f"{EMOJI_ARROW} **Your User Premium:** {up_line}\n"
                f"{EMOJI_ARROW} **This Server ({ctx.guild.name}):** {srv_line}\n"
                f"{EMOJI_ARROW} **Your Unused Server Slots:** `0` (`{len(ustatus['active_slots'])}` active • `{len(ustatus['stacked_slots'])}` stacked)\n\n"
                f"{XYPHER_CODE} **How to activate Server Premium:**\n"
                f"{EMOJI_ARROW} **Step 1:** Run `/premium redeem <code>` (or click **Redeem a Code** below).\n"
                f"{EMOJI_ARROW} **Step 2:** Run `/premium activate` here — **no code needed!**",
                color=WARN_COLOR,
            )
            view = NoSlotActionView(self.bot, self.db, ctx.author.id, ctx.guild)
            msg = await _send_reply(ctx, embed=embed, view=view)
            view.message = msg
            return

        view = ActivateConfirmView(
            self.bot,
            self.db,
            ctx.author,
            ctx.guild,
            ustatus["unused_slots"],
            gstatus,
            ustatus,
        )
        msg = await _send_reply(ctx, embed=view.build_embed(), view=view)
        view.message = msg

    # -----------------------------------------------------------------------
    # 5) premium profile  [Hybrid: `/premium profile` & `>premium profile` — Manage Server]
    # -----------------------------------------------------------------------

    @premium.command(
        name="profile",
        aliases=["botprofile", "customize", "appearance"],
        description="Check Server Premium status and manage the bot's profile in this server.",
    )
    async def premium_profile(self, ctx: commands.Context) -> None:
        if ctx.guild is None:
            await _send_reply(
                ctx,
                embed=_error_embed("Server Only", "Use `/premium profile` inside a server."),
                ephemeral=True,
            )
            return
        if not (ctx.author.guild_permissions.manage_guild or _is_bot_owner(ctx.author.id)):
            await _send_reply(
                ctx,
                embed=_error_embed(
                    "Missing Permission",
                    "You need the **Manage Server** permission to customize the bot profile.",
                ),
                ephemeral=True,
            )
            return
        view = BotProfileView(self.bot, self.db, ctx.author.id, ctx.guild)
        embed = await view.build_embed()
        msg = await _send_reply(ctx, embed=embed, view=view)
        view.message = msg

    # -----------------------------------------------------------------------
    # 6) premium add <user> <duration>  [Bot Owner — Personal User Premium]
    # -----------------------------------------------------------------------

    @premium.command(
        name="add",
        description="Grant personal User Premium to a user across all servers (Bot Owner).",
    )
    @app_commands.describe(
        user="Target user for personal User Premium (Bot Owner only)",
        duration="Duration for User Premium, e.g. 12h, 30d, 3mo, 1y, permanent",
    )
    async def premium_add(
        self,
        ctx: commands.Context,
        user: discord.User,
        duration: str,
    ) -> None:
        if not _is_bot_owner(ctx.author.id):
            await _send_reply(
                ctx,
                embed=_error_embed(
                    "Owner Only",
                    "Granting personal User Premium is restricted to **Bot Owners**.\n"
                    f"{EMOJI_ARROW} To upgrade a server with a code, redeem it first with `/premium redeem <code>`, then run `/premium activate`!",
                ),
                ephemeral=True,
            )
            return

        dur_secs, err = parse_duration(duration)
        if err:
            await _send_reply(ctx, embed=_error_embed("Invalid Duration", err), ephemeral=True)
            return

        res = await self.db.add_user_premium(user.id, dur_secs, granted_by=ctx.author.id)
        exp_str = _format_expiry(res["expires_at"], "F")
        embed = _success_embed(
            "User Premium Granted",
            f"{BLACKCROWN} Granted personal **User [Premium]({SUPPORT_URL})** to **{user}** (`{user.id}`).\n"
            "────────────────────────\n"
            f"{EMOJI_ARROW} **Scope:** Personal (follows user across every server; does NOT create a server slot)\n"
            f"{EMOJI_ARROW} **Duration:** `{res['duration_label']}`\n"
            f"{EMOJI_ARROW} **Active Until:** {exp_str}\n"
            f"{EMOJI_ARROW} **Perks:** No-Prefix (`>premium noprefix on/off`), playlists, music filters, 250 queue & 1,050-char reviews.",
        )
        await _send_reply(ctx, embed=embed)

        # DM the user gracefully
        try:
            dm_embed = build_premium_embed(
                "You Received User Premium!",
                f"{TADAA} You now have personal **User [Premium]({SUPPORT_URL})** on Xypher!\n"
                "────────────────────────\n"
                f"{EMOJI_ARROW} **Active Until:** {exp_str}\n"
                f"{EMOJI_ARROW} **No-Prefix Mode:** {ENABLE} Enabled — toggle anytime with `/premium noprefix on/off`.",
                color=SUCCESS_COLOR,
            )
            await user.send(embed=dm_embed)
        except (discord.Forbidden, discord.HTTPException):
            pass

        await send_premium_log(
            self.bot,
            "User Premium Granted",
            [
                f"{EMOJI_ARROW} **Owner:** `{ctx.author}` (`{ctx.author.id}`)",
                f"{EMOJI_ARROW} **User:** `{user}` (`{user.id}`)",
                f"{EMOJI_ARROW} **Duration:** `{res['duration_label']}` | **Until:** {exp_str}",
            ],
            color=SUCCESS_COLOR,
        )

    @premium_add.error
    async def premium_add_error(self, ctx: commands.Context, error: commands.CommandError) -> None:
        # If someone accidentally pastes a 16-digit code into `>premium add <code>`, delete their message for safety & guide them!
        orig = getattr(error, "original", error)
        if ctx.interaction is None and ctx.message and ctx.message.content:
            parts = ctx.message.content.split()
            if len(parts) >= 3 and normalize_code(parts[2]) is not None:
                await _try_delete_message(ctx.message)
                await _send_reply(
                    ctx,
                    embed=build_premium_embed(
                        "Redeem Your Code First!",
                        f"{WARNING} I deleted your message to keep your code private.\n"
                        "────────────────────────\n"
                        f"{EMOJI_ARROW} **Step 1:** Run `/premium redeem <code>` to claim your code into a slot.\n"
                        f"{EMOJI_ARROW} **Step 2:** Run `/premium activate` in your server — **no code needed!**",
                        color=WARN_COLOR,
                    ),
                )
                return
        await _send_reply(ctx, embed=_error_embed("Command Error", str(orig)), ephemeral=True)

    # -----------------------------------------------------------------------
    # 7) premium check [target]  (Check User Premium & Server Premium status)
    # -----------------------------------------------------------------------

    @premium.command(
        name="check",
        aliases=["info", "whois"],
        description="Check whether a user or server has active Server or User Premium.",
    )
    @app_commands.describe(target="Optional user mention/ID or server ID (Bot Owners can inspect anyone)")
    async def premium_check(self, ctx: commands.Context, target: Optional[str] = None) -> None:
        if target is None:
            # Inspect self + current server
            ustatus = await self.db.get_user_status(ctx.author.id)
            gstatus = await self.db.get_guild_status(ctx.guild.id) if ctx.guild else None
            up = ustatus["user_premium"]
            lines = [
                f"{EMOJI_ARROW} **User:** `{ctx.author}` (`{ctx.author.id}`)",
                f"{EMOJI_ARROW} **User Premium:** {ENABLE + ' Active until ' + _format_expiry(up['expires_at'], 'F') if up else DISABLE + ' Not active'}",
                f"{EMOJI_ARROW} **No-Prefix Mode:** {ENABLE + ' ON' if (up and up['noprefix_enabled']) else DISABLE + ' OFF'}",
                f"{EMOJI_ARROW} **Server Slots:** `{len(ustatus['unused_slots'])}` unused • `{len(ustatus['active_slots'])}` active • `{len(ustatus['stacked_slots'])}` stacked",
            ]
            if ctx.guild and gstatus:
                srv_val = (
                    f"{ENABLE} Active until {_format_expiry(gstatus['current_end'], 'F')}"
                    if gstatus["active"]
                    else f"{DISABLE} Not active"
                )
                lines.append(f"{EMOJI_ARROW} **This Server ({ctx.guild.name}):** {srv_val}")
            await _send_reply(
                ctx,
                embed=build_premium_embed("Premium Check", "────────────────────────\n" + "\n".join(lines)),
            )
            return

        if not _is_bot_owner(ctx.author.id):
            await _send_reply(
                ctx,
                embed=_error_embed("Owner Only", "Only **Bot Owners** can check another user or server ID. Run `/premium check` with no target to check yourself."),
                ephemeral=True,
            )
            return

        cleaned = re.sub(r"[<@!&>]", "", target.strip())
        if not cleaned.isdigit():
            await _send_reply(
                ctx,
                embed=_error_embed("Invalid Target", "Provide a valid **@User mention**, **User ID**, or **Server ID**."),
                ephemeral=True,
            )
            return

        tid = int(cleaned)
        is_mention = target.strip().startswith("<@")
        gstatus = await self.db.get_guild_status(tid) if not is_mention else {"active": False}
        guild_obj = self.bot.get_guild(tid) if not is_mention else None

        if gstatus["active"] or (guild_obj is not None and not is_mention):
            gname = guild_obj.name if guild_obj else f"Server {tid}"
            srv_val = (
                f"{ENABLE} Active until {_format_expiry(gstatus['current_end'], 'F')}"
                if gstatus["active"]
                else f"{DISABLE} Not active"
            )
            lines = [
                f"{EMOJI_ARROW} **Server:** `{gname}` (`{tid}`)",
                f"{EMOJI_ARROW} **Server Premium:** {srv_val}",
                f"{EMOJI_ARROW} **Total Plans:** `{len(gstatus.get('plans', []))}` (`{len(gstatus.get('stacked_plans', []))}` stacked)",
            ]
            await _send_reply(
                ctx,
                embed=build_premium_embed("Server Premium Check", "────────────────────────\n" + "\n".join(lines)),
            )
            return

        ustatus = await self.db.get_user_status(tid)
        u = self.bot.get_user(tid)
        uname = str(u) if u else f"User {tid}"
        up = ustatus["user_premium"]
        lines = [
            f"{EMOJI_ARROW} **User:** `{uname}` (`{tid}`)",
            f"{EMOJI_ARROW} **User Premium:** {ENABLE + ' Active until ' + _format_expiry(up['expires_at'], 'F') if up else DISABLE + ' Not active'}",
            f"{EMOJI_ARROW} **No-Prefix Mode:** {ENABLE + ' ON' if (up and up['noprefix_enabled']) else DISABLE + ' OFF'}",
            f"{EMOJI_ARROW} **Server Slots:** `{len(ustatus['unused_slots'])}` unused • `{len(ustatus['active_slots'])}` active • `{len(ustatus['stacked_slots'])}` stacked",
        ]
        await _send_reply(
            ctx,
            embed=build_premium_embed("User Premium Check", "────────────────────────\n" + "\n".join(lines)),
        )

    # -----------------------------------------------------------------------
    # 8) premium create <user> <duration>  [Bot Owner]
    # -----------------------------------------------------------------------

    @premium.command(
        name="create",
        aliases=["generate", "gen"],
        description="Generate a 16-digit Server Premium code and DM it to a user (Bot Owner).",
    )
    @app_commands.describe(user="Recipient who will receive the code via DM", duration="e.g. 12h, 30d, 3mo, 1y, permanent")
    async def premium_create(self, ctx: commands.Context, user: discord.User, duration: str) -> None:
        if not _is_bot_owner(ctx.author.id):
            await _send_reply(
                ctx,
                embed=_error_embed("Owner Only", "Only **Bot Owners** can generate Premium codes."),
                ephemeral=True,
            )
            return

        dur_secs, err = parse_duration(duration)
        if err:
            await _send_reply(ctx, embed=_error_embed("Invalid Duration", err), ephemeral=True)
            return

        created = await self.db.create_code(ctx.author.id, user.id, dur_secs)
        plain_code = created["code"]
        dur_label = created["duration_label"]

        # Exact Fynox "Premium Code" DM card with strict 2-step Redeem -> Activate guide
        dm_embed = build_premium_embed(
            "Premium Code",
            f"{TADAA} You received a Xypher Server [Premium]({SUPPORT_URL}) code!\n"
            "────────────────────────\n"
            f"```\n{plain_code}\n```\n"
            f"{EMOJI_ARROW} **Duration:** `{dur_label}`\n"
            f"{EMOJI_ARROW} **Scope:** Server Premium (1 server slot)\n"
            f"{EMOJI_ARROW} **Step 1 (Redeem):** Run `/premium redeem code:{plain_code}` to claim your slot.\n"
            f"{EMOJI_ARROW} **Step 2 (Activate):** Run `/premium activate` inside your server (**no code needed!**).\n"
            f"{WARNING} **Keep this code private!** Anyone with this code can redeem it.",
            color=SUCCESS_COLOR,
        )

        dm_sent = False
        try:
            await user.send(embed=dm_embed)
            dm_sent = True
        except (discord.Forbidden, discord.HTTPException):
            dm_sent = False

        if dm_sent:
            # NEVER show the secret code publicly in the channel!
            confirm = _success_embed(
                "Premium Code Sent",
                f"{CHECKMARK} Generated a **`{dur_label}`** Server [Premium]({SUPPORT_URL}) code and DM'd it to **{user}** (`{user.id}`).\n"
                "────────────────────────\n"
                f"{EMOJI_ARROW} **Code ID:** `#{created['id']}`\n"
                f"{EMOJI_ARROW} **Privacy:** Code hidden from public channel.",
            )
            await _send_reply(ctx, embed=confirm, ephemeral=True)
        else:
            # DMs closed -> NEVER post code publicly; deliver ONLY privately to owner!
            private_embed = build_premium_embed(
                "User DMs Closed — Private Delivery",
                f"{WARNING} Could not DM **{user}** (`{user.id}`) because their DMs are closed.\n"
                "────────────────────────\n"
                f"```\n{plain_code}\n```\n"
                f"{EMOJI_ARROW} **Duration:** `{dur_label}`\n"
                f"{EMOJI_ARROW} Share this code with them privately. Nothing was posted in the channel.",
                color=WARN_COLOR,
            )
            if ctx.interaction is not None:
                await _send_reply(ctx, embed=private_embed, ephemeral=True)
            else:
                try:
                    await ctx.author.send(embed=private_embed)
                    await ctx.send(
                        embed=build_premium_embed(
                            "User DMs Closed",
                            f"{WARNING} **{user}** has DMs closed, so I sent the code **privately to your DMs** instead.",
                            color=WARN_COLOR,
                        )
                    )
                except (discord.Forbidden, discord.HTTPException):
                    await ctx.send(
                        embed=_error_embed(
                            "DMs Closed",
                            f"Both **{user}** and your DMs are closed! Use `/premium create` (slash command) so I can hand you the code ephemerally without leaking it.",
                        )
                    )

        await send_premium_log(
            self.bot,
            "Premium Code Created",
            [
                f"{EMOJI_ARROW} **Owner:** `{ctx.author}` (`{ctx.author.id}`)",
                f"{EMOJI_ARROW} **Recipient:** `{user}` (`{user.id}`)",
                f"{EMOJI_ARROW} **Duration:** `{dur_label}` | **Code ID:** `#{created['id']}` | **DM Sent:** `{dm_sent}`",
            ],
        )

    # -----------------------------------------------------------------------
    # 9) premium grant <user> <duration>  [Bot Owner]
    # -----------------------------------------------------------------------

    @premium.command(
        name="grant",
        aliases=["give"],
        description="Grant a Server Premium slot directly to a user (Bot Owner).",
    )
    @app_commands.describe(user="User to receive a Server Premium slot", duration="e.g. 12h, 30d, 3mo, 1y, permanent")
    async def premium_grant(self, ctx: commands.Context, user: discord.User, duration: str) -> None:
        if not _is_bot_owner(ctx.author.id):
            await _send_reply(
                ctx,
                embed=_error_embed("Owner Only", "Only **Bot Owners** can grant Premium slots."),
                ephemeral=True,
            )
            return

        dur_secs, err = parse_duration(duration)
        if err:
            await _send_reply(ctx, embed=_error_embed("Invalid Duration", err), ephemeral=True)
            return

        res = await self.db.grant_slot(user.id, dur_secs)
        dur_label = res["duration_label"]

        dm_ok = False
        try:
            dm_embed = build_premium_embed(
                "You Received a Premium Slot!",
                f"You were granted a **`{dur_label}`** Server [Premium]({SUPPORT_URL}) slot on Xypher!\n"
                "────────────────────────\n"
                f"{EMOJI_ARROW} **How to activate:** Run `/premium activate` in the server you want to upgrade.",
                color=SUCCESS_COLOR,
            )
            await user.send(embed=dm_embed)
            dm_ok = True
        except (discord.Forbidden, discord.HTTPException):
            dm_ok = False

        embed = _success_embed(
            "Server Premium Slot Granted",
            f"{CHECKMARK} Granted a **`{dur_label}`** Server [Premium]({SUPPORT_URL}) slot to **{user}** (`{user.id}`).\n"
            "────────────────────────\n"
            f"{EMOJI_ARROW} **Slot ID:** `#{res['slot_id']}` | **DM Notified:** `{'Yes' if dm_ok else 'No (DMs closed)'}`\n"
            f"{INFO} *Tip: For personal User Premium (no-prefix & personal music perks), use `premium add @user <duration>`.*",
        )
        await _send_reply(ctx, embed=embed)
        await send_premium_log(
            self.bot,
            "Server Slot Granted",
            [
                f"{EMOJI_ARROW} **Owner:** `{ctx.author}` (`{ctx.author.id}`)",
                f"{EMOJI_ARROW} **User:** `{user}` (`{user.id}`)",
                f"{EMOJI_ARROW} **Slot ID:** `#{res['slot_id']}` | **Duration:** `{dur_label}`",
            ],
            color=SUCCESS_COLOR,
        )

    # -----------------------------------------------------------------------
    # 10) premium guilds  [Bot Owner]
    # -----------------------------------------------------------------------

    @premium.command(
        name="guilds",
        aliases=["servers", "pguilds"],
        description="List all servers with active Premium (Bot Owner).",
    )
    async def premium_guilds(self, ctx: commands.Context) -> None:
        if not _is_bot_owner(ctx.author.id):
            await _send_reply(
                ctx,
                embed=_error_embed("Owner Only", "Only **Bot Owners** can view all Premium servers."),
                ephemeral=True,
            )
            return

        rows = await self.db.list_guilds()
        lines: List[str] = []
        for idx, r in enumerate(rows, start=1):
            gid = r["guild_id"]
            g = self.bot.get_guild(gid)
            gname = g.name if g else "Unknown Server"
            stack_txt = f" • `+{r['stacked_count']}` stacked" if r["stacked_count"] else ""
            lines.append(
                f"{EMOJI_ARROW} **`{idx}.`** **{gname}** (`{gid}`) — {_format_expiry(r['current_end'], 'R')}{stack_txt}"
            )
        view = PaginatedListView(ctx.author.id, "Premium Servers", lines, per_page=10)
        msg = await _send_reply(ctx, embed=view.build_embed(), view=view)
        view.message = msg

    # -----------------------------------------------------------------------
    # 11) premium users  [Bot Owner]
    # -----------------------------------------------------------------------

    @premium.command(
        name="users",
        aliases=["members", "pusers"],
        description="List all users holding Premium slots or personal Premium (Bot Owner).",
    )
    async def premium_users(self, ctx: commands.Context) -> None:
        if not _is_bot_owner(ctx.author.id):
            await _send_reply(
                ctx,
                embed=_error_embed("Owner Only", "Only **Bot Owners** can view all Premium users."),
                ephemeral=True,
            )
            return

        rows = await self.db.list_users()
        lines: List[str] = []
        for idx, r in enumerate(rows, start=1):
            uid = r["user_id"]
            u = self.bot.get_user(uid)
            uname = str(u) if u else f"<@{uid}>"
            personal = (
                f" • {STAR} Personal ({_format_expiry(r['user_expires_at'], 'R')})"
                if r["user_premium"]
                else ""
            )
            lines.append(
                f"{EMOJI_ARROW} **`{idx}.`** **{uname}** (`{uid}`) — "
                f"`{r['unused']}` unused / `{r['active']}` active / `{r['stacked']}` stacked{personal}"
            )
        view = PaginatedListView(ctx.author.id, "Premium Users", lines, per_page=10)
        msg = await _send_reply(ctx, embed=view.build_embed(), view=view)
        view.message = msg

    # -----------------------------------------------------------------------
    # 12) premium remove <user or server ID>  [Bot Owner]
    # -----------------------------------------------------------------------

    @premium.command(
        name="remove",
        aliases=["revoke", "take"],
        description="Remove all Premium from a user or remove Premium from a server ID (Bot Owner).",
    )
    @app_commands.describe(target="User mention/ID or Server ID to revoke Premium from")
    async def premium_remove(self, ctx: commands.Context, target: str) -> None:
        if not _is_bot_owner(ctx.author.id):
            await _send_reply(
                ctx,
                embed=_error_embed("Owner Only", "Only **Bot Owners** can revoke Premium."),
                ephemeral=True,
            )
            return

        cleaned = re.sub(r"[<@!&>]", "", (target or "").strip())
        if not cleaned.isdigit():
            await _send_reply(
                ctx,
                embed=_error_embed("Invalid Target", "Provide a valid **@User mention**, **User ID**, or **Server ID**."),
                ephemeral=True,
            )
            return

        tid = int(cleaned)
        # Check whether tid matches an active guild first (unless it's a mention `<@...>`)
        is_mention = target.strip().startswith("<@")
        gstatus = await self.db.get_guild_status(tid) if not is_mention else {"active": False}
        guild_obj = self.bot.get_guild(tid) if not is_mention else None

        if gstatus["active"] or (guild_obj is not None and not is_mention):
            kind = "guild"
            label = guild_obj.name if guild_obj else f"Server {tid}"
            summary = f"Remove all Server [Premium]({SUPPORT_URL}) plans from **{label}** (`{tid}`) and reset its custom bot profile?"
        else:
            kind = "user"
            u = self.bot.get_user(tid)
            label = str(u) if u else f"User {tid}"
            summary = f"Remove **all Server Premium slots AND personal User Premium** from **{label}** (`{tid}`)?"

        embed = build_premium_embed(
            "Confirm Removal",
            f"{WARNING} {summary}\n────────────────────────\n{EMOJI_ARROW} This action takes effect immediately.",
            color=WARN_COLOR,
        )
        view = RemoveConfirmView(self.bot, self.db, ctx.author, kind, tid, label)
        msg = await _send_reply(ctx, embed=embed, view=view)
        view.message = msg

    # -----------------------------------------------------------------------
    # 13) premium noprefix <on|off>  [User Premium]
    # -----------------------------------------------------------------------

    @premium.command(
        name="noprefix",
        aliases=["np"],
        description="Toggle personal No-Prefix mode on or off (User Premium).",
    )
    @app_commands.describe(mode="Turn personal No-Prefix mode on or off")
    @app_commands.choices(
        mode=[
            app_commands.Choice(name="on", value="on"),
            app_commands.Choice(name="off", value="off"),
        ]
    )
    async def premium_noprefix(self, ctx: commands.Context, mode: str) -> None:
        val = (mode or "").strip().lower()
        if val not in ("on", "off"):
            await _send_reply(
                ctx,
                embed=_error_embed("Invalid Option", "Use `premium noprefix on` or `premium noprefix off`."),
                ephemeral=True,
            )
            return

        if not await self.db.is_user_premium(ctx.author.id):
            await _send_reply(
                ctx,
                embed=_error_embed(
                    "User Premium Required",
                    f"Personal **No-Prefix Mode** requires **User [Premium]({SUPPORT_URL})**.",
                ),
                ephemeral=True,
            )
            return

        enabled = val == "on"
        await self.db.set_user_noprefix(ctx.author.id, enabled)
        state = "**ENABLED**" if enabled else "**DISABLED**"
        embed = _success_embed(
            "No-Prefix Updated",
            f"{CHECKMARK} Your personal No-Prefix mode is now {state}.\n"
            "────────────────────────\n"
            f"{EMOJI_ARROW} {'You can run commands without typing a prefix in any server!' if enabled else 'Commands now require the server prefix or @mention.'}",
        )
        await _send_reply(ctx, embed=embed, ephemeral=True)

    # -----------------------------------------------------------------------
    # Interactive Fynox-style Premium Help Command (`premium help`)
    # -----------------------------------------------------------------------

    @premium.command(
        name="help",
        description="Browse detailed help for every Premium command.",
    )
    async def premium_help(self, ctx: commands.Context) -> None:
        view = PremiumHelpView(ctx.author.id)
        msg = await _send_reply(ctx, embed=view.build_overview_embed(), view=view)
        view.message = msg


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Premium(bot))
