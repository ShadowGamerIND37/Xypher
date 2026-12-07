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

# cogs/commands/ticket.py

import discord
from utils.emoji import CAST, CODEBASE, CROSS, DELETE_ALT1, HANDSHAKE, ICONLOAD, INFO, LOCK, TICK, TICKET, UNLOCK, ZBAN, ZMODULE, ZPLUS, ZSETTINGS, ZWRENCH
from discord import app_commands
from discord.ext import commands
import sqlite3
from datetime import datetime
import asyncio
import io
import os
import re
from utils.config import *
from utils.cv2 import CV2Embed, add_action_rows, create_container, create_error_box, create_info_box, create_success_box, create_warning_box

# --- Configurable Variables ---
EMBED_COLOR = 0xFF0000
TICKET_CHANNEL_IMAGE_URL = "https://cdn.discordapp.com/attachments/1403014653214330951/1403022431303630900/images_2.jpg?ex=68a1e776&is=68a095f6&hm=2c4e74b079fa409410920507bfb55549d485aafa89e194d15ab548eaba684555&"

# --- Emoji Variables ---
SUCCESS_EMOJI = TICK
ERROR_EMOJI = CROSS
LOCK_EMOJI = LOCK
UNLOCK_EMOJI = UNLOCK
CLAIM_EMOJI = HANDSHAKE
CLOSE_EMOJI = ZBAN
DELETE_EMOJI = DELETE_ALT1
REOPEN_EMOJI = ZWRENCH
TRANSCRIPT_EMOJI = ZMODULE

# --- Constants ---
if not os.path.exists('db'):
    os.makedirs('db')
DB_PATH = 'db/ticket.db'
MAX_CATEGORIES = 15
TICKET_LIMIT_PER_USER = 3

