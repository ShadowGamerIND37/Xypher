# ╔══════════════════════════════════════════════════════════════════╗
# ║                                                                  ║
# ║   ░█▀▀░█▀█░█▀▄░█▀▀░█░█   ░█▀▄░█▀▀░█░█░█▀▀                     ║
# ║   ░█░░░█░█░█░█░█▀▀░▄▀▄   ░█░█░█▀▀░▀▄▀░▀▀█                     ║
# ║   ░▀▀▀░▀▀▀░▀▀░░▀▀▀░▀░▀   ░▀▀░░▀▀▀░░▀░░▀▀▀                     ║
# ║                                                                  ║
# ║            © 2026 ShadowGamerIND — All Rights Reserved           ║
# ║                                                                  ║
# ║   Xypher Bot-Owner Global DM Broadcast Cog (/dmall)              ║
# ║   Owner-Only • Cross-Server Dedup • Test DM • Pause/Resume •     ║
# ║   Custom Title & Banner • Live Stats • Safety Circuit-Breakers   ║
# ║                                                                  ║
# ╚══════════════════════════════════════════════════════════════════╝

from __future__ import annotations

import asyncio
import logging
import re
import time
from typing import Any, Dict, List, Optional, Set, Tuple

import discord
from discord import app_commands
from discord.ext import commands

from utils.config import BRAND_NAME, OWNER_IDS
from utils.cv2 import (
    CV2Embed,
    add_action_rows,
    create_error_box,
    create_info_box,
    create_success_box,
    create_warning_box,
)
from utils.emoji import (
    ARROWRED,
    BLACKCROWN,
    CAST,
    CROSS,
    DENIED,
    INFO,
    KING,
    LOADING,
    LOCK,
    MESSAGE,
    ONLINE,
    RED_BUTTON,
    STAR_ALT1,
    TADAA,
    TICK,
    TIME,
    TIMER_ALT1,
    XYPHER_GLOBAL,
    XYPHER_OWNER,
    XYPHERSYS,
    ZARROW,
    ZCOUNTING,
    ZHUMAN,
    ZPAUSE,
    ZPEOPLE,
    ZPLAY,
    ZROCKET,
    ZWARNING,
    _37496ALERT,
)

logger = logging.getLogger("xypher.dmall")

DM_ALL_DELAY_SECONDS: float = 3.0
DM_ALL_PROGRESS_INTERVAL: int = 20
DM_ALL_MAX_CONSECUTIVE_ERRORS: int = 5
_HTTPS_URL_RE = re.compile(r"^https?://[^\s<>\"']+$", re.IGNORECASE)


async def is_bot_owner(bot: Any, user: Any) -> bool:
    """Strictly verify that `user` is a configured bot owner (OWNER_IDS or Discord app owner)."""
    if user is None:
        return False
    uid = getattr(user, "id", None)
    if uid is None:
        return False
    if uid in OWNER_IDS:
        return True
    checker = getattr(bot, "is_owner", None)
    if callable(checker):
        try:
            return bool(await checker(user))
        except Exception:
            return False
    return False


def collect_global_recipients(
    bot: Any,
    exclude_user_id: Optional[int] = None,
    guild_id: Optional[int] = None,
) -> Tuple[List[Any], int]:
    """
    Collect deduplicated non-bot human users across ALL guilds the bot is in
    (or a single guild if `guild_id` is specified).
    Returns (unique_members_or_users, guild_count_scanned).
    """
    seen_ids: Set[int] = set()
    recipients: List[Any] = []
    bot_user_id = getattr(getattr(bot, "user", None), "id", None)

    guilds = list(getattr(bot, "guilds", []) or [])
    if guild_id is not None:
        guilds = [g for g in guilds if getattr(g, "id", None) == guild_id]

    for guild in guilds:
        for member in getattr(guild, "members", []) or []:
            mid = getattr(member, "id", None)
            if mid is None:
                continue
            if getattr(member, "bot", False):
                continue
            if mid == bot_user_id or (exclude_user_id is not None and mid == exclude_user_id):
                continue
            if mid in seen_ids:
                continue
            seen_ids.add(mid)
            recipients.append(member)

    return recipients, len(guilds)


