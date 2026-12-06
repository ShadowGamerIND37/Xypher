"""Owner-only Discord display-name styling for Xypher.

Discord does not document these display-name style fields as a supported bot API.
Every change is therefore treated as tentative: we only persist a style after the
corresponding Discord request returns successfully, and every refusal is surfaced.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional, Sequence

import aiosqlite
import discord
from discord.ext import commands, tasks

from utils.config import OWNER_IDS
from utils.emoji import CROSS, EMOTE, INFO, REDRULESBOOK, TICK, XYPHER_SEARCH, ZWARNING

logger = logging.getLogger("xypher.namestyle")

# These IDs are community-documented, not part of Discord's supported bot API.
# Discord's response to each PATCH remains the only confirmation that a style
# can actually be used by this bot account.
FONT_OPTIONS: tuple[tuple[str, int, bool], ...] = (
    ("Bangers", 1, True),
    ("BioRhyme", 2, True),
    ("Sakura", 3, False),
    ("Jellybean", 4, False),
    ("Compagnon", 5, True),
    ("Modern", 6, False),
    ("Medieval", 7, False),
    ("8bit", 8, False),
    ("Ribes", 9, True),
    ("Vampyre", 10, False),
    ("Default", 11, False),
    ("Tempo", 12, False),
    ("Monkey Bars", 13, False),
    ("Mainframe", 14, False),
    ("Headbang", 15, False),
    ("Journal", 16, False),
)

# (display name, Discord ID, number of colors, single-source warning)
EFFECT_OPTIONS: tuple[tuple[str, int, str, bool], ...] = (
    ("Solid", 1, "1", False),
    ("Gradient", 2, "1–5", False),
    ("Neon", 3, "1", False),
    ("Toon", 4, "1", False),
    ("Pop", 5, "1", False),
    ("Glow", 6, "1–5", False),
    ("Prism", 7, "1–5", True),
    ("Gummy", 8, "1–5", True),
)

FONT_IDS = {name.casefold().replace(" ", ""): font_id for name, font_id, _deprecated in FONT_OPTIONS}
EFFECT_IDS = {name.casefold(): effect_id for name, effect_id, _colors, _single_source in EFFECT_OPTIONS}
FONT_BY_ID = {font_id: name for name, font_id, _deprecated in FONT_OPTIONS}
FONT_SINGLE_SOURCE_IDS = frozenset({12, 13, 14, 15, 16})
EFFECT_BY_ID = {effect_id: name for name, effect_id, _colors, _single_source in EFFECT_OPTIONS}

# The default theme requested in the reference screenshots: Sakura / Prism,
# with a two-colour pink-to-violet palette.
DEFAULT_STYLE = (3, 7, (0xFF79C6, 0x9B59B6))
# Reset fallback requested by the screenshots if Discord rejects clearing fields.
RESET_FALLBACK_STYLE = (11, 1, (0xFFFFFF,))
RETRY_INTERVAL_HOURS = 3
BULK_REQUEST_DELAY_SECONDS = 0.7
MAX_DISCORD_ERROR_TEXT = 280

SINGLE_COLOR_EFFECTS = frozenset({1, 3, 4, 5})

NAMED_COLORS: dict[str, int] = {
    "black": 0x000000,
    "white": 0xFFFFFF,
    "red": 0xED4245,
    "orange": 0xE67E22,
    "yellow": 0xFEE75C,
    "green": 0x57F287,
    "teal": 0x1ABC9C,
    "cyan": 0x00B8D9,
    "blue": 0x5865F2,
    "blurple": 0x5865F2,
    "purple": 0x9B59B6,
    "violet": 0x9B59B6,
    "pink": 0xFF79C6,
    "sakura": 0xFF79C6,
    "gold": 0xF1C40F,
    "grey": 0x95A5A6,
    "gray": 0x95A5A6,
}


@dataclass(frozen=True)
class DisplayNameStyle:
    font_id: int
    effect_id: int
    colors: tuple[int, ...]

    def payload(self) -> dict[str, Any]:
        return {
            "display_name_font_id": self.font_id,
            "display_name_effect_id": self.effect_id,
            "display_name_colors": list(self.colors),
        }

    @property
    def label(self) -> str:
        font = FONT_BY_ID.get(self.font_id, f"font {self.font_id}")
        effect = "none" if self.effect_id == 0 else EFFECT_BY_ID.get(self.effect_id, f"effect {self.effect_id}")
        colors = ", ".join(f"#{color:06X}" for color in self.colors) or "none"
        return f"{font} / {effect} / {colors}"


@dataclass(frozen=True)
class StyleRecord:
    """Persisted guild style; enabled=False is a reset marker for auto-reapply."""

    enabled: bool
    style: Optional[DisplayNameStyle]


@dataclass(frozen=True)
class ApplyResult:
    accepted: bool
    message: str = ""
    request_sent: bool = True
    status: Optional[int] = None
    code: Optional[int] = None


def _name_key(value: str) -> str:
    return re.sub(r"[\s_-]+", "", (value or "").strip().casefold())


def parse_color(raw: str) -> int:
    """Convert a supported CSS-like name or six-digit hex color to an RGB integer."""
    value = (raw or "").strip()
    named = NAMED_COLORS.get(_name_key(value))
    if named is not None:
        return named
    if re.fullmatch(r"#?[0-9a-fA-F]{6}", value):
        return int(value.lstrip("#"), 16)
    raise ValueError(f"`{raw}` is not a supported color name or six-digit hex value.")


def _style_from_tuple(raw: Sequence[Any]) -> DisplayNameStyle:
    return DisplayNameStyle(int(raw[0]), int(raw[1]), tuple(int(c) for c in raw[2]))


def _style_color_count_error(effect_id: int, color_count: int) -> Optional[str]:
    if effect_id == 0:
        return "The `none` effect has no colors; choose an effect before changing colors."
    if effect_id in SINGLE_COLOR_EFFECTS and color_count != 1:
        return f"{EFFECT_BY_ID[effect_id]} uses exactly one color."
    if effect_id not in SINGLE_COLOR_EFFECTS and color_count not in (1, 2):
        return f"{EFFECT_BY_ID.get(effect_id, 'This effect')} accepts one or two colors here."
    return None


async def is_bot_owner(bot: Any, user: Any) -> bool:
    """Allow only configured owners or Discord application owners."""
    user_id = getattr(user, "id", None)
    if user_id is None:
        return False
    if int(user_id) in {int(owner_id) for owner_id in OWNER_IDS}:
        return True
    checker = getattr(bot, "is_owner", None)
    if callable(checker):
        try:
            return bool(await checker(user))
        except Exception:
            return False
    return False


async def bot_owner_only(ctx: commands.Context) -> bool:
    return await is_bot_owner(ctx.bot, ctx.author)


class Namestyle(commands.Cog, name="Namestyle"):
    """Owner-only server and global display-name style manager."""

    def __init__(self, bot: commands.Bot, db_path: Optional[str] = None) -> None:
        self.bot = bot
        self.db_path = db_path or str((Path(__file__).resolve().parents[2] / "db" / "namestyle.db").resolve())
        self._db_lock = asyncio.Lock()
        self._apply_lock = asyncio.Lock()
        self._db_ready = False

    async def cog_load(self) -> None:
        await self._ensure_database()
        if not self.retry_check.is_running():
            self.retry_check.start()
        if getattr(self.bot, "is_ready", lambda: False)():
            asyncio.create_task(self._reapply_all(reason="cog loaded while ready"))

    async def cog_unload(self) -> None:
        self.retry_check.cancel()

    async def _ensure_database(self) -> None:
        if self._db_ready:
            return
        async with self._db_lock:
            if self._db_ready:
                return
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
            async with aiosqlite.connect(self.db_path) as db:
                await db.execute(
                    """
                    CREATE TABLE IF NOT EXISTS namestyle_guilds (
                        guild_id INTEGER PRIMARY KEY,
                        enabled INTEGER NOT NULL DEFAULT 1,
                        font_id INTEGER NOT NULL,
                        effect_id INTEGER NOT NULL,
                        colors TEXT NOT NULL,
                        updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                    )
                    """
                )
                await db.execute(
                    """
                    CREATE TABLE IF NOT EXISTS namestyle_global (
                        profile_id INTEGER PRIMARY KEY CHECK (profile_id = 1),
                        font_id INTEGER NOT NULL,
                        effect_id INTEGER NOT NULL,
                        colors TEXT NOT NULL,
                        updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                    )
                    """
                )
                await db.commit()
            self._db_ready = True

    async def _get_guild_record(self, guild_id: int) -> Optional[StyleRecord]:
        await self._ensure_database()
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute(
                "SELECT enabled, font_id, effect_id, colors FROM namestyle_guilds WHERE guild_id = ?",
                (int(guild_id),),
            ) as cursor:
                row = await cursor.fetchone()
        if row is None:
            return None
        enabled, font_id, effect_id, colors_json = row
        if not enabled:
            return StyleRecord(enabled=False, style=None)
        try:
            colors = json.loads(colors_json)
            return StyleRecord(
                enabled=True,
                style=DisplayNameStyle(int(font_id), int(effect_id), tuple(int(c) for c in colors)),
            )
        except Exception as exc:
            logger.warning("Invalid saved display-name style for guild %s: %s", guild_id, exc)
            return None

    async def _save_guild_style(self, guild_id: int, style: DisplayNameStyle) -> None:
        await self._ensure_database()
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                """
                INSERT INTO namestyle_guilds (guild_id, enabled, font_id, effect_id, colors, updated_at)
                VALUES (?, 1, ?, ?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT(guild_id) DO UPDATE SET
                    enabled = 1,
                    font_id = excluded.font_id,
                    effect_id = excluded.effect_id,
                    colors = excluded.colors,
                    updated_at = CURRENT_TIMESTAMP
                """,
                (int(guild_id), style.font_id, style.effect_id, json.dumps(list(style.colors))),
            )
            await db.commit()

    async def _mark_guild_reset(self, guild_id: int) -> None:
        """Record that reset succeeded so background retries do not re-add a style."""
        await self._ensure_database()
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                """
                INSERT INTO namestyle_guilds (guild_id, enabled, font_id, effect_id, colors, updated_at)
                VALUES (?, 0, 0, 0, '[]', CURRENT_TIMESTAMP)
                ON CONFLICT(guild_id) DO UPDATE SET
                    enabled = 0,
                    font_id = 0,
                    effect_id = 0,
                    colors = '[]',
                    updated_at = CURRENT_TIMESTAMP
                """,
                (int(guild_id),),
            )
            await db.commit()

    async def _get_global_style(self) -> Optional[DisplayNameStyle]:
        await self._ensure_database()
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute(
                "SELECT font_id, effect_id, colors FROM namestyle_global WHERE profile_id = 1"
            ) as cursor:
                row = await cursor.fetchone()
        if row is None:
            return None
        try:
            return DisplayNameStyle(int(row[0]), int(row[1]), tuple(int(c) for c in json.loads(row[2])))
        except Exception as exc:
            logger.warning("Invalid saved global display-name style: %s", exc)
            return None

    async def _save_global_style(self, style: DisplayNameStyle) -> None:
        await self._ensure_database()
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                """
                INSERT INTO namestyle_global (profile_id, font_id, effect_id, colors, updated_at)
                VALUES (1, ?, ?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT(profile_id) DO UPDATE SET
                    font_id = excluded.font_id,
                    effect_id = excluded.effect_id,
                    colors = excluded.colors,
                    updated_at = CURRENT_TIMESTAMP
                """,
                (style.font_id, style.effect_id, json.dumps(list(style.colors))),
            )
            await db.commit()

    @staticmethod
    def _guild_permission_state(guild: Any, bot_user_id: Optional[int]) -> tuple[Optional[bool], str]:
        member = getattr(guild, "me", None)
        if member is None and bot_user_id is not None and hasattr(guild, "get_member"):
            member = guild.get_member(bot_user_id)
        permissions = getattr(member, "guild_permissions", None)
        if permissions is None:
            return None, "Change Nickname permission could not be read from the bot member cache."
        can_change = bool(
            getattr(permissions, "administrator", False)
            or getattr(permissions, "change_nickname", False)
            or getattr(permissions, "manage_nicknames", False)
        )
        return can_change, "Change Nickname" if can_change else "missing Change Nickname permission"

    async def _apply_guild_payload(self, guild: Any, payload: dict[str, Any]) -> ApplyResult:
        permission, permission_label = self._guild_permission_state(
            guild,
            getattr(getattr(self.bot, "user", None), "id", None),
        )
        if permission is False:
            return ApplyResult(
                accepted=False,
                message=f"Not sent: the bot has {permission_label} in this server.",
                request_sent=False,
            )
        http = getattr(self.bot, "http", None)
        method = getattr(http, "edit_my_member", None)
        if not callable(method):
            return ApplyResult(
                accepted=False,
                message="This discord.py HTTP client does not expose edit_my_member; no request was sent.",
                request_sent=False,
            )
        try:
            # discord.py's HTTP method accepts arbitrary member-profile fields.
            await method(int(guild.id), **payload)
        except discord.HTTPException as exc:
            return self._http_failure(exc)
        except Exception as exc:
            logger.warning("Could not confirm name style for guild %s: %s", guild.id, exc)
            return ApplyResult(False, f"Could not confirm Discord accepted the request: {exc}")
        return ApplyResult(True, "Discord accepted the request.")

    async def _apply_global_payload(self, payload: dict[str, Any]) -> ApplyResult:
        http = getattr(self.bot, "http", None)
        method = getattr(http, "edit_profile", None)
        if not callable(method):
            return ApplyResult(
                accepted=False,
                message="This discord.py HTTP client does not expose edit_profile; no request was sent.",
                request_sent=False,
            )
        try:
            await method(payload)
        except discord.HTTPException as exc:
            return self._http_failure(exc)
        except Exception as exc:
            logger.warning("Could not confirm global name style: %s", exc)
            return ApplyResult(False, f"Could not confirm Discord accepted the request: {exc}")
        return ApplyResult(True, "Discord accepted the request.")

    @staticmethod
    def _http_failure(exc: discord.HTTPException) -> ApplyResult:
        status = getattr(exc, "status", None)
        code = getattr(exc, "code", None)
        detail = getattr(exc, "text", None) or str(exc)
        detail = " ".join(str(detail).split())[:MAX_DISCORD_ERROR_TEXT]
        identifiers = []
        if status is not None:
            identifiers.append(f"HTTP {status}")
        if code not in (None, 0):
            identifiers.append(f"Discord code {code}")
        prefix = f"Discord refused the request ({', '.join(identifiers)})" if identifiers else "Discord refused the request"
        return ApplyResult(False, f"{prefix}: {detail}", status=status, code=code)

    async def _apply_guild_and_save(
        self, guild: Any, style: DisplayNameStyle
    ) -> tuple[ApplyResult, Optional[str]]:
        result = await self._apply_guild_payload(guild, style.payload())
        if not result.accepted:
            return result, None
        try:
            await self._save_guild_style(guild.id, style)
        except Exception as exc:
            logger.exception("Discord accepted style for guild %s, but local save failed", guild.id)
            return result, str(exc)
        return result, None

    async def _apply_global_and_save(self, style: DisplayNameStyle) -> tuple[ApplyResult, Optional[str]]:
        result = await self._apply_global_payload(style.payload())
        if not result.accepted:
            return result, None
        try:
            await self._save_global_style(style)
        except Exception as exc:
            logger.exception("Discord accepted global style, but local save failed")
            return result, str(exc)
        return result, None

    async def _current_guild_style(self, guild_id: int) -> DisplayNameStyle:
        record = await self._get_guild_record(guild_id)
        if record is not None and record.enabled and record.style is not None:
            return record.style
        return _style_from_tuple(DEFAULT_STYLE)

    async def _respond_to_apply(
        self,
        ctx: commands.Context,
        result: ApplyResult,
        style: DisplayNameStyle,
        target: str,
        save_error: Optional[str] = None,
    ) -> None:
        if not result.accepted:
            await ctx.reply(
                f"{ZWARNING} Discord did not confirm the {target} style. This requested change was not saved; any previous saved style is unchanged. {result.message}",
                mention_author=False,
            )
            return
        if save_error:
            await ctx.reply(
                f"{TICK} Discord accepted and applied **{style.label}** to {target}, but the local save failed; automatic reapplication is not guaranteed. ({save_error})",
                mention_author=False,
            )
            return
        await ctx.reply(
            f"{TICK} Discord accepted and applied **{style.label}** to {target}; the accepted style was saved for reapplication.",
            mention_author=False,
        )

    @commands.group(
        name="namestyle",
        aliases=["nm", "nstyle", "displaystyle"],
        invoke_without_command=True,
        help=(
            "Apply Xypher's saved Discord display-name style in this server. "
            "The default is Sakura with Prism in pink and violet. The style endpoint is undocumented for bots; "
            "a style is saved only after Discord accepts the request."
        ),
    )
    @commands.check(bot_owner_only)
    async def namestyle(self, ctx: commands.Context) -> None:
        """Apply this server's saved display-name style (or the default if none is saved)."""
        if ctx.guild is None:
            await ctx.reply(f"{INFO} `namestyle` needs to be used in a server.", mention_author=False)
            return
        async with self._apply_lock:
            style = await self._current_guild_style(ctx.guild.id)
            result, save_error = await self._apply_guild_and_save(ctx.guild, style)
        await self._respond_to_apply(ctx, result, style, f"**{ctx.guild.name}**", save_error)

    @namestyle.command(
        name="show",
        aliases=["status", "current"],
        help="Show the locally saved style for this server and the bot's Change Nickname permission. Sends nothing to Discord.",
    )
    async def show(self, ctx: commands.Context) -> None:
        if ctx.guild is None:
            await ctx.reply(f"{INFO} `namestyle show` needs to be used in a server.", mention_author=False)
            return
        record = await self._get_guild_record(ctx.guild.id)
        permitted, permission_label = self._guild_permission_state(
            ctx.guild,
            getattr(getattr(self.bot, "user", None), "id", None),
        )
        if record is None:
            saved_text = "No style has been confirmed and saved for this server. The next automatic check will try the default style."
        elif not record.enabled:
            saved_text = "The style was reset here. Automatic checks will leave this server plain until you apply a style again."
        elif record.style is None:
            saved_text = "The saved style could not be read; the next successful request will replace it with the default."
        else:
            saved_text = f"Saved style: **{record.style.label}**."
        if permitted is None:
            permission_text = permission_label
        else:
            permission_text = "Yes" if permitted else "No"
        await ctx.reply(
            f"{XYPHER_SEARCH} **Display name style — {ctx.guild.name}**\n{saved_text}\n"
            f"Bot has Change Nickname permission: **{permission_text}**.\n"
            "This command only reads local state and cached permissions; it sends no request to Discord.",
            mention_author=False,
        )

    @namestyle.command(
        name="font",
        help="Change this server's font and apply it. Use `namestyle fonts` to see documented names and IDs.",
    )
    async def font(self, ctx: commands.Context, *, name: str) -> None:
        if ctx.guild is None:
            await ctx.reply(f"{INFO} `namestyle font` needs to be used in a server.", mention_author=False)
            return
        font_id = FONT_IDS.get(_name_key(name))
        if font_id is None:
            await ctx.reply(
                f"{CROSS} Unknown font `{name}`. Use `namestyle fonts` to list supported documented IDs.",
                mention_author=False,
            )
            return
        current = await self._current_guild_style(ctx.guild.id)
        style = DisplayNameStyle(font_id, current.effect_id, current.colors)
        await self._apply_current_style(ctx, style)

    @namestyle.command(
        name="effect",
        help="Change this server's effect and apply it. Use `namestyle effects` for IDs and color counts; `none` requests no effect.",
    )
    async def effect(self, ctx: commands.Context, *, name: str) -> None:
        if ctx.guild is None:
            await ctx.reply(f"{INFO} `namestyle effect` needs to be used in a server.", mention_author=False)
            return
        key = _name_key(name)
        if key in {"none", "noeffect", "off"}:
            style = DisplayNameStyle((await self._current_guild_style(ctx.guild.id)).font_id, 0, ())
        else:
            effect_id = EFFECT_IDS.get(key)
            if effect_id is None:
                await ctx.reply(
                    f"{CROSS} Unknown effect `{name}`. Use `namestyle effects` to list documented IDs.",
                    mention_author=False,
                )
                return
            current = await self._current_guild_style(ctx.guild.id)
            if effect_id in SINGLE_COLOR_EFFECTS:
                colors = (current.colors[0] if current.colors else DEFAULT_STYLE[2][0],)
            elif len(current.colors) >= 2:
                colors = current.colors[:2]
            else:
                colors = DEFAULT_STYLE[2]
            style = DisplayNameStyle(current.font_id, effect_id, tuple(colors))
        await self._apply_current_style(ctx, style)

    @namestyle.command(
        name="color",
        aliases=["colour", "colors", "colours"],
        help="Change one or two colors using names or #RRGGBB values, then apply the style.",
    )
    async def color(
        self,
        ctx: commands.Context,
        first: str,
        second: Optional[str] = None,
    ) -> None:
        if ctx.guild is None:
            await ctx.reply(f"{INFO} `namestyle color` needs to be used in a server.", mention_author=False)
            return
        try:
            colors = (parse_color(first),) if second is None else (parse_color(first), parse_color(second))
        except ValueError as exc:
            await ctx.reply(f"{CROSS} {exc} Examples: `namestyle color blue green` or `namestyle color #FF79C6 #9B59B6`.", mention_author=False)
            return
        current = await self._current_guild_style(ctx.guild.id)
        count_error = _style_color_count_error(current.effect_id, len(colors))
        if count_error:
            await ctx.reply(f"{CROSS} {count_error}", mention_author=False)
            return
        await self._apply_current_style(ctx, DisplayNameStyle(current.font_id, current.effect_id, colors))

    @namestyle.command(
        name="fonts",
        help="List documented font names and Discord IDs. The reference is unofficial; the request response is authoritative.",
    )
    async def fonts(self, ctx: commands.Context) -> None:
        lines = []
        for name, font_id, deprecated in FONT_OPTIONS:
            notes = []
            if deprecated:
                notes.append("deprecated in the reference")
            if font_id in FONT_SINGLE_SOURCE_IDS:
                notes.append("single-source")
            note = f" — {', '.join(notes)}" if notes else ""
            lines.append(f"`{font_id:>2}` **{name}**{note}")
        embed = discord.Embed(
            title=f"{REDRULESBOOK} Display Name Fonts",
            description=(
                "IDs come from community-maintained API references, not an official bot API guarantee. "
                "Tempo, Monkey Bars, Mainframe, Headbang, and Journal appear in only one current reference. "
                "A failed request is not saved.\n\n" + "\n".join(lines)
            ),
            color=0xD946EF,
        )
        await ctx.reply(embed=embed, mention_author=False)

    @namestyle.command(
        name="effects",
        help="List documented effects, IDs, and color counts. Prism and Gummy have single-source support only.",
    )
    async def effects(self, ctx: commands.Context) -> None:
        lines = []
        for name, effect_id, colors, single_source in EFFECT_OPTIONS:
            note = " † single-source; Discord may refuse it" if single_source else ""
            lines.append(f"`{effect_id}` **{name}** — {colors} color{'s' if colors != '1' else ''}{note}")
        embed = discord.Embed(
            title=f"{EMOTE} Display Name Effects",
            description=(
                "Documented color ranges may differ from what the bot endpoint accepts; this command allows at most two colors. "
                "Discord's response is authoritative, and failed requests are not saved.\n\n"
                + "\n".join(lines)
                + "\n\n`none` uses effect ID 0 and an empty color list; Discord may refuse that reset form."
            ),
            color=0xD946EF,
        )
        await ctx.reply(embed=embed, mention_author=False)

    @namestyle.command(
        name="reset",
        aliases=["clear", "remove"],
        help="Try to clear this server's style. If Discord refuses the clear, try Default font + solid white; save only an accepted result.",
    )
    async def reset(self, ctx: commands.Context) -> None:
        if ctx.guild is None:
            await ctx.reply(f"{INFO} `namestyle reset` needs to be used in a server.", mention_author=False)
            return
        async with self._apply_lock:
            clear_result = await self._apply_guild_payload(
                ctx.guild,
                {
                    "display_name_font_id": None,
                    "display_name_effect_id": None,
                    "display_name_colors": [],
                },
            )
            if clear_result.accepted:
                try:
                    await self._mark_guild_reset(ctx.guild.id)
                except Exception as exc:
                    await ctx.reply(
                        f"{TICK} Discord accepted the clear for **{ctx.guild.name}**, but the local reset marker could not be saved; automatic reapplication may restore the default. ({exc})",
                        mention_author=False,
                    )
                    return
                await ctx.reply(
                    f"{TICK} Discord accepted the clear for **{ctx.guild.name}**. The saved style was removed; automatic checks will leave this server plain.",
                    mention_author=False,
                )
                return
            if not clear_result.request_sent or clear_result.status is None:
                await ctx.reply(
                    f"{ZWARNING} Discord did not confirm a reset for **{ctx.guild.name}**. No reset was saved; any previous saved style is unchanged. {clear_result.message}",
                    mention_author=False,
                )
                return

            fallback = _style_from_tuple(RESET_FALLBACK_STYLE)
            fallback_result, save_error = await self._apply_guild_and_save(ctx.guild, fallback)
        if not fallback_result.accepted:
            await ctx.reply(
                f"{ZWARNING} Discord refused the clear and the plain Default/solid fallback. The reset was not saved; any previous saved style is unchanged. Clear: {clear_result.message} Fallback: {fallback_result.message}",
                mention_author=False,
            )
            return
        if save_error:
            await ctx.reply(
                f"{TICK} Discord refused the clear, but accepted the plain fallback **{fallback.label}**. The local save failed, so automatic reapplication is not guaranteed. ({save_error})",
                mention_author=False,
            )
            return
        await ctx.reply(
            f"{TICK} Discord refused the clear, but accepted the plain fallback **{fallback.label}**. That accepted fallback was saved.",
            mention_author=False,
        )

    @namestyle.command(
        name="all",
        aliases=["everyone", "everywhere"],
        help="Apply this server's saved style in every server the bot is in and list the servers Discord refused.",
    )
    async def all_servers(self, ctx: commands.Context) -> None:
        if ctx.guild is None:
            await ctx.reply(f"{INFO} `namestyle all` needs to be used in a server.", mention_author=False)
            return
        style = await self._current_guild_style(ctx.guild.id)
        await self._apply_to_all_guilds(ctx, style, title="Server style sync")

    @namestyle.command(
        name="sync",
        aliases=["auto"],
        help="Apply the default Sakura/Prism pink-to-violet style to the global profile and every server, replacing saved server choices.",
    )
    async def sync_default(self, ctx: commands.Context) -> None:
        style = _style_from_tuple(DEFAULT_STYLE)
        await self._sync_default_everywhere(ctx, style)

    @namestyle.command(
        name="global",
        aliases=["dm", "dms"],
        help="Apply the default Sakura/Prism pink-to-violet style to the bot's global profile only. Discord may refuse bot profile edits.",
    )
    async def global_profile(self, ctx: commands.Context) -> None:
        style = _style_from_tuple(DEFAULT_STYLE)
        async with self._apply_lock:
            result, save_error = await self._apply_global_and_save(style)
        await self._respond_to_apply(ctx, result, style, "the bot's global profile (the name shown in DMs)", save_error)

    async def _apply_current_style(self, ctx: commands.Context, style: DisplayNameStyle) -> None:
        async with self._apply_lock:
            result, save_error = await self._apply_guild_and_save(ctx.guild, style)
        await self._respond_to_apply(ctx, result, style, f"**{ctx.guild.name}**", save_error)

    async def _apply_to_all_guilds(
        self,
        ctx: commands.Context,
        style: DisplayNameStyle,
        *,
        title: str,
    ) -> None:
        guilds = list(getattr(self.bot, "guilds", ()) or ())
        failures: list[str] = []
        accepted = 0
        save_failures: list[str] = []
        async with self._apply_lock:
            for index, guild in enumerate(guilds):
                result, save_error = await self._apply_guild_and_save(guild, style)
                if result.accepted:
                    accepted += 1
                    if save_error:
                        save_failures.append(f"{guild.name} (`{guild.id}`): local save failed")
                else:
                    failures.append(f"{guild.name} (`{guild.id}`): {result.message}")
                if index + 1 < len(guilds):
                    await asyncio.sleep(BULK_REQUEST_DELAY_SECONDS)
        await self._send_bulk_report(ctx, title, accepted, len(guilds), failures, save_failures)

    async def _sync_default_everywhere(self, ctx: commands.Context, style: DisplayNameStyle) -> None:
        guilds = list(getattr(self.bot, "guilds", ()) or ())
        failures: list[str] = []
        save_failures: list[str] = []
        accepted_guilds = 0
        global_result: Optional[ApplyResult] = None
        async with self._apply_lock:
            global_result, global_save_error = await self._apply_global_and_save(style)
            if global_result.accepted and global_save_error:
                save_failures.append("Global profile: local save failed")
            elif not global_result.accepted:
                failures.append(f"Global profile: {global_result.message}")

            for index, guild in enumerate(guilds):
                result, save_error = await self._apply_guild_and_save(guild, style)
                if result.accepted:
                    accepted_guilds += 1
                    if save_error:
                        save_failures.append(f"{guild.name} (`{guild.id}`): local save failed")
                else:
                    failures.append(f"{guild.name} (`{guild.id}`): {result.message}")
                if index + 1 < len(guilds):
                    await asyncio.sleep(BULK_REQUEST_DELAY_SECONDS)
        await self._send_bulk_report(
            ctx,
            "Default style sync",
            accepted_guilds,
            len(guilds),
            failures,
            save_failures,
            global_result=global_result,
        )

    async def _send_bulk_report(
        self,
        ctx: commands.Context,
        title: str,
        accepted: int,
        total: int,
        failures: list[str],
        save_failures: list[str],
        *,
        global_result: Optional[ApplyResult] = None,
    ) -> None:
        global_status = ""
        if global_result is not None:
            global_status = "\nGlobal profile: " + ("Discord accepted" if global_result.accepted else "Discord refused")
        summary = (
            f"{TICK} **{title} finished.** Discord accepted **{accepted}/{total}** server request(s)."
            f"{global_status}\n"
            "Only requests Discord accepted were saved."
        )
        await ctx.reply(summary, mention_author=False)
        details = [f"Discord refused — {entry}" for entry in failures]
        details.extend(f"Discord accepted but local save failed — {entry}" for entry in save_failures)
        if not details:
            await ctx.reply(f"{TICK} No failures to report.", mention_author=False)
            return
        # Keep each follow-up well under Discord's 2,000-character message limit.
        chunks: list[str] = []
        current = ""
        for entry in details:
            line = f"• {entry}\n"
            if current and len(current) + len(line) > 1750:
                chunks.append(current.rstrip())
                current = ""
            current += line
        if current:
            chunks.append(current.rstrip())
        for index, chunk in enumerate(chunks, start=1):
            await ctx.reply(
                f"**Failures / save issues ({index}/{len(chunks)}):**\n{chunk}",
                mention_author=False,
            )

    async def _reapply_all(self, *, reason: str) -> None:
        try:
            async with self._apply_lock:
                global_style = await self._get_global_style() or _style_from_tuple(DEFAULT_STYLE)
                global_result, global_save_error = await self._apply_global_and_save(global_style)
                if not global_result.accepted:
                    logger.info("Global display-name reapply (%s) was refused: %s", reason, global_result.message)
                elif global_save_error:
                    logger.error("Global display-name reapply succeeded but save failed: %s", global_save_error)

                guilds = list(getattr(self.bot, "guilds", ()) or ())
                for index, guild in enumerate(guilds):
                    record = await self._get_guild_record(guild.id)
                    if record is not None and not record.enabled:
                        continue
                    style = record.style if record and record.style else _style_from_tuple(DEFAULT_STYLE)
                    result, save_error = await self._apply_guild_and_save(guild, style)
                    if not result.accepted:
                        logger.info(
                            "Display-name reapply (%s) refused in %s (%s): %s",
                            reason,
                            getattr(guild, "name", "unknown guild"),
                            guild.id,
                            result.message,
                        )
                    elif save_error:
                        logger.error("Guild %s style accepted but save failed: %s", guild.id, save_error)
                    if index + 1 < len(guilds):
                        await asyncio.sleep(BULK_REQUEST_DELAY_SECONDS)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Display-name style reapply failed (%s)", reason)

    @tasks.loop(hours=RETRY_INTERVAL_HOURS)
    async def retry_check(self) -> None:
        await self._reapply_all(reason="periodic retry")

    @retry_check.before_loop
    async def before_retry_check(self) -> None:
        await self.bot.wait_until_ready()
        # The gateway-ready event performs the startup pass. Delay the first
        # periodic pass so we do not immediately duplicate every request.
        await asyncio.sleep(RETRY_INTERVAL_HOURS * 60 * 60)

    @commands.Cog.listener()
    async def on_ready(self) -> None:
        # on_ready fires on initial startup and after a fresh gateway reconnect.
        await self._reapply_all(reason="startup / gateway ready")

    @commands.Cog.listener()
    async def on_resumed(self) -> None:
        # A resumed session does not always produce on_ready.
        await self._reapply_all(reason="gateway resumed")

    @commands.Cog.listener()
    async def on_guild_join(self, guild: discord.Guild) -> None:
        record = await self._get_guild_record(guild.id)
        if record is not None and not record.enabled:
            return
        style = record.style if record and record.style else _style_from_tuple(DEFAULT_STYLE)
        async with self._apply_lock:
            result, save_error = await self._apply_guild_and_save(guild, style)
        if not result.accepted:
            logger.info("Default style on guild join was refused in %s (%s): %s", guild.name, guild.id, result.message)
        elif save_error:
            logger.error("Guild %s accepted join style but save failed: %s", guild.id, save_error)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Namestyle(bot))
