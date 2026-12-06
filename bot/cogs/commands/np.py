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

from __future__ import annotations

import logging
import os
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional, Tuple

import aiosqlite
import discord
from discord.ext import commands, tasks
from discord.ui import Button, Select, View

from utils.config import BRAND_NAME, BotName, OWNER_IDS, SUPPORT_SERVER_URL
from utils.emoji import (
    ARROWRED,
    BOOST,
    CROSS,
    ICONS_WARNING,
    INFO,
    MENTION,
    PREMIUM,
    TICK,
    TIME,
    TIMER_ALT1,
    U_ADMIN,
    XYPHERHAMMER,
    XYPHERSYS,
    ZDIL,
    ZHUMAN,
)

logger = logging.getLogger("xypher.np")

# Resolve db/np.db reliably whether launched from bot/ or repo root
_BOT_DIR = Path(__file__).resolve().parents[2]
DEFAULT_NP_DB_PATH = str((_BOT_DIR / "db" / "np.db").resolve())


def _optional_int_env(key: str, default: int = 0) -> int:
    raw = os.getenv(key, "").strip()
    return int(raw) if raw.isdigit() else default


NP_GUILD_ID = _optional_int_env("NP_GUILD_ID", 1401125905677553716)
NP_ROLE_ID = _optional_int_env("NP_ROLE_ID", 1401134167873290311)
NP_LOG_CHANNEL_ID = _optional_int_env("NP_LOG_CHANNEL_ID", 1396794297386532978)
AUTONP_ADD_LOG_CHANNEL_ID = _optional_int_env("AUTONP_ADD_LOG_CHANNEL_ID", 1406566123234787378)
AUTONP_REMOVE_LOG_CHANNEL_ID = _optional_int_env("AUTONP_REMOVE_LOG_CHANNEL_ID", 1406566257070964756)

DURATION_PRESETS = {
    "10m": ("10 Minutes", timedelta(minutes=10)),
    "1h": ("1 Hour", timedelta(hours=1)),
    "1d": ("1 Day", timedelta(days=1)),
    "1w": ("1 Week", timedelta(weeks=1)),
    "3w": ("3 Weeks", timedelta(weeks=3)),
    "1m": ("1 Month", timedelta(days=30)),
    "3m": ("3 Months", timedelta(days=90)),
    "6m": ("6 Months", timedelta(days=180)),
    "1y": ("1 Year", timedelta(days=365)),
    "3y": ("3 Years", timedelta(days=365 * 3)),
    "lifetime": ("Lifetime", None),
}


def parse_duration(raw: str) -> Tuple[Optional[str], Optional[timedelta], Optional[str]]:
    """
    Parse a duration string into (tier_label, timedelta_or_None_for_lifetime, error_message).
    Supports presets (`10m`, `1w`, `3w`, `1m`, `3m`, `6m`, `1y`, `3y`, `lifetime`, `perm`)
    as well as flexible `<number><unit>` strings like `30m`, `12h`, `7d`, `2w`, `2mo`, `2y`.
    """
    token = (raw or "").strip().lower()
    if not token:
        return None, None, "Empty duration."
    if token in ("lifetime", "perm", "permanent", "forever", "inf", "infinite"):
        return "LIFETIME", None, None
    if token in DURATION_PRESETS:
        label, delta = DURATION_PRESETS[token]
        return token.upper(), delta, None

    match = re.fullmatch(r"(\d+)\s*(m|min|mins|minute|minutes|h|hr|hrs|hour|hours|d|day|days|w|wk|wks|week|weeks|mo|mon|month|months|y|yr|yrs|year|years)", token)
    if not match:
        return (
            None,
            None,
            f"Invalid duration `{raw}`. Examples: `10m`, `1h`, `7d`, `1w`, `1m`, `3m`, `6m`, `1y`, `lifetime`.",
        )

    amount = int(match.group(1))
    unit = match.group(2)
    if amount <= 0:
        return None, None, "Duration must be greater than 0."

    if unit in ("m", "min", "mins", "minute", "minutes"):
        # Note: bare "1m" is caught by DURATION_PRESETS above as 1 Month; e.g. "15m" = 15 minutes
        delta = timedelta(minutes=amount)
    elif unit in ("h", "hr", "hrs", "hour", "hours"):
        delta = timedelta(hours=amount)
    elif unit in ("d", "day", "days"):
        delta = timedelta(days=amount)
    elif unit in ("w", "wk", "wks", "week", "weeks"):
        delta = timedelta(weeks=amount)
    elif unit in ("mo", "mon", "month", "months"):
        delta = timedelta(days=30 * amount)
    else:
        delta = timedelta(days=365 * amount)

    # Cap at 50 years to avoid OverflowError
    if delta.days > 365 * 50:
        return "LIFETIME", None, None
    return token.upper(), delta, None


def parse_expiry_iso(raw: Optional[str]) -> Optional[datetime]:
    """Safely parse stored ISO expiry string into a timezone-aware UTC datetime."""
    if not raw or str(raw).strip().lower() in ("null", "none", ""):
        return None
    try:
        dt = datetime.fromisoformat(str(raw).strip())
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except ValueError:
        return None


def load_owner_ids():
    return OWNER_IDS


async def is_staff(user, staff_ids):
    return user.id in staff_ids


async def is_owner_or_staff(ctx: commands.Context) -> bool:
    """Allow Discord bot application owner(s), OWNER_IDS from .env, and live DB staff members."""
    if ctx.author.id in OWNER_IDS:
        return True
    try:
        if await ctx.bot.is_owner(ctx.author):
            return True
    except Exception:
        pass
    cog = ctx.cog
    if cog is not None and hasattr(cog, "is_staff_member"):
        return await cog.is_staff_member(ctx.author.id)
    return False


