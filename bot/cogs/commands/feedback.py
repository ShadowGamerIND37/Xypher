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
Xypher Feedback & Review System
Ported from Feedback-Bot (JS -> Python) with Discord Components V2,
persistent SQLite storage, interactive rating modals, screenshot upload
support, channel locking, and rating analytics.
"""

from __future__ import annotations

import asyncio
import datetime
import logging
import os
import re
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

import aiosqlite
import discord
from discord import app_commands, ui
from discord.ext import commands

from utils.Tools import blacklist_check, ignore_check
from utils.config import BRAND_NAME
from utils.cv2 import CV2, build_container
from utils.emoji import (
    CHANNEL,
    CHECKMARK as CHECK_MARK,
    CROSS,
    HEART3,
    HEART_EM,
    INFO,
    LOCK,
    MESSAGE,
    SKIP,
    STAR,
    TADAA,
    WARNING,
    ZARROW,
    ZCIRCLE,
    ZSAFE,
)

logger = logging.getLogger("xypher.feedback")

FEEDBACK_DB_PATH = os.path.join("bot", "db", "feedback.db")
IMAGE_UPLOAD_TIMEOUT = 60  # seconds

# Accent colors matching rating tiers
COLOR_EXCELLENT = 0x57F287  # 4-5 stars (emerald)
COLOR_AVERAGE = 0xFEE75C    # 3 stars (gold)
COLOR_POOR = 0xED4245       # 1-2 stars (crimson)
COLOR_PRIMARY = 0x5865F2    # Panel / neutral accent

_IMAGE_EXT_RE = re.compile(r"\.(png|jpe?g|gif|webp|bmp)(\?.*)?$", re.IGNORECASE)


def rating_color(rating: int) -> int:
    if rating >= 4:
        return COLOR_EXCELLENT
    if rating == 3:
        return COLOR_AVERAGE
    return COLOR_POOR


def format_stars(rating: int) -> str:
    clamped = max(1, min(5, int(rating)))
    return (STAR * clamped) + (ZCIRCLE * (5 - clamped))


def rating_label(rating: int) -> str:
    return {
        5: "Outstanding",
        4: "Great",
        3: "Good",
        2: "Fair",
        1: "Needs Work",
    }.get(max(1, min(5, int(rating))), "Review")


def is_valid_image_url(url: str) -> bool:
    if not url:
        return False
    stripped = url.strip()
    return stripped.startswith(("http://", "https://")) and len(stripped) <= 2048


def is_image_attachment(attachment: discord.Attachment) -> bool:
    if attachment.content_type and attachment.content_type.startswith("image/"):
        return True
    return bool(_IMAGE_EXT_RE.search(attachment.filename or ""))


@dataclass
class PendingImageSubmission:
    guild_id: int
    channel_id: int
    user_id: int
    rating: int
    review: str
    prompt_message: Optional[discord.Message] = None
    timeout_task: Optional[asyncio.Task] = None
    completed: bool = False


class FeedbackDatabase:
    """Async SQLite persistence for guild feedback channels and submitted reviews."""

    def __init__(self, db_path: str = FEEDBACK_DB_PATH) -> None:
        self.db_path = db_path
        self._initialized = False

    async def initialize(self) -> None:
        if self._initialized:
            return
        os.makedirs(os.path.dirname(self.db_path) or ".", exist_ok=True)
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("PRAGMA journal_mode=WAL")
            await db.execute(
                """
                CREATE TABLE IF NOT EXISTS feedback_config (
                    guild_id INTEGER PRIMARY KEY,
                    channel_id INTEGER NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            await db.execute(
                """
                CREATE TABLE IF NOT EXISTS feedback_reviews (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    guild_id INTEGER NOT NULL,
                    user_id INTEGER NOT NULL,
                    username TEXT NOT NULL,
                    rating INTEGER NOT NULL,
                    review TEXT NOT NULL,
                    image_url TEXT,
                    created_at TEXT NOT NULL
                )
                """
            )
            await db.execute(
                "CREATE INDEX IF NOT EXISTS idx_feedback_reviews_guild ON feedback_reviews(guild_id)"
            )
            await db.commit()
        self._initialized = True

    async def set_channel(self, guild_id: int, channel_id: int) -> None:
        await self.initialize()
        now = datetime.datetime.now(datetime.timezone.utc).isoformat()
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                """
                INSERT INTO feedback_config (guild_id, channel_id, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(guild_id) DO UPDATE SET
                    channel_id = excluded.channel_id,
                    updated_at = excluded.updated_at
                """,
                (guild_id, channel_id, now),
            )
            await db.commit()

    async def get_channel(self, guild_id: int) -> Optional[int]:
        await self.initialize()
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute(
                "SELECT channel_id FROM feedback_config WHERE guild_id = ?",
                (guild_id,),
            ) as cursor:
                row = await cursor.fetchone()
                return int(row[0]) if row else None

    async def delete_channel(self, guild_id: int) -> bool:
        await self.initialize()
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute(
                "DELETE FROM feedback_config WHERE guild_id = ?",
                (guild_id,),
            )
            await db.commit()
            return cursor.rowcount > 0

    async def add_review(
        self,
        guild_id: int,
        user_id: int,
        username: str,
        rating: int,
        review: str,
        image_url: Optional[str] = None,
    ) -> int:
        await self.initialize()
        now = datetime.datetime.now(datetime.timezone.utc).isoformat()
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute(
                """
                INSERT INTO feedback_reviews (guild_id, user_id, username, rating, review, image_url, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (guild_id, user_id, username, int(rating), review, image_url, now),
            )
            await db.commit()
            return int(cursor.lastrowid)

    async def get_stats(self, guild_id: int) -> Dict[str, object]:
        await self.initialize()
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute(
                "SELECT COUNT(*), COALESCE(AVG(rating), 0) FROM feedback_reviews WHERE guild_id = ?",
                (guild_id,),
            ) as cursor:
                row = await cursor.fetchone()
                total = int(row[0]) if row else 0
                avg = float(row[1]) if row else 0.0

            counts = {i: 0 for i in range(1, 6)}
            async with db.execute(
                "SELECT rating, COUNT(*) FROM feedback_reviews WHERE guild_id = ? GROUP BY rating",
                (guild_id,),
            ) as cursor:
                async for r_val, cnt in cursor:
                    if 1 <= int(r_val) <= 5:
                        counts[int(r_val)] = int(cnt)

            recent: List[Tuple[str, int, str]] = []
            async with db.execute(
                """
                SELECT username, rating, review
                FROM feedback_reviews
                WHERE guild_id = ?
                ORDER BY id DESC
                LIMIT 3
                """,
                (guild_id,),
            ) as cursor:
                async for uname, r_val, rev in cursor:
                    recent.append((str(uname), int(r_val), str(rev)))

        return {
            "total": total,
            "average": round(avg, 2),
            "distribution": counts,
            "recent": recent,
        }


# ---------------------------------------------------------------------------
# Components V2 Builders & Persistent Interactive Views
# ---------------------------------------------------------------------------


def build_feedback_panel_view(cog: "FeedbackCog") -> ui.LayoutView:
    """Persistent review invitation panel (Components V2)."""
    view = ui.LayoutView(timeout=None)

    open_btn = ui.Button(
        label="Write Your Review",
        style=discord.ButtonStyle.primary,
        emoji=MESSAGE,
        custom_id="xypher:open_feedback_modal",
    )

    async def _on_open(interaction: discord.Interaction) -> None:
        await cog.handle_open_modal(interaction)

    open_btn.callback = _on_open

    container = build_container(
        ui.TextDisplay(f"## {TADAA} We Value Your Feedback"),
        ui.TextDisplay(
            f"Have you used **{BRAND_NAME}** or our server services recently?\n"
            "Share your experience, rate us from **1 to 5 stars**, and optionally attach a screenshot!"
        ),
        ui.Separator(visible=True),
        ui.TextDisplay(
            f"{ZARROW} **Step 1:** Click **Write Your Review** below\n"
            f"{ZARROW} **Step 2:** Enter your **1–5 star rating** & review\n"
            f"{ZARROW} **Step 3:** Paste an image URL or upload a screenshot *(optional)*"
        ),
        ui.Separator(visible=True),
        ui.ActionRow(open_btn),
        ui.TextDisplay(f"-# Powered by {BRAND_NAME} Feedback System"),
        accent_color=COLOR_PRIMARY,
    )
    view.add_item(container)
    return view


def build_feedback_card_view(
    cog: "FeedbackCog",
    user: discord.abc.User,
    rating: int,
    review: str,
    image_url: Optional[str] = None,
) -> ui.LayoutView:
    """Published review card (Components V2) with colour-coded rating & persistent review button."""
    view = ui.LayoutView(timeout=None)
    stars = format_stars(rating)
    tier = rating_label(rating)
    ts = int(datetime.datetime.now(datetime.timezone.utc).timestamp())
    avatar_url = str(user.display_avatar.url) if getattr(user, "display_avatar", None) else None

    header_block = (
        f"## {HEART_EM} New Customer Review\n"
        f"**Rating:** {stars}  `{rating}/5` · *{tier}*\n"
        f"**Reviewer:** {user.mention} (`{user.name}`)"
    )

    items: List[ui.Item] = []
    if avatar_url:
        items.append(
            ui.Section(
                ui.TextDisplay(header_block),
                accessory=ui.Thumbnail(avatar_url),
            )
        )
    else:
        items.append(ui.TextDisplay(header_block))

    safe_review = review.strip()
    if len(safe_review) > 1950:
        safe_review = safe_review[:1947] + "..."

    items.append(ui.Separator(visible=True))
    items.append(ui.TextDisplay(f"### Review\n> {safe_review.replace(chr(10), chr(10) + '> ')}"))

    if image_url and is_valid_image_url(image_url):
        items.append(ui.Separator(visible=True))
        items.append(ui.MediaGallery(discord.MediaGalleryItem(image_url)))

    leave_btn = ui.Button(
        label="Leave a Review Too",
        style=discord.ButtonStyle.secondary,
        emoji=MESSAGE,
        custom_id="xypher:open_feedback_modal",
    )

    async def _on_leave(interaction: discord.Interaction) -> None:
        await cog.handle_open_modal(interaction)

    leave_btn.callback = _on_leave

    items.append(ui.Separator(visible=True))
    items.append(ui.ActionRow(leave_btn))
    items.append(ui.TextDisplay(f"-# Submitted <t:{ts}:R> • User ID: `{user.id}` • {BRAND_NAME}"))

    container = build_container(*items, accent_color=rating_color(rating))
    view.add_item(container)
    return view


class SkipImageView(ui.LayoutView):
    """60-second optional screenshot upload prompt with a Skip button."""

    def __init__(self, cog: "FeedbackCog", user_id: int) -> None:
        super().__init__(timeout=IMAGE_UPLOAD_TIMEOUT)
        self.cog = cog
        self.user_id = user_id

        skip_btn = ui.Button(
            label="Skip — Post Without Image",
            style=discord.ButtonStyle.secondary,
            emoji=SKIP,
        )
        skip_btn.callback = self._on_skip

        container = build_container(
            ui.TextDisplay(f"### {INFO} Attach a Screenshot *(Optional)*"),
            ui.TextDisplay(
                f"Upload an image right here in this channel within **{IMAGE_UPLOAD_TIMEOUT} seconds** "
                "to include it with your review, or click **Skip** to publish immediately."
            ),
            ui.Separator(visible=True),
            ui.ActionRow(skip_btn),
            accent_color=COLOR_PRIMARY,
        )
        self.add_item(container)

    async def _on_skip(self, interaction: discord.Interaction) -> None:
        if interaction.user.id != self.user_id:
            await interaction.response.send_message(
                view=CV2(f"{CROSS} This prompt belongs to another user."),
                ephemeral=True,
            )
            return
        await interaction.response.defer(ephemeral=True)
        await self.cog.finalize_pending_submission(
            user_id=self.user_id,
            image_url=None,
            interaction=interaction,
        )


class FeedbackModal(ui.Modal, title="Submit Your Feedback"):
    """Interactive rating & review modal (ported from Feedback-Bot)."""

    rating_input = ui.TextInput(
        label="Rate our service (1 to 5)",
        placeholder="Enter a number from 1 to 5 (e.g., 5)",
        min_length=1,
        max_length=1,
        required=True,
    )
    review_input = ui.TextInput(
        label="Your Feedback",
        placeholder="Tell us what you loved or how we can improve...",
        style=discord.TextStyle.paragraph,
        min_length=3,
        max_length=2000,
        required=True,
    )
    image_url_input = ui.TextInput(
        label="Screenshot / Image URL (optional)",
        placeholder="https://... (leave blank to upload a screenshot next or skip)",
        style=discord.TextStyle.short,
        required=False,
        max_length=500,
    )

    def __init__(self, cog: "FeedbackCog", guild_id: int) -> None:
        super().__init__()
        self.cog = cog
        self.guild_id = guild_id

    async def on_submit(self, interaction: discord.Interaction) -> None:
        raw_rating = self.rating_input.value.strip()
        if not raw_rating.isdigit() or not (1 <= int(raw_rating) <= 5):
            await interaction.response.send_message(
                view=CV2(
                    f"{CROSS} Invalid Rating",
                    "Please enter a whole number between **1** and **5**.",
                ),
                ephemeral=True,
            )
            return

        rating = int(raw_rating)
        review = self.review_input.value.strip()
        raw_url = (self.image_url_input.value or "").strip()

        # Enforce review length perk (525 free -> 1,050 Server or User Premium)
        try:
            from utils.premium_db import get_limit
            from utils.premium_tasks import build_perk_limit_embed
            max_review_chars = await get_limit(self.guild_id, "review_chars", user_id=interaction.user.id)
            if len(review) > max_review_chars:
                await interaction.response.send_message(
                    embed=build_perk_limit_embed("Review Character Limit", "525 chars", "1,050 chars"),
                    ephemeral=True,
                )
                return
        except Exception:
            pass

        if raw_url and not is_valid_image_url(raw_url):
            await interaction.response.send_message(
                view=CV2(
                    f"{CROSS} Invalid Image URL",
                    "The screenshot URL must start with `http://` or `https://`.",
                ),
                ephemeral=True,
            )
            return

        # If image URL was provided, publish immediately
        if raw_url:
            await interaction.response.defer(ephemeral=True)
            await self.cog.publish_feedback(
                guild_id=self.guild_id,
                user=interaction.user,
                rating=rating,
                review=review,
                image_url=raw_url,
                responder=interaction,
            )
            return

        # Otherwise offer the 60-second screenshot upload / skip flow
        channel_id = interaction.channel_id or 0
        await self.cog.start_image_prompt(
            interaction=interaction,
            guild_id=self.guild_id,
            channel_id=channel_id,
            rating=rating,
            review=review,
        )


# ---------------------------------------------------------------------------
# Main Feedback Cog
# ---------------------------------------------------------------------------


class FeedbackCog(commands.Cog, name="Feedback"):
    """Customer feedback & star-rating review system (Components V2)."""

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self.db = FeedbackDatabase()
        # user_id -> guild_id when user triggered prefix feedback in a guild and opened via DM
        self.pending_guild_map: Dict[int, int] = {}
        # user_id -> PendingImageSubmission awaiting optional screenshot upload
        self.pending_images: Dict[int, PendingImageSubmission] = {}

    async def cog_load(self) -> None:
        await self.db.initialize()
        # Register persistent view so "Write Your Review" / "Leave a Review Too" buttons survive restarts
        self.bot.add_view(build_feedback_panel_view(self))

    async def cog_unload(self) -> None:
        for pending in list(self.pending_images.values()):
            if pending.timeout_task and not pending.timeout_task.done():
                pending.timeout_task.cancel()
        self.pending_images.clear()

    def _resolve_guild_id(self, interaction: discord.Interaction) -> Optional[int]:
        if interaction.guild_id:
            return interaction.guild_id
        return self.pending_guild_map.get(interaction.user.id)

    async def handle_open_modal(self, interaction: discord.Interaction) -> None:
        guild_id = self._resolve_guild_id(interaction)
        if not guild_id:
            await interaction.response.send_message(
                view=CV2(
                    f"{CROSS} Server Context Missing",
                    "Please run `/feedback` inside a server first so I know which server to post your review in.",
                ),
                ephemeral=True,
            )
            return

        channel_id = await self.db.get_channel(guild_id)
        if not channel_id:
            await interaction.response.send_message(
                view=CV2(
                    f"{WARNING} Feedback Not Configured",
                    "An administrator needs to run `/feedback setup` first to set a feedback channel.",
                ),
                ephemeral=True,
            )
            return

        await interaction.response.send_modal(FeedbackModal(self, guild_id))

    async def start_image_prompt(
        self,
        interaction: discord.Interaction,
        guild_id: int,
        channel_id: int,
        rating: int,
        review: str,
    ) -> None:
        user_id = interaction.user.id

        # Cancel any previous pending submission for this user
        old = self.pending_images.pop(user_id, None)
        if old and old.timeout_task and not old.timeout_task.done():
            old.timeout_task.cancel()

        skip_view = SkipImageView(self, user_id)
        await interaction.response.send_message(view=skip_view, ephemeral=True)

        pending = PendingImageSubmission(
            guild_id=guild_id,
            channel_id=channel_id,
            user_id=user_id,
            rating=rating,
            review=review,
        )

        async def _auto_finalize() -> None:
            try:
                await asyncio.sleep(IMAGE_UPLOAD_TIMEOUT)
                if user_id in self.pending_images and not pending.completed:
                    await self.finalize_pending_submission(
                        user_id=user_id,
                        image_url=None,
                        interaction=None,
                    )
            except asyncio.CancelledError:
                return

        pending.timeout_task = asyncio.create_task(_auto_finalize())
        self.pending_images[user_id] = pending

    async def finalize_pending_submission(
        self,
        user_id: int,
        image_url: Optional[str],
        interaction: Optional[discord.Interaction] = None,
        fallback_channel: Optional[discord.abc.Messageable] = None,
    ) -> None:
        pending = self.pending_images.pop(user_id, None)
        if not pending or pending.completed:
            return
        pending.completed = True

        if pending.timeout_task and not pending.timeout_task.done():
            pending.timeout_task.cancel()

        user = self.bot.get_user(user_id)
        if user is None:
            try:
                user = await self.bot.fetch_user(user_id)
            except Exception:
                return

        await self.publish_feedback(
            guild_id=pending.guild_id,
            user=user,
            rating=pending.rating,
            review=pending.review,
            image_url=image_url,
            responder=interaction,
            fallback_channel=fallback_channel,
        )

    async def publish_feedback(
        self,
        guild_id: int,
        user: discord.abc.User,
        rating: int,
        review: str,
        image_url: Optional[str] = None,
        responder: Optional[discord.Interaction] = None,
        fallback_channel: Optional[discord.abc.Messageable] = None,
    ) -> bool:
        channel_id = await self.db.get_channel(guild_id)
        guild = self.bot.get_guild(guild_id)
        target_channel = guild.get_channel(channel_id) if (guild and channel_id) else None

        if not isinstance(target_channel, discord.TextChannel):
            err_view = CV2(
                f"{CROSS} Feedback Channel Unavailable",
                "The configured feedback channel could not be found. Please ask an admin to re-run `/feedback setup`.",
            )
            if responder:
                try:
                    await responder.followup.send(view=err_view, ephemeral=True)
                except Exception:
                    pass
            elif fallback_channel:
                try:
                    await fallback_channel.send(view=err_view)
                except Exception:
                    pass
            return False

        card_view = build_feedback_card_view(self, user, rating, review, image_url=image_url)
        try:
            await target_channel.send(view=card_view)
        except discord.Forbidden:
            err_view = CV2(
                f"{CROSS} Missing Permissions",
                f"I don't have permission to post in {target_channel.mention}.",
            )
            if responder:
                try:
                    await responder.followup.send(view=err_view, ephemeral=True)
                except Exception:
                    pass
            return False

        await self.db.add_review(
            guild_id=guild_id,
            user_id=user.id,
            username=str(user.name),
            rating=rating,
            review=review,
            image_url=image_url,
        )
        self.pending_guild_map.pop(user.id, None)

        ok_view = CV2(
            f"{CHECK_MARK} Thank You for Your Review!",
            f"Your **{rating}/5** ({format_stars(rating)}) feedback has been posted in {target_channel.mention}.",
        )
        if responder:
            try:
                await responder.followup.send(view=ok_view, ephemeral=True)
            except Exception:
                pass
        elif fallback_channel:
            try:
                await fallback_channel.send(view=ok_view, delete_after=10)
            except Exception:
                pass
        return True

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message) -> None:
        if message.author.bot:
            return
        pending = self.pending_images.get(message.author.id)
        if not pending or pending.completed:
            return
        if pending.channel_id and message.channel.id != pending.channel_id:
            return

        image_attachment = next(
            (att for att in message.attachments if is_image_attachment(att)),
            None,
        )
        if not image_attachment:
            return

        image_url = image_attachment.url
        # Delete the user's raw upload in guild channels if possible to keep chat tidy
        if message.guild:
            try:
                await message.delete()
            except Exception:
                pass

        await self.finalize_pending_submission(
            user_id=message.author.id,
            image_url=image_url,
            interaction=None,
            fallback_channel=message.channel,
        )

    async def _lock_and_setup_channel(
        self,
        ctx: commands.Context,
        channel: Optional[discord.TextChannel] = None,
    ) -> None:
        if not ctx.guild:
            await ctx.send(view=CV2(f"{CROSS} Server Only", "This command can only be used inside a server."))
            return

        target = channel
        if target is None:
            # Auto-create a dedicated feedback channel if none specified
            overwrites = {
                ctx.guild.default_role: discord.PermissionOverwrite(
                    view_channel=True,
                    send_messages=False,
                    add_reactions=False,
                    create_public_threads=False,
                    create_private_threads=False,
                ),
                ctx.guild.me: discord.PermissionOverwrite(
                    view_channel=True,
                    send_messages=True,
                    embed_links=True,
                    attach_files=True,
                    manage_messages=True,
                ),
            }
            try:
                target = await ctx.guild.create_text_channel(
                    name="xypher-reviews",
                    topic=f"Community reviews & feedback powered by {BRAND_NAME}",
                    overwrites=overwrites,
                    reason=f"Feedback system setup by {ctx.author}",
                )
            except discord.Forbidden:
                await ctx.send(
                    view=CV2(
                        f"{CROSS} Missing Permissions",
                        "I need **Manage Channels** permission to create a feedback channel, or pass an existing channel: `/feedback setup #channel`.",
                    )
                )
                return
        else:
            # Lock existing channel so only the bot posts formatted review cards
            try:
                await target.set_permissions(
                    ctx.guild.default_role,
                    send_messages=False,
                    add_reactions=False,
                    create_public_threads=False,
                    create_private_threads=False,
                    reason=f"Feedback channel lock by {ctx.author}",
                )
                await target.set_permissions(
                    ctx.guild.me,
                    view_channel=True,
                    send_messages=True,
                    embed_links=True,
                    attach_files=True,
                    manage_messages=True,
                )
            except discord.Forbidden:
                logger.warning("Could not lock feedback channel %s due to missing permissions", target.id)

        await self.db.set_channel(ctx.guild.id, target.id)

        panel_view = build_feedback_panel_view(self)
        try:
            await target.send(view=panel_view)
        except discord.Forbidden:
            await ctx.send(
                view=CV2(
                    f"{CROSS} Cannot Post Panel",
                    f"Saved {target.mention}, but I lack permission to send messages there.",
                )
            )
            return

        await ctx.send(
            view=CV2(
                f"{ZSAFE} Feedback System Configured!",
                f"{CHANNEL} **Channel:** {target.mention}\n"
                f"{LOCK} **Channel Lock:** Enabled (`@everyone` read-only)\n"
                f"{HEART3} **Review Panel:** Posted & persistent across restarts\n"
                f"{ZARROW} Users can click **Write Your Review** or run `/feedback submit` anytime!",
            )
        )

    # -----------------------------------------------------------------------
    # Commands
    # -----------------------------------------------------------------------

    @commands.hybrid_group(
        name="feedback",
        aliases=["review", "reviews"],
        fallback="submit",
        invoke_without_command=True,
        help="Leave a star-rated review or manage the server feedback system.",
    )
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 5, commands.BucketType.user)
    async def feedback(self, ctx: commands.Context) -> None:
        if not ctx.guild:
            await ctx.send(view=CV2(f"{CROSS} Server Only", "Run this command inside a server to submit a review."))
            return

        channel_id = await self.db.get_channel(ctx.guild.id)
        if not channel_id:
            await ctx.send(
                view=CV2(
                    f"{WARNING} Feedback System Not Set Up",
                    "Ask a server administrator to run `/feedback setup` first!",
                ),
                ephemeral=bool(ctx.interaction),
            )
            return

        self.pending_guild_map[ctx.author.id] = ctx.guild.id
        panel_view = build_feedback_panel_view(self)

        if ctx.interaction:
            await ctx.send(view=panel_view, ephemeral=True)
            return

        # Prefix command: mirror Feedback-Bot DM flow with graceful channel fallback
        try:
            await ctx.message.delete()
        except Exception:
            pass

        try:
            await ctx.author.send(view=panel_view)
            await ctx.send(
                view=CV2(f"{CHECK_MARK} Check Your DMs", f"{ctx.author.mention}, I sent you the review panel in DM!"),
                delete_after=8,
            )
        except discord.Forbidden:
            await ctx.send(view=panel_view)

    @feedback.command(
        name="setup",
        help="Configure & lock a feedback channel and post the persistent review panel.",
    )
    @commands.has_permissions(manage_guild=True)
    @app_commands.describe(channel="Channel for reviews (leave empty to auto-create #xypher-reviews)")
    @blacklist_check()
    @ignore_check()
    async def feedback_setup(
        self,
        ctx: commands.Context,
        channel: Optional[discord.TextChannel] = None,
    ) -> None:
        await self._lock_and_setup_channel(ctx, channel)

    @commands.command(
        name="feedbacksetup",
        aliases=["fbsetup"],
        help="Quickly set up the server feedback & review channel (prefix alias for /feedback setup).",
    )
    @commands.has_permissions(manage_guild=True)
    @blacklist_check()
    @ignore_check()
    async def feedbacksetup_alias(
        self,
        ctx: commands.Context,
        channel: Optional[discord.TextChannel] = None,
    ) -> None:
        await self._lock_and_setup_channel(ctx, channel)

    @feedback.command(
        name="panel",
        help="Repost the persistent 'Write Your Review' panel in a channel.",
    )
    @commands.has_permissions(manage_guild=True)
    @app_commands.describe(channel="Target channel (defaults to configured feedback channel)")
    @blacklist_check()
    @ignore_check()
    async def feedback_panel(
        self,
        ctx: commands.Context,
        channel: Optional[discord.TextChannel] = None,
    ) -> None:
        if not ctx.guild:
            return
        target = channel
        if target is None:
            ch_id = await self.db.get_channel(ctx.guild.id)
            target = ctx.guild.get_channel(ch_id) if ch_id else ctx.channel
        if not isinstance(target, discord.TextChannel):
            await ctx.send(view=CV2(f"{CROSS} No Channel", "Specify a text channel or run `/feedback setup` first."))
            return
        await target.send(view=build_feedback_panel_view(self))
        await ctx.send(
            view=CV2(f"{CHECK_MARK} Panel Posted", f"Posted the feedback panel in {target.mention}."),
            ephemeral=bool(ctx.interaction),
        )

    @feedback.command(
        name="stats",
        help="Show server feedback statistics, star breakdown, and latest reviews.",
    )
    @blacklist_check()
    @ignore_check()
    async def feedback_stats(self, ctx: commands.Context) -> None:
        if not ctx.guild:
            return
        stats = await self.db.get_stats(ctx.guild.id)
        total = int(stats["total"])
        avg = float(stats["average"])
        dist: Dict[int, int] = stats["distribution"]  # type: ignore[assignment]
        recent: List[Tuple[str, int, str]] = stats["recent"]  # type: ignore[assignment]

        if total == 0:
            await ctx.send(
                view=CV2(
                    f"{INFO} Feedback Statistics",
                    "No reviews have been submitted yet! Be the first with `/feedback`.",
                )
            )
            return

        bar_lines = []
        for star in range(5, 0, -1):
            cnt = dist.get(star, 0)
            pct = (cnt / total) * 100 if total else 0
            filled = round((cnt / total) * 10) if total else 0
            bar = "█" * filled + "░" * (10 - filled)
            bar_lines.append(f"`{star}`{STAR} `{bar}` **{cnt}** ({pct:.0f}%)")

        recent_lines = []
        for uname, r_val, rev in recent:
            snippet = rev if len(rev) <= 85 else rev[:82] + "..."
            recent_lines.append(f"{format_stars(r_val)} **{uname}:** {snippet}")

        view = ui.LayoutView(timeout=None)
        container = build_container(
            ui.TextDisplay(f"## {TADAA} {ctx.guild.name} — Feedback Stats"),
            ui.TextDisplay(
                f"{ZARROW} **Average Rating:** `{avg:.2f} / 5.0` ({format_stars(round(avg))})\n"
                f"{ZARROW} **Total Reviews:** `{total}`"
            ),
            ui.Separator(visible=True),
            ui.TextDisplay("### Rating Distribution\n" + "\n".join(bar_lines)),
            ui.Separator(visible=True),
            ui.TextDisplay("### Recent Reviews\n" + "\n".join(recent_lines)),
            accent_color=rating_color(round(avg)),
        )
        view.add_item(container)
        await ctx.send(view=view)

    @feedback.command(
        name="disable",
        help="Disable the feedback system for this server.",
    )
    @commands.has_permissions(manage_guild=True)
    @blacklist_check()
    @ignore_check()
    async def feedback_disable(self, ctx: commands.Context) -> None:
        if not ctx.guild:
            return
        removed = await self.db.delete_channel(ctx.guild.id)
        if removed:
            await ctx.send(view=CV2(f"{CHECK_MARK} Feedback Disabled", "The feedback channel configuration has been removed."))
        else:
            await ctx.send(view=CV2(f"{INFO} Not Configured", "The feedback system is not currently configured for this server."))


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(FeedbackCog(bot))