# --- Database Class ---
class TicketDatabase:
    def __init__(self, path):
        self.conn = sqlite3.connect(path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._create_tables()

    def _create_tables(self):
        with self.conn:
            self.conn.execute("CREATE TABLE IF NOT EXISTS guild_configs (guild_id INTEGER PRIMARY KEY, panel_channel_id INTEGER, logging_channel_id INTEGER, panel_message_id INTEGER, panel_type TEXT, embed_title TEXT, embed_description TEXT, embed_color INTEGER, embed_image_url TEXT, embed_thumbnail_url TEXT, closed_category_id INTEGER)")
            self.conn.execute("CREATE TABLE IF NOT EXISTS ticket_categories (category_id INTEGER PRIMARY KEY AUTOINCREMENT, guild_id INTEGER, name TEXT NOT NULL, emoji TEXT, notified_roles TEXT, button_style INTEGER, discord_category_id INTEGER, FOREIGN KEY (guild_id) REFERENCES guild_configs(guild_id) ON DELETE CASCADE)")
            self.conn.execute("CREATE TABLE IF NOT EXISTS open_tickets (channel_id INTEGER PRIMARY KEY, ticket_number INTEGER, guild_id INTEGER, creator_id INTEGER NOT NULL, category_db_id INTEGER, created_at TEXT NOT NULL, closed_by_id INTEGER, closed_at TEXT, is_locked BOOLEAN DEFAULT FALSE, is_claimed BOOLEAN DEFAULT FALSE, claimed_by_id INTEGER, FOREIGN KEY (guild_id) REFERENCES guild_configs(guild_id) ON DELETE CASCADE, FOREIGN KEY (category_db_id) REFERENCES ticket_categories(category_id) ON DELETE SET NULL)")
            self.conn.execute("CREATE TABLE IF NOT EXISTS user_ticket_counts (guild_id INTEGER, user_id INTEGER, ticket_count INTEGER DEFAULT 0, PRIMARY KEY (guild_id, user_id))")

    def execute(self, q, p=()):
        with self.conn: return self.conn.execute(q, p)
    def fetchone(self, q, p=()):
        cur = self.conn.cursor(); cur.execute(q, p); return cur.fetchone()
    def fetchall(self, q, p=()):
        cur = self.conn.cursor(); cur.execute(q, p); return cur.fetchall()
    def close(self):
        if self.conn: self.conn.close()

# --- Utility Functions ---
async def get_or_create_log_channel(db, guild):
    config = db.fetchone("SELECT logging_channel_id FROM guild_configs WHERE guild_id = ?", (guild.id,))
    if config and config["logging_channel_id"] and (ch := guild.get_channel(config["logging_channel_id"])): return ch
    overwrites = {guild.default_role: discord.PermissionOverwrite(view_channel=False)}
    try:
        ch = await guild.create_text_channel(f"{BRAND_NAME}-ticket-logs", overwrites=overwrites)
        db.execute("INSERT INTO guild_configs (guild_id, logging_channel_id) VALUES (?,?) ON CONFLICT(guild_id) DO UPDATE SET logging_channel_id=excluded.logging_channel_id", (guild.id, ch.id))
        return ch
    except: return None

async def log_ticket_action(db, guild, user, action, details):
    if log_channel := await get_or_create_log_channel(db, guild):
        embed = discord.Embed(title=f"Ticket Action: {action}", color=EMBED_COLOR, timestamp=datetime.now())
        embed.add_field(name="Action By", value=user.mention).add_field(name="Details", value=details, inline=False)
        try: await log_channel.send(view=CV2Embed.from_embed(embed))
        except: pass

async def get_or_create_closed_category(db, guild):
    config = db.fetchone("SELECT closed_category_id FROM guild_configs WHERE guild_id = ?", (guild.id,))
    if config and config["closed_category_id"] and (cat := guild.get_channel(config["closed_category_id"])): return cat
    overwrites = {guild.default_role: discord.PermissionOverwrite(view_channel=False)}
    try:
        cat = await guild.create_category("Closed Tickets", overwrites=overwrites)
        db.execute("UPDATE guild_configs SET closed_category_id = ? WHERE guild_id = ?", (cat.id, guild.id))
        return cat
    except: return None

# --- Setup Views ---
class EmbedEditorView(discord.ui.LayoutView):
    def __init__(self, cog, ctx, panel_channel, panel_type):
        super().__init__(timeout=600)
        self.cog, self.ctx, self.panel_channel, self.panel_type = cog, ctx, panel_channel, panel_type
        self.message = None
        self.embed_data = {
            "title": "Support Tickets",
            "description": "Click a button or select an option below to create a ticket.",
            "color": EMBED_COLOR,
        }
        self._rebuild_layout()

    def _rebuild_layout(self):
        self.clear_items()
        title = self.embed_data.get("title", "Support Tickets")[:256]
        description = self.embed_data.get("description", "")[:4000]
        parts = [
            discord.ui.TextDisplay(f"## {TICKET} Ticket Panel Setup"),
            discord.ui.Separator(visible=True),
            discord.ui.TextDisplay(f"**{title}**\n{description}"),
        ]
        if thumbnail_url := self.embed_data.get("thumbnail", {}).get("url"):
            parts.append(
                discord.ui.Section(
                    discord.ui.TextDisplay("Panel thumbnail"),
                    accessory=discord.ui.Thumbnail(thumbnail_url),
                )
            )
        if image_url := self.embed_data.get("image", {}).get("url"):
            parts.append(discord.ui.MediaGallery(discord.MediaGalleryItem(image_url)))

        controls = [
            discord.ui.Button(label="Title", style=discord.ButtonStyle.success, emoji=CODEBASE, custom_id=f"ticket_setup:{self.ctx.author.id}:title"),
            discord.ui.Button(label="Description", style=discord.ButtonStyle.success, emoji=INFO, custom_id=f"ticket_setup:{self.ctx.author.id}:description"),
            discord.ui.Button(label="Image URL", style=discord.ButtonStyle.primary, emoji=CAST, custom_id=f"ticket_setup:{self.ctx.author.id}:image"),
            discord.ui.Button(label="Thumbnail URL", style=discord.ButtonStyle.primary, emoji=ICONLOAD, custom_id=f"ticket_setup:{self.ctx.author.id}:thumbnail"),
            discord.ui.Button(label="Submit & Continue", style=discord.ButtonStyle.success, emoji=TICK, custom_id=f"ticket_setup:{self.ctx.author.id}:submit"),
        ]
        controls[0].callback = self.edit_title
        controls[1].callback = self.edit_desc
        controls[2].callback = self.edit_image
        controls[3].callback = self.edit_thumb
        controls[4].callback = self.submit

        container = create_container(*parts, accent_color=EMBED_COLOR)
        add_action_rows(container, controls)
        self.add_item(container)
        self.container = container

    async def start(self, interaction):
        await interaction.response.send_message(view=self, ephemeral=True)
        self.message = await interaction.original_response()

    async def _prompt(self, inter, prompt):
        await inter.response.send_message(view=create_info_box("Ticket panel setup", prompt), ephemeral=True)
        try:
            msg = await self.cog.bot.wait_for(
                "message",
                check=lambda m: m.author.id == self.ctx.author.id and m.channel.id == self.ctx.channel.id,
                timeout=120,
            )
            try:
                await msg.delete()
            except discord.HTTPException:
                pass
            return msg.content
        except asyncio.TimeoutError:
            return None

    async def edit_title(self, inter):
        if title := await self._prompt(inter, "Enter new title (up to 256 characters):"):
            if len(title) > 256:
                return await inter.followup.send(
                    view=create_warning_box("Title too long", "Ticket panel titles must be 256 characters or fewer."),
                    ephemeral=True,
                )
            self.embed_data["title"] = title
            self._rebuild_layout()
            await self.message.edit(view=self)

    async def edit_desc(self, inter):
        if desc := await self._prompt(inter, "Enter new description:"):
            from utils.premium_db import get_limit
            from utils.premium_tasks import build_perk_limit_embed
            max_chars = await get_limit(self.ctx.guild.id, "ticket_panel_chars")
            if len(desc) > max_chars:
                return await inter.followup.send(
                    view=CV2Embed.from_embed(
                        build_perk_limit_embed("Ticket Panel Description Length", "2,000 chars", "4,000 chars")
                    ),
                    ephemeral=True,
                )
            self.embed_data["description"] = desc
            self._rebuild_layout()
            await self.message.edit(view=self)

    async def edit_image(self, inter):
        if url := await self._prompt(inter, "Enter image URL (`none` to remove):"):
            self.embed_data["image"] = {"url": url} if url.lower() != "none" else {}
            self._rebuild_layout()
            await self.message.edit(view=self)

    async def edit_thumb(self, inter):
        if url := await self._prompt(inter, "Enter thumbnail URL (`none` to remove):"):
            self.embed_data["thumbnail"] = {"url": url} if url.lower() != "none" else {}
            self._rebuild_layout()
            await self.message.edit(view=self)

    async def submit(self, inter):
        await inter.response.defer()
        for item in self.walk_children():
            if isinstance(item, discord.ui.Button):
                item.disabled = True
        try:
            await self.message.edit(view=self)
        except discord.HTTPException:
            pass
        self.cog.db.execute(
            "INSERT INTO guild_configs (guild_id, panel_channel_id, panel_type, embed_title, embed_description, embed_color, embed_image_url, embed_thumbnail_url) VALUES (?,?,?,?,?,?,?,?) ON CONFLICT(guild_id) DO UPDATE SET panel_channel_id=excluded.panel_channel_id, panel_type=excluded.panel_type, embed_title=excluded.embed_title, embed_description=excluded.embed_description, embed_color=excluded.embed_color, embed_image_url=excluded.embed_image_url, embed_thumbnail_url=excluded.embed_thumbnail_url",
            (
                self.ctx.guild.id,
                self.panel_channel.id,
                self.panel_type,
                self.embed_data["title"],
                self.embed_data["description"],
                self.embed_data["color"],
                self.embed_data.get("image", {}).get("url"),
                self.embed_data.get("thumbnail", {}).get("url"),
            ),
        )
        await CategoryConfigView(self.cog, self.ctx).start(inter)
        self.stop()


class CategoryConfigView(discord.ui.LayoutView):
    def __init__(self, cog, ctx):
        super().__init__(timeout=900)
        self.cog, self.ctx, self.message, self.categories = cog, ctx, None, []
        self._rebuild_layout()

    def _rebuild_layout(self):
        self.clear_items()
        options = [
            discord.SelectOption(label=category["name"][:100], value=str(index), emoji=category.get("emoji") or TICKET)
            for index, category in enumerate(self.categories)
        ] or [discord.SelectOption(label="No categories to remove", value="placeholder")]
        self.add_button = discord.ui.Button(
            label="Add Category", style=discord.ButtonStyle.success, emoji=ZPLUS, custom_id="add_cat"
        )
        self.remove_select = discord.ui.Select(
            placeholder="Select a category to remove...", custom_id="remove_cat", options=options
        )
        self.finish_button = discord.ui.Button(
            label="Finish Setup", style=discord.ButtonStyle.primary, emoji=TICK, custom_id="finish_setup"
        )
        self.add_button.callback = self._add_category_flow
        self.remove_select.callback = self._remove_selected_category
        self.finish_button.callback = self._finish_setup

        names = "\n".join(
            f"{category.get('emoji') or TICKET} {category['name']}"
            for category in self.categories
        ) or "None yet. Click **Add Category** to begin."
        container = create_container(
            discord.ui.TextDisplay(f"## {ZSETTINGS} Category Configuration"),
            discord.ui.Separator(visible=True),
            discord.ui.TextDisplay("Add or remove ticket categories for your panel."),
            discord.ui.Separator(visible=True),
            discord.ui.TextDisplay(f"**Current Categories**\n{names}"),
            accent_color=EMBED_COLOR,
        )
        add_action_rows(container, [self.remove_select, self.add_button, self.finish_button])
        self.add_item(container)
        self.container = container

    async def start(self, interaction):
        self.message = await interaction.followup.send(view=self, ephemeral=True, wait=True)

    async def _prompt(self, inter: discord.Interaction, prompt_text: str, followup: bool = False):
        send_method = inter.followup.send if followup else inter.response.send_message
        await send_method(view=create_info_box("Ticket setup", prompt_text), ephemeral=True)
        try:
            msg = await self.cog.bot.wait_for(
                "message",
                check=lambda m: m.author.id == self.ctx.author.id and m.channel.id == inter.channel.id,
                timeout=120.0,
            )
            try:
                await msg.delete()
            except discord.HTTPException:
                pass
            return msg.content
        except asyncio.TimeoutError:
            return None

    async def interaction_check(self, interaction):
        if interaction.user.id != self.ctx.author.id:
            await interaction.response.send_message(
                view=create_warning_box("Not allowed", "Only the person who started this setup can use it."),
                ephemeral=True,
            )
            return False
        return True

    async def _remove_selected_category(self, interaction: discord.Interaction):
        value = interaction.data["values"][0]
        await self._remove_category(interaction, value)

    async def _add_category_flow(self, inter: discord.Interaction):
        await inter.response.defer()
        from utils.premium_db import get_limit
        from utils.premium_tasks import build_perk_limit_embed

        max_cats = await get_limit(self.ctx.guild.id, "ticket_categories")
        if len(self.categories) >= max_cats:
            return await inter.followup.send(
                view=CV2Embed.from_embed(build_perk_limit_embed("Ticket Categories", "10 categories", "25 categories")),
                ephemeral=True,
            )

        cat_name = await self._prompt(inter, "Please type the name for the new category (e.g., General Support).", followup=True)
        if not cat_name:
            return await inter.followup.send(view=create_warning_box("Timed out", "No category name was received."), ephemeral=True)

        emoji = await self._prompt(inter, "Please provide an emoji for the category, or type `skip`.", followup=True)
        if not emoji:
            return await inter.followup.send(view=create_warning_box("Timed out", "No category emoji was received."), ephemeral=True)
        if emoji.lower() == "skip":
            emoji = None

        role_input = await self._prompt(
            inter,
            "Please mention one or more staff roles to ping, separated by spaces, or type `none`.",
            followup=True,
        )
        if not role_input:
            return await inter.followup.send(view=create_warning_box("Timed out", "No staff role selection was received."), ephemeral=True)

        role_ids = []
        if role_input.lower() != "none":
            role_ids = [int(role_id) for role_id in re.findall(r"<@&(\d+)>", role_input)]

        max_pings = await get_limit(self.ctx.guild.id, "staff_pings")
        if len(role_ids) > max_pings:
            return await inter.followup.send(
                view=CV2Embed.from_embed(build_perk_limit_embed("Staff Ping Roles", "3 roles", "5 roles")),
                ephemeral=True,
            )

        self.categories.append({
            "name": cat_name,
            "emoji": emoji,
            "notified_roles": ",".join(map(str, role_ids)) if role_ids else None,
            "button_style": discord.ButtonStyle.secondary.value,
        })
        self._rebuild_layout()
        await self.message.edit(view=self)
        await inter.followup.send(view=create_success_box("Category added", f"Category **{cat_name}** was added."), ephemeral=True)

    async def _remove_category(self, inter, value):
        await inter.response.defer()
        if value != "placeholder":
            try:
                idx = int(value)
                if 0 <= idx < len(self.categories):
                    self.categories.pop(idx)
            except ValueError:
                pass
        self._rebuild_layout()
        await self.message.edit(view=self)

    async def _finish_setup(self, inter):
        if not self.categories:
            return await inter.response.send_message(
                view=create_warning_box("Add a category", "Add at least one category before finishing setup."),
                ephemeral=True,
            )
        await inter.response.defer()
        db, guild_id = self.cog.db, self.ctx.guild.id
        db.execute("DELETE FROM ticket_categories WHERE guild_id = ?", (guild_id,))
        for cat in self.categories:
            try:
                cat_ch = await self.ctx.guild.create_category(
                    f"{cat['name']} Tickets",
                    overwrites={self.ctx.guild.default_role: discord.PermissionOverwrite(view_channel=False)},
                )
            except discord.HTTPException:
                return await inter.followup.send(
                    view=create_error_box("Category creation failed", f"I could not create a category for **{cat['name']}**."),
                    ephemeral=True,
                )
            db.execute(
                "INSERT INTO ticket_categories (guild_id, name, emoji, notified_roles, button_style, discord_category_id) VALUES (?,?,?,?,?,?)",
                (guild_id, cat["name"], cat["emoji"], cat["notified_roles"], cat["button_style"], cat_ch.id),
            )
        config = db.fetchone("SELECT * FROM guild_configs WHERE guild_id=?", (guild_id,))
        panel_ch = self.ctx.guild.get_channel(config["panel_channel_id"])
        final_view = self.cog.create_panel_view(guild_id)
        msg = await panel_ch.send(view=final_view)
        db.execute("UPDATE guild_configs SET panel_message_id = ? WHERE guild_id = ?", (msg.id, guild_id))
        await self.message.edit(
            view=create_success_box("Ticket setup complete", f"Panel sent to {panel_ch.mention}."),
            embeds=[],
        )
        self.stop()

class TicketCog(commands.Cog, name="Ticket System"):
    def __init__(self, bot):
        self.bot, self.db = bot, TicketDatabase(DB_PATH)
        self.bot.loop.create_task(self.load_persistent_views())

    async def load_persistent_views(self):
        await self.bot.wait_until_ready()
        for config in self.db.fetchall("SELECT guild_id, panel_message_id FROM guild_configs WHERE panel_message_id IS NOT NULL"):
            if view := self.create_panel_view(config['guild_id']): self.bot.add_view(view, message_id=config['panel_message_id'])

    def create_panel_view(self, guild_id):
        config = self.db.fetchone("SELECT * FROM guild_configs WHERE guild_id=?", (guild_id,))
        categories = self.db.fetchall("SELECT * FROM ticket_categories WHERE guild_id=?", (guild_id,))
        if not config or not categories:
            return None
        view_class = TicketPanelSelect if config["panel_type"] == "dropdown" else TicketPanelButtons
        return view_class(self, config, categories)

    def cog_unload(self): self.db.close()

    async def create_ticket_flow(self, inter, cat_id):
        await inter.response.defer(ephemeral=True)
        guild, user = inter.guild, inter.user
        count = self.db.fetchone(
            "SELECT ticket_count FROM user_ticket_counts WHERE guild_id=? AND user_id=?",
            (guild.id, user.id),
        )
        if count and count["ticket_count"] >= TICKET_LIMIT_PER_USER:
            return await inter.followup.send(
                view=create_warning_box(
                    "Ticket limit reached",
                    f"You have reached the maximum of {TICKET_LIMIT_PER_USER} open tickets.",
                ),
                ephemeral=True,
            )

        cat_info = self.db.fetchone("SELECT * FROM ticket_categories WHERE category_id=?", (cat_id,))
        if not cat_info:
            return await inter.followup.send(
                view=create_error_box("Category unavailable", "This ticket category has been deleted or misconfigured."),
                ephemeral=True,
            )
        disc_cat = guild.get_channel(cat_info["discord_category_id"])
        if not disc_cat:
            return await inter.followup.send(
                view=create_error_box("Category unavailable", "The Discord category for this ticket no longer exists."),
                ephemeral=True,
            )

        t_num = (self.db.fetchone(
            "SELECT MAX(ticket_number) as n FROM open_tickets WHERE guild_id=?", (guild.id,)
        )["n"] or 0) + 1
        overwrites = {
            guild.default_role: discord.PermissionOverwrite(view_channel=False),
            user: discord.PermissionOverwrite(view_channel=True),
            guild.me: discord.PermissionOverwrite(view_channel=True, manage_channels=True),
        }
        pings = [user.mention]
        if cat_info["notified_roles"]:
            for role_id in cat_info["notified_roles"].split(","):
                if role := guild.get_role(int(role_id)):
                    overwrites[role] = discord.PermissionOverwrite(view_channel=True)
                    pings.append(role.mention)

        try:
            channel = await disc_cat.create_text_channel(
                name=f"ticket-{t_num:04d}-{user.name.lower()}",
                overwrites=overwrites,
            )
        except discord.HTTPException:
            return await inter.followup.send(
                view=create_error_box("Ticket creation failed", "I lack permission to create the ticket channel."),
                ephemeral=True,
            )

        self.db.execute(
            "INSERT INTO open_tickets VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (channel.id, t_num, guild.id, user.id, cat_id, datetime.now().isoformat(), None, None, False, False, None),
        )
        self.db.execute(
            "INSERT INTO user_ticket_counts VALUES (?,?,1) ON CONFLICT(guild_id,user_id) DO UPDATE SET ticket_count=ticket_count+1",
            (guild.id, user.id),
        )
        await log_ticket_action(
            self.db,
            guild,
            user,
            "Ticket Created",
            f"Ticket {channel.mention} by {user.mention} (Category: {cat_info['name']}).",
        )

        await channel.send(
            view=TicketActionsView(
                self,
                channel.id,
                cat_id,
                heading=f"Welcome to your Ticket (#{t_num:04d})",
                description=(
                    "Thank you for reaching out for support. Our staff team has been notified and will be with you as soon as possible.\n\n"
                    "Please describe your issue in detail while you wait."
                ),
                image_url=TICKET_CHANNEL_IMAGE_URL,
                mentions=pings,
            )
        )
        await inter.followup.send(
            view=create_success_box("Ticket created", f"Your ticket is ready: {channel.mention}"),
            ephemeral=True,
        )

    async def _dispatch_action(self, ctx, action):
        """Run a ticket control from either a prefix or slash command context."""
        action = str(action).lower()
        if action not in {"close", "lock", "unlock", "claim"}:
            return await ctx.send(view=create_error_box("Unknown ticket action", "That ticket action is not supported."))

        interaction = getattr(ctx, "interaction", None)
        if interaction is not None and not interaction.response.is_done():
            await interaction.response.defer(ephemeral=True)

        async def respond(view):
            kwargs = {"view": view}
            if interaction is not None:
                kwargs["ephemeral"] = True
            return await ctx.send(**kwargs)

        guild = getattr(ctx, "guild", None)
        channel = getattr(ctx, "channel", None)
        if guild is None or channel is None:
            return await respond(create_warning_box("Server ticket required", "Use this command inside a ticket channel."))

        ticket = self.db.fetchone(
            "SELECT * FROM open_tickets WHERE channel_id=? AND guild_id=?",
            (channel.id, guild.id),
        )
        if ticket is None:
            return await respond(create_warning_box("Not a ticket", "This channel is not registered as a ticket."))

        is_closed = bool(ticket["closed_at"] or ticket["closed_by_id"])
        if is_closed:
            return await respond(create_info_box("Ticket already closed", "This ticket has already been archived."))

        creator = guild.get_member(ticket["creator_id"])
        actor = ctx.author

        if action == "lock":
            if ticket["is_locked"]:
                return await respond(create_info_box("Already locked", "This ticket is already locked."))
            try:
                if creator:
                    await channel.set_permissions(creator, send_messages=False)
            except discord.Forbidden:
                return await respond(create_error_box("Could not lock ticket", "I do not have permission to update this ticket's permissions."))
            except discord.HTTPException:
                return await respond(create_error_box("Could not lock ticket", "Discord rejected the permission update. Please try again."))
            self.db.execute("UPDATE open_tickets SET is_locked=1 WHERE channel_id=?", (channel.id,))
            await log_ticket_action(self.db, guild, actor, "Locked", f"{channel.mention}")
            return await respond(create_success_box("Ticket locked", f"Ticket locked by {actor.mention}."))

        if action == "unlock":
            if not ticket["is_locked"]:
                return await respond(create_info_box("Already unlocked", "This ticket is already unlocked."))
            try:
                if creator:
                    await channel.set_permissions(creator, send_messages=True)
            except discord.Forbidden:
                return await respond(create_error_box("Could not unlock ticket", "I do not have permission to update this ticket's permissions."))
            except discord.HTTPException:
                return await respond(create_error_box("Could not unlock ticket", "Discord rejected the permission update. Please try again."))
            self.db.execute("UPDATE open_tickets SET is_locked=0 WHERE channel_id=?", (channel.id,))
            await log_ticket_action(self.db, guild, actor, "Unlocked", f"{channel.mention}")
            return await respond(create_success_box("Ticket unlocked", f"Ticket unlocked by {actor.mention}."))

        if action == "claim":
            from utils.premium_db import get_limit

            if not await get_limit(guild.id, "ticket_claim"):
                from utils.premium_tasks import build_perk_limit_embed

                return await respond(
                    CV2Embed.from_embed(build_perk_limit_embed("Claim / Unclaim Tickets", "Disabled", "Enabled"))
                )
            if ticket["is_claimed"]:
                return await respond(
                    create_info_box("Already claimed", f"This ticket is already claimed by <@{ticket['claimed_by_id']}>.")
                )
            self.db.execute(
                "UPDATE open_tickets SET is_claimed=1, claimed_by_id=? WHERE channel_id=?",
                (actor.id, channel.id),
            )
            await log_ticket_action(self.db, guild, actor, "Claimed", f"{channel.mention}")
            return await respond(
                create_success_box("Ticket claimed", f"Ticket claimed by {actor.mention}. They will now handle this request.")
            )

        category_info = self.db.fetchone(
            "SELECT name FROM ticket_categories WHERE category_id=?",
            (ticket["category_db_id"],),
        )
        category_name = category_info["name"] if category_info else "Unknown"
        closed_category = await get_or_create_closed_category(self.db, guild)
        if closed_category:
            await channel.edit(category=closed_category)

        self.db.execute(
            "UPDATE user_ticket_counts SET ticket_count=MAX(0,ticket_count-1) WHERE guild_id=? AND user_id=?",
            (guild.id, ticket["creator_id"]),
        )
        if creator:
            await channel.set_permissions(creator, send_messages=False, view_channel=False)
        closed_at = datetime.now().isoformat()
        self.db.execute(
            "UPDATE open_tickets SET closed_by_id=?, closed_at=? WHERE channel_id=?",
            (actor.id, closed_at, channel.id),
        )
        await log_ticket_action(
            self.db,
            guild,
            actor,
            "Closed",
            f"Ticket {channel.mention} (Category: {category_name})",
        )
        await channel.send(
            view=ClosedTicketActionsView(
                self,
                channel.id,
                ticket["category_db_id"],
                creator_id=ticket["creator_id"],
                closed_by=actor,
                category_name=category_name,
            )
        )
        try:
            from utils.premium_db import get_limit

            if creator and await get_limit(guild.id, "ticket_close_dm"):
                closed_dm = discord.Embed(
                    title=f"Ticket Closed — {guild.name}",
                    description=f"Your ticket in **{guild.name}** (`{category_name}`) was closed by {actor.mention}.",
                    color=EMBED_COLOR,
                    timestamp=datetime.now(),
                )
                await creator.send(view=CV2Embed.from_embed(closed_dm))
        except (discord.Forbidden, discord.HTTPException):
            pass
        return await respond(create_success_box("Ticket closed", "The ticket was archived."))

    @commands.hybrid_group(name="ticket", description="Main command group for the ticket system.")
    @commands.guild_only()
    async def ticket(self, ctx):
        if ctx.invoked_subcommand is None: await ctx.send_help(ctx.command)

    @ticket.command(name="setup", description="Start the interactive setup for the ticket panel.")
    @commands.has_permissions(manage_guild=True)
    @app_commands.describe(style="The style of the ticket creation panel.", channel="The channel where the ticket panel will be sent.")
    @app_commands.choices(style=[app_commands.Choice(name="Dropdown Menu", value="dropdown"), app_commands.Choice(name="Buttons", value="button")])
    async def setup(self, ctx, style: app_commands.Choice[str], channel: discord.TextChannel):
        await EmbedEditorView(self, ctx, channel, style.value).start(ctx.interaction)

    @ticket.command(name="close", description="Close the current ticket channel.")
    @commands.has_permissions(manage_channels=True)
    async def close(self, ctx): await self._dispatch_action(ctx, "close")
    
    @ticket.command(name="lock", description="Lock the ticket, preventing the user from sending messages.")
    @commands.has_permissions(manage_channels=True)
    async def lock(self, ctx): await self._dispatch_action(ctx, "lock")
    
    @ticket.command(name="unlock", description="Unlock the ticket, allowing the user to send messages again.")
    @commands.has_permissions(manage_channels=True)
    async def unlock(self, ctx): await self._dispatch_action(ctx, "unlock")
    
    @ticket.command(name="claim", description="Claim the ticket to notify others that you are handling it.")
    @commands.has_permissions(manage_channels=True)
    async def claim(self, ctx): await self._dispatch_action(ctx, "claim")

    @ticket.command(name="transcript", description="Generate a transcript of a closed ticket.")
    @commands.has_permissions(manage_channels=True)
    async def transcript(self, ctx):
        if not ctx.interaction:
            return await ctx.send(view=create_warning_box("Slash command required", "Please use the slash command version of this command."))
        await ClosedTicketActionsView(self, ctx.channel.id)._generate_transcript(ctx.interaction, False)

def _ticket_panel_parts(config):
    title = (config["embed_title"] or "Support Tickets")[:256]
    description = (config["embed_description"] or "")[:4000]
    parts = [
        discord.ui.TextDisplay(f"## {TICKET} {title}"),
        discord.ui.Separator(visible=True),
        discord.ui.TextDisplay(description or "\u200b"),
    ]
    if thumbnail_url := config["embed_thumbnail_url"]:
        parts.append(
            discord.ui.Section(
                discord.ui.TextDisplay("Ticket panel thumbnail"),
                accessory=discord.ui.Thumbnail(thumbnail_url),
            )
        )
    if image_url := config["embed_image_url"]:
        parts.append(discord.ui.MediaGallery(discord.MediaGalleryItem(image_url)))
    return parts


class TicketPanelSelect(discord.ui.LayoutView):
    def __init__(self, cog, config, categories):
        super().__init__(timeout=None)
        self.cog = cog
        self.category_select = discord.ui.Select(
            placeholder="Select a category to open a ticket...",
            custom_id="ticket_panel_select",
            options=[
                discord.SelectOption(
                    label=category["name"][:100],
                    value=str(category["category_id"]),
                    emoji=category["emoji"] or TICKET,
                )
                for category in categories
            ],
        )
        self.category_select.callback = self.select_ticket
        self.container = create_container(*_ticket_panel_parts(config), accent_color=config["embed_color"] or EMBED_COLOR)
        add_action_rows(self.container, [self.category_select])
        self.add_item(self.container)

    async def select_ticket(self, interaction):
        await self.cog.create_ticket_flow(interaction, int(interaction.data["values"][0]))


class TicketPanelButtons(discord.ui.LayoutView):
    def __init__(self, cog, config, categories):
        super().__init__(timeout=None)
        self.cog = cog
        self.category_buttons = []
        for category in categories:
            try:
                style = discord.ButtonStyle(category["button_style"] or discord.ButtonStyle.secondary.value)
            except ValueError:
                style = discord.ButtonStyle.secondary
            button = discord.ui.Button(
                label=category["name"][:80],
                style=style,
                emoji=category["emoji"] or TICKET,
                custom_id=f"create_ticket_{category['category_id']}",
            )
            category_id = int(category["category_id"])

            async def create_ticket(interaction, selected_category_id=category_id):
                await self.cog.create_ticket_flow(interaction, selected_category_id)

            button.callback = create_ticket
            self.category_buttons.append(button)
        self.container = create_container(*_ticket_panel_parts(config), accent_color=config["embed_color"] or EMBED_COLOR)
        add_action_rows(self.container, self.category_buttons)
        self.add_item(self.container)


class TicketActionsView(discord.ui.LayoutView):
    def __init__(self, cog, ch_id, cat_id, *, heading="Ticket controls", description="", image_url=None, mentions=None):
        super().__init__(timeout=None)
        self.cog, self.ch_id, self.cat_id = cog, ch_id, cat_id
        parts = []
        if mentions:
            parts.append(discord.ui.TextDisplay(" ".join(mentions)))
        parts.extend((discord.ui.TextDisplay(f"## {TICKET} {heading}"), discord.ui.Separator(visible=True)))
        if description:
            parts.append(discord.ui.TextDisplay(description[:4000]))
        if image_url:
            parts.append(discord.ui.MediaGallery(discord.MediaGalleryItem(image_url)))

        self.lock_button = discord.ui.Button(
            label="Lock", emoji=LOCK_EMOJI, custom_id="t_lock", style=discord.ButtonStyle.secondary
        )
        self.unlock_button = discord.ui.Button(
            label="Unlock", emoji=UNLOCK_EMOJI, custom_id="t_unlock", style=discord.ButtonStyle.secondary
        )
        self.claim_button = discord.ui.Button(
            label="Claim", emoji=CLAIM_EMOJI, custom_id="t_claim", style=discord.ButtonStyle.primary
        )
        self.close_button = discord.ui.Button(
            label="Close", emoji=CLOSE_EMOJI, custom_id="t_close", style=discord.ButtonStyle.danger
        )
        self.lock_button.callback = self.b_lock
        self.unlock_button.callback = self.b_unlock
        self.claim_button.callback = self.b_claim
        self.close_button.callback = self.b_close

        self.container = create_container(*parts, accent_color=EMBED_COLOR)
        add_action_rows(
            self.container,
            [self.lock_button, self.unlock_button, self.claim_button, self.close_button],
        )
        self.add_item(self.container)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        ticket = self.cog.db.fetchone("SELECT closed_at, closed_by_id FROM open_tickets WHERE channel_id=?", (self.ch_id,))
        if ticket is None or ticket["closed_at"] or ticket["closed_by_id"]:
            await interaction.response.send_message(
                view=create_info_box("Ticket closed", "These controls are no longer active because this ticket is closed."),
                ephemeral=True,
            )
            return False
        cat_info = self.cog.db.fetchone(
            "SELECT notified_roles FROM ticket_categories WHERE category_id=?", (self.cat_id,)
        )
        if not cat_info or not cat_info["notified_roles"]:
            await interaction.response.send_message(
                view=create_warning_box("Ticket misconfigured", "No staff roles are assigned to this ticket category."),
                ephemeral=True,
            )
            return False

        allowed_role_ids = {int(role_id) for role_id in cat_info["notified_roles"].split(",")}
        user_role_ids = {role.id for role in interaction.user.roles}
        if not user_role_ids.intersection(allowed_role_ids):
            await interaction.response.send_message(
                view=create_warning_box("Not allowed", "You do not have the required role to perform this action."),
                ephemeral=True,
            )
            return False
        return True

    async def b_lock(self, interaction):
        ticket = self.cog.db.fetchone("SELECT * FROM open_tickets WHERE channel_id=?", (self.ch_id,))
        if ticket["is_locked"]:
            return await interaction.response.send_message(
                view=create_info_box("Already locked", "This ticket is already locked."), ephemeral=True
            )
        creator = interaction.guild.get_member(ticket["creator_id"])
        if creator:
            await interaction.channel.set_permissions(creator, send_messages=False)
        self.cog.db.execute("UPDATE open_tickets SET is_locked=1 WHERE channel_id=?", (self.ch_id,))
        await interaction.response.send_message(
            view=create_success_box("Ticket locked", f"Ticket locked by {interaction.user.mention}.")
        )
        await log_ticket_action(self.cog.db, interaction.guild, interaction.user, "Locked", f"{interaction.channel.mention}")

    async def b_unlock(self, interaction):
        ticket = self.cog.db.fetchone("SELECT * FROM open_tickets WHERE channel_id=?", (self.ch_id,))
        if not ticket["is_locked"]:
            return await interaction.response.send_message(
                view=create_info_box("Already unlocked", "This ticket is already unlocked."), ephemeral=True
            )
        creator = interaction.guild.get_member(ticket["creator_id"])
        if creator:
            await interaction.channel.set_permissions(creator, send_messages=True)
        self.cog.db.execute("UPDATE open_tickets SET is_locked=0 WHERE channel_id=?", (self.ch_id,))
        await interaction.response.send_message(
            view=create_success_box("Ticket unlocked", f"Ticket unlocked by {interaction.user.mention}.")
        )
        await log_ticket_action(self.cog.db, interaction.guild, interaction.user, "Unlocked", f"{interaction.channel.mention}")

    async def b_claim(self, interaction):
        from utils.premium_db import get_limit
        from utils.premium_tasks import build_perk_limit_embed

        if not await get_limit(interaction.guild.id, "ticket_claim"):
            return await interaction.response.send_message(
                view=CV2Embed.from_embed(build_perk_limit_embed("Claim / Unclaim Tickets", "Disabled", "Enabled")),
                ephemeral=True,
            )
        ticket = self.cog.db.fetchone("SELECT * FROM open_tickets WHERE channel_id=?", (self.ch_id,))
        if ticket["is_claimed"]:
            return await interaction.response.send_message(
                view=create_info_box("Already claimed", f"This ticket is already claimed by <@{ticket['claimed_by_id']}>."),
                ephemeral=True,
            )
        self.cog.db.execute(
            "UPDATE open_tickets SET is_claimed=1, claimed_by_id=? WHERE channel_id=?",
            (interaction.user.id, self.ch_id),
        )
        await interaction.response.send_message(
            view=create_success_box(
                "Ticket claimed",
                f"Ticket claimed by {interaction.user.mention}. They will now handle this request.",
            )
        )
        await log_ticket_action(self.cog.db, interaction.guild, interaction.user, "Claimed", f"{interaction.channel.mention}")

    async def b_close(self, interaction):
        await interaction.response.defer(ephemeral=True)
        ticket = self.cog.db.fetchone("SELECT * FROM open_tickets WHERE channel_id=?", (self.ch_id,))
        creator = interaction.guild.get_member(ticket["creator_id"])
        if creator:
            self.cog.db.execute(
                "UPDATE user_ticket_counts SET ticket_count=MAX(0,ticket_count-1) WHERE guild_id=? AND user_id=?",
                (interaction.guild.id, creator.id),
            )
            await interaction.channel.set_permissions(creator, send_messages=False, view_channel=False)

        category_info = self.cog.db.fetchone("SELECT name FROM ticket_categories WHERE category_id=?", (self.cat_id,))
        category_name = category_info["name"] if category_info else "Unknown"
        closed_category = await get_or_create_closed_category(self.cog.db, interaction.guild)
        if closed_category:
            await interaction.channel.edit(category=closed_category)

        self.cog.db.execute(
            "UPDATE open_tickets SET closed_by_id=?, closed_at=? WHERE channel_id=?",
            (interaction.user.id, datetime.now().isoformat(), self.ch_id),
        )
        await log_ticket_action(
            self.cog.db,
            interaction.guild,
            interaction.user,
            "Closed",
            f"Ticket {interaction.channel.mention} (Category: {category_name})",
        )

        await interaction.channel.send(
            view=ClosedTicketActionsView(
                self.cog,
                self.ch_id,
                self.cat_id,
                creator_id=ticket["creator_id"],
                closed_by=interaction.user,
                category_name=category_name,
            )
        )
        await interaction.message.edit(view=None)

        try:
            from utils.premium_db import get_limit
            if creator and await get_limit(interaction.guild.id, "ticket_close_dm"):
                closed_dm = discord.Embed(
                    title=f"Ticket Closed — {interaction.guild.name}",
                    description=f"Your ticket in **{interaction.guild.name}** (`{category_name}`) was closed by {interaction.user.mention}.",
                    color=EMBED_COLOR,
                    timestamp=datetime.now(),
                )
                await creator.send(view=CV2Embed.from_embed(closed_dm))
        except (discord.Forbidden, discord.HTTPException):
            pass

        await interaction.followup.send(
            view=create_success_box("Ticket closed", "The ticket was archived."), ephemeral=True
        )
        self.stop()


class ClosedTicketActionsView(discord.ui.LayoutView):
    def __init__(self, cog, ch_id, cat_id, *, creator_id=None, closed_by=None, category_name="Unknown"):
        super().__init__(timeout=None)
        self.cog, self.ch_id, self.cat_id = cog, ch_id, cat_id
        parts = [
            discord.ui.TextDisplay(f"## {TICKET} Ticket Closed"),
            discord.ui.Separator(visible=True),
            discord.ui.TextDisplay(
                f"This ticket has been officially closed and archived by {getattr(closed_by, 'mention', 'a staff member')}.\n"
                "The ticket creator has been removed from the channel. Staff can reopen the ticket, generate a transcript, or permanently delete it."
            ),
        ]
        details = [f"**Original Category:** {category_name}"]
        if creator_id is not None:
            details.insert(0, f"**Ticket Creator:** <@{creator_id}>")
        if closed_by is not None:
            details.append(f"**Closed By:** {closed_by.mention}")
        parts.extend((discord.ui.Separator(visible=True), discord.ui.TextDisplay("\n".join(details))))

        self.reopen_button = discord.ui.Button(
            label="Reopen", emoji=REOPEN_EMOJI, style=discord.ButtonStyle.success, custom_id="ticket_closed:reopen"
        )
        self.transcript_button = discord.ui.Button(
            label="Transcript", emoji=TRANSCRIPT_EMOJI, style=discord.ButtonStyle.primary, custom_id="ticket_closed:transcript"
        )
        self.delete_button = discord.ui.Button(
            label="Delete", emoji=DELETE_EMOJI, style=discord.ButtonStyle.danger, custom_id="ticket_closed:delete"
        )
        self.reopen_button.callback = self.b_reopen
        self.transcript_button.callback = self.b_transcript
        self.delete_button.callback = self.b_delete
        self.container = create_container(*parts, accent_color=EMBED_COLOR)
        add_action_rows(self.container, [self.reopen_button, self.transcript_button, self.delete_button])
        self.add_item(self.container)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        cat_info = self.cog.db.fetchone(
            "SELECT notified_roles FROM ticket_categories WHERE category_id=?", (self.cat_id,)
        )
        if not cat_info or not cat_info["notified_roles"]:
            await interaction.response.send_message(
                view=create_warning_box("Ticket misconfigured", "No staff roles are assigned to this ticket category."),
                ephemeral=True,
            )
            return False
        allowed_role_ids = {int(role_id) for role_id in cat_info["notified_roles"].split(",")}
        user_role_ids = {role.id for role in interaction.user.roles}
        if not user_role_ids.intersection(allowed_role_ids):
            await interaction.response.send_message(
                view=create_warning_box("Not allowed", "You do not have the required role for this action."),
                ephemeral=True,
            )
            return False
        return True

    async def b_reopen(self, interaction):
        await interaction.response.defer(ephemeral=True)
        ticket = self.cog.db.fetchone("SELECT * FROM open_tickets WHERE channel_id=?", (self.ch_id,))
        category_info = self.cog.db.fetchone(
            "SELECT discord_category_id FROM ticket_categories WHERE category_id=?", (self.cat_id,)
        )
        original_category = interaction.guild.get_channel(category_info["discord_category_id"]) if category_info else None
        if original_category:
            await interaction.channel.edit(category=original_category)

        creator = interaction.guild.get_member(ticket["creator_id"])
        if creator:
            await interaction.channel.set_permissions(creator, view_channel=True, send_messages=True)
            self.cog.db.execute(
                "INSERT INTO user_ticket_counts VALUES (?,?,1) ON CONFLICT(guild_id,user_id) DO UPDATE SET ticket_count=ticket_count+1",
                (interaction.guild.id, creator.id),
            )

        self.cog.db.execute("UPDATE open_tickets SET closed_by_id=NULL, closed_at=NULL WHERE channel_id=?", (self.ch_id,))
        await interaction.channel.send(
            view=TicketActionsView(
                self.cog,
                self.ch_id,
                self.cat_id,
                heading="Ticket Reopened",
                description=f"This ticket has been reopened by {interaction.user.mention}.",
            )
        )
        await interaction.message.edit(view=None)
        await log_ticket_action(self.cog.db, interaction.guild, interaction.user, "Reopened", f"{interaction.channel.mention}")
        await interaction.followup.send(
            view=create_success_box("Ticket reopened", "The ticket is open again."), ephemeral=True
        )
        self.stop()

    async def b_transcript(self, interaction):
        await self._generate_transcript(interaction, False)

    async def b_delete(self, interaction):
        await self._generate_transcript(interaction, True)

    async def _generate_transcript(self, interaction, delete_after):
        await interaction.response.defer(ephemeral=True, thinking=True)
        channel = interaction.guild.get_channel(self.ch_id)
        if not channel:
            return await interaction.followup.send(
                view=create_error_box("Channel not found", "The ticket channel no longer exists."), ephemeral=True
            )

        messages = [message async for message in channel.history(limit=None, oldest_first=True)]
        content = f"Transcript for ticket #{channel.name} in {interaction.guild.name}\n\n"
        for message in messages:
            content += f"[{message.created_at.strftime('%Y-%m-%d %H:%M:%S')}] {message.author.display_name}: {message.clean_content}\n"
            for attachment in message.attachments:
                content += f"  [Attachment: {attachment.url}]\n"
        file = discord.File(io.BytesIO(content.encode()), filename=f"transcript-{channel.name}.txt")

        try:
            await interaction.user.send(
                view=create_info_box("Ticket transcript", f"Transcript for {channel.mention} in {interaction.guild.name}."),
                file=file,
            )
            await interaction.followup.send(
                view=create_success_box("Transcript sent", "The transcript was delivered to your DMs."),
                ephemeral=True,
            )
        except (discord.Forbidden, discord.HTTPException):
            await interaction.followup.send(
                view=create_warning_box("Could not DM transcript", "Your DMs may be disabled; the transcript is attached here."),
                file=file,
                ephemeral=True,
            )

        if delete_after:
            await interaction.followup.send(
                view=create_warning_box("Ticket scheduled for deletion", "This ticket channel will be permanently deleted in 10 seconds."),
                ephemeral=True,
            )
            await log_ticket_action(self.cog.db, interaction.guild, interaction.user, "Deletion Scheduled", f"{channel.mention}")
            await asyncio.sleep(10)
            await channel.delete()
            self.cog.db.execute("DELETE FROM open_tickets WHERE channel_id=?", (self.ch_id,))

async def setup(bot):
    await bot.add_cog(TicketCog(bot))