class TimeSelect(Select):
    def __init__(
        self,
        cog: "NoPrefix",
        user: discord.User,
        author: discord.abc.User,
        scope: str = "global",
        guild_id: Optional[int] = None,
        guild_name: Optional[str] = None,
    ):
        super().__init__(
            placeholder="Select No-Prefix duration...",
            min_values=1,
            max_values=1,
            options=[
                discord.SelectOption(label="10 Minutes", description="Trial for 10 minutes", value="10m"),
                discord.SelectOption(label="1 Day", description="No prefix for 1 day", value="1d"),
                discord.SelectOption(label="1 Week", description="No prefix for 1 week", value="1w"),
                discord.SelectOption(label="3 Weeks", description="No prefix for 3 weeks", value="3w"),
                discord.SelectOption(label="1 Month", description="No prefix for 1 month", value="1m"),
                discord.SelectOption(label="3 Months", description="No prefix for 3 months", value="3m"),
                discord.SelectOption(label="6 Months", description="No prefix for 6 months", value="6m"),
                discord.SelectOption(label="1 Year", description="No prefix for 1 year", value="1y"),
                discord.SelectOption(label="3 Years", description="No prefix for 3 years", value="3y"),
                discord.SelectOption(label="Lifetime", description="Permanent No Prefix", value="lifetime"),
            ],
        )
        self.cog = cog
        self.target_user = user
        self.author = author
        self.scope = scope
        self.guild_id = guild_id
        self.guild_name = guild_name

    async def callback(self, interaction: discord.Interaction):
        if interaction.user.id != self.author.id:
            await interaction.response.send_message(
                f"{CROSS} Only {self.author.mention} can choose this duration.", ephemeral=True
            )
            return

        selected = self.values[0]
        tier, delta, err = parse_duration(selected)
        if err:
            await interaction.response.send_message(f"{CROSS} {err}", ephemeral=True)
            return

        if self.scope == "guild":
            if self.guild_id is None:
                await interaction.response.send_message(
                    f"{CROSS} A guild-scoped grant needs a target server.", ephemeral=True
                )
                return
            expiry_dt = await self.cog.grant_guild_no_prefix(
                guild_id=self.guild_id,
                user=self.target_user,
                duration=delta,
                actor=self.author,
                tier=tier or selected.upper(),
                guild_name=self.guild_name,
            )
        else:
            expiry_dt = await self.cog.grant_no_prefix(
                user=self.target_user,
                duration=delta,
                actor=self.author,
                tier=tier or selected.upper(),
            )
        embed = self.cog.build_added_embed(
            self.target_user,
            self.author,
            expiry_dt,
            tier or selected.upper(),
            scope=self.scope,
            guild_id=self.guild_id,
            guild_name=self.guild_name,
        )
        for child in self.view.children:
            child.disabled = True
        await interaction.response.edit_message(embed=embed, view=self.view)


class TimeSelectView(View):
    def __init__(
        self,
        cog: "NoPrefix",
        user: discord.User,
        author: discord.abc.User,
        scope: str = "global",
        guild_id: Optional[int] = None,
        guild_name: Optional[str] = None,
        timeout: float = 120.0,
    ):
        super().__init__(timeout=timeout)
        self.add_item(TimeSelect(cog, user, author, scope, guild_id, guild_name))


class ResetConfirmView(View):
    def __init__(self, cog: "NoPrefix", author: discord.abc.User, timeout: float = 60.0):
        super().__init__(timeout=timeout)
        self.cog = cog
        self.author = author

    @discord.ui.button(label="Confirm Reset", style=discord.ButtonStyle.danger)
    async def confirm_btn(self, interaction: discord.Interaction, button: Button):
        if interaction.user.id != self.author.id:
            await interaction.response.send_message(f"{CROSS} This confirmation is not for you.", ephemeral=True)
            return

        count = await self.cog.reset_all_no_prefix(actor=self.author)
        embed = discord.Embed(
            title=f"{TICK} Global No-Prefix Reset Complete",
            description=f"Successfully removed **{count}** global grant(s). Guild-scoped grants were not changed.",
            color=0x10B981,
            timestamp=datetime.now(timezone.utc),
        )
        for child in self.children:
            child.disabled = True
        await interaction.response.edit_message(embed=embed, view=self)

    @discord.ui.button(label="Cancel", style=discord.ButtonStyle.secondary)
    async def cancel_btn(self, interaction: discord.Interaction, button: Button):
        if interaction.user.id != self.author.id:
            await interaction.response.send_message(f"{CROSS} This confirmation is not for you.", ephemeral=True)
            return

        embed = discord.Embed(
            title=f"{INFO} Reset Cancelled",
            description="No changes were made to the Global No-Prefix grants.",
            color=0x64748B,
            timestamp=datetime.now(timezone.utc),
        )
        for child in self.children:
            child.disabled = True
        await interaction.response.edit_message(embed=embed, view=self)


