# ╔══════════════════════════════════════════════════════════════════╗
# ║                                                                  ║
# ║   ░█▀▀░█▀█░█▀▄░█▀▀░█░█   ░█▀▄░█▀▀░█░█░█▀▀                     ║
# ║   ░█░░░█░█░█░█░█▀▀░▄▀▄   ░█░█░█▀▀░▀▄▀░▀▀█                     ║
# ║   ░▀▀▀░▀▀▀░▀▀░░▀▀▀░▀░▀   ░▀▀░░▀▀▀░░▀░░▀▀▀                     ║
# ║                                                                  ║
# ║            © 2026 ShadowGamerIND — All Rights Reserved           ║
# ║                                                                  ║
# ║   Xypher Bot-Owner Global DM Broadcast Cog (/dmall)              ║
# ║   Owner-Only • Cross-Server Dedup • Paced • Confirm • Stop UI    ║
# ║                                                                  ║
# ╚══════════════════════════════════════════════════════════════════╝

from __future__ import annotations

import asyncio
import logging
from typing import Any, Dict, List, Optional, Set, Tuple

import discord
from discord import app_commands
from discord.ext import commands

from utils.config import BRAND_NAME, OWNER_IDS
from utils.emoji import CAST, CROSS, KING, MESSAGE, TICK, ZBAN, ZWARNING

logger = logging.getLogger("xypher.dmall")

DM_ALL_DELAY_SECONDS: float = 3.0
DM_ALL_PROGRESS_INTERVAL: int = 20
DM_ALL_MAX_CONSECUTIVE_ERRORS: int = 5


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


def _progress_bar(done: int, total: int, width: int = 12) -> str:
    if total <= 0:
        return f"`{'█' * width}` **100%**"
    ratio = max(0.0, min(1.0, done / total))
    filled = int(round(ratio * width))
    return f"`{'█' * filled}{'░' * (width - filled)}` **{int(round(ratio * 100))}%**"


def build_dm_all_progress_embed(
    title: str,
    total: int,
    sent: int,
    closed: int,
    failed: int,
    guild_count: int,
    note: str = "",
    color: int = 0x5865F2,
) -> discord.Embed:
    processed = sent + closed + failed
    description = (
        f"{_progress_bar(processed, total)} (`{processed}/{total}`)\n\n"
        f"{TICK} **Sent:** `{sent}`\n"
        f"{ZWARNING} **DMs Closed:** `{closed}`\n"
        f"{CROSS} **Failed:** `{failed}`\n"
        f"{CAST} **Servers Scanned:** `{guild_count}` • **Unique Users:** `{total}`"
    )
    if note:
        description += f"\n\n> {note}"
    embed = discord.Embed(
        title=title,
        description=description,
        color=color,
        timestamp=discord.utils.utcnow(),
    )
    embed.set_footer(text=f"{BRAND_NAME} • Owner Global DM Broadcast")
    return embed