def collect_global_reach_stats(bot: Any, exclude_user_id: Optional[int] = None) -> Dict[str, int]:
    """Calculate global cross-server reach statistics including deduplication savings."""
    bot_user_id = getattr(getattr(bot, "user", None), "id", None)
    guilds = list(getattr(bot, "guilds", []) or [])
    total_human_slots = 0
    seen_ids: Set[int] = set()
    for guild in guilds:
        for member in getattr(guild, "members", []) or []:
            mid = getattr(member, "id", None)
            if mid is None or getattr(member, "bot", False):
                continue
            if mid == bot_user_id or (exclude_user_id is not None and mid == exclude_user_id):
                continue
            total_human_slots += 1
            seen_ids.add(mid)
    unique_count = len(seen_ids)
    return {
        "guild_count": len(guilds),
        "total_human_slots": total_human_slots,
        "unique_users": unique_count,
        "duplicates_avoided": max(0, total_human_slots - unique_count),
    }


def _format_duration(seconds: float) -> str:
    secs = max(0, int(round(seconds)))
    if secs < 60:
        return f"{secs}s"
    mins, rem = divmod(secs, 60)
    if mins < 60:
        return f"{mins}m {rem}s"
    hrs, rem_m = divmod(mins, 60)
    return f"{hrs}h {rem_m}m"


def _progress_bar(done: int, total: int, width: int = 12) -> str:
    if total <= 0:
        return f"`{'█' * width}` **100%**"
    ratio = max(0.0, min(1.0, done / total))
    filled = int(round(ratio * width))
    return f"`{'█' * filled}{'░' * (width - filled)}` **{int(round(ratio * 100))}%**"


def build_broadcast_dm_embed(
    text: str,
    title: Optional[str] = None,
    image_url: Optional[str] = None,
) -> discord.Embed:
    """Build the formatted DM announcement embed delivered to users."""
    clean_title = (title or f"Announcement from {BRAND_NAME}").strip()
    embed = discord.Embed(
        title=f"{CAST} {clean_title}"[:256],
        description=text[:4000],
        color=0x5865F2,
        timestamp=discord.utils.utcnow(),
    )
    if image_url and _HTTPS_URL_RE.match(image_url.strip()):
        embed.set_image(url=image_url.strip())
    embed.set_footer(text=f"Global Announcement • {BRAND_NAME} Official")
    return embed


def build_dm_all_progress_embed(
    title: str,
    total: int,
    sent: int,
    closed: int,
    failed: int,
    guild_count: int,
    note: str = "",
    color: int = 0x5865F2,
    elapsed_seconds: Optional[float] = None,
    delay_seconds: float = DM_ALL_DELAY_SECONDS,
    paused: bool = False,
) -> discord.Embed:
    processed = sent + closed + failed
    delivery_rate = int(round((sent / processed) * 100)) if processed > 0 else 0
    remaining = max(0, total - processed)
    eta_text = _format_duration(remaining * delay_seconds) if remaining > 0 else "0s"

    lines = [
        f"{_progress_bar(processed, total)} (`{processed}/{total}`)",
        "",
        f"{TICK} **Delivered:** `{sent}` *(Delivery Rate: `{delivery_rate}%`)*",
        f"{LOCK} **DMs Closed:** `{closed}`",
        f"{CROSS} **Failed:** `{failed}`",
        f"{XYPHER_GLOBAL} **Servers Scanned:** `{guild_count}` • {ZPEOPLE} **Unique Users:** `{total}`",
    ]
    timing_parts: List[str] = []
    if elapsed_seconds is not None:
        timing_parts.append(f"{TIME} **Elapsed:** `{_format_duration(elapsed_seconds)}`")
    if remaining > 0 and not paused:
        timing_parts.append(f"{TIMER_ALT1} **ETA:** `~{eta_text}`")
    if paused:
        timing_parts.append(f"{ZPAUSE} **Status:** `PAUSED`")
    if timing_parts:
        lines.append(" • ".join(timing_parts))
    if note:
        lines.extend(["", f"> {note}"])

    embed = discord.Embed(
        title=title,
        description="\n".join(lines),
        color=color,
        timestamp=discord.utils.utcnow(),
    )
    embed.set_footer(text=f"{BRAND_NAME} • Bot Owner Global DM Broadcast")
    return embed