class NoPrefix(commands.Cog):
    def __init__(self, client: commands.Bot, db_path: Optional[str] = None):
        self.client = client
        self.staff: set[int] = set()
        self.db_path = db_path or DEFAULT_NP_DB_PATH
        self._db_ready = False

    async def cog_load(self):
        """Initialize database tables, warm bot NP cache, and start expiry watcher."""
        await self.setup_database()
        await self.load_staff()
        await self.sync_bot_cache()
        if not self.expiry_check.is_running():
            self.expiry_check.start()

    async def cog_unload(self):
        if self.expiry_check.is_running():
            self.expiry_check.cancel()

    async def setup_database(self):
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                """
                CREATE TABLE IF NOT EXISTS np (
                    id INTEGER PRIMARY KEY,
                    expiry_time TEXT NULL
                )
                """
            )
            async with db.execute("PRAGMA table_info(np);") as cursor:
                columns = [info[1] for info in await cursor.fetchall()]
            if "expiry_time" not in columns:
                await db.execute("ALTER TABLE np ADD COLUMN expiry_time TEXT NULL;")

            await db.execute(
                """
                CREATE TABLE IF NOT EXISTS np_guild (
                    guild_id INTEGER NOT NULL,
                    user_id INTEGER NOT NULL,
                    expiry_time TEXT NULL,
                    PRIMARY KEY (guild_id, user_id)
                )
                """
            )
            await db.execute(
                """
                CREATE TABLE IF NOT EXISTS autonp (
                    guild_id INTEGER PRIMARY KEY
                )
                """
            )
            await db.execute(
                """
                CREATE TABLE IF NOT EXISTS staff (
                    id INTEGER PRIMARY KEY
                )
                """
            )
            await db.commit()
        self._db_ready = True

    async def ensure_ready(self):
        if not self._db_ready:
            await self.setup_database()

    async def load_staff(self):
        await self.ensure_ready()
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute("SELECT id FROM staff") as cursor:
                self.staff = {row[0] for row in await cursor.fetchall()}

    async def is_staff_member(self, user_id: int) -> bool:
        """Check live staff table so `staff_add` / `staff_remove` applies immediately."""
        await self.ensure_ready()
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute("SELECT 1 FROM staff WHERE id = ?", (user_id,)) as cursor:
                row = await cursor.fetchone()
        if row:
            self.staff.add(user_id)
            return True
        self.staff.discard(user_id)
        return False

    async def sync_bot_cache(self):
        """Push active NP rows into `self.client._np_cache` for instant `get_prefix` lookups."""
        await self.ensure_ready()
        if hasattr(self.client, "refresh_np_cache"):
            await self.client.refresh_np_cache(db_path=self.db_path)
            return

        cache = {}
        guild_cache = {}
        now = datetime.now(timezone.utc)
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute("SELECT id, expiry_time FROM np") as cursor:
                for uid, raw_exp in await cursor.fetchall():
                    exp_dt = parse_expiry_iso(raw_exp)
                    if exp_dt is None or exp_dt > now:
                        cache[int(uid)] = exp_dt
            async with db.execute("SELECT guild_id, user_id, expiry_time FROM np_guild") as cursor:
                for guild_id, uid, raw_exp in await cursor.fetchall():
                    exp_dt = parse_expiry_iso(raw_exp)
                    if exp_dt is None or exp_dt > now:
                        guild_cache[(int(guild_id), int(uid))] = exp_dt
        setattr(self.client, "_np_cache", cache)
        setattr(self.client, "_np_guild_cache", guild_cache)
        setattr(self.client, "_np_cache_loaded", True)

    async def _try_manage_np_role(self, user_id: int, add: bool, reason: str):
        if not NP_GUILD_ID or not NP_ROLE_ID:
            return
        guild = self.client.get_guild(NP_GUILD_ID)
        if not guild:
            return
        member = guild.get_member(user_id)
        role = guild.get_role(NP_ROLE_ID)
        if not member or not role:
            return
        try:
            if add and role not in member.roles:
                await member.add_roles(role, reason=reason)
            elif not add and role in member.roles:
                await member.remove_roles(role, reason=reason)
        except (discord.Forbidden, discord.HTTPException):
            pass

    async def _try_send_log(self, channel_id: int, embed: discord.Embed, content: Optional[str] = None, publish: bool = False):
        if not channel_id:
            return
        channel = self.client.get_channel(channel_id)
        if not channel:
            return
        try:
            msg = await channel.send(content=content, embed=embed)
            if publish and getattr(channel, "type", None) == discord.ChannelType.news:
                await msg.publish()
        except (discord.Forbidden, discord.HTTPException):
            pass

    @staticmethod
    def build_added_embed(
        user: discord.abc.User,
        actor: discord.abc.User,
        expiry_dt: Optional[datetime],
        tier: str,
        scope: str = "global",
        guild_id: Optional[int] = None,
        guild_name: Optional[str] = None,
    ) -> discord.Embed:
        if expiry_dt is None:
            expiry_text = "**Lifetime**"
            expiry_timestamp = "None (Permanent)"
        else:
            expiry_text = f"`{expiry_dt.strftime('%Y-%m-%d %H:%M:%S')} UTC`"
            expiry_timestamp = f"<t:{int(expiry_dt.timestamp())}:F> (<t:{int(expiry_dt.timestamp())}:R>)"

        scope_label = "Global" if scope == "global" else "Guild"
        scope_detail = (
            "Applies in every server and DMs."
            if scope == "global"
            else f"Applies only in **{guild_name or 'this server'}** (`{guild_id}`)."
        )
        embed = discord.Embed(
            title=f"{TICK} {scope_label} No-Prefix Added",
            description=(
                f"{ZHUMAN} **User:** {user.mention} (`{user}`)\n"
                f"{XYPHERSYS} **User ID:** `{user.id}`\n"
                f"{INFO} **Scope:** {scope_detail}\n\n"
                f"__**Details**__\n"
                f"{XYPHERHAMMER} **Added By:** {actor.mention}\n"
                f"{PREMIUM} **Tier:** `{tier}`\n"
                f"{TIME} **Expiry:** {expiry_text}\n"
                f"{BOOST} **Timestamp:** {expiry_timestamp}"
            ),
            color=0x10B981,
            timestamp=datetime.now(timezone.utc),
        )
        embed.set_thumbnail(url=user.display_avatar.url)
        embed.set_footer(text="No-Prefix is active immediately; Xypher will attempt a DM when this grant expires.")
        return embed

    async def grant_no_prefix(
        self,
        user: discord.abc.User,
        duration: Optional[timedelta],
        actor: Optional[discord.abc.User] = None,
        tier: str = "LIFETIME",
        send_log: bool = True,
    ) -> Optional[datetime]:
        """Insert or update a user's No-Prefix record and immediately refresh cache."""
        await self.ensure_ready()
        expiry_dt = (datetime.now(timezone.utc) + duration) if duration is not None else None
        expiry_str = expiry_dt.isoformat() if expiry_dt is not None else None

        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                "INSERT OR REPLACE INTO np (id, expiry_time) VALUES (?, ?)",
                (user.id, expiry_str),
            )
            await db.commit()

        await self.sync_bot_cache()
        await self._try_manage_np_role(user.id, add=True, reason="No prefix added")

        if send_log and actor is not None:
            expiry_text = "**Lifetime**" if expiry_dt is None else f"{expiry_dt.strftime('%Y-%m-%d %H:%M:%S')} UTC"
            expiry_ts = "None (Permanent)" if expiry_dt is None else f"<t:{int(expiry_dt.timestamp())}:F>"
            log_embed = discord.Embed(
                title=f"{TICK} User Added to No Prefix",
                description=(
                    f"**User:** [{user}](https://discord.com/users/{user.id})\n"
                    f"**User Mention:** {user.mention}\n"
                    f"**ID:** `{user.id}`\n\n"
                    f"**Added By:** [{actor.display_name}](https://discord.com/users/{actor.id})\n"
                    f"{TIMER_ALT1} **Expiry Time:** {expiry_text}\n"
                    f"{ZDIL} **Timestamp:** {expiry_ts}\n"
                    f"{PREMIUM} **Tier:** **{tier}**"
                ),
                color=0x10B981,
                timestamp=datetime.now(timezone.utc),
            )
            log_embed.set_thumbnail(url=user.display_avatar.url)
            await self._try_send_log(NP_LOG_CHANNEL_ID, log_embed)

        return expiry_dt

    async def grant_guild_no_prefix(
        self,
        guild_id: int,
        user: discord.abc.User,
        duration: Optional[timedelta],
        actor: Optional[discord.abc.User] = None,
        tier: str = "LIFETIME",
        guild_name: Optional[str] = None,
        send_log: bool = True,
    ) -> Optional[datetime]:
        """Grant No-Prefix to a user in one guild, without changing global access."""
        await self.ensure_ready()
        expiry_dt = (datetime.now(timezone.utc) + duration) if duration is not None else None
        expiry_str = expiry_dt.isoformat() if expiry_dt is not None else None
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                "INSERT OR REPLACE INTO np_guild (guild_id, user_id, expiry_time) VALUES (?, ?, ?)",
                (guild_id, user.id, expiry_str),
            )
            await db.commit()

        await self.sync_bot_cache()
        if send_log and actor is not None:
            expiry_text = "Lifetime" if expiry_dt is None else f"{expiry_dt.strftime('%Y-%m-%d %H:%M:%S')} UTC"
            log_embed = discord.Embed(
                title=f"{TICK} User Added to Guild No-Prefix",
                description=(
                    f"**User:** {user.mention} (`{user.id}`)\n"
                    f"**Guild:** {guild_name or 'Unknown'} (`{guild_id}`)\n"
                    f"**Added By:** {actor.mention}\n"
                    f"**Expiry:** {expiry_text}\n"
                    f"**Tier:** `{tier}`"
                ),
                color=0x10B981,
                timestamp=datetime.now(timezone.utc),
            )
            log_embed.set_thumbnail(url=user.display_avatar.url)
            await self._try_send_log(NP_LOG_CHANNEL_ID, log_embed)
        return expiry_dt

    async def revoke_guild_no_prefix(
        self,
        guild_id: int,
        user: discord.abc.User,
        actor: Optional[discord.abc.User] = None,
        guild_name: Optional[str] = None,
        send_log: bool = True,
    ) -> bool:
        """Remove only this user's No-Prefix grant for the selected guild."""
        await self.ensure_ready()
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute(
                "SELECT 1 FROM np_guild WHERE guild_id = ? AND user_id = ?",
                (guild_id, user.id),
            ) as cursor:
                row = await cursor.fetchone()
            if not row:
                return False
            await db.execute(
                "DELETE FROM np_guild WHERE guild_id = ? AND user_id = ?",
                (guild_id, user.id),
            )
            await db.commit()

        await self.sync_bot_cache()
        if send_log:
            remover = actor.mention if actor else f"**{BotName}**"
            log_embed = discord.Embed(
                title=f"{ICONS_WARNING} Guild No-Prefix Removed",
                description=(
                    f"**User:** {user.mention} (`{user.id}`)\n"
                    f"**Guild:** {guild_name or 'Unknown'} (`{guild_id}`)\n"
                    f"**Removed By:** {remover}"
                ),
                color=0xEF4444,
                timestamp=datetime.now(timezone.utc),
            )
            log_embed.set_thumbnail(url=user.display_avatar.url)
            await self._try_send_log(NP_LOG_CHANNEL_ID, log_embed)
        return True

    async def get_guild_user_np_status(
        self, guild_id: int, user_id: int
    ) -> Tuple[bool, Optional[datetime]]:
        """Return the active state and expiry for one guild-scoped grant."""
        await self.ensure_ready()
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute(
                "SELECT expiry_time FROM np_guild WHERE guild_id = ? AND user_id = ?",
                (guild_id, user_id),
            ) as cursor:
                row = await cursor.fetchone()
            if not row:
                return False, None
            exp_dt = parse_expiry_iso(row[0])
            if exp_dt is not None and exp_dt <= datetime.now(timezone.utc):
                await db.execute(
                    "DELETE FROM np_guild WHERE guild_id = ? AND user_id = ?",
                    (guild_id, user_id),
                )
                await db.commit()
                await self.sync_bot_cache()
                return False, None
            return True, exp_dt

    async def revoke_no_prefix(
        self,
        user: discord.abc.User,
        actor: Optional[discord.abc.User] = None,
        send_log: bool = True,
    ) -> bool:
        """Delete a user from the No-Prefix list and immediately refresh cache."""
        await self.ensure_ready()
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute("SELECT id FROM np WHERE id = ?", (user.id,)) as cursor:
                row = await cursor.fetchone()
            if not row:
                return False
            await db.execute("DELETE FROM np WHERE id = ?", (user.id,))
            await db.commit()

        await self.sync_bot_cache()
        await self._try_manage_np_role(user.id, add=False, reason="No prefix removed")

        if send_log:
            remover = actor.mention if actor else f"**{BotName}**"
            log_embed = discord.Embed(
                title=f"{ICONS_WARNING} No Prefix Removed",
                description=(
                    f"**User:** [{user}](https://discord.com/users/{user.id})\n"
                    f"**User Mention:** {user.mention}\n"
                    f"**ID:** `{user.id}`\n\n"
                    f"**Removed By:** {remover}"
                ),
                color=0xEF4444,
                timestamp=datetime.now(timezone.utc),
            )
            log_embed.set_thumbnail(url=user.display_avatar.url)
            log_embed.set_footer(text="No Prefix Removal Log")
            await self._try_send_log(NP_LOG_CHANNEL_ID, log_embed)

        return True

    async def reset_all_no_prefix(self, actor: discord.abc.User) -> int:
        await self.ensure_ready()
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute("SELECT COUNT(*) FROM np") as cursor:
                count = (await cursor.fetchone())[0]
            await db.execute("DELETE FROM np")
            await db.commit()

        await self.sync_bot_cache()

        if NP_GUILD_ID and NP_ROLE_ID:
            guild = self.client.get_guild(NP_GUILD_ID)
            if guild:
                role = guild.get_role(NP_ROLE_ID)
                if role:
                    for member in list(role.members):
                        try:
                            await member.remove_roles(role, reason="Global no-prefix reset")
                        except (discord.Forbidden, discord.HTTPException):
                            pass

        log_embed = discord.Embed(
            title=f"{ICONS_WARNING} Global No-Prefix List Reset",
            description=(
                f"**Reset By:** [{actor.display_name}](https://discord.com/users/{actor.id})\n"
                f"{INFO} **Users Removed:** `{count}`"
            ),
            color=0xEF4444,
            timestamp=datetime.now(timezone.utc),
        )
        log_embed.set_footer(text="No Prefix Reset Log")
        await self._try_send_log(NP_LOG_CHANNEL_ID, log_embed)
        return count

    async def get_user_np_status(self, user_id: int) -> Tuple[bool, Optional[datetime]]:
        """Return (is_active, expiry_datetime_or_None). Auto-prunes expired entries."""
        await self.ensure_ready()
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute("SELECT expiry_time FROM np WHERE id = ?", (user_id,)) as cursor:
                row = await cursor.fetchone()
            if not row:
                return False, None
            exp_dt = parse_expiry_iso(row[0])
            if exp_dt is not None and exp_dt <= datetime.now(timezone.utc):
                await db.execute("DELETE FROM np WHERE id = ?", (user_id,))
                await db.commit()
                await self.sync_bot_cache()
                return False, None
            return True, exp_dt

    async def is_user_in_np(self, user_id: int) -> bool:
        active, _ = await self.get_user_np_status(user_id)
        return active

    async def purge_expired_users(self) -> list[int]:
        """Find and delete all expired NP rows, sync cache, and return removed user IDs."""
        await self.ensure_ready()
        now = datetime.now(timezone.utc)
        expired_ids: list[int] = []
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute("SELECT id, expiry_time FROM np WHERE expiry_time IS NOT NULL") as cursor:
                for uid, raw_exp in await cursor.fetchall():
                    exp_dt = parse_expiry_iso(raw_exp)
                    if exp_dt is not None and exp_dt <= now:
                        expired_ids.append(int(uid))
            if expired_ids:
                placeholders = ",".join("?" * len(expired_ids))
                await db.execute(f"DELETE FROM np WHERE id IN ({placeholders})", expired_ids)
                await db.commit()
        if expired_ids:
            await self.sync_bot_cache()
        return expired_ids

    async def purge_expired_guild_users(
        self, guild_id: Optional[int] = None
    ) -> list[tuple[int, int]]:
        """Delete expired guild-scoped grants and return (guild_id, user_id) pairs."""
        await self.ensure_ready()
        now = datetime.now(timezone.utc)
        expired: list[tuple[int, int]] = []
        async with aiosqlite.connect(self.db_path) as db:
            if guild_id is None:
                query = "SELECT guild_id, user_id, expiry_time FROM np_guild WHERE expiry_time IS NOT NULL"
                params = ()
            else:
                query = (
                    "SELECT guild_id, user_id, expiry_time FROM np_guild "
                    "WHERE guild_id = ? AND expiry_time IS NOT NULL"
                )
                params = (guild_id,)
            async with db.execute(query, params) as cursor:
                for grant_guild_id, uid, raw_exp in await cursor.fetchall():
                    exp_dt = parse_expiry_iso(raw_exp)
                    if exp_dt is not None and exp_dt <= now:
                        expired.append((int(grant_guild_id), int(uid)))
            if expired:
                await db.executemany(
                    "DELETE FROM np_guild WHERE guild_id = ? AND user_id = ?",
                    expired,
                )
                await db.commit()
        if expired:
            await self.sync_bot_cache()
        return expired

    @tasks.loop(minutes=5)
    async def expiry_check(self):
        try:
            expired_users = await self.purge_expired_users()
            for user_id in expired_users:
                await self._try_manage_np_role(user_id, add=False, reason="No prefix expired")
                user = self.client.get_user(user_id)
                if not user:
                    try:
                        user = await self.client.fetch_user(user_id)
                    except (discord.NotFound, discord.HTTPException):
                        continue

                log_embed = discord.Embed(
                    title=f"{ICONS_WARNING} No Prefix Expired",
                    description=(
                        f"**User:** [{user}](https://discord.com/users/{user.id})\n"
                        f"**User Mention:** {user.mention}\n"
                        f"**ID:** `{user.id}`\n\n"
                        f"**Removed By:** **{BotName}**"
                    ),
                    color=0xEF4444,
                    timestamp=datetime.now(timezone.utc),
                )
                log_embed.set_thumbnail(url=user.display_avatar.url)
                log_embed.set_footer(text="No Prefix Removal Log")
                await self._try_send_log(NP_LOG_CHANNEL_ID, log_embed)

                dm_embed = discord.Embed(
                    title=f"{ICONS_WARNING} No Prefix Expired",
                    description=(
                        f"Your Global No-Prefix status on **{BRAND_NAME}** has **expired**. "
                        f"You will now need to use the server prefix for commands."
                    ),
                    color=0xEF4444,
                    timestamp=datetime.now(timezone.utc),
                )
                dm_embed.set_footer(text=f"{BRAND_NAME} • Join support to regain No-Prefix access.")
                dm_view = View()
                dm_view.add_item(Button(label="Support Server", style=discord.ButtonStyle.link, url=SUPPORT_SERVER_URL))
                try:
                    await user.send(embed=dm_embed, view=dm_view)
                except (discord.Forbidden, discord.HTTPException):
                    pass

            expired_guild_grants = await self.purge_expired_guild_users()
            for guild_id, user_id in expired_guild_grants:
                user = self.client.get_user(user_id)
                if not user:
                    try:
                        user = await self.client.fetch_user(user_id)
                    except (discord.NotFound, discord.HTTPException):
                        continue
                guild = self.client.get_guild(guild_id)
                guild_name = guild.name if guild else f"Guild {guild_id}"
                log_embed = discord.Embed(
                    title=f"{ICONS_WARNING} Guild No-Prefix Expired",
                    description=(
                        f"**User:** {user.mention} (`{user.id}`)\n"
                        f"**Guild:** {guild_name} (`{guild_id}`)\n"
                        f"**Removed By:** **{BotName}**"
                    ),
                    color=0xEF4444,
                    timestamp=datetime.now(timezone.utc),
                )
                await self._try_send_log(NP_LOG_CHANNEL_ID, log_embed)
                dm_embed = discord.Embed(
                    title=f"{ICONS_WARNING} Guild No-Prefix Expired",
                    description=(
                        f"Your guild-scoped No-Prefix grant for **{guild_name}** has expired. "
                        "Global grants and other No-Prefix access are unaffected."
                    ),
                    color=0xEF4444,
                    timestamp=datetime.now(timezone.utc),
                )
                try:
                    await user.send(embed=dm_embed)
                except (discord.Forbidden, discord.HTTPException):
                    pass
        except Exception as exc:
            logger.error("Error in NoPrefix.expiry_check: %s", exc)

    @expiry_check.before_loop
    async def before_expiry_check(self):
        await self.client.wait_until_ready()

    # ── Commands ────────────────────────────────────────────────────

    @commands.group(
        name="np",
        aliases=["noprefix"],
        invoke_without_command=True,
        help="Manage global and per-guild No-Prefix grants and check their status.",
    )
    async def _np(self, ctx: commands.Context):
        is_priv = await is_owner_or_staff(ctx)
        active, exp_dt = await self.get_user_np_status(ctx.author.id)
        if active:
            own_status = (
                f"{TICK} **Active** (Lifetime)"
                if exp_dt is None
                else f"{TICK} **Active** — expires <t:{int(exp_dt.timestamp())}:R>"
            )
        else:
            own_status = f"{CROSS} **Not active**"

        lines = [
            f"> {ZHUMAN} **Your Global No-Prefix Grant:** {own_status}\n",
            f"{ARROWRED} `np status [user]` — Check a global grant (another user: owner/staff only)",
            f"{ARROWRED} `np status guild [user]` — Check a grant for this server",
            "No scope means **global**. A `guild` grant applies only in the server where you run the command; it does not replace or remove a global grant.",
        ]
        if is_priv:
            lines.extend(
                [
                    f"{ARROWRED} `np add <user> [duration]` — Legacy shorthand for a global grant",
                    f"{ARROWRED} `np add global <user> [duration]` — Grant globally; without duration, choose from the menu",
                    f"{ARROWRED} `np add guild <user> [duration]` — Grant in this server only",
                    f"{ARROWRED} `np remove [global] <user>` / `np remove guild <user>` — Revoke only that scope",
                    f"{ARROWRED} `np list [global|guild]` — List global grants or this server's grants",
                    f"{ARROWRED} `np reset` — Clear global grants only *(Owner only)*",
                    f"{ARROWRED} `autonp guild <add|remove|list>` — Partner boost auto-grants (separate feature; Owner only)",
                ]
            )
        embed = discord.Embed(
            title=f"{PREMIUM} {BRAND_NAME} No-Prefix System",
            description="\n".join(lines),
            color=0x5865F2,
            timestamp=datetime.now(timezone.utc),
        )
        embed.set_footer(text="Users with No-Prefix can run commands without typing the server prefix.")
        await ctx.reply(embed=embed, mention_author=False)

    @_np.group(
        name="list",
        aliases=["ls"],
        invoke_without_command=True,
        help="List global grants, or this server's grants with the guild scope.",
    )
    @commands.check(is_owner_or_staff)
    async def np_list(self, ctx: commands.Context):
        await self._send_np_list(ctx, "global")

    @np_list.command(name="global", help="List active Global No-Prefix grants.")
    @commands.check(is_owner_or_staff)
    async def np_list_global(self, ctx: commands.Context):
        await self._send_np_list(ctx, "global")

    @np_list.command(name="guild", help="List No-Prefix grants for the current server only.")
    @commands.check(is_owner_or_staff)
    async def np_list_guild(self, ctx: commands.Context):
        if not ctx.guild:
            await ctx.reply(f"{CROSS} `np list guild` must be used in the target server.", mention_author=False)
            return
        await self._send_np_list(ctx, "guild", guild_id=ctx.guild.id, guild_name=ctx.guild.name)

    async def _send_np_list(
        self,
        ctx: commands.Context,
        scope: str,
        guild_id: Optional[int] = None,
        guild_name: Optional[str] = None,
    ) -> None:
        if scope == "global":
            await self.purge_expired_users()
            async with aiosqlite.connect(self.db_path) as db:
                async with db.execute("SELECT id, expiry_time FROM np ORDER BY id ASC") as cursor:
                    rows = await cursor.fetchall()
            title = f"Global No-Prefix Users [{len(rows)}]"
            empty_message = f"{INFO} No users are currently in the Global No-Prefix list."
        else:
            if guild_id is None:
                return
            await self.purge_expired_guild_users(guild_id)
            async with aiosqlite.connect(self.db_path) as db:
                async with db.execute(
                    "SELECT user_id, expiry_time FROM np_guild WHERE guild_id = ? ORDER BY user_id ASC",
                    (guild_id,),
                ) as cursor:
                    rows = await cursor.fetchall()
            title = f"Guild No-Prefix Users · {guild_name or guild_id} [{len(rows)}]"
            empty_message = f"{INFO} No guild-scoped No-Prefix grants are active in **{guild_name or guild_id}**."

        if not rows:
            await ctx.reply(empty_message, mention_author=False)
            return

        entries = []
        for idx, (uid, raw_exp) in enumerate(rows, start=1):
            exp_dt = parse_expiry_iso(raw_exp)
            exp_str = "Lifetime" if exp_dt is None else f"Expires <t:{int(exp_dt.timestamp())}:R>"
            entries.append(f"`#{idx}` <@{uid}> (`{uid}`) • {exp_str}")

        try:
            from utils import DescriptionEmbedPaginator, Paginator

            paginator = Paginator(
                source=DescriptionEmbedPaginator(
                    entries=entries,
                    title=title,
                    description="",
                    per_page=10,
                    color=0x5865F2,
                ),
                ctx=ctx,
            )
            await paginator.paginate()
        except Exception:
            embed = discord.Embed(
                title=title,
                description="\n".join(entries[:25])[:4000],
                color=0x5865F2,
                timestamp=datetime.now(timezone.utc),
            )
            await ctx.reply(embed=embed, mention_author=False)

    @_np.group(
        name="add",
        invoke_without_command=True,
        help="Grant Global No-Prefix (legacy shorthand), or choose an explicit global/guild scope.",
    )
    @commands.check(is_owner_or_staff)
    async def np_add(self, ctx: commands.Context, user: discord.User, duration: Optional[str] = None):
        await self._send_np_grant(ctx, user, scope="global", duration=duration)

    @np_add.command(name="global", help="Grant No-Prefix across all servers and DMs.")
    @commands.check(is_owner_or_staff)
    async def np_add_global(
        self, ctx: commands.Context, user: discord.User, duration: Optional[str] = None
    ):
        await self._send_np_grant(ctx, user, scope="global", duration=duration)

    @np_add.command(name="guild", help="Grant No-Prefix in the server where this command is used.")
    @commands.check(is_owner_or_staff)
    async def np_add_guild(
        self, ctx: commands.Context, user: discord.User, duration: Optional[str] = None
    ):
        if not ctx.guild:
            await ctx.reply(f"{CROSS} `np add guild` must be used in the target server.", mention_author=False)
            return
        await self._send_np_grant(
            ctx,
            user,
            scope="guild",
            duration=duration,
            guild_id=ctx.guild.id,
            guild_name=ctx.guild.name,
        )

    async def _send_np_grant(
        self,
        ctx: commands.Context,
        user: discord.User,
        scope: str,
        duration: Optional[str] = None,
        guild_id: Optional[int] = None,
        guild_name: Optional[str] = None,
    ) -> None:
        if scope == "guild" and guild_id is None:
            await ctx.reply(f"{CROSS} A guild-scoped grant must be used in the target server.", mention_author=False)
            return

        if duration:
            tier, delta, err = parse_duration(duration)
            if err:
                await ctx.reply(f"{CROSS} {err}", mention_author=False)
                return
            if scope == "guild":
                expiry_dt = await self.grant_guild_no_prefix(
                    guild_id=guild_id,
                    user=user,
                    duration=delta,
                    actor=ctx.author,
                    tier=tier or duration.upper(),
                    guild_name=guild_name,
                )
            else:
                expiry_dt = await self.grant_no_prefix(
                    user=user,
                    duration=delta,
                    actor=ctx.author,
                    tier=tier or duration.upper(),
                )
            embed = self.build_added_embed(
                user,
                ctx.author,
                expiry_dt,
                tier or duration.upper(),
                scope=scope,
                guild_id=guild_id,
                guild_name=guild_name,
            )
            await ctx.reply(embed=embed, mention_author=False)
            return

        if scope == "guild":
            active, current_exp = await self.get_guild_user_np_status(guild_id, user.id)
            scope_name = f"this server, **{guild_name}**"
            command_base = f"np add guild {user.id}"
        else:
            active, current_exp = await self.get_user_np_status(user.id)
            scope_name = "every server and DMs (Global)"
            command_base = f"np add global {user.id}"
        note = ""
        if active:
            note = (
                "\n\n> **Note:** This user already has a grant in this scope ("
                + ("Lifetime" if current_exp is None else f"expires <t:{int(current_exp.timestamp())}:R>")
                + "). Selecting a new duration will update it."
            )

        embed = discord.Embed(
            title=f"{TIME} Select No-Prefix Duration",
            description=(
                f"Choose how long No-Prefix should be enabled for **{user}** (`{user.id}`) in {scope_name}:{note}\n\n"
                f"*Tip: Pass a duration directly, e.g. `{command_base} 1m` or `{command_base} lifetime`.*"
            ),
            color=0x5865F2,
            timestamp=datetime.now(timezone.utc),
        )
        embed.set_thumbnail(url=user.display_avatar.url)
        view = TimeSelectView(
            self,
            user,
            ctx.author,
            scope=scope,
            guild_id=guild_id,
            guild_name=guild_name,
        )
        await ctx.reply(embed=embed, view=view, mention_author=False)

    @_np.group(
        name="remove",
        aliases=["rm", "del", "delete"],
        invoke_without_command=True,
        help="Revoke a global grant, or choose the global/guild scope explicitly.",
    )
    @commands.check(is_owner_or_staff)
    async def np_remove(self, ctx: commands.Context, user: discord.User):
        await self._send_np_revoke(ctx, user, scope="global")

    @np_remove.command(name="global", help="Revoke only the user's Global No-Prefix grant.")
    @commands.check(is_owner_or_staff)
    async def np_remove_global(self, ctx: commands.Context, user: discord.User):
        await self._send_np_revoke(ctx, user, scope="global")

    @np_remove.command(name="guild", help="Revoke only the grant for the current server.")
    @commands.check(is_owner_or_staff)
    async def np_remove_guild(self, ctx: commands.Context, user: discord.User):
        if not ctx.guild:
            await ctx.reply(f"{CROSS} `np remove guild` must be used in the target server.", mention_author=False)
            return
        await self._send_np_revoke(
            ctx,
            user,
            scope="guild",
            guild_id=ctx.guild.id,
            guild_name=ctx.guild.name,
        )

    async def _send_np_revoke(
        self,
        ctx: commands.Context,
        user: discord.User,
        scope: str,
        guild_id: Optional[int] = None,
        guild_name: Optional[str] = None,
    ) -> None:
        if scope == "guild":
            removed = await self.revoke_guild_no_prefix(
                guild_id=guild_id,
                user=user,
                actor=ctx.author,
                guild_name=guild_name,
            )
            scope_label = f"Guild No-Prefix · {guild_name or guild_id}"
        else:
            removed = await self.revoke_no_prefix(user=user, actor=ctx.author)
            scope_label = "Global No-Prefix"

        if not removed:
            embed = discord.Embed(
                title=f"{CROSS} No Grant in This Scope",
                description=(
                    f"**{user}** (`{user.id}`) has no active **{scope_label}** grant.\n\n"
                    f"{U_ADMIN} **Requested By:** {ctx.author.mention}"
                ),
                color=0xEF4444,
            )
            await ctx.reply(embed=embed, mention_author=False)
            return

        embed = discord.Embed(
            title=f"{TICK} {scope_label} Removed",
            description=(
                f"**User:** {user.mention} (`{user}`)\n"
                f"**User ID:** `{user.id}`\n"
                f"**Scope:** {scope_label}\n"
                f"**Removed By:** {ctx.author.mention}"
            ),
            color=0x10B981,
            timestamp=datetime.now(timezone.utc),
        )
        embed.set_thumbnail(url=user.display_avatar.url)
        await ctx.reply(embed=embed, mention_author=False)

    @_np.group(
        name="status",
        aliases=["check", "info"],
        invoke_without_command=True,
        help="Check a Global grant, or choose global/guild scope explicitly.",
    )
    async def np_status(self, ctx: commands.Context, user: Optional[discord.User] = None):
        await self._send_np_status(ctx, user=user, scope="global")

    @np_status.command(name="global", help="Check Global No-Prefix status for yourself or a user.")
    async def np_status_global(self, ctx: commands.Context, user: Optional[discord.User] = None):
        await self._send_np_status(ctx, user=user, scope="global")

    @np_status.command(name="guild", help="Check the current server's No-Prefix grant for yourself or a user.")
    async def np_status_guild(self, ctx: commands.Context, user: Optional[discord.User] = None):
        if not ctx.guild:
            await ctx.reply(f"{CROSS} `np status guild` must be used in the target server.", mention_author=False)
            return
        await self._send_np_status(
            ctx,
            user=user,
            scope="guild",
            guild_id=ctx.guild.id,
            guild_name=ctx.guild.name,
        )

    async def _send_np_status(
        self,
        ctx: commands.Context,
        user: Optional[discord.User],
        scope: str,
        guild_id: Optional[int] = None,
        guild_name: Optional[str] = None,
    ) -> None:
        target = user or ctx.author
        if target.id != ctx.author.id and not await is_owner_or_staff(ctx):
            await ctx.reply(f"{CROSS} Only bot owners or staff can check another user's No-Prefix grant.", mention_author=False)
            return

        if scope == "guild":
            active, exp_dt = await self.get_guild_user_np_status(guild_id, target.id)
            scope_label = f"Guild grant · {guild_name or guild_id}"
            empty_scope = f"in **{guild_name or guild_id}**"
        else:
            active, exp_dt = await self.get_user_np_status(target.id)
            scope_label = "Global grant"
            empty_scope = "globally"

        if not active:
            separate_scope_note = (
                "Global grants are separate and are not shown here."
                if scope == "guild"
                else "Guild-scoped grants are separate; use `np status guild` in that server."
            )
            embed = discord.Embed(
                title=f"{INFO} No-Prefix Status · {scope_label}",
                description=(
                    f"{CROSS} **{target}** (`{target.id}`) has no active No-Prefix grant {empty_scope}.\n"
                    f"{separate_scope_note}\n\n**Requested By:** {ctx.author.mention}"
                ),
                color=0x64748B,
                timestamp=datetime.now(timezone.utc),
            )
            embed.set_thumbnail(url=target.display_avatar.url)
            await ctx.reply(embed=embed, mention_author=False)
            return

        expiry_line = "**Lifetime** (Permanent)" if exp_dt is None else (
            f"<t:{int(exp_dt.timestamp())}:F> (<t:{int(exp_dt.timestamp())}:R>)"
        )
        embed = discord.Embed(
            title=f"{TICK} No-Prefix Status — {scope_label} Active",
            description=(
                f"**User:** {target.mention} (`{target}`)\n"
                f"**User ID:** `{target.id}`\n"
                f"**Scope:** {scope_label}\n"
                f"{TIME} **Expiry:** {expiry_line}"
            ),
            color=0x10B981,
            timestamp=datetime.now(timezone.utc),
        )
        embed.set_thumbnail(url=target.display_avatar.url)
        await ctx.reply(embed=embed, mention_author=False)

    @_np.command(name="on", help="Enable personal No-Prefix mode (User Premium).")
    async def np_user_on(self, ctx: commands.Context):
        from utils.premium_db import get_premium_db
        from utils.premium_tasks import build_premium_embed
        from utils.config import EMOJI_ARROW, SUPPORT_URL

        db = get_premium_db()
        if not await db.is_user_premium(ctx.author.id):
            embed = build_premium_embed(
                "User Premium Required",
                f"Personal **No-Prefix Mode** requires **User [Premium]({SUPPORT_URL})**.\n"
                "────────────────────────\n"
                f"{EMOJI_ARROW} Ask a Bot Owner or join our Support Server to unlock User Premium.",
                color=0xED4245,
            )
            await ctx.reply(embed=embed, mention_author=False)
            return
        await db.set_user_noprefix(ctx.author.id, True)
        embed = build_premium_embed(
            "No-Prefix Enabled",
            f"{TICK} Your personal No-Prefix mode is now **ON** across all servers!",
            color=0x57F287,
        )
        await ctx.reply(embed=embed, mention_author=False)

    @_np.command(name="off", help="Disable personal No-Prefix mode (User Premium).")
    async def np_user_off(self, ctx: commands.Context):
        from utils.premium_db import get_premium_db
        from utils.premium_tasks import build_premium_embed
        from utils.config import EMOJI_ARROW, SUPPORT_URL

        db = get_premium_db()
        if not await db.is_user_premium(ctx.author.id):
            embed = build_premium_embed(
                "User Premium Required",
                f"Personal **No-Prefix Mode** requires **User [Premium]({SUPPORT_URL})**.\n"
                "────────────────────────\n"
                f"{EMOJI_ARROW} You do not currently have User Premium active.",
                color=0xED4245,
            )
            await ctx.reply(embed=embed, mention_author=False)
            return
        await db.set_user_noprefix(ctx.author.id, False)
        embed = build_premium_embed(
            "No-Prefix Disabled",
            f"{TICK} Your personal No-Prefix mode is now **OFF**. Use the server prefix or @mention.",
            color=0x57F287,
        )
        await ctx.reply(embed=embed, mention_author=False)

    @_np.command(name="reset", help="Clear Global No-Prefix grants only; guild grants remain (Owner only).")
    @commands.is_owner()
    async def np_reset(self, ctx: commands.Context):
        embed = discord.Embed(
            title=f"{ICONS_WARNING} Confirm Global No-Prefix Reset",
            description="Are you sure you want to remove **ALL global grants**? Guild-scoped grants are not affected. This action cannot be undone.",
            color=0xEF4444,
            timestamp=datetime.now(timezone.utc),
        )
        view = ResetConfirmView(self, ctx.author)
        await ctx.reply(embed=embed, view=view, mention_author=False)

    # ── Auto No-Prefix for Partner Boosters ─────────────────────────

    @commands.group(name="autonp", invoke_without_command=True, help="Manage auto No-Prefix for partner guilds.")
    @commands.is_owner()
    async def autonp(self, ctx: commands.Context):
        await ctx.send_help(ctx.command)

    @autonp.group(name="guild", invoke_without_command=True, help="Manage partner guilds for auto No-Prefix.")
    @commands.is_owner()
    async def autonp_guild(self, ctx: commands.Context):
        await ctx.send_help(ctx.command)

    @autonp_guild.command(name="add", help="Add a guild to auto No-Prefix.")
    @commands.is_owner()
    async def add_guild(self, ctx: commands.Context, guild_id: int):
        await self.ensure_ready()
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute("SELECT 1 FROM autonp WHERE guild_id = ?", (guild_id,)) as cursor:
                if await cursor.fetchone():
                    await ctx.reply(f"{INFO} Guild `{guild_id}` is already in auto No-Prefix.", mention_author=False)
                    return
            await db.execute("INSERT INTO autonp (guild_id) VALUES (?)", (guild_id,))
            await db.commit()
        await ctx.reply(f"{TICK} Guild `{guild_id}` added to auto No-Prefix.", mention_author=False)

    @autonp_guild.command(name="remove", help="Remove a guild from auto No-Prefix.")
    @commands.is_owner()
    async def remove_guild(self, ctx: commands.Context, guild_id: int):
        await self.ensure_ready()
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute("SELECT 1 FROM autonp WHERE guild_id = ?", (guild_id,)) as cursor:
                if not await cursor.fetchone():
                    await ctx.reply(f"{INFO} Guild `{guild_id}` is not in auto No-Prefix.", mention_author=False)
                    return
            await db.execute("DELETE FROM autonp WHERE guild_id = ?", (guild_id,))
            await db.commit()
        await ctx.reply(f"{TICK} Guild `{guild_id}` removed from auto No-Prefix.", mention_author=False)

    @autonp_guild.command(name="list", help="List all guilds with auto No-Prefix.")
    @commands.check(is_owner_or_staff)
    async def list_guilds(self, ctx: commands.Context):
        await self.ensure_ready()
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute("SELECT guild_id FROM autonp") as cursor:
                guilds = [row[0] for row in await cursor.fetchall()]
        if not guilds:
            await ctx.reply(f"{INFO} No guilds are currently in auto No-Prefix.", mention_author=False)
            return
        await ctx.reply(
            f"{INFO} **Auto No-Prefix Partner Guilds ({len(guilds)}):**\n" + "\n".join(f"- `{g}`" for g in guilds),
            mention_author=False,
        )

    @commands.Cog.listener()
    async def on_member_update(self, before: discord.Member, after: discord.Member):
        try:
            await self.ensure_ready()
            if before.premium_since is None and after.premium_since is not None:
                async with aiosqlite.connect(self.db_path) as db:
                    async with db.execute("SELECT 1 FROM autonp WHERE guild_id = ?", (after.guild.id,)) as cursor:
                        if not await cursor.fetchone():
                            return
                if not await self.is_user_in_np(after.id):
                    await self.add_np(after, timedelta(days=60))
                    embed = discord.Embed(
                        title=f"{BOOST} Added No-Prefix (Partner Server Boost)",
                        description=(
                            f"**User:** [{after}](https://discord.com/users/{after.id}) (`{after.id}`)\n"
                            f"**Server:** {after.guild.name}"
                        ),
                        color=0x10B981,
                        timestamp=datetime.now(timezone.utc),
                    )
                    ping = " ".join(f"<@{oid}>" for oid in OWNER_IDS) or None
                    await self._try_send_log(AUTONP_ADD_LOG_CHANNEL_ID, embed, content=ping, publish=True)

            elif before.premium_since is not None and after.premium_since is None:
                await self.handle_boost_removal(after)
        except Exception as exc:
            logger.error("Error in NoPrefix.on_member_update: %s", exc)

    async def handle_boost_removal(self, user: discord.Member):
        await self.ensure_ready()
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute("SELECT 1 FROM autonp WHERE guild_id = ?", (user.guild.id,)) as cursor:
                if not await cursor.fetchone():
                    return
        if await self.is_user_in_np(user.id):
            await self.remove_np(user)
            embed = discord.Embed(
                title=f"{ICONS_WARNING} Removed No-Prefix (Partner Server Unboost)",
                description=(
                    f"**User:** [{user}](https://discord.com/users/{user.id}) (`{user.id}`)\n"
                    f"**Server:** {user.guild.name}"
                ),
                color=0xEF4444,
                timestamp=datetime.now(timezone.utc),
            )
            ping = " ".join(f"<@{oid}>" for oid in OWNER_IDS) or None
            await self._try_send_log(AUTONP_REMOVE_LOG_CHANNEL_ID, embed, content=ping, publish=True)

    async def add_np(self, user: discord.abc.User, duration: timedelta):
        await self.grant_no_prefix(user=user, duration=duration, actor=None, tier="PARTNER BOOST", send_log=False)
        embed = discord.Embed(
            title=f"{BOOST} You received 2 Months of Global No-Prefix!",
            description=(
                f"You've been credited 2 months of Global No-Prefix for boosting our partnered server! "
                f"You can now run **{BRAND_NAME}** commands without a prefix.\n\n"
                f"Need help? Visit our [Support Server]({SUPPORT_SERVER_URL})."
            ),
            color=0x10B981,
            timestamp=datetime.now(timezone.utc),
        )
        try:
            await user.send(embed=embed)
        except (discord.Forbidden, discord.HTTPException):
            pass

    async def remove_np(self, user: discord.abc.User):
        await self.ensure_ready()
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute("SELECT expiry_time FROM np WHERE id = ?", (user.id,)) as cursor:
                row = await cursor.fetchone()
                # Preserve permanent (Lifetime) NP users even if they unboost
                if row is None or row[0] is None:
                    return
            await db.execute("DELETE FROM np WHERE id = ?", (user.id,))
            await db.commit()

        await self.sync_bot_cache()
        await self._try_manage_np_role(user.id, add=False, reason="Partner server unboost")

        embed = discord.Embed(
            title=f"{ICONS_WARNING} Global No-Prefix Expired",
            description=(
                f"Hey {user.mention}, your Global No-Prefix has expired!\n\n"
                f"**Reason:** Unboosting our partnered server.\n"
                f"If you believe this is a mistake, reach out in our [Support Server]({SUPPORT_SERVER_URL})."
            ),
            color=0xEF4444,
            timestamp=datetime.now(timezone.utc),
        )
        try:
            await user.send(embed=embed)
        except (discord.Forbidden, discord.HTTPException):
            pass


async def setup(bot: commands.Bot):
    await bot.add_cog(NoPrefix(bot))