class DMAllStopView(discord.ui.View):
    """Stop button displayed while a global DM broadcast is running (Bot-Owner only)."""

    def __init__(self, cog: "DMAll") -> None:
        super().__init__(timeout=None)
        self.cog = cog

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if await is_bot_owner(self.cog.bot, interaction.user):
            return True
        await interaction.response.send_message(
            f"{CROSS} **Insufficient Permissions:** Only the **Bot Owner** can stop a global DM broadcast.",
            ephemeral=True,
        )
        return False

    @discord.ui.button(label="Stop Broadcast", style=discord.ButtonStyle.danger, emoji=ZBAN)
    async def stop_sending(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        self.cog.stop_requested = True
        await interaction.response.send_message(
            f"{ZWARNING} Stopping global DM broadcast after the current message...",
            ephemeral=True,
        )


class DMAllConfirmView(discord.ui.View):
    """Confirmation prompt before launching a global DM broadcast (Bot-Owner only)."""

    def __init__(
        self,
        cog: "DMAll",
        author_id: int,
        recipients: List[Any],
        guild_count: int,
        text: str,
    ) -> None:
        super().__init__(timeout=90)
        self.cog = cog
        self.author_id = author_id
        self.recipients = recipients
        self.guild_count = guild_count
        self.text = text

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id == self.author_id and await is_bot_owner(self.cog.bot, interaction.user):
            return True
        await interaction.response.send_message(
            f"{CROSS} Only the **Bot Owner** who initiated this command can confirm or cancel it.",
            ephemeral=True,
        )
        return False

    @discord.ui.button(label="Send to All Users", style=discord.ButtonStyle.danger, emoji=MESSAGE)
    async def send_now(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        if self.cog.is_running:
            await interaction.response.send_message(
                f"{ZWARNING} A global DM broadcast is already running.",
                ephemeral=True,
            )
            return

        self.cog.is_running = True
        self.cog.stop_requested = False
        self.stop()
        await interaction.response.edit_message(
            embed=discord.Embed(
                title=f"{TICK} Global DM Broadcast Started",
                description=(
                    f"Sending to **{len(self.recipients)}** unique user(s) across **{self.guild_count}** server(s).\n"
                    "Live progress appears below — you can stop it at any time."
                ),
                color=0x10B981,
                timestamp=discord.utils.utcnow(),
            ),
            view=None,
        )
        task = asyncio.create_task(
            self.cog.run_global_dm_all(
                channel=interaction.channel,
                recipients=self.recipients,
                guild_count=self.guild_count,
                text=self.text,
            )
        )
        self.cog._active_task = task
        task.add_done_callback(lambda _: setattr(self.cog, "_active_task", None))

    @discord.ui.button(label="Cancel", style=discord.ButtonStyle.secondary)
    async def cancel(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        self.stop()
        await interaction.response.edit_message(
            embed=discord.Embed(
                title=f"{CROSS} Broadcast Cancelled",
                description="Nothing was sent.",
                color=0x64748B,
            ),
            view=None,
        )


class DMAll(commands.Cog):
    """Bot-Owner-Only Global DM Broadcast across all servers."""

    def __init__(self, bot: Any, delay_seconds: float = DM_ALL_DELAY_SECONDS):
        self.bot = bot
        self.delay_seconds = delay_seconds
        self.is_running: bool = False
        self.stop_requested: bool = False
        self._active_task: Optional[asyncio.Task] = None

    async def cog_unload(self) -> None:
        self.stop_requested = True
        if self._active_task is not None and not self._active_task.done():
            self._active_task.cancel()

    async def run_global_dm_all(
        self,
        channel: Any,
        recipients: List[Any],
        guild_count: int,
        text: str,
    ) -> Dict[str, Any]:
        """Deliver DMs sequentially with pacing, live progress updates, and safety circuit-breakers."""
        self.is_running = True
        self.stop_requested = False

        total = len(recipients)
        sent = 0
        closed = 0
        failed = 0
        consecutive_bad = 0
        stopped = False
        aborted = ""

        dm_embed = discord.Embed(
            title=f"{CAST} Announcement from {BRAND_NAME}"[:256],
            description=text[:4000],
            color=0x5865F2,
            timestamp=discord.utils.utcnow(),
        )
        dm_embed.set_footer(text=f"Global announcement from {BRAND_NAME} Bot Owner")

        progress: Optional[Any] = None
        if channel is not None and hasattr(channel, "send"):
            try:
                progress = await channel.send(
                    embed=build_dm_all_progress_embed(
                        f"{MESSAGE} Sending Global DMs...", total, 0, 0, 0, guild_count
                    ),
                    view=DMAllStopView(self),
                )
            except discord.HTTPException:
                progress = None

        try:
            for index, user in enumerate(recipients, start=1):
                if self.stop_requested:
                    stopped = True
                    break
                try:
                    await user.send(embed=dm_embed)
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
                            embed=build_dm_all_progress_embed(
                                f"{MESSAGE} Sending Global DMs...",
                                total,
                                sent,
                                closed,
                                failed,
                                guild_count,
                            )
                        )
                    except discord.HTTPException:
                        pass

                if index < total and self.delay_seconds > 0:
                    await asyncio.sleep(self.delay_seconds)
        finally:
            self.is_running = False
            self.stop_requested = False

        note = aborted or ("Stopped by Bot Owner." if stopped else "Finished cleanly.")
        final_color = 0xEF4444 if aborted else (0xF59E0B if stopped else 0x10B981)
        final_embed = build_dm_all_progress_embed(
            f"{MESSAGE} Global DM Broadcast Finished",
            total,
            sent,
            closed,
            failed,
            guild_count,
            note=note,
            color=final_color,
        )
        if progress is not None:
            try:
                await progress.edit(embed=final_embed, view=None)
            except discord.HTTPException:
                pass
        elif channel is not None and hasattr(channel, "send"):
            try:
                await channel.send(embed=final_embed)
            except discord.HTTPException:
                pass

        return {
            "total": total,
            "sent": sent,
            "closed": closed,
            "failed": failed,
            "guild_count": guild_count,
            "stopped": stopped,
            "aborted": aborted,
        }

    @commands.hybrid_command(
        name="dmall",
        description="[Bot Owner Only] DM all unique users across all servers where the bot is in",
    )
    @app_commands.describe(
        message="Message to broadcast (use \\n for new lines, 1–1800 chars)",
        guild_id="Optional: limit broadcast to one server ID (leave blank for ALL servers)",
    )
    async def dm_all_command(
        self,
        ctx: commands.Context,
        *,
        message: str,
        guild_id: Optional[str] = None,
    ) -> None:
        """Bot-Owner-Only global DM broadcast with confirmation preview and live stop button."""
        if not await is_bot_owner(self.bot, ctx.author):
            embed = discord.Embed(
                title=f"{CROSS} Insufficient Permissions — Bot Owner Only",
                description=(
                    f"{KING} The `dmall` global broadcast command is **strictly restricted to the Bot Owner**.\n"
                    "Server administrators and regular users cannot run this command."
                ),
                color=0xEF4444,
                timestamp=discord.utils.utcnow(),
            )
            embed.set_footer(text=f"{BRAND_NAME} • Owner Security Guard")
            await ctx.reply(embed=embed, mention_author=False)
            return

        text = message.replace("\\n", "\n").strip()
        if not text or len(text) > 1800:
            await ctx.reply(
                embed=discord.Embed(
                    title=f"{CROSS} Invalid Message Length",
                    description="Message must be between **1** and **1,800** characters.",
                    color=0xEF4444,
                ),
                mention_author=False,
            )
            return

        if self.is_running:
            await ctx.reply(
                embed=discord.Embed(
                    title=f"{ZWARNING} Broadcast Already Running",
                    description="A global DM broadcast is already in progress. Use the **Stop Broadcast** button or `dmallstop`.",
                    color=0xF59E0B,
                ),
                mention_author=False,
            )
            return

        target_gid: Optional[int] = None
        if guild_id:
            if not guild_id.strip().isdigit():
                await ctx.reply(f"{CROSS} `guild_id` must be a numeric Discord server ID.", mention_author=False)
                return
            target_gid = int(guild_id.strip())

        recipients, guild_count = collect_global_recipients(
            self.bot,
            exclude_user_id=ctx.author.id,
            guild_id=target_gid,
        )
        if not recipients:
            await ctx.reply(
                embed=discord.Embed(
                    title=f"{ZWARNING} No Recipients Found",
                    description="No eligible non-bot users were found across the target server(s).",
                    color=0xF59E0B,
                ),
                mention_author=False,
            )
            return

        est_minutes = max(1, round((len(recipients) * self.delay_seconds) / 60))
        scope_label = f"server `{target_gid}`" if target_gid else f"**ALL {guild_count} server(s)**"
        preview = discord.Embed(
            title=f"{KING} Confirm Global DM Broadcast",
            description=(
                f"This will DM **{len(recipients):,}** unique user(s) across {scope_label} "
                f"(estimated time: **~{est_minutes} min** at `{self.delay_seconds:g}s`/user).\n\n"
                f"**Message Preview:**\n{text[:1000]}\n\n"
                f"{ZWARNING} **Notice:** Mass DMs can trigger Discord rate limits. Users with closed DMs are "
                "skipped automatically, and the broadcast auto-halts on `40003` or 5 consecutive errors."
            ),
            color=0xF59E0B,
            timestamp=discord.utils.utcnow(),
        )
        preview.set_footer(text=f"{BRAND_NAME} • Bot Owner Only • Deduplicated Across All Servers")
        await ctx.reply(
            embed=preview,
            view=DMAllConfirmView(self, ctx.author.id, recipients, guild_count, text),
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
                f"{CROSS} **Insufficient Permissions:** Only the **Bot Owner** can run `dmallstop`.",
                mention_author=False,
            )
            return
        if not self.is_running:
            await ctx.reply(f"{ZWARNING} No global DM broadcast is currently running.", mention_author=False)
            return
        self.stop_requested = True
        await ctx.reply(f"{TICK} Stop signal sent — the global DM broadcast will halt after the current message.", mention_author=False)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(DMAll(bot))