class DMAllStopView:
    """Build Components V2 pause/stop controls for a global DM broadcast."""

    def __init__(self, cog: "DMAll") -> None:
        self.cog = cog

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if await is_bot_owner(self.cog.bot, interaction.user):
            return True
        await interaction.response.send_message(
            view=create_error_box(
                "Insufficient Permissions",
                "Only the bot owner can control a global DM broadcast.",
            ),
            ephemeral=True,
        )
        return False

    async def toggle_pause(
        self,
        interaction: discord.Interaction,
        button: discord.ui.Button,
        view: CV2Embed,
    ) -> None:
        if not await self.interaction_check(interaction):
            return
        self.cog.is_paused = not self.cog.is_paused
        if self.cog.is_paused:
            button.label = "Resume"
            button.style = discord.ButtonStyle.success
            button.emoji = ZPLAY
            msg = f"{ZPAUSE} Global DM broadcast paused. Click Resume to continue."
        else:
            button.label = "Pause"
            button.style = discord.ButtonStyle.secondary
            button.emoji = ZPAUSE
            msg = f"{ZPLAY} Global DM broadcast resumed."
        await interaction.response.edit_message(view=view)
        await interaction.followup.send(view=create_info_box("Broadcast Updated", msg), ephemeral=True)

    async def stop_sending(self, interaction: discord.Interaction) -> None:
        if not await self.interaction_check(interaction):
            return
        self.cog.stop_requested = True
        self.cog.is_paused = False
        await interaction.response.send_message(
            view=create_warning_box(
                "Stopping Broadcast",
                "The global DM broadcast will stop after the current message.",
            ),
            ephemeral=True,
        )

    def build(self, embed: discord.Embed) -> CV2Embed:
        """Render progress details and controls in one Components V2 layout."""
        view = CV2Embed.from_embed(embed, timeout=None)
        pause_button = discord.ui.Button(
            label="Pause",
            style=discord.ButtonStyle.secondary,
            emoji=ZPAUSE,
            custom_id=f"dmall:pause:{id(view):x}",
        )
        stop_button = discord.ui.Button(
            label="Stop Broadcast",
            style=discord.ButtonStyle.danger,
            emoji=RED_BUTTON,
            custom_id=f"dmall:stop:{id(view):x}",
        )

        async def toggle(interaction: discord.Interaction) -> None:
            await self.toggle_pause(interaction, pause_button, view)

        async def stop(interaction: discord.Interaction) -> None:
            await self.stop_sending(interaction)

        pause_button.callback = toggle
        stop_button.callback = stop
        add_action_rows(view.container, [pause_button, stop_button])
        view.broadcast_buttons = [pause_button, stop_button]
        return view


