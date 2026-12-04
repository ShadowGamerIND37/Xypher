# ╔══════════════════════════════════════════════════════════════════╗
# ║                                                                  ║
# ║   ░█▀▀░█▀█░█▀▄░█▀▀░█░█   ░█▀▄░█▀▀░█░█░█▀▀                     ║
# ║   ░█░░░█░█░█░█░█▀▀░▄▀▄   ░█░█░█▀▀░▀▄▀░▀▀█                     ║
# ║   ░▀▀▀░▀▀▀░▀▀░░▀▀▀░▀░▀   ░▀▀░░▀▀▀░░▀░░▀▀▀                     ║
# ║                                                                  ║
# ║            © 2026 ShadowGamerIND — All Rights Reserved           ║
# ║                                                                  ║
# ║   Xypher Honeypot Security Trap Cog                              ║
# ║   /honeypot activate & deactivate • Auto-Ban • Auto-Unban DM •   ║
# ║   Timeout/Kick • Mod Logs • Interactive Control Panel            ║
# ║                                                                  ║
# ╚══════════════════════════════════════════════════════════════════╝

from __future__ import annotations

import asyncio
import datetime
import json
import logging
import os
import re
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set, Tuple

import aiosqlite
import discord
from discord import app_commands
from discord.ext import commands

from ai_agent.permissions import format_permission_list
from ai_agent.security import redact_secrets
from utils.emoji import (
    ARROWRED,
    CHANNEL,
    CROSS,
    DELETE_ALT1,
    DENIED,
    DISABLE,
    ENABLE,
    HEADMOD,
    INFO,
    LOCK,
    MUTE,
    ONLINE,
    REDRULESBOOK,
    TADAA,
    THUNDER,
    TICK,
    TIMER,
    TIMER_ALT1,
    UNLOCK,
    XYPHERHAMMER,
    XYPHERLINKS,
    XYPHERSYS,
    ZARROW,
    ZBAN,
    ZCOUNTING,
    ZROCKET,
    ZSAFE,
    ZSETTINGS,
    ZWARNING,
    _37496ALERT,
)

logger = logging.getLogger("xypher.honeypot")

HONEYPOT_CHANNEL_NAME = "🍯-honeypot"
HONEYPOT_CHANNEL_TOPIC = (
    "🍯 Xypher Security Trap — DO NOT TYPE HERE. "
    "Automated anti-spam & anti-scam honeypot protecting this server."
)
HONEYPOT_TIMEOUT = datetime.timedelta(days=28)
HONEYPOT_DEDUP_SECONDS = 60.0
HONEYPOT_REFRESH_INTERVAL = 5.0
VALID_ACTIONS = ("ban", "timeout", "kick")
_INVITE_URL_RE = re.compile(r"^https?://(?:discord\.gg|discord(?:app)?\.com/invite)/[A-Za-z0-9-]+$", re.IGNORECASE)


@dataclass
class HoneypotConfig:
    guild_id: int
    channel_id: Optional[int] = None
    message_id: Optional[int] = None
    action: str = "ban"  # ban (default) | timeout | kick
    dm_reinvite: bool = False  # /honeypot dm on/off — DEFAULT OFF
    purge_hours: int = 24  # Hours of messages deleted across server when banning (0-168)
    log_channel_id: Optional[int] = None
    custom_invite_url: Optional[str] = None
    exempt_role_ids: List[int] = field(default_factory=list)
    caught_count: int = 0

    @property
    def is_armed(self) -> bool:
        return bool(self.channel_id)