class DMAllConfirmView:
    """Build a V2 confirmation card with test, send, and cancel actions."""

    def __init__(
        self,
        cog: "DMAll",
        author_id: int,
        recipients: List[Any],
        guild_count: int,
        text: str,
        title: Optional[str] = None,
        image_url: Optional[str] = None,
    ) -> None:
        self.cog = cog
        self.author_id = author_id
        self.recipients = recipients
        self.guild_count = guild_count
        self.text = text
        self.title = title
        self.image_url = image_url

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id == self.author_id and await is_bot_owner(self.cog.bot, interaction.user):
            return True
        await interaction.response.send_message(
            view=create_error_box(
                "Not Allowed",
                "Only the bot owner who initiated this command can confirm, test, or cancel it.",
            ),
            ephemeral=True,
        )
        return False

    async def send_now(self, interaction: discord.Interaction, view: CV2Embed) -> None:
        if not await self.interaction_check(interaction):
            return
        if self.cog.is_running:
            await interaction.response.send_message(
                view=create_warning_box("Broadcast Already Running", "A global DM broadcast is already running."),
                ephemeral=True,
            )
            return

        self.cog.is_running = True
        self.cog.is_paused = False
        self.cog.stop_requested = False
        view.stop()
        await interaction.response.edit_message(
            view=create_success_box(
                "Global DM Broadcast Launched",
                f"{LOADING} Sending to **{len(self.recipients):,}** unique user(s) across **{self.guild_count}** server(s).\n"
                f"{ZARROW} Live progress and Pause / Stop controls will appear below.",
            ),
            embed=None,
        )
        task = asyncio.create_task(
            self.cog.run_global_dm_all(
                channel=interaction.channel,
                recipients=self.recipients,
                guild_count=self.guild_count,
                text=self.text,
                title=self.title,
                image_url=self.image_url,
            )
        )
        self.cog._active_task = task
        task.add_done_callback(lambda _: setattr(self.cog, "_active_task", None))

    async def test_self(self, interaction: discord.Interaction) -> None:
        """Send a V2 preview copy to the Bot Owner's own DMs."""
        if not await self.interaction_check(interaction):
            return
        dm_view = CV2Embed.from_embed(
            build_broadcast_dm_embed(self.text, title=self.title, image_url=self.image_url)
        )
        try:
            await interaction.user.send(view=dm_view)
            await interaction.response.send_message(
                view=create_success_box(
                    "Test Preview Sent",
                    "Check your inbox, then return here to send the broadcast.",
                ),
                ephemeral=True,
            )
        except (discord.Forbidden, discord.HTTPException):
            await interaction.response.send_message(
                view=create_error_box("Could Not Send Preview", "Make sure your server DMs are open."),
                ephemeral=True,
            )

    async def cancel(self, interaction: discord.Interaction, view: CV2Embed) -> None:
        if not await self.interaction_check(interaction):
            return
        view.stop()
        await interaction.response.edit_message(
            view=create_warning_box("Broadcast Cancelled", "Cancelled cleanly — zero DMs were sent."),
            embed=None,
        )

    def build(self, embed: discord.Embed) -> CV2Embed:
        """Render a confirmation preview and attach owner-guarded controls."""
        view = CV2Embed.from_embed(embed, timeout=90)
        send_button = discord.ui.Button(
            label="Send to All Users",
            style=discord.ButtonStyle.danger,
            emoji=ZROCKET,
            custom_id=f"dmall:send:{id(view):x}",
        )
        test_button = discord.ui.Button(
            label="Test DM Myself",
            style=discord.ButtonStyle.primary,
            emoji=MESSAGE,
            custom_id=f"dmall:test:{id(view):x}",
        )
        cancel_button = discord.ui.Button(
            label="Cancel",
            style=discord.ButtonStyle.secondary,
            emoji=CROSS,
            custom_id=f"dmall:cancel:{id(view):x}",
        )

        async def send(interaction: discord.Interaction) -> None:
            await self.send_now(interaction, view)

        async def test(interaction: discord.Interaction) -> None:
            await self.test_self(interaction)

        async def cancel(interaction: discord.Interaction) -> None:
            await self.cancel(interaction, view)

        send_button.callback = send
        test_button.callback = test
        cancel_button.callback = cancel
        buttons = [send_button, test_button, cancel_button]
        add_action_rows(view.container, buttons)
        view.broadcast_buttons = buttons

        async def on_timeout() -> None:
            for button in buttons:
                button.disabled = True
            if view.message is not None:
                try:
                    await view.message.edit(view=view)
                except discord.HTTPException:
                    pass

        view.on_timeout = on_timeout
        return view


class DMAll(commands.Cog):
    """Bot-Owner-Only Global DM Broadcast across all servers."""

    def __init__(self, bot: Any, delay_seconds: float = DM_ALL_DELAY_SECONDS):
        self.bot = bot
        self.delay_seconds = delay_seconds
        self.is_running: bool = False
        self.is_paused: bool = False
        self.stop_requested: bool = False
        self._active_task: Optional[asyncio.Task] = None
        self._last_stats: Optional[Dict[str, Any]] = None

    async def cog_unload(self) -> None:
        self.stop_requested = True
        self.is_paused = False
        if self._active_task is not None and not self._active_task.done():
            self._active_task.cancel()

    async def cog_command_error(self, ctx: commands.Context, error: commands.CommandError) -> None:
        orig = getattr(error, "original", error)
        cmd_name = ctx.command.qualified_name if ctx.command else "dmall"
        prefix = getattr(ctx, "clean_prefix", "/") or "/"

        if isinstance(orig, commands.MissingRequiredArgument):
            embed = discord.Embed(
                title=f"{ZWARNING} Missing Required Argument",
                description=(
                    f"{CROSS} Missing required parameter: **`{orig.param.name}`**\n"
                    f"{ZARROW} **Usage:** `{prefix}{cmd_name} {ctx.command.signature if ctx.command else ''}`\n"
                    f"{INFO} Example: `{prefix}dmall Big announcement for all servers!`"
                ),
                color=0xF59E0B,
                timestamp=discord.utils.utcnow(),
            )
            embed.set_footer(text=f"{BRAND_NAME} • Owner Global DM Broadcast")
            await ctx.send(view=CV2Embed.from_embed(embed))
            return

        if isinstance(orig, commands.BadArgument):
            await ctx.send(view=create_error_box("Invalid Argument", str(orig)))
            return

        if isinstance(orig, commands.CheckFailure):
            await ctx.send(
                view=create_error_box("Bot Owner Only", f"Only the bot owner can run `{cmd_name}`.")
            )
            return

        logger.error("Unhandled error in DMAll command '%s': %s", cmd_name, orig, exc_info=orig)
        await ctx.send(
            view=create_error_box("Command Error", f"Something went wrong while running `{cmd_name}`.")
        )

    async def run_global_dm_all(
        self,
        channel: Any,
        recipients: List[Any],
        guild_count: int,
        text: str,
        title: Optional[str] = None,
        image_url: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Deliver DMs sequentially with pacing, pause/resume, live progress updates, and safety circuit-breakers."""
        self.is_running = True
        self.is_paused = False
        self.stop_requested = False

        started_at = time.monotonic()
        total = len(recipients)
        sent = 0
        closed = 0
        failed = 0
        consecutive_bad = 0
        stopped = False
        aborted = ""

        dm_embed = build_broadcast_dm_embed(text=text, title=title, image_url=image_url)

        progress: Optional[Any] = None
        progress_controls = DMAllStopView(self)
        if channel is not None and hasattr(channel, "send"):
            try:
                progress = await channel.send(
                    view=progress_controls.build(
                        build_dm_all_progress_embed(
                            f"{LOADING} Sending Global DMs...",
                            total,
                            0,
                            0,
                            0,
                            guild_count,
                            elapsed_seconds=0.0,
                            delay_seconds=self.delay_seconds,
                        )
                    )
                )
            except discord.HTTPException:
                progress = None

        try:
            for index, user in enumerate(recipients, start=1):
                # Support live Pause / Resume cleanly
                while self.is_paused and not self.stop_requested:
                    await asyncio.sleep(0.5)

                if self.stop_requested:
                    stopped = True
                    break
                try:
                    await user.send(view=CV2Embed.from_embed(dm_embed))
                    sent += 1
                    consecutive_bad = 0
                except discord.Forbidden as err:
                    if getattr(err, "code", None) == 50007:
                        closed += 1
                        consecutive_bad = 0
                    else:
                        failed += 1
                        consecutive_bad += 1
                except discord.HTTPException as err:
                    failed += 1
                    consecutive_bad += 1
                    if getattr(err, "code", None) == 40003:
                        aborted = "Discord reported DMs are being opened too fast (code 40003) — stopped automatically."
                        break
                except Exception as exc:
                    logger.warning("Unexpected error DMing user %s: %s", getattr(user, "id", "?"), exc)
                    failed += 1
                    consecutive_bad += 1

                if consecutive_bad >= DM_ALL_MAX_CONSECUTIVE_ERRORS:
                    aborted = f"{DM_ALL_MAX_CONSECUTIVE_ERRORS} consecutive delivery errors — stopped automatically to protect the bot."
                    break

                if progress is not None and index % DM_ALL_PROGRESS_INTERVAL == 0:
                    try:
                        await progress.edit(
                            view=progress_controls.build(
                                build_dm_all_progress_embed(
                                    f"{LOADING} Sending Global DMs...",
                                    total,
                                    sent,
                                    closed,
                                    failed,
                                    guild_count,
                                    elapsed_seconds=time.monotonic() - started_at,
                                    delay_seconds=self.delay_seconds,
                                    paused=self.is_paused,
                                )
                            )
                        )
                    except discord.HTTPException:
                        pass

                if index < total and self.delay_seconds > 0:
                    await asyncio.sleep(self.delay_seconds)
        finally:
            self.is_running = False
            self.is_paused = False
            self.stop_requested = False

        elapsed = time.monotonic() - started_at
        note = (
            f"{_37496ALERT} {aborted}"
            if aborted
            else (f"{ZWARNING} Stopped by Bot Owner." if stopped else f"{TADAA} Finished cleanly across all target servers!")
        )
        final_color = 0xEF4444 if aborted else (0xF59E0B if stopped else 0x10B981)
        final_title = (
            f"{_37496ALERT} Global DM Broadcast Aborted"
            if aborted
            else (f"{ZWARNING} Global DM Broadcast Stopped" if stopped else f"{TADAA} Global DM Broadcast Finished")
        )
        final_embed = build_dm_all_progress_embed(
            final_title,
            total,
            sent,
            closed,
            failed,
            guild_count,
            note=note,
            color=final_color,
            elapsed_seconds=elapsed,
            delay_seconds=self.delay_seconds,
        )
        if progress is not None:
            try:
                await progress.edit(view=CV2Embed.from_embed(final_embed))
            except discord.HTTPException:
                pass
        elif channel is not None and hasattr(channel, "send"):
            try:
                await channel.send(view=CV2Embed.from_embed(final_embed))
            except discord.HTTPException:
                pass

        result = {
            "total": total,
            "sent": sent,
            "closed": closed,
            "failed": failed,
            "guild_count": guild_count,
            "stopped": stopped,
            "aborted": aborted,
            "elapsed_seconds": round(elapsed, 2),
        }
        self._last_stats = result
        return result

    @commands.hybrid_command(
        name="dmall",
        description="[Bot Owner Only] DM all unique users across all servers where the bot is in",
    )
    @app_commands.describe(
        message="Message to broadcast (use \\n for new lines, 1–1800 chars)",
        title="Optional custom embed title for the announcement",
        image_url="Optional banner image URL (https://...)",
        guild_id="Optional: limit broadcast to one server ID (leave blank for ALL servers)",
    )
    async def dm_all_command(
        self,
        ctx: commands.Context,
        *,
        message: str,
        title: Optional[str] = None,
        image_url: Optional[str] = None,
        guild_id: Optional[str] = None,
    ) -> None:
        """Bot-Owner-Only global DM broadcast with confirmation preview, self-test DM, pause/resume & stop controls."""
        if not await is_bot_owner(self.bot, ctx.author):
            embed = discord.Embed(
                title=f"{DENIED} Insufficient Permissions — Bot Owner Only",
                description=(
                    f"{BLACKCROWN} The `dmall` global broadcast command is **strictly restricted to the Bot Owner**.\n"
                    f"{ZWARNING} Server administrators and regular users cannot run this command."
                ),
                color=0xEF4444,
                timestamp=discord.utils.utcnow(),
            )
            await ctx.reply(
                view=create_error_box(
                    "Bot Owner Only",
                    f"{BLACKCROWN} The `dmall` global broadcast command is restricted to the bot owner.\n"
                    f"{ZWARNING} Server administrators and regular users cannot run this command.",
                    footer=f"{BRAND_NAME} • Owner Security Guard",
                ),
                mention_author=False,
            )
            return

        text = message.replace("\\n", "\n").strip()
        if not text or len(text) > 1800:
            await ctx.reply(
                view=create_error_box(
                    "Invalid Message Length",
                    "Message must be between **1** and **1,800** characters.",
                ),
                mention_author=False,
            )
            return

        if image_url and not _HTTPS_URL_RE.match(image_url.strip()):
            await ctx.reply(
                view=create_error_box(
                    "Invalid Image URL",
                    "`image_url` must start with `https://` or `http://`.",
                ),
                mention_author=False,
            )
            return

        if self.is_running:
            await ctx.reply(
                view=create_warning_box(
                    "Broadcast Already Running",
                    f"{LOADING} A global DM broadcast is already in progress.\n"
                    f"{ZARROW} Use the Pause / Stop Broadcast controls or run `/dmallstop`.",
                ),
                mention_author=False,
            )
            return

        target_gid: Optional[int] = None
        if guild_id:
            if not guild_id.strip().isdigit():
                await ctx.reply(
                    view=create_error_box("Invalid Server ID", "`guild_id` must be a numeric Discord server ID."),
                    mention_author=False,
                )
                return
            target_gid = int(guild_id.strip())

        recipients, guild_count = collect_global_recipients(
            self.bot,
            exclude_user_id=ctx.author.id,
            guild_id=target_gid,
        )
        if not recipients:
            await ctx.reply(
                view=create_warning_box(
                    "No Recipients Found",
                    "No eligible non-bot users were found across the target server(s).",
                ),
                mention_author=False,
            )
            return

        est_duration = _format_duration(len(recipients) * self.delay_seconds)
        scope_label = f"server `{target_gid}`" if target_gid else f"**ALL {guild_count} server(s)**"
        title_line = f"{STAR_ALT1} **Custom Title:** `{title.strip()}`\n" if title else ""
        banner_line = f"{ZROCKET} **Banner Image:** Attached\n" if image_url else ""

        preview = discord.Embed(
            title=f"{BLACKCROWN} Confirm Global DM Broadcast",
            description=(
                f"{XYPHER_GLOBAL} **Scope:** {scope_label}\n"
                f"{ZPEOPLE} **Unique Recipients:** **{len(recipients):,}** *(deduplicated across servers)*\n"
                f"{TIMER_ALT1} **Estimated Time:** **~{est_duration}** (`{self.delay_seconds:g}s`/user)\n"
                f"{title_line}{banner_line}\n"
                f"{ARROWRED} **Message Preview:**\n{text[:1000]}\n\n"
                f"{ZWARNING} **Safety Protections:** Closed DMs (`50007`) are skipped automatically, "
                "you can **Test DM Myself** first, and delivery auto-halts on `40003` or 5 consecutive errors."
            ),
            color=0xF59E0B,
            timestamp=discord.utils.utcnow(),
        )
        if image_url:
            preview.set_thumbnail(url=image_url.strip())
        preview.set_footer(text=f"{BRAND_NAME} • Bot Owner Only • Global Deduplicated Reach")
        confirmation = DMAllConfirmView(
            self,
            ctx.author.id,
            recipients,
            guild_count,
            text,
            title=title,
            image_url=image_url,
        )
        await ctx.reply(
            view=confirmation.build(preview),
            mention_author=False,
            allowed_mentions=discord.AllowedMentions.none(),
        )

    @commands.hybrid_command(
        name="dmallstop",
        description="[Bot Owner Only] Stop an active global DM broadcast",
    )
    async def dm_all_stop_command(self, ctx: commands.Context) -> None:
        """Emergency stop for an active global DM broadcast (Bot-Owner only)."""
        if not await is_bot_owner(self.bot, ctx.author):
            await ctx.reply(
                view=create_error_box("Bot Owner Only", "Only the bot owner can run `dmallstop`."),
                mention_author=False,
            )
            return
        if not self.is_running:
            await ctx.reply(
                view=create_warning_box("No Broadcast Running", "There is no global DM broadcast to stop."),
                mention_author=False,
            )
            return
        self.stop_requested = True
        self.is_paused = False
        await ctx.reply(
            view=create_success_box(
                "Stop Signal Sent",
                "The global DM broadcast will halt after the current message.",
            ),
            mention_author=False,
        )

    @commands.hybrid_command(
        name="dmallstats",
        description="[Bot Owner Only] Preview global DM reach, deduplication savings & broadcast status",
    )
    async def dm_all_stats_command(self, ctx: commands.Context) -> None:
        """Show global cross-server DM reach statistics without sending any DMs (Bot-Owner only)."""
        if not await is_bot_owner(self.bot, ctx.author):
            await ctx.reply(
                view=create_error_box("Bot Owner Only", "Only the bot owner can run `dmallstats`."),
                mention_author=False,
            )
            return

        reach = collect_global_reach_stats(self.bot, exclude_user_id=ctx.author.id)
        est = _format_duration(reach["unique_users"] * self.delay_seconds)
        if self.is_running and self.is_paused:
            live_status = f"{ZPAUSE} **PAUSED**"
        elif self.is_running:
            live_status = f"{LOADING} **BROADCASTING LIVE**"
        else:
            live_status = f"{ONLINE} **IDLE / READY**"

        embed = discord.Embed(
            title=f"{KING} Global DM Reach Dashboard — {BRAND_NAME}",
            description=(
                f"{XYPHERSYS} **Broadcast Engine:** {live_status}\n"
                f"{XYPHER_OWNER} **Access Level:** Bot Owner Only"
            ),
            color=0x5865F2,
            timestamp=discord.utils.utcnow(),
        )
        embed.add_field(
            name=f"{XYPHER_GLOBAL} Total Servers",
            value=f"**{reach['guild_count']:,}**",
            inline=True,
        )
        embed.add_field(
            name=f"{ZHUMAN} Unique Human Users",
            value=f"**{reach['unique_users']:,}**",
            inline=True,
        )
        embed.add_field(
            name=f"{ZCOUNTING} Duplicates Prevented",
            value=f"**{reach['duplicates_avoided']:,}**",
            inline=True,
        )
        embed.add_field(
            name=f"{TIMER_ALT1} Full Broadcast ETA",
            value=f"`~{est}` (`{self.delay_seconds:g}s`/user)",
            inline=True,
        )
        if self._last_stats:
            ls = self._last_stats
            embed.add_field(
                name=f"{MESSAGE} Last Broadcast",
                value=f"{TICK} `{ls['sent']}` sent • {LOCK} `{ls['closed']}` closed • {CROSS} `{ls['failed']}` failed",
                inline=False,
            )
        embed.set_footer(text=f"{BRAND_NAME} • Owner Global Reach Analytics")
        await ctx.reply(view=CV2Embed.from_embed(embed), mention_author=False)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(DMAll(bot))