class HoneypotDatabase:
    """Persistent per-guild SQLite store for Honeypot configs & incident history."""

    def __init__(self, db_path: str = "db/honeypot.db"):
        self.db_path = db_path
        self._conn: Optional[aiosqlite.Connection] = None
        self._lock = asyncio.Lock()

    async def initialize(self) -> None:
        async with self._lock:
            if self._conn is not None:
                return
            parent = os.path.dirname(self.db_path)
            if parent:
                os.makedirs(parent, exist_ok=True)
            self._conn = await aiosqlite.connect(self.db_path)
            self._conn.row_factory = aiosqlite.Row
            await self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS honeypot_config (
                    guild_id INTEGER PRIMARY KEY,
                    channel_id INTEGER,
                    message_id INTEGER,
                    action TEXT NOT NULL DEFAULT 'ban',
                    dm_reinvite INTEGER NOT NULL DEFAULT 0,
                    purge_hours INTEGER NOT NULL DEFAULT 24,
                    log_channel_id INTEGER,
                    custom_invite_url TEXT,
                    exempt_role_ids TEXT NOT NULL DEFAULT '[]',
                    caught_count INTEGER NOT NULL DEFAULT 0
                )
                """
            )
            await self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS honeypot_incidents (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    guild_id INTEGER NOT NULL,
                    user_id INTEGER NOT NULL,
                    username TEXT NOT NULL,
                    action_taken TEXT NOT NULL,
                    unbanned INTEGER NOT NULL DEFAULT 0,
                    dm_sent INTEGER NOT NULL DEFAULT 0,
                    invite_sent INTEGER NOT NULL DEFAULT 0,
                    snippet TEXT,
                    created_at TEXT NOT NULL
                )
                """
            )
            await self._conn.commit()

    async def close(self) -> None:
        async with self._lock:
            if self._conn is not None:
                await self._conn.close()
                self._conn = None

    async def get_config(self, guild_id: int) -> HoneypotConfig:
        await self.initialize()
        assert self._conn is not None
        async with self._conn.execute(
            "SELECT * FROM honeypot_config WHERE guild_id = ?", (guild_id,)
        ) as cur:
            row = await cur.fetchone()
        if row is None:
            return HoneypotConfig(guild_id=guild_id)
        try:
            exempt_roles = [int(r) for r in json.loads(row["exempt_role_ids"] or "[]")]
        except Exception:
            exempt_roles = []
        action = str(row["action"] or "ban").lower()
        if action not in VALID_ACTIONS:
            action = "ban"
        return HoneypotConfig(
            guild_id=guild_id,
            channel_id=int(row["channel_id"]) if row["channel_id"] else None,
            message_id=int(row["message_id"]) if row["message_id"] else None,
            action=action,
            dm_reinvite=bool(row["dm_reinvite"]),
            purge_hours=max(0, min(int(row["purge_hours"] if row["purge_hours"] is not None else 24), 168)),
            log_channel_id=int(row["log_channel_id"]) if row["log_channel_id"] else None,
            custom_invite_url=str(row["custom_invite_url"]) if row["custom_invite_url"] else None,
            exempt_role_ids=exempt_roles,
            caught_count=int(row["caught_count"] or 0),
        )

    async def save_config(self, cfg: HoneypotConfig) -> None:
        await self.initialize()
        assert self._conn is not None
        await self._conn.execute(
            """
            INSERT INTO honeypot_config (
                guild_id, channel_id, message_id, action, dm_reinvite,
                purge_hours, log_channel_id, custom_invite_url, exempt_role_ids, caught_count
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(guild_id) DO UPDATE SET
                channel_id = excluded.channel_id,
                message_id = excluded.message_id,
                action = excluded.action,
                dm_reinvite = excluded.dm_reinvite,
                purge_hours = excluded.purge_hours,
                log_channel_id = excluded.log_channel_id,
                custom_invite_url = excluded.custom_invite_url,
                exempt_role_ids = excluded.exempt_role_ids,
                caught_count = excluded.caught_count
            """,
            (
                cfg.guild_id,
                cfg.channel_id,
                cfg.message_id,
                cfg.action,
                1 if cfg.dm_reinvite else 0,
                max(0, min(int(cfg.purge_hours), 168)),
                cfg.log_channel_id,
                cfg.custom_invite_url,
                json.dumps(sorted(set(int(r) for r in cfg.exempt_role_ids))),
                int(cfg.caught_count),
            ),
        )
        await self._conn.commit()

    async def record_incident(
        self,
        guild_id: int,
        user_id: int,
        username: str,
        action_taken: str,
        unbanned: bool,
        dm_sent: bool,
        invite_sent: bool,
        snippet: str,
    ) -> None:
        await self.initialize()
        assert self._conn is not None
        await self._conn.execute(
            """
            INSERT INTO honeypot_incidents (
                guild_id, user_id, username, action_taken, unbanned, dm_sent, invite_sent, snippet, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                guild_id,
                user_id,
                username[:80],
                action_taken,
                1 if unbanned else 0,
                1 if dm_sent else 0,
                1 if invite_sent else 0,
                redact_secrets(snippet)[:220],
                datetime.datetime.now(datetime.timezone.utc).isoformat(),
            ),
        )
        await self._conn.commit()

    async def get_recent_incidents(self, guild_id: int, limit: int = 5) -> List[Dict[str, Any]]:
        await self.initialize()
        assert self._conn is not None
        async with self._conn.execute(
            """
            SELECT user_id, username, action_taken, unbanned, dm_sent, invite_sent, snippet, created_at
            FROM honeypot_incidents
            WHERE guild_id = ?
            ORDER BY id DESC
            LIMIT ?
            """,
            (guild_id, max(1, min(limit, 20))),
        ) as cur:
            rows = await cur.fetchall()
        return [dict(r) for r in rows]

    async def clear_incidents(self, guild_id: int) -> None:
        await self.initialize()
        assert self._conn is not None
        await self._conn.execute("DELETE FROM honeypot_incidents WHERE guild_id = ?", (guild_id,))
        await self._conn.commit()


# ── Helpers & Rich Custom-Emoji Embed Builders ─────────────────────

def is_honeypot_exempt(guild: Any, member: Any, cfg: HoneypotConfig) -> bool:
    """Staff (Admin / Manage Server / Manage Messages / Ban Members), owner, bots & exempt roles are immune."""
    if member is None:
        return True
    if getattr(member, "bot", False):
        return True
    owner_id = getattr(guild, "owner_id", None)
    if owner_id is not None and getattr(member, "id", None) == owner_id:
        return True
    perms = getattr(member, "guild_permissions", None)
    if perms is not None and (
        getattr(perms, "administrator", False)
        or getattr(perms, "manage_messages", False)
        or getattr(perms, "manage_guild", False)
        or getattr(perms, "ban_members", False)
    ):
        return True
    if cfg.exempt_role_ids:
        member_role_ids = {getattr(r, "id", None) for r in getattr(member, "roles", [])}
        if member_role_ids.intersection(set(cfg.exempt_role_ids)):
            return True
    return False


def _action_summary(cfg: HoneypotConfig) -> Tuple[str, str, str]:
    """Return (bullet_line, short_action_label, counter_noun)."""
    if cfg.action == "timeout":
        return (
            f"> {MUTE} You are **timed out for 28 days**",
            f"{MUTE} **28-day timeout**\nMessage deleted • No warning",
            "Timeout",
        )
    if cfg.action == "kick":
        return (
            f"> {XYPHERHAMMER} You are **kicked immediately** from the server",
            f"{XYPHERHAMMER} **Instant Kick**\nMessage deleted • No warning",
            "Kick",
        )
    # Default: ban (with optional auto-unban + invite DM recovery!)
    if cfg.dm_reinvite:
        purge_note = f" + last `{cfg.purge_hours}h` spam purged" if cfg.purge_hours > 0 else ""
        return (
            f"> {ZBAN} You are **banned & spam-purged{purge_note}**, then **unbanned with a recovery invite DM**",
            f"{ZBAN} **Softban + Recovery Invite DM**\nPurges `{cfg.purge_hours}h` spam • Auto-unban",
            "Caught",
        )
    purge_note = f" + last `{cfg.purge_hours}h` messages purged" if cfg.purge_hours > 0 else ""
    return (
        f"> {ZBAN} You are **permanently banned**{purge_note}",
        f"{ZBAN} **Instant Ban** (`{cfg.purge_hours}h` purge)\nMessage deleted • No warning",
        "Ban",
    )


def build_honeypot_embed(guild: Any, cfg: HoneypotConfig) -> discord.Embed:
    """Build the high-visibility Honeypot Trap Channel warning embed with Xypher custom emojis."""
    action_bullet, action_box, counter_noun = _action_summary(cfg)
    embed = discord.Embed(
        title=f"{_37496ALERT}  TRAP CHANNEL  •  DO NOT TYPE HERE",
        description=(
            f"{DENIED} **Stop. Do not send anything in this channel.**\n\n"
            f"{ZSAFE} This is an active **security trap** protected by **{guild.name} Security**. It exists "
            "strictly to catch spam bots, scam accounts, and compromised users before they "
            "reach the rest of the server.\n\n"
            f"{ARROWRED} **If you send a message here:**\n"
            f"> {DELETE_ALT1} Your message is **deleted instantly**\n"
            f"{action_bullet}\n"
            f"> {TIMER_ALT1} **No warning** and automated security logging\n\n"
            f"{INFO} **Normal members have no reason to talk here** — head to the other "
            "channels instead. Seeing this by mistake? Simply leave it alone."
        ),
        color=discord.Colour.red(),
        timestamp=discord.utils.utcnow(),
    )
    embed.add_field(
        name=f"{XYPHERHAMMER} Automatic Action",
        value=action_box,
        inline=True,
    )
    embed.add_field(
        name=f"{HEADMOD} Exempt Staff",
        value="Staff with **Manage Messages**, **Manage Server**, **Ban Members**, or **Administrator**.",
        inline=True,
    )
    embed.add_field(
        name=f"{ZCOUNTING} Total {counter_noun}s",
        value=f"{ONLINE} **{cfg.caught_count}** recorded",
        inline=True,
    )
    recovery_text = (
        f"{XYPHERLINKS} If a compromised account triggered this, **change your password, enable 2FA**, "
        "and remove unknown Authorized Apps — check your DMs for a **1-use recovery invite** to rejoin once safe."
        if (cfg.action == "ban" and cfg.dm_reinvite)
        else (
            f"{REDRULESBOOK} If a compromised account triggered this, **change your password, enable 2FA**, "
            "and contact server staff / open an appeal so staff can review and lift the punishment."
        )
    )
    embed.add_field(
        name=f"{ZWARNING} Account hacked?",
        value=recovery_text,
        inline=False,
    )
    embed.set_footer(text=f"{guild.name} Security • Xypher Automated Honeypot Protection")
    return embed


def build_honeypot_dm_embed(
    guild: Any,
    cfg: HoneypotConfig,
    action_taken: str,
    unbanned: bool = False,
    invite_url: Optional[str] = None,
) -> discord.Embed:
    """Build the custom-emoji DM sent to a user who triggered the honeypot trap."""
    if action_taken == "ban" and unbanned and invite_url:
        outcome_line = (
            "Your message was deleted, you were **banned to purge spam**, and then **automatically unbanned** "
            "so you can rejoin once your account is secured!"
        )
        color = 0xF59E0B
    elif action_taken == "ban":
        outcome_line = "Your message was deleted and you were **banned** from the server to protect members from spam/scams."
        color = 0xEF4444
    elif action_taken == "timeout":
        outcome_line = "Your message was deleted and you were **timed out for 28 days**."
        color = 0xEF4444
    elif action_taken == "kick":
        outcome_line = "Your message was deleted and you were **kicked** from the server."
        color = 0xEF4444
    else:
        outcome_line = "Your message was deleted."
        color = 0xEF4444

    lines = [
        f"{ZSAFE} You sent a message in a **honeypot trap channel** in **{guild.name}** that is strictly used to catch "
        "spam bots, scam links, and hacked accounts.",
        "",
        f"> {XYPHERHAMMER} **Action Taken:** {outcome_line}",
        "",
        f"{REDRULESBOOK} **If your account was hacked or compromised, secure it first:**",
        f"{ZARROW} **1.** Change your Discord password immediately",
        f"{ZARROW} **2.** Enable Two-Factor Authentication (**2FA**)",
        f"{ZARROW} **3.** Remove unknown apps in **Settings → Authorized Apps**",
    ]
    if invite_url:
        lines.extend(
            [
                "",
                f"{XYPHERLINKS} **Rejoin {guild.name} once your account is safe:**",
                f"{invite_url}",
                f"{TIMER} *(This recovery invite expires in 24 hours and is single-use.)*",
            ]
        )
    else:
        lines.append(f"{ZARROW} **4.** Contact **{guild.name}** staff if this was triggered by mistake.")

    embed = discord.Embed(
        title=f"{_37496ALERT} Honeypot Trap Triggered — {guild.name}",
        description="\n".join(lines)[:4000],
        color=color,
        timestamp=discord.utils.utcnow(),
    )
    embed.set_footer(text=f"{guild.name} Security • Xypher Automated Trap Protection")
    return embed


def build_honeypot_status_embed(guild: Any, cfg: HoneypotConfig, incidents: List[Dict[str, Any]]) -> discord.Embed:
    """Build the rich custom-emoji Honeypot Status & Control Panel embed."""
    status_badge = f"{ENABLE} **ARMED**" if cfg.is_armed else f"{DISABLE} **DISARMED**"
    embed = discord.Embed(
        title=f"{ZSAFE} Honeypot Security Dashboard — {guild.name}",
        description=(
            f"{ARROWRED} **System Status:** {status_badge}\n"
            f"{ZARROW} Use the quick buttons below or `/honeypot` commands to manage your trap."
        ),
        color=0x10B981 if cfg.is_armed else 0xF59E0B,
        timestamp=discord.utils.utcnow(),
    )
    embed.add_field(
        name=f"{CHANNEL} Trap Channel",
        value=f"<#{cfg.channel_id}>" if cfg.channel_id else f"{DISABLE} `Not armed`",
        inline=True,
    )
    embed.add_field(
        name=f"{XYPHERHAMMER} Action Mode",
        value=f"`{cfg.action.upper()}` (`{cfg.purge_hours}h` purge)",
        inline=True,
    )
    embed.add_field(
        name=f"{XYPHERLINKS} DM Auto-Unban Invite",
        value=f"{ENABLE} `ON`" if cfg.dm_reinvite else f"{DISABLE} `OFF` *(default)*",
        inline=True,
    )
    embed.add_field(
        name=f"{ZCOUNTING} Total Caught",
        value=f"{ONLINE} **{cfg.caught_count}**",
        inline=True,
    )
    embed.add_field(
        name=f"{REDRULESBOOK} Log Channel",
        value=f"<#{cfg.log_channel_id}>" if cfg.log_channel_id else f"{DISABLE} `Disabled`",
        inline=True,
    )
    embed.add_field(
        name=f"{ZROCKET} Invite Source",
        value=f"{TICK} `Custom URL`" if cfg.custom_invite_url else f"{THUNDER} `Auto 1-use (24h)`",
        inline=True,
    )
    if cfg.exempt_role_ids:
        embed.add_field(
            name=f"{LOCK} Exempt Roles",
            value=", ".join(f"<@&{rid}>" for rid in cfg.exempt_role_ids[:15])[:1024],
            inline=False,
        )
    if incidents:
        lines = []
        for inc in incidents:
            unban_tag = f" {ZARROW} Unbanned+Invite" if inc["unbanned"] else ""
            lines.append(f"{ZARROW} `{inc['username']}` (`{inc['user_id']}`) — `{inc['action_taken']}`{unban_tag}")
        embed.add_field(name=f"{TIMER_ALT1} Recent Incidents", value="\n".join(lines)[:1024], inline=False)
    embed.set_footer(text="Xypher Security • Automated Honeypot Protection")
    return embed


class HoneypotCounterView(discord.ui.View):
    """Disabled button under the trap message displaying live caught counter with custom emoji."""

    def __init__(self, count: int, noun: str = "Ban") -> None:
        super().__init__(timeout=None)
        label_word = noun if count == 1 else (f"{noun}s" if not noun.endswith("t") else noun)
        self.add_item(
            discord.ui.Button(
                label=f"{count} {label_word} Caught" if noun == "Caught" else f"{count} {label_word}",
                emoji=ZCOUNTING,
                style=discord.ButtonStyle.secondary,
                disabled=True,
            )
        )


class HoneypotRejoinView(discord.ui.View):
    """Clickable link button included in the recovery DM when /honeypot dm on is active."""

    def __init__(self, guild_name: str, invite_url: str) -> None:
        super().__init__(timeout=None)
        self.add_item(
            discord.ui.Button(
                label=f"Rejoin {guild_name}"[:80],
                url=invite_url,
                emoji=XYPHERLINKS,
                style=discord.ButtonStyle.link,
            )
        )


class HoneypotControlView(discord.ui.View):
    """Interactive staff quick-control panel for managing the Honeypot live."""

    def __init__(self, cog: "Honeypot", guild_id: int, armed: bool, dm_reinvite: bool) -> None:
        super().__init__(timeout=180)
        self.cog = cog
        self.guild_id = guild_id
        self._sync_button_states(armed=armed, dm_reinvite=dm_reinvite)

    def _sync_button_states(self, armed: bool, dm_reinvite: bool) -> None:
        self.toggle_dm_btn.label = "DM Invite: ON" if dm_reinvite else "DM Invite: OFF"
        self.toggle_dm_btn.style = discord.ButtonStyle.success if dm_reinvite else discord.ButtonStyle.secondary
        self.toggle_dm_btn.emoji = ENABLE if dm_reinvite else DISABLE
        self.deactivate_btn.disabled = not armed

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        perms = getattr(interaction.user, "guild_permissions", None)
        if perms and (perms.administrator or perms.manage_guild):
            return True
        await interaction.response.send_message(
            f"{DENIED} **Insufficient Permissions:** You need **Manage Server** (`manage_guild`) to control Honeypot.",
            ephemeral=True,
        )
        return False

    @discord.ui.button(label="DM Invite: OFF", style=discord.ButtonStyle.secondary, emoji=DISABLE)
    async def toggle_dm_btn(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        cfg = await self.cog.db.get_config(self.guild_id)
        cfg.dm_reinvite = not cfg.dm_reinvite
        await self.cog.db.save_config(cfg)
        await self.cog._refresh_trap_message(interaction.guild, cfg=cfg, immediate=True)
        self._sync_button_states(armed=cfg.is_armed, dm_reinvite=cfg.dm_reinvite)
        incidents = await self.cog.db.get_recent_incidents(self.guild_id, limit=5)
        await interaction.response.edit_message(
            embed=build_honeypot_status_embed(interaction.guild, cfg, incidents),
            view=self,
        )

    @discord.ui.button(label="Cycle Action", style=discord.ButtonStyle.primary, emoji=XYPHERHAMMER)
    async def cycle_action_btn(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        cfg = await self.cog.db.get_config(self.guild_id)
        idx = VALID_ACTIONS.index(cfg.action) if cfg.action in VALID_ACTIONS else 0
        cfg.action = VALID_ACTIONS[(idx + 1) % len(VALID_ACTIONS)]
        await self.cog.db.save_config(cfg)
        await self.cog._refresh_trap_message(interaction.guild, cfg=cfg, immediate=True)
        self._sync_button_states(armed=cfg.is_armed, dm_reinvite=cfg.dm_reinvite)
        incidents = await self.cog.db.get_recent_incidents(self.guild_id, limit=5)
        await interaction.response.edit_message(
            embed=build_honeypot_status_embed(interaction.guild, cfg, incidents),
            view=self,
        )

    @discord.ui.button(label="Preview Trap", style=discord.ButtonStyle.secondary, emoji=ZSAFE)
    async def preview_btn(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        cfg = await self.cog.db.get_config(self.guild_id)
        trap_embed = build_honeypot_embed(interaction.guild, cfg)
        sample_invite = (
            (cfg.custom_invite_url or "https://discord.gg/example-recovery")
            if (cfg.action == "ban" and cfg.dm_reinvite)
            else None
        )
        dm_embed = build_honeypot_dm_embed(
            interaction.guild,
            cfg,
            action_taken=cfg.action,
            unbanned=bool(cfg.action == "ban" and cfg.dm_reinvite),
            invite_url=sample_invite,
        )
        await interaction.response.send_message(
            content=f"{INFO} **Honeypot Dry-Run Preview** (Trap Embed + Offender DM):",
            embeds=[trap_embed, dm_embed],
            ephemeral=True,
        )

    @discord.ui.button(label="Deactivate & Delete", style=discord.ButtonStyle.danger, emoji=DELETE_ALT1)
    async def deactivate_btn(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        embed, _ = await self.cog._perform_deactivate(interaction.guild, actor=interaction.user)
        cfg = await self.cog.db.get_config(self.guild_id)
        self._sync_button_states(armed=cfg.is_armed, dm_reinvite=cfg.dm_reinvite)
        await interaction.response.edit_message(embed=embed, view=self)


# ── Main Honeypot Cog ──────────────────────────────────────────────

class Honeypot(commands.Cog):
    """Automated Honeypot Security Trap Cog (/honeypot activate & deactivate, Auto-Ban, Invite DM, Logs & Panel)."""

    def __init__(self, bot: Any, db_path: str = "db/honeypot.db"):
        self.bot = bot
        self.db = HoneypotDatabase(db_path=db_path)
        self._recent_triggers: Dict[Tuple[int, int], float] = {}
        self._refresh_pending: Set[int] = set()
        self._refresh_tasks: Set[asyncio.Task] = set()
        self._last_edit: Dict[int, float] = {}

    async def cog_load(self) -> None:
        await self.db.initialize()

    async def cog_unload(self) -> None:
        for task in list(self._refresh_tasks):
            task.cancel()
        self._refresh_tasks.clear()
        await self.db.close()

    async def cog_command_error(self, ctx: commands.Context, error: commands.CommandError) -> None:
        orig = getattr(error, "original", error)
        cmd_name = ctx.command.qualified_name if ctx.command else "honeypot"
        prefix = getattr(ctx, "clean_prefix", "/") or "/"

        if isinstance(orig, commands.MissingPermissions):
            missing = format_permission_list(orig.missing_permissions)
            embed = discord.Embed(
                title=f"{DENIED} Insufficient Permissions",
                description=(
                    f"{ZWARNING} You don't have enough permissions to run `{cmd_name}`.\n"
                    f"{ZARROW} **Missing Permission(s):** {missing}\n\n"
                    f"{HEADMOD} Ask a server administrator to grant you these permissions."
                ),
                color=0xF59E0B,
                timestamp=discord.utils.utcnow(),
            )
            embed.set_footer(text="Xypher Security • Permission Guard")
            await ctx.send(embed=embed)
            return

        if isinstance(orig, commands.BotMissingPermissions):
            missing = format_permission_list(orig.missing_permissions)
            embed = discord.Embed(
                title=f"{CROSS} Bot Missing Permissions",
                description=(
                    f"{ZWARNING} I need the following Discord permission(s) to run `{cmd_name}`:\n"
                    f"{ZARROW} **Missing Bot Permission(s):** {missing}\n\n"
                    f"{ZSETTINGS} Update my role permissions in Server Settings and try again."
                ),
                color=0xEF4444,
                timestamp=discord.utils.utcnow(),
            )
            embed.set_footer(text="Xypher Security • Permission Guard")
            await ctx.send(embed=embed)
            return

        if isinstance(orig, commands.MissingRequiredArgument):
            param_name = orig.param.name
            sig = ctx.command.signature if ctx.command else ""
            usage = f"`{prefix}{cmd_name} {sig}`".strip()
            extra_tip = ""
            if cmd_name == "honeypot set":
                extra_tip = (
                    f"\n\n{ZROCKET} **Tip:** Want Xypher to auto-create `{HONEYPOT_CHANNEL_NAME}` at the top of your server? "
                    f"Just run **`{prefix}honeypot activate`**!"
                )
            embed = discord.Embed(
                title=f"{ZWARNING} Missing Required Argument",
                description=(
                    f"{CROSS} Missing required parameter: **`{param_name}`**\n"
                    f"{ZARROW} **Usage:** {usage}{extra_tip}"
                ),
                color=0xF59E0B,
                timestamp=discord.utils.utcnow(),
            )
            embed.set_footer(text="Xypher Security • Honeypot Command Help")
            await ctx.send(embed=embed)
            return

        if isinstance(orig, (commands.ChannelNotFound, commands.RoleNotFound, commands.BadArgument)):
            sig = ctx.command.signature if ctx.command else ""
            embed = discord.Embed(
                title=f"{CROSS} Invalid Argument",
                description=(
                    f"{ZWARNING} {orig}\n"
                    f"{ZARROW} **Usage:** `{prefix}{cmd_name} {sig}`"
                ),
                color=0xEF4444,
                timestamp=discord.utils.utcnow(),
            )
            embed.set_footer(text="Xypher Security • Honeypot Command Help")
            await ctx.send(embed=embed)
            return

        if isinstance(orig, commands.NoPrivateMessage):
            await ctx.send(f"{DENIED} `{cmd_name}` can only be used inside a Discord server.")
            return

        if isinstance(orig, commands.CommandOnCooldown):
            await ctx.send(f"{TIMER} Slow down! Try `{cmd_name}` again in `{orig.retry_after:.1f}s`.")
            return

        if isinstance(orig, commands.CheckFailure):
            await ctx.send(f"{DENIED} You don't meet the requirements to run `{cmd_name}`.")
            return

        logger.error("Unhandled error in Honeypot command '%s': %s", cmd_name, orig, exc_info=orig)
        await ctx.send(
            embed=discord.Embed(
                title=f"{CROSS} Command Error",
                description=f"{ZWARNING} Something went wrong while running `{cmd_name}`. Please try again.",
                color=0xEF4444,
            )
        )

    async def _create_recovery_invite(self, guild: Any, cfg: HoneypotConfig) -> Optional[str]:
        """Return custom invite URL or generate a fresh single-use 24h invite from a safe non-trap channel."""
        if cfg.custom_invite_url:
            return cfg.custom_invite_url

        me = getattr(guild, "me", None)
        candidates: List[Any] = []
        sys_ch = getattr(guild, "system_channel", None)
        if sys_ch is not None and getattr(sys_ch, "id", None) != cfg.channel_id:
            candidates.append(sys_ch)
        for ch in getattr(guild, "text_channels", None) or getattr(guild, "channels", []):
            if getattr(ch, "id", None) == cfg.channel_id:
                continue
            if hasattr(ch, "create_invite") and ch not in candidates:
                candidates.append(ch)

        for ch in candidates[:8]:
            if me is not None and callable(getattr(ch, "permissions_for", None)):
                try:
                    perms = ch.permissions_for(me)
                    if isinstance(perms, discord.Permissions) and not perms.create_instant_invite:
                        continue
                except Exception:
                    pass
            try:
                inv = await ch.create_invite(
                    max_age=86400,
                    max_uses=1,
                    unique=True,
                    reason="Xypher Honeypot recovery invite (DM auto-unban enabled)",
                )
                url = getattr(inv, "url", None)
                if url:
                    return str(url)
            except (discord.Forbidden, discord.HTTPException):
                continue
        return None

    async def _refresh_trap_message(self, guild: Any, cfg: Optional[HoneypotConfig] = None, immediate: bool = False) -> None:
        """Update the trap embed & counter button (debounced to at most once every 5s during raids)."""
        if guild is None:
            return
        if not immediate and guild.id in self._refresh_pending:
            return
        if not immediate:
            self._refresh_pending.add(guild.id)
        try:
            if not immediate:
                wait = HONEYPOT_REFRESH_INTERVAL - (time.monotonic() - self._last_edit.get(guild.id, 0.0))
                if wait > 0:
                    await asyncio.sleep(wait)
            live_cfg = cfg or await self.db.get_config(guild.id)
            if not live_cfg.channel_id or not live_cfg.message_id:
                return
            channel = guild.get_channel(int(live_cfg.channel_id))
            if channel is None:
                return
            _, _, noun = _action_summary(live_cfg)
            embed = build_honeypot_embed(guild, live_cfg)
            view = HoneypotCounterView(live_cfg.caught_count, noun=noun)
            try:
                if hasattr(channel, "get_partial_message"):
                    await channel.get_partial_message(int(live_cfg.message_id)).edit(embed=embed, view=view)
                elif hasattr(channel, "fetch_message"):
                    msg = await channel.fetch_message(int(live_cfg.message_id))
                    await msg.edit(embed=embed, view=view)
            except (discord.Forbidden, discord.HTTPException):
                pass
            self._last_edit[guild.id] = time.monotonic()
        finally:
            self._refresh_pending.discard(guild.id)

    async def _send_log_embed(
        self,
        guild: Any,
        cfg: HoneypotConfig,
        member: Any,
        content_snippet: str,
        action_taken: str,
        punished: bool,
        unbanned: bool,
        dm_sent: bool,
        invite_url: Optional[str],
        error_note: Optional[str] = None,
    ) -> None:
        if not cfg.log_channel_id:
            return
        log_ch = guild.get_channel(int(cfg.log_channel_id))
        if log_ch is None or not hasattr(log_ch, "send"):
            return

        status_bits = [f"{XYPHERHAMMER} Action: `{action_taken.upper()}` ({TICK if punished else CROSS})"]
        if unbanned:
            status_bits.append(f"{UNLOCK} Auto-Unbanned: `YES`")
        status_bits.append(f"{INFO} DM Sent: `{'YES' if dm_sent else 'NO'}`")
        if invite_url:
            status_bits.append(f"{XYPHERLINKS} Recovery Invite: `YES`")

        embed = discord.Embed(
            title=f"{_37496ALERT} Honeypot Triggered — {getattr(member, 'display_name', str(member))}",
            description=(
                f"{ZARROW} **Member:** {getattr(member, 'mention', str(member))} (`{getattr(member, 'id', 0)}`)\n"
                f"{CHANNEL} **Trap Channel:** <#{cfg.channel_id}>\n"
                f"{ZSAFE} **Outcome:** {' • '.join(status_bits)}"
            ),
            color=0x10B981 if punished else 0xEF4444,
            timestamp=discord.utils.utcnow(),
        )
        safe_snip = redact_secrets(content_snippet or "*[no text / attachment only]*")[:500]
        embed.add_field(name=f"{DELETE_ALT1} Deleted Message", value=f"```\n{safe_snip}\n```", inline=False)
        if error_note:
            embed.add_field(name=f"{ZWARNING} Notice", value=error_note[:500], inline=False)
        embed.set_footer(text=f"Total Caught: {cfg.caught_count} • Xypher Honeypot Security")
        try:
            await log_ch.send(embed=embed)
        except (discord.Forbidden, discord.HTTPException):
            pass

    async def _perform_deactivate(self, guild: Any, actor: Any) -> Tuple[discord.Embed, bool]:
        """Core deactivate flow: turns off honeypot system AND deletes the honeypot channel."""
        cfg = await self.db.get_config(guild.id)
        target_channel = guild.get_channel(int(cfg.channel_id)) if cfg.channel_id else None

        # Also check for an orphaned 🍯-honeypot channel if DB wasn't pointing to one
        if target_channel is None and not cfg.channel_id:
            for ch in getattr(guild, "text_channels", None) or getattr(guild, "channels", []):
                if getattr(ch, "name", "") == HONEYPOT_CHANNEL_NAME:
                    target_channel = ch
                    break

        if not cfg.channel_id and target_channel is None:
            return (
                discord.Embed(
                    title=f"{INFO} Honeypot Already Inactive",
                    description=(
                        f"{DISABLE} There is no active honeypot trap or `{HONEYPOT_CHANNEL_NAME}` channel in this server.\n"
                        f"{ZARROW} Run `/honeypot activate` to automatically create `{HONEYPOT_CHANNEL_NAME}` at the top and arm protection!"
                    ),
                    color=0x5865F2,
                    timestamp=discord.utils.utcnow(),
                ),
                False,
            )

        old_ch_id = cfg.channel_id or getattr(target_channel, "id", None)
        old_ch_name = getattr(target_channel, "name", None) or f"channel-{old_ch_id}"

        # Always turn off the honeypot system in DB first
        cfg.channel_id = None
        cfg.message_id = None
        await self.db.save_config(cfg)

        deleted_ok = False
        delete_note = ""
        if target_channel is not None:
            me = getattr(guild, "me", None)
            guild_perms = getattr(me, "guild_permissions", None) if me else None
            ch_perms = target_channel.permissions_for(me) if (me and callable(getattr(target_channel, "permissions_for", None))) else None
            can_delete = True
            if isinstance(guild_perms, discord.Permissions) and not (guild_perms.administrator or guild_perms.manage_channels):
                if isinstance(ch_perms, discord.Permissions) and not ch_perms.manage_channels:
                    can_delete = False
            if not can_delete:
                delete_note = (
                    f"{ZWARNING} Honeypot system is now **OFF**, but I lacked **Manage Channels** (`manage_channels`) "
                    f"to delete `#{old_ch_name}`. Please delete it manually or grant me `Manage Channels`."
                )
            else:
                try:
                    await target_channel.delete(reason=f"Xypher Honeypot deactivated by {actor}")
                    deleted_ok = True
                    delete_note = f"{DELETE_ALT1} Removed trap channel **`#{old_ch_name}`** cleanly."
                except discord.NotFound:
                    deleted_ok = True
                    delete_note = f"{DELETE_ALT1} Trap channel **`#{old_ch_name}`** was already removed."
                except (discord.Forbidden, discord.HTTPException) as exc:
                    delete_note = f"{ZWARNING} Honeypot system is **OFF**, but deleting `#{old_ch_name}` failed: `{exc}`"
        else:
            delete_note = f"{INFO} Stored trap channel (`{old_ch_id}`) was already missing — config cleared cleanly."

        embed = discord.Embed(
            title=f"{DISABLE} Honeypot Deactivated",
            description=(
                f"{TICK} **Honeypot security trap system is now `OFF`.**\n"
                f"{delete_note}\n\n"
                f"{ZARROW} Want to re-enable protection anytime? Run **`/honeypot activate`**."
            ),
            color=0x10B981 if deleted_ok or target_channel is None else 0xF59E0B,
            timestamp=discord.utils.utcnow(),
        )
        embed.set_footer(text=f"{guild.name} Security • Xypher Honeypot")
        return embed, deleted_ok

    async def handle_honeypot_message(self, message: Any) -> bool:
        """Core trap handler called on every guild message. Returns True if message was in trap channel."""
        guild = getattr(message, "guild", None)
        author = getattr(message, "author", None)
        channel = getattr(message, "channel", None)
        if guild is None or author is None or channel is None:
            return False
        if getattr(author, "bot", False):
            return False

        cfg = await self.db.get_config(guild.id)
        if not cfg.channel_id or getattr(channel, "id", None) != cfg.channel_id:
            return False

        if is_honeypot_exempt(guild, author, cfg):
            return False

        # Delete the offending message immediately
        try:
            await message.delete()
        except (discord.Forbidden, discord.HTTPException):
            pass

        # 60-second dedup guard so multi-message spam bursts only punish/DM/log once
        dedup_key = (guild.id, author.id)
        now = time.monotonic()
        if now - self._recent_triggers.get(dedup_key, 0.0) < HONEYPOT_DEDUP_SECONDS:
            return True
        self._recent_triggers[dedup_key] = now

        # Check bot hierarchy & permission BEFORE sending DM so we never send a misleading DM
        me = getattr(guild, "me", None)
        bot_perms = getattr(me, "guild_permissions", None) if me is not None else None
        bot_top = getattr(getattr(me, "top_role", None), "position", -1)
        member_top = getattr(getattr(author, "top_role", None), "position", -1)
        hierarchy_ok = (me is not None) and (bot_top > member_top)

        can_punish = False
        error_note: Optional[str] = None
        if cfg.action == "ban":
            if not hierarchy_ok:
                error_note = "Bot role must be above the offender's highest role to ban."
            elif bot_perms is not None and not (getattr(bot_perms, "administrator", False) or getattr(bot_perms, "ban_members", False)):
                error_note = "Bot lacks **Ban Members** (`ban_members`) permission."
            else:
                can_punish = True
        elif cfg.action == "kick":
            if not hierarchy_ok:
                error_note = "Bot role must be above the offender's highest role to kick."
            elif bot_perms is not None and not (getattr(bot_perms, "administrator", False) or getattr(bot_perms, "kick_members", False)):
                error_note = "Bot lacks **Kick Members** (`kick_members`) permission."
            else:
                can_punish = True
        else:  # timeout
            if not hierarchy_ok:
                error_note = "Bot role must be above the offender's highest role to time out."
            elif bot_perms is not None and not (getattr(bot_perms, "administrator", False) or getattr(bot_perms, "moderate_members", False)):
                error_note = "Bot lacks **Timeout Members** (`moderate_members`) permission."
            else:
                can_punish = True

        # Prepare recovery invite ONLY when action == "ban" AND /honeypot dm on is enabled!
        will_unban_reinvite = bool(can_punish and cfg.action == "ban" and cfg.dm_reinvite)
        invite_url: Optional[str] = None
        if will_unban_reinvite:
            invite_url = await self._create_recovery_invite(guild, cfg)

        # IMPORTANT: Send DM *before* ban/kick so Discord allows delivery while sharing a mutual server!
        dm_sent = False
        if can_punish:
            dm_embed = build_honeypot_dm_embed(
                guild=guild,
                cfg=cfg,
                action_taken=cfg.action,
                unbanned=will_unban_reinvite,
                invite_url=invite_url,
            )
            dm_view = HoneypotRejoinView(guild.name, invite_url) if invite_url else None
            try:
                if dm_view is not None:
                    await author.send(embed=dm_embed, view=dm_view)
                else:
                    await author.send(embed=dm_embed)
                dm_sent = True
            except (discord.Forbidden, discord.HTTPException):
                dm_sent = False

        # Execute the configured punishment
        punished = False
        unbanned = False
        if can_punish:
            try:
                if cfg.action == "ban":
                    purge_secs = max(0, min(int(cfg.purge_hours) * 3600, 604800))
                    try:
                        await guild.ban(
                            author,
                            reason="Triggered Xypher honeypot security trap channel",
                            delete_message_seconds=purge_secs,
                        )
                    except TypeError:
                        await author.ban(reason="Triggered Xypher honeypot security trap channel")
                    punished = True

                    # If `/honeypot dm on` is enabled, immediately unban so the user can rejoin via invite!
                    if cfg.dm_reinvite:
                        try:
                            await guild.unban(
                                author,
                                reason="Xypher honeypot auto-unban (DM recovery invite enabled)",
                            )
                            unbanned = True
                        except (discord.Forbidden, discord.HTTPException) as unban_exc:
                            error_note = f"Banned user, but auto-unban failed: {unban_exc}"
                elif cfg.action == "kick":
                    await guild.kick(author, reason="Triggered Xypher honeypot security trap channel")
                    punished = True
                else:
                    await author.timeout(HONEYPOT_TIMEOUT, reason="Triggered Xypher honeypot security trap channel")
                    punished = True
            except (discord.Forbidden, discord.HTTPException) as exc:
                error_note = f"Honeypot could not execute `{cfg.action}` on `{author}`: {exc}"
                logger.warning("Honeypot punishment failed in guild=%s: %s", guild.id, exc)

        if punished:
            cfg.caught_count += 1
            await self.db.save_config(cfg)

        snippet = str(getattr(message, "content", "") or "")
        await self.db.record_incident(
            guild_id=guild.id,
            user_id=author.id,
            username=str(author),
            action_taken=cfg.action if punished else f"{cfg.action}_failed",
            unbanned=unbanned,
            dm_sent=dm_sent,
            invite_sent=bool(dm_sent and invite_url),
            snippet=snippet,
        )

        await self._send_log_embed(
            guild=guild,
            cfg=cfg,
            member=author,
            content_snippet=snippet,
            action_taken=cfg.action,
            punished=punished,
            unbanned=unbanned,
            dm_sent=dm_sent,
            invite_url=invite_url,
            error_note=error_note,
        )

        # Schedule debounced counter update without blocking on_message
        task = asyncio.create_task(self._refresh_trap_message(guild))
        self._refresh_tasks.add(task)
        task.add_done_callback(self._refresh_tasks.discard)
        return True

    @commands.Cog.listener("on_message")
    async def on_honeypot_message(self, message: discord.Message) -> None:
        if message.guild is None or message.author.bot:
            return
        try:
            await self.handle_honeypot_message(message)
        except Exception as exc:
            logger.error("Unexpected error in honeypot listener: %s", exc)

    @commands.Cog.listener("on_guild_channel_delete")
    async def on_honeypot_channel_delete(self, channel: discord.abc.GuildChannel) -> None:
        """Auto-disarm Honeypot in DB if someone manually deletes the active trap channel."""
        guild = getattr(channel, "guild", None)
        if guild is None:
            return
        try:
            cfg = await self.db.get_config(guild.id)
            if cfg.channel_id and cfg.channel_id == getattr(channel, "id", None):
                cfg.channel_id = None
                cfg.message_id = None
                await self.db.save_config(cfg)
                logger.info("Honeypot auto-disarmed in guild=%s because channel=%s was deleted.", guild.id, channel.id)
        except Exception as exc:
            logger.warning("Failed to auto-disarm honeypot after channel delete: %s", exc)

    # ── Hybrid Command Suite (/honeypot & ?honeypot) ───────────────

    @commands.hybrid_group(
        name="honeypot",
        aliases=["trap"],
        invoke_without_command=True,
        description="Automated honeypot trap channel to catch spam bots & hacked accounts",
    )
    @commands.guild_only()
    @commands.has_permissions(manage_guild=True)
    async def honeypot(self, ctx: commands.Context) -> None:
        """Honeypot Security Hub with Interactive Control Panel."""
        cfg = await self.db.get_config(ctx.guild.id)
        armed_str = f"{ENABLE} Armed in <#{cfg.channel_id}>" if cfg.is_armed else f"{DISABLE} Disarmed"
        dm_str = f"{ENABLE} ON (ban {ZARROW} purge {ZARROW} unban + invite DM)" if cfg.dm_reinvite else f"{DISABLE} OFF (default)"
        embed = discord.Embed(
            title=f"{_37496ALERT} Xypher Honeypot Security Trap",
            description=(
                f"{ZSAFE} **Status:** {armed_str}\n"
                f"{XYPHERHAMMER} **Action:** `{cfg.action.upper()}` (`{cfg.purge_hours}h` purge) • "
                f"{XYPHERLINKS} **DM Invite:** {dm_str}\n\n"
                f"{ARROWRED} **Quick One-Click Setup:**\n"
                f"> {ZROCKET} `/honeypot activate` — Auto-create `{HONEYPOT_CHANNEL_NAME}` at the **top** & arm it!\n"
                f"> {DELETE_ALT1} `/honeypot deactivate` — Turn **OFF** honeypot & **delete** the trap channel\n\n"
                f"{ZSETTINGS} **All Commands:**\n"
                f"> {CHANNEL} `/honeypot set #channel` — Arm an existing channel as the trap\n"
                f"> {DISABLE} `/honeypot off` — Disarm without deleting the channel\n"
                f"> {XYPHERLINKS} `/honeypot dm <on|off>` — Toggle auto-unban + server invite DM *(default: **OFF**)*\n"
                f"> {XYPHERHAMMER} `/honeypot action <ban|timeout|kick>` — Choose punishment *(default: **ban**)*\n"
                f"> {REDRULESBOOK} `/honeypot log [#channel]` — Set staff mod-log channel for alerts\n"
                f"> {LOCK} `/honeypot exempt <add|remove|list> [@role]` — Manage exempt roles\n"
                f"> {TIMER} `/honeypot purge-hours <0-168>` — Hours of spam deleted on ban *(default: 24)*\n"
                f"> {THUNDER} `/honeypot invite <url|auto>` — Custom invite link or auto 1-use invite\n"
                f"> {INFO} `/honeypot status` • `/honeypot test` • `/honeypot reset`"
            ),
            color=0xEF4444 if cfg.is_armed else 0x5865F2,
            timestamp=discord.utils.utcnow(),
        )
        embed.set_footer(text="Xypher Security • Honeypot Anti-Spam Protection")
        view = HoneypotControlView(self, ctx.guild.id, armed=cfg.is_armed, dm_reinvite=cfg.dm_reinvite)
        await ctx.send(embed=embed, view=view)

    @honeypot.command(
        name="activate",
        aliases=["enable", "start", "setup"],
        description="Create 🍯-honeypot at the very top of the server and arm the honeypot trap",
    )
    @commands.guild_only()
    @commands.has_permissions(manage_guild=True)
    async def honeypot_activate(self, ctx: commands.Context) -> None:
        """One-click activate: creates 🍯-honeypot at position 0 (top of server), arms it & posts the trap embed."""
        cfg = await self.db.get_config(ctx.guild.id)

        # If already armed AND that channel still exists, inform staff cleanly
        if cfg.channel_id:
            existing = ctx.guild.get_channel(int(cfg.channel_id))
            if existing is not None:
                embed = discord.Embed(
                    title=f"{INFO} Honeypot Is Already Active",
                    description=(
                        f"{ENABLE} Your honeypot trap is already armed in {existing.mention}.\n"
                        f"{ZARROW} Use `/honeypot status` to view live stats or `/honeypot deactivate` to turn it off and remove the channel."
                    ),
                    color=0x5865F2,
                    timestamp=discord.utils.utcnow(),
                )
                embed.set_footer(text="Xypher Security • Honeypot")
                await ctx.send(embed=embed)
                return

        # Verify required bot permissions upfront
        me = ctx.guild.me
        guild_perms = me.guild_permissions if me else discord.Permissions.none()
        missing: List[str] = []
        if not guild_perms.administrator:
            if not guild_perms.manage_channels:
                missing.append("manage_channels")
            if not guild_perms.send_messages:
                missing.append("send_messages")
            if not guild_perms.embed_links:
                missing.append("embed_links")
            if not guild_perms.manage_messages:
                missing.append("manage_messages")
            if cfg.action == "ban" and not guild_perms.ban_members:
                missing.append("ban_members")
            elif cfg.action == "kick" and not guild_perms.kick_members:
                missing.append("kick_members")
            elif cfg.action == "timeout" and not guild_perms.moderate_members:
                missing.append("moderate_members")

        if missing:
            await ctx.send(
                embed=discord.Embed(
                    title=f"{CROSS} Bot Missing Permissions",
                    description=(
                        f"{ZWARNING} I cannot activate the honeypot trap until you grant me:\n"
                        f"{ZARROW} **Missing Permission(s):** {format_permission_list(missing)}"
                    ),
                    color=0xEF4444,
                    timestamp=discord.utils.utcnow(),
                )
            )
            return

        # Build clean overwrites: everyone can view & type (to trap bots), no reactions/threads; bot has full control
        overwrites: Dict[Any, discord.PermissionOverwrite] = {}
        default_role = getattr(ctx.guild, "default_role", None)
        if default_role is not None:
            overwrites[default_role] = discord.PermissionOverwrite(
                view_channel=True,
                send_messages=True,
                read_message_history=True,
                add_reactions=False,
                create_public_threads=False,
                create_private_threads=False,
            )
        if me is not None:
            overwrites[me] = discord.PermissionOverwrite(
                view_channel=True,
                send_messages=True,
                embed_links=True,
                manage_messages=True,
                read_message_history=True,
                manage_channels=True,
            )

        # Create 🍯-honeypot at the very top of the server (position=0, no category)
        try:
            channel = await ctx.guild.create_text_channel(
                name=HONEYPOT_CHANNEL_NAME,
                position=0,
                category=None,
                topic=HONEYPOT_CHANNEL_TOPIC,
                overwrites=overwrites,
                reason=f"Xypher Honeypot activated by {ctx.author}",
            )
            # Double-ensure top position 0 in case Discord placed it below other uncategorized channels
            if getattr(channel, "position", 0) != 0 and hasattr(channel, "edit"):
                try:
                    await channel.edit(position=0, reason="Move Xypher Honeypot channel to top of server")
                except (discord.Forbidden, discord.HTTPException):
                    pass
        except (discord.Forbidden, discord.HTTPException) as exc:
            await ctx.send(
                embed=discord.Embed(
                    title=f"{CROSS} Failed to Create Trap Channel",
                    description=f"{ZWARNING} Couldn't create `{HONEYPOT_CHANNEL_NAME}`: `{exc}`",
                    color=0xEF4444,
                )
            )
            return

        _, _, noun = _action_summary(cfg)
        try:
            sent = await channel.send(
                embed=build_honeypot_embed(ctx.guild, cfg),
                view=HoneypotCounterView(cfg.caught_count, noun=noun),
            )
        except (discord.Forbidden, discord.HTTPException) as exc:
            await ctx.send(f"{CROSS} Created {channel.mention}, but couldn't post the trap embed: `{exc}`")
            return

        cfg.channel_id = channel.id
        cfg.message_id = sent.id
        await self.db.save_config(cfg)

        dm_note = (
            f"{ENABLE} **ON** *(ban {ZARROW} purge {ZARROW} unban + invite DM)*"
            if cfg.dm_reinvite
            else f"{DISABLE} **OFF** *(enable anytime with `/honeypot dm on`)*"
        )
        embed = discord.Embed(
            title=f"{TADAA} Honeypot Activated & Armed!",
            description=(
                f"{TICK} Created {channel.mention} (`{HONEYPOT_CHANNEL_NAME}`) at the **very top** of **{ctx.guild.name}** "
                f"and armed the automated security trap!\n\n"
                f"{CHANNEL} **Trap Channel:** {channel.mention} *(Position #1 — Top)*\n"
                f"{XYPHERHAMMER} **Punishment:** `{cfg.action.upper()}` (`{cfg.purge_hours}h` spam purge)\n"
                f"{XYPHERLINKS} **DM Auto-Unban Invite:** {dm_note}\n"
                f"{HEADMOD} **Staff Immune:** Admins & Moderators are automatically exempt\n\n"
                f"{ZARROW} Run **`/honeypot deactivate`** anytime to turn it off and remove `{HONEYPOT_CHANNEL_NAME}`."
            ),
            color=0x10B981,
            timestamp=discord.utils.utcnow(),
        )
        embed.set_footer(text=f"{ctx.guild.name} Security • Xypher Automated Honeypot")
        view = HoneypotControlView(self, ctx.guild.id, armed=True, dm_reinvite=cfg.dm_reinvite)
        await ctx.send(embed=embed, view=view)

    @honeypot.command(
        name="deactivate",
        aliases=["destroy", "uninstall"],
        description="Turn off the honeypot system and delete the honeypot channel",
    )
    @commands.guild_only()
    @commands.has_permissions(manage_guild=True)
    async def honeypot_deactivate(self, ctx: commands.Context) -> None:
        """Turn off the honeypot security system and delete the honeypot trap channel."""
        embed, _ = await self._perform_deactivate(ctx.guild, actor=ctx.author)
        await ctx.send(embed=embed)

    @honeypot.command(name="set", description="Arm an existing channel as the honeypot trap and post the warning embed")
    @app_commands.describe(channel="Text channel to arm as the security trap")
    @commands.guild_only()
    @commands.has_permissions(manage_guild=True)
    async def honeypot_set(self, ctx: commands.Context, channel: discord.TextChannel) -> None:
        """Arm an existing trap channel and verify all required bot permissions upfront."""
        ai_cog = self.bot.get_cog("AI") if hasattr(self.bot, "get_cog") else None
        if ai_cog is not None and getattr(ai_cog, "chatbot_channels", {}).get(ctx.guild.id) == channel.id:
            await ctx.send(f"{CROSS} Pick another channel — {channel.mention} is the active AI chat channel.")
            return

        cfg = await self.db.get_config(ctx.guild.id)
        me = ctx.guild.me
        ch_perms = channel.permissions_for(me) if me else discord.Permissions.none()
        guild_perms = me.guild_permissions if me else discord.Permissions.none()
        missing: List[str] = []
        if not ch_perms.send_messages:
            missing.append("send_messages")
        if not ch_perms.embed_links:
            missing.append("embed_links")
        if not ch_perms.manage_messages:
            missing.append("manage_messages")
        if cfg.action == "ban" and not guild_perms.ban_members:
            missing.append("ban_members")
        elif cfg.action == "kick" and not guild_perms.kick_members:
            missing.append("kick_members")
        elif cfg.action == "timeout" and not guild_perms.moderate_members:
            missing.append("moderate_members")

        if missing:
            await ctx.send(
                embed=discord.Embed(
                    title=f"{CROSS} Bot Missing Permissions",
                    description=(
                        f"{ZWARNING} I cannot arm {channel.mention} until you grant me:\n"
                        f"{ZARROW} **Missing:** {format_permission_list(missing)}"
                    ),
                    color=0xEF4444,
                )
            )
            return

        _, _, noun = _action_summary(cfg)
        try:
            sent = await channel.send(
                embed=build_honeypot_embed(ctx.guild, cfg),
                view=HoneypotCounterView(cfg.caught_count, noun=noun),
            )
        except discord.HTTPException as exc:
            await ctx.send(f"{CROSS} Couldn't post trap message in {channel.mention}: `{exc}`")
            return

        cfg.channel_id = channel.id
        cfg.message_id = sent.id
        await self.db.save_config(cfg)

        dm_note = (
            f"{ENABLE} Auto-Unban + Recovery Invite DM is **ON**."
            if cfg.dm_reinvite
            else f"{DISABLE} Auto-Unban + Recovery Invite DM is **OFF** (enable with `/honeypot dm on`)."
        )
        embed = discord.Embed(
            title=f"{TICK} Honeypot Armed",
            description=(
                f"{ZSAFE} {channel.mention} is now an active **security trap**.\n"
                f"{XYPHERHAMMER} **Punishment:** `{cfg.action.upper()}` (`{cfg.purge_hours}h` spam purge)\n"
                f"{XYPHERLINKS} **Recovery DM:** {dm_note}"
            ),
            color=0x10B981,
            timestamp=discord.utils.utcnow(),
        )
        embed.set_footer(text=f"{ctx.guild.name} Security • Xypher Honeypot")
        await ctx.send(embed=embed)

    @honeypot.command(name="off", aliases=["disable", "disarm"], description="Disarm the active honeypot trap without deleting the channel")
    @commands.guild_only()
    @commands.has_permissions(manage_guild=True)
    async def honeypot_off(self, ctx: commands.Context) -> None:
        cfg = await self.db.get_config(ctx.guild.id)
        if not cfg.channel_id:
            await ctx.send(f"{INFO} There is no active honeypot trap in this server.")
            return
        old_ch = cfg.channel_id
        cfg.channel_id = None
        cfg.message_id = None
        await self.db.save_config(cfg)
        await ctx.send(
            embed=discord.Embed(
                title=f"{DISABLE} Honeypot Disarmed",
                description=(
                    f"{TICK} Honeypot disarmed for <#{old_ch}>. Typing there will no longer trigger any action.\n"
                    f"{ZARROW} Want to also delete the channel next time? Use **`/honeypot deactivate`**."
                ),
                color=0x5865F2,
                timestamp=discord.utils.utcnow(),
            )
        )

    @honeypot.command(
        name="dm",
        description="Toggle auto-unban + server invite DM when someone is banned by the honeypot (default: off)",
    )
    @app_commands.describe(mode="on or off (default: off)")
    @app_commands.choices(
        mode=[
            app_commands.Choice(name="on — Ban, purge spam, auto-unban & DM server invite link", value="on"),
            app_commands.Choice(name="off — Stay banned (default)", value="off"),
        ]
    )
    @commands.guild_only()
    @commands.has_permissions(manage_guild=True)
    async def honeypot_dm(self, ctx: commands.Context, mode: str) -> None:
        """Enable or disable auto-unban + server invite link DM recovery mode (default: OFF)."""
        val = mode.strip().lower()
        if val not in ("on", "off", "enable", "disable", "true", "false"):
            await ctx.send(f"{INFO} Usage: `/honeypot dm on` or `/honeypot dm off` (default is **off**).")
            return
        enabled = val in ("on", "enable", "true")

        cfg = await self.db.get_config(ctx.guild.id)
        cfg.dm_reinvite = enabled
        await self.db.save_config(cfg)
        await self._refresh_trap_message(ctx.guild, cfg=cfg, immediate=True)

        if enabled:
            desc = (
                f"{ENABLE} **Honeypot Auto-Unban + Invite DM is now `ON`.**\n\n"
                f"{ARROWRED} **When a non-staff member messages in the trap channel:**\n"
                f"{ZARROW} **1.** {DELETE_ALT1} Their message is deleted immediately\n"
                f"{ZARROW} **2.** {XYPHERLINKS} Xypher sends them a **DM with security recovery steps + a server invite link**\n"
                f"{ZARROW} **3.** {ZBAN} Xypher **bans** them (purging their last `{cfg.purge_hours}h` of spam across the server)\n"
                f"{ZARROW} **4.** {UNLOCK} Xypher **immediately unbans** them so they can rejoin once their account is safe!"
            )
            if cfg.action != "ban":
                desc += f"\n\n{ZWARNING} *Note: Current action is `{cfg.action}`. Run `/honeypot action ban` for the ban + unban + invite flow.*"
            color = 0x10B981
        else:
            desc = (
                f"{DISABLE} **Honeypot Auto-Unban + Invite DM is now `OFF` (default).**\n\n"
                f"{LOCK} Members banned by the trap channel will **remain banned** and will NOT receive an auto-unban or server invite link."
            )
            color = 0x5865F2

        embed = discord.Embed(
            title=f"{ZSETTINGS} Honeypot DM Recovery Updated",
            description=desc,
            color=color,
            timestamp=discord.utils.utcnow(),
        )
        embed.set_footer(text=f"{ctx.guild.name} Security • Xypher Honeypot")
        await ctx.send(embed=embed)

    @honeypot.command(name="action", description="Set punishment action when someone types in the honeypot (ban, timeout, kick)")
    @app_commands.describe(action="ban (default) | timeout (28 days) | kick")
    @app_commands.choices(
        action=[
            app_commands.Choice(name="ban — Ban member & purge recent spam (default)", value="ban"),
            app_commands.Choice(name="timeout — 28-day timeout", value="timeout"),
            app_commands.Choice(name="kick — Kick member from server", value="kick"),
        ]
    )
    @commands.guild_only()
    @commands.has_permissions(manage_guild=True)
    async def honeypot_action(self, ctx: commands.Context, action: str) -> None:
        chosen = action.strip().lower()
        if chosen not in VALID_ACTIONS:
            await ctx.send(f"{CROSS} Valid actions: `ban`, `timeout`, `kick`.")
            return
        cfg = await self.db.get_config(ctx.guild.id)
        cfg.action = chosen
        await self.db.save_config(cfg)
        await self._refresh_trap_message(ctx.guild, cfg=cfg, immediate=True)
        await ctx.send(f"{TICK} {XYPHERHAMMER} Honeypot punishment action set to **`{chosen.upper()}`**.")

    @honeypot.command(name="log", description="Set or disable the staff log channel for honeypot alerts")
    @app_commands.describe(channel="Log channel (omit to disable logging)")
    @commands.guild_only()
    @commands.has_permissions(manage_guild=True)
    async def honeypot_log(self, ctx: commands.Context, channel: Optional[discord.TextChannel] = None) -> None:
        cfg = await self.db.get_config(ctx.guild.id)
        cfg.log_channel_id = channel.id if channel else None
        await self.db.save_config(cfg)
        if channel:
            await ctx.send(f"{TICK} {REDRULESBOOK} Honeypot security logs will now be sent to {channel.mention}.")
        else:
            await ctx.send(f"{DISABLE} Honeypot logging disabled.")

    @honeypot.command(name="purge-hours", aliases=["purgehours"], description="Set how many hours of messages to delete on ban (0-168)")
    @app_commands.describe(hours="Hours of spam to purge across the server (0 = none, 24 = 1 day, 168 = 7 days)")
    @commands.guild_only()
    @commands.has_permissions(manage_guild=True)
    async def honeypot_purge_hours(self, ctx: commands.Context, hours: int) -> None:
        if hours < 0 or hours > 168:
            await ctx.send(f"{CROSS} `hours` must be between **0** and **168** (7 days).")
            return
        cfg = await self.db.get_config(ctx.guild.id)
        cfg.purge_hours = hours
        await self.db.save_config(cfg)
        await self._refresh_trap_message(ctx.guild, cfg=cfg, immediate=True)
        await ctx.send(f"{TICK} {TIMER} Honeypot ban message-purge window set to **`{hours}` hour(s)**.")

    @honeypot.command(name="invite", description="Set a custom server invite link for `/honeypot dm on`, or `auto` for 1-use invites")
    @app_commands.describe(url="Invite URL (https://discord.gg/...) or `auto`")
    @commands.guild_only()
    @commands.has_permissions(manage_guild=True)
    async def honeypot_invite(self, ctx: commands.Context, url: str) -> None:
        clean = url.strip()
        cfg = await self.db.get_config(ctx.guild.id)
        if clean.lower() in ("auto", "default", "clear", "none"):
            cfg.custom_invite_url = None
            await self.db.save_config(cfg)
            await ctx.send(
                f"{TICK} {XYPHERLINKS} Honeypot will now automatically generate a fresh **1-use 24h invite link** when `/honeypot dm on` triggers."
            )
            return
        if not _INVITE_URL_RE.match(clean):
            await ctx.send(f"{CROSS} Provide a valid Discord invite URL (e.g. `https://discord.gg/yourcode`) or `auto`.")
            return
        cfg.custom_invite_url = clean
        await self.db.save_config(cfg)
        await ctx.send(f"{TICK} {XYPHERLINKS} Custom honeypot recovery invite URL saved.")

    @honeypot.command(name="exempt", description="Add, remove, or list roles exempt from the honeypot trap")
    @app_commands.describe(mode="add | remove | list", role="Role to exempt/unexempt")
    @commands.guild_only()
    @commands.has_permissions(manage_guild=True)
    async def honeypot_exempt(self, ctx: commands.Context, mode: str = "list", role: Optional[discord.Role] = None) -> None:
        cfg = await self.db.get_config(ctx.guild.id)
        op = mode.strip().lower()
        if op == "list":
            roles_txt = ", ".join(f"<@&{rid}>" for rid in cfg.exempt_role_ids) or "*None (default staff perms still exempt)*"
            await ctx.send(f"{ZSAFE} **Honeypot Exempt Roles:** {roles_txt}")
            return
        if role is None:
            await ctx.send(f"{CROSS} Please specify a `@role` to `{op}`.")
            return
        if op == "add":
            if role.id not in cfg.exempt_role_ids:
                cfg.exempt_role_ids.append(role.id)
                await self.db.save_config(cfg)
            await ctx.send(f"{TICK} {LOCK} {role.mention} is now **exempt** from the honeypot trap.")
        elif op in ("remove", "del"):
            cfg.exempt_role_ids = [rid for rid in cfg.exempt_role_ids if rid != role.id]
            await self.db.save_config(cfg)
            await ctx.send(f"{TICK} {UNLOCK} Removed {role.mention} from honeypot exemptions.")
        else:
            await ctx.send(f"{INFO} Usage: `/honeypot exempt add @role`, `/honeypot exempt remove @role`, or `/honeypot exempt list`.")

    @honeypot.command(name="status", description="Show honeypot configuration, stats, recent incidents & interactive controls")
    @commands.guild_only()
    @commands.has_permissions(manage_guild=True)
    async def honeypot_status(self, ctx: commands.Context) -> None:
        cfg = await self.db.get_config(ctx.guild.id)
        incidents = await self.db.get_recent_incidents(ctx.guild.id, limit=5)
        embed = build_honeypot_status_embed(ctx.guild, cfg, incidents)
        view = HoneypotControlView(self, ctx.guild.id, armed=cfg.is_armed, dm_reinvite=cfg.dm_reinvite)
        await ctx.send(embed=embed, view=view)

    @honeypot.command(name="test", description="Preview the trap channel embed and recovery DM embed without punishing anyone")
    @commands.guild_only()
    @commands.has_permissions(manage_guild=True)
    async def honeypot_test(self, ctx: commands.Context) -> None:
        """Staff dry-run preview of how the trap message & DM will look."""
        cfg = await self.db.get_config(ctx.guild.id)
        trap_embed = build_honeypot_embed(ctx.guild, cfg)
        sample_invite = (cfg.custom_invite_url or "https://discord.gg/example-recovery") if (cfg.action == "ban" and cfg.dm_reinvite) else None
        dm_embed = build_honeypot_dm_embed(
            ctx.guild,
            cfg,
            action_taken=cfg.action,
            unbanned=bool(cfg.action == "ban" and cfg.dm_reinvite),
            invite_url=sample_invite,
        )
        await ctx.send(
            content=f"{XYPHERSYS} **Honeypot Dry-Run Preview** (Trap Embed + Offender DM Embed):",
            embeds=[trap_embed, dm_embed],
        )

    @honeypot.command(name="reset", description="Reset the honeypot caught counter and clear incident history")
    @commands.guild_only()
    @commands.has_permissions(manage_guild=True)
    async def honeypot_reset(self, ctx: commands.Context) -> None:
        cfg = await self.db.get_config(ctx.guild.id)
        cfg.caught_count = 0
        await self.db.save_config(cfg)
        await self.db.clear_incidents(ctx.guild.id)
        await self._refresh_trap_message(ctx.guild, cfg=cfg, immediate=True)
        await ctx.send(f"{TICK} {ZCOUNTING} Honeypot counter reset to `0` and incident history cleared.")


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Honeypot(bot))
