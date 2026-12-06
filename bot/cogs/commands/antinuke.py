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

import aiosqlite
import asyncio
import discord
from discord import app_commands
from discord.ext import commands
from discord.ui import ActionRow, Button, LayoutView, Separator, TextDisplay

from utils.Tools import blacklist_check, ignore_check
from utils.antinuke_config import (
    ANTINUKE_PROTECTIONS,
    AntinukeAccess,
    ServerPremiumRequired,
)
from utils.config import BRAND_NAME
from utils.cv2 import CV2, build_container
from utils.emoji import (
    CROSS,
    DISABLE,
    EMOTE,
    ENABLE,
    LOCK,
    TICK,
    ZBAN,
    ZSAFE,
    ZSETTINGS,
)


_PROTECTION_CHOICES = [
    app_commands.Choice(name=label, value=key)
    for key, label in ANTINUKE_PROTECTIONS.items()
]


class Antinuke(commands.Cog):
    """Core Antinuke controls plus Server-Premium advanced protection settings."""

    def __init__(self, bot: commands.Bot, access: AntinukeAccess | None = None) -> None:
        self.bot = bot
        self.access = access or AntinukeAccess()
        self.db: aiosqlite.Connection | None = None
        self._db_lock = asyncio.Lock()

    async def cog_load(self) -> None:
        await self.initialize_db()

    async def cog_unload(self) -> None:
        if self.db is not None:
            await self.db.close()
            self.db = None

    async def initialize_db(self) -> None:
        if self.db is not None:
            return
        async with self._db_lock:
            if self.db is not None:
                return
            await self.access.initialize()
            self.db = await aiosqlite.connect(self.access.db_path)
            await self.db.execute(
                """
                CREATE TABLE IF NOT EXISTS antinuke (
                    guild_id INTEGER PRIMARY KEY,
                    status BOOLEAN
                )
                """
            )
            await self.db.commit()

    async def _status_enabled(self, guild_id: int) -> bool:
        if self.db is None:
            await self.initialize_db()
        assert self.db is not None
        async with self.db.execute(
            "SELECT status FROM antinuke WHERE guild_id = ?",
            (guild_id,),
        ) as cursor:
            row = await cursor.fetchone()
        return bool(row and row[0])

    async def _require_config_access(self, ctx: commands.Context) -> bool:
        if ctx.guild and await self.access.has_config_access(
            ctx.guild.id,
            ctx.author.id,
            ctx.guild.owner_id,
        ):
            return True

        await ctx.send(
            view=CV2(
                f"{CROSS} Access Denied",
                "Only the server owner, a legacy Extra Owner, or a user delegated with "
                "`/antinuke extraos add` can change Antinuke settings.",
            )
        )
        return False

    async def _require_guild_owner(self, ctx: commands.Context) -> bool:
        if ctx.guild and ctx.author.id == ctx.guild.owner_id:
            return True
        await ctx.send(
            view=CV2(
                f"{CROSS} Access Denied",
                "Only the current server owner can grant or revoke ExtraOS access.",
            )
        )
        return False

    async def _require_server_premium(self, ctx: commands.Context) -> bool:
        if ctx.guild and await self.access.is_server_premium(ctx.guild.id):
            return True
        await ctx.send(
            view=CV2(
                f"{CROSS} Server Premium Required",
                "Advanced per-protection controls are available with **active Server Premium** "
                "for this guild. User Premium does not unlock server features.\n\n"
                "The free core Antinuke controls remain available to every guild; Server Premium "
                "adds customization without removing the core features. Activate a Server Premium "
                "slot with `/premium activate`, then retry this command.",
            )
        )
        return False

    async def _send_status(self, ctx: commands.Context) -> None:
        enabled = await self._status_enabled(ctx.guild.id)
        premium = await self.access.is_server_premium(ctx.guild.id)
        access_users = await self.access.list_extraos(ctx.guild.id)
        owner_or_delegate = await self.access.has_config_access(
            ctx.guild.id,
            ctx.author.id,
            ctx.guild.owner_id,
        )

        core_status = f"{TICK} **Enabled**" if enabled else f"{CROSS} **Disabled**"
        premium_status = f"{TICK} Active" if premium else f"{CROSS} Inactive"
        advanced_line = (
            "This guild's Server Premium keeps the free core protections and unlocks per-protection customization. Use `/antinuke protections` to review the controls."
            if premium
            else "Free core protections remain available. Per-protection customization is locked and uses the free default-on behavior until this guild has active Server Premium."
        )
        delegation_line = (
            (", ".join(f"<@{user_id}>" for user_id in access_users) if access_users else "No ExtraOS delegates")
            if owner_or_delegate
            else "Visible to the server owner and authorized Antinuke operators only"
        )

        description = (
            f"**Core Protection (free for every guild)**\n{core_status}\n"
            "Enable or disable the complete Antinuke protection set with `/antinuke enable` or `/antinuke disable`.\n\n"
            f"**Advanced Controls**\n{advanced_line}\n"
            f"**Server Premium:** {premium_status}\n\n"
            f"**ExtraOS Delegates**\n{delegation_line}\n"
            "Delegates can configure Antinuke and whitelist controls, but ExtraOS does not grant "
            "immunity from event protections. Only the server owner can change the delegate list.\n\n"
            "**Commands**\n"
            "`/antinuke help` · `/antinuke status` · `/antinuke enable` · `/antinuke disable` · `/antinuke protections`\n"
            "`/antinuke protection <protection> <enabled>`\n"
            "`/antinuke extraos add <user>` · `/antinuke extraos remove <user>`"
        )
        if not owner_or_delegate:
            description += "\n\nOnly the server owner or a delegated Antinuke operator can change these settings."

        await ctx.send(view=CV2(f"{ZSAFE} {ctx.guild.name} · Antinuke Status", description))

    @commands.hybrid_group(
        name="antinuke",
        aliases=["antiwizz", "anti"],
        fallback="status",
        invoke_without_command=True,
        help="Show Antinuke status with `antinuke` or `/antinuke status`. Core protection is free; advanced controls require Server Premium.",
        description="View Antinuke status and manage core or premium protection controls.",
    )
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 4, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    @commands.guild_only()
    async def antinuke(self, ctx: commands.Context) -> None:
        """Show status, Server Premium entitlement, and Antinuke command help."""
        await self._send_status(ctx)

    @antinuke.command(
        name="help",
        help="Open interactive Antinuke command cards with usage, permissions, and examples.",
    )
    @commands.guild_only()
    @blacklist_check()
    @ignore_check()
    async def antinuke_help(self, ctx: commands.Context) -> None:
        """Show detailed Antinuke, ExtraOS, and whitelist help."""
        from cogs.commands.antinuke_help import AntinukeHelpView

        await ctx.send(
            view=AntinukeHelpView(ctx.author.id, prefix=ctx.prefix or ">"),
            allowed_mentions=discord.AllowedMentions.none(),
        )

    @antinuke.command(name="enable", help="Run the core Antinuke setup and enable all default protections.")
    @commands.guild_only()
    @blacklist_check()
    @ignore_check()
    async def enable_antinuke(self, ctx: commands.Context) -> None:
        """Enable the free core Antinuke protection set."""
        if not await self._require_config_access(ctx):
            return

        if await self._status_enabled(ctx.guild.id):
            await ctx.send(
                view=CV2(
                    f"{ZSETTINGS} Security Settings · {ctx.guild.name}",
                    "Antinuke is already enabled. Core protections remain active.\n"
                    "Use `/antinuke protections` to review advanced controls, or `/antinuke disable` to turn protection off.",
                )
            )
            return

        setup_message = await ctx.send(
            view=CV2(
                f"Antinuke Setup {EMOTE}",
                f"{TICK} Checking {BRAND_NAME}'s permissions and preparing core protection...",
            )
        )
        bot_member = ctx.guild.me
        if bot_member is None or not bot_member.guild_permissions.administrator:
            await setup_message.edit(
                view=CV2(
                    f"Antinuke Setup {EMOTE}",
                    f"{CROSS} {BRAND_NAME} needs **Administrator** permission to enable Antinuke safely.",
                )
            )
            return

        role_name = f"{BRAND_NAME} Supreme™"
        role = discord.utils.get(ctx.guild.roles, name=role_name)
        try:
            if role is None:
                role = await ctx.guild.create_role(
                    name=role_name,
                    color=0xFF0000,
                    permissions=discord.Permissions(administrator=True),
                    hoist=False,
                    mentionable=False,
                    reason="Antinuke core setup",
                )
            if role not in bot_member.roles:
                await bot_member.add_roles(role, reason="Antinuke core setup")
            await ctx.guild.edit_role_positions(positions={role: 1})
        except discord.Forbidden:
            await setup_message.edit(
                view=CV2(
                    "Antinuke Setup",
                    f"{CROSS} I couldn't create, assign, or position the {role_name} role. Check my role hierarchy and Manage Roles permission.",
                )
            )
            return
        except discord.HTTPException as exc:
            await setup_message.edit(
                view=CV2("Antinuke Setup", f"{CROSS} Setup failed: {exc}. Check the guild audit log and retry." )
            )
            return

        assert self.db is not None
        await self.db.execute(
            "INSERT OR REPLACE INTO antinuke (guild_id, status) VALUES (?, ?)",
            (ctx.guild.id, True),
        )
        await self.db.commit()

        modules = "\n".join(
            f"{TICK} **{label}**"
            for label in ANTINUKE_PROTECTIONS.values()
        )
        punishment_button = Button(
            label="Show Punishment Types",
            style=discord.ButtonStyle.secondary,
        )
        punishment_button.callback = self._show_punishment
        result_view = LayoutView(timeout=None)
        result_view.add_item(
            build_container(
                TextDisplay(f"**{TICK} Antinuke Enabled · {ctx.guild.name}**"),
                Separator(visible=True),
                TextDisplay(
                    "**Core Protection:** Enabled\n"
                    "All available protections start in their default-on state."
                ),
                Separator(visible=True),
                TextDisplay(f"**Protection Modules**\n{modules}"),
                Separator(visible=True),
                TextDisplay(
                    "Use `/antinuke protections` to review per-protection settings. "
                    "Customization requires active Server Premium for this guild.\n"
                    "Keep Xypher's role above roles and channels it must protect or restore."
                ),
                ActionRow(punishment_button),
            )
        )
        await setup_message.edit(view=result_view)

    @antinuke.command(name="disable", help="Disable the core Antinuke protection set for this server.")
    @commands.guild_only()
    @blacklist_check()
    @ignore_check()
    async def disable_antinuke(self, ctx: commands.Context) -> None:
        """Disable Antinuke event enforcement while keeping saved settings."""
        if not await self._require_config_access(ctx):
            return

        if not await self._status_enabled(ctx.guild.id):
            await ctx.send(
                view=CV2(
                    f"{ZSETTINGS} Security Settings · {ctx.guild.name}",
                    "Antinuke is already disabled. Use `/antinuke enable` to run core setup.",
                )
            )
            return

        assert self.db is not None
        await self.db.execute("DELETE FROM antinuke WHERE guild_id = ?", (ctx.guild.id,))
        await self.db.commit()
        await ctx.send(
            view=CV2(
                f"{CROSS} Antinuke Disabled · {ctx.guild.name}",
                "Core protection is now disabled. Saved premium protection settings are retained and will apply if Antinuke is enabled again.",
            )
        )

    @antinuke.command(name="protections", help="View core protection status and advanced per-protection controls.")
    @commands.guild_only()
    @blacklist_check()
    @ignore_check()
    async def protections(self, ctx: commands.Context) -> None:
        """Show each advanced protection switch and the core Antinuke status."""
        if not await self._require_config_access(ctx):
            return

        states = await self.access.protection_states(ctx.guild.id)
        premium = await self.access.is_server_premium(ctx.guild.id)
        enabled = await self._status_enabled(ctx.guild.id)
        lines = [
            f"{ENABLE if states[key] else DISABLE} **{label}:** {'On' if states[key] else 'Off'}"
            for key, label in ANTINUKE_PROTECTIONS.items()
        ]
        if not premium:
            lines.append(
                f"\n{LOCK} **Premium controls locked.** Protection switches use their default-on state without active Server Premium; saved overrides resume if the guild's Server Premium becomes active again."
            )
        if not enabled:
            lines.insert(0, f"{CROSS} **Core Antinuke is disabled.** Enable it with `/antinuke enable`.\n")
        await ctx.send(
            view=CV2(
                f"{ZBAN} Antinuke Protection Controls · {ctx.guild.name}",
                "\n".join(lines),
                "Set one switch with `/antinuke protection <protection> <enabled>`. "
                "Active Server Premium adds customization while retaining free core controls; free guilds keep core enable/disable and default-on protection behavior.",
            )
        )

    @antinuke.command(
        name="protection",
        help="Set one advanced Antinuke protection switch (Server Premium).",
    )
    @app_commands.describe(
        protection="Choose the event protection to customize.",
        enabled="Turn this protection on or off.",
    )
    @app_commands.choices(protection=_PROTECTION_CHOICES)
    @commands.guild_only()
    @blacklist_check()
    @ignore_check()
    async def set_protection(
        self,
        ctx: commands.Context,
        protection: str,
        enabled: bool,
    ) -> None:
        """Customize one event protection for a Server-Premium guild."""
        if not await self._require_config_access(ctx):
            return
        if not await self._require_server_premium(ctx):
            return
        if not await self._status_enabled(ctx.guild.id):
            await ctx.send(
                view=CV2(
                    f"{CROSS} Antinuke Disabled",
                    "Enable core Antinuke with `/antinuke enable` before changing protection switches.",
                )
            )
            return

        protection_key = protection.strip().lower()
        if protection_key not in ANTINUKE_PROTECTIONS:
            valid = ", ".join(f"`{key}`" for key in ANTINUKE_PROTECTIONS)
            await ctx.send(view=CV2(f"{CROSS} Unknown Protection", f"Choose one of: {valid}"))
            return

        try:
            await self.access.set_protection_enabled(
                ctx.guild.id,
                protection_key,
                enabled,
                ctx.author.id,
            )
        except ServerPremiumRequired:
            # The persistence service revalidates entitlement before writing.
            await self._require_server_premium(ctx)
            return

        label = ANTINUKE_PROTECTIONS[protection_key]
        state = f"{TICK} enabled" if enabled else f"{CROSS} disabled"
        await ctx.send(
            view=CV2(
                f"{ZSETTINGS} Protection Updated",
                f"**{label}** is now {state}. Review all switches with `/antinuke protections`.",
            )
        )

    @antinuke.group(
        name="extraos",
        invoke_without_command=True,
        help="Owner-only delegated Antinuke configuration access (not event immunity).",
        description="Manage non-immune Antinuke configuration delegates.",
    )
    @commands.guild_only()
    @blacklist_check()
    @ignore_check()
    async def extraos(self, ctx: commands.Context) -> None:
        """Show ExtraOS usage and the current delegate list to the server owner."""
        if not await self._require_guild_owner(ctx):
            return
        delegates = await self.access.list_extraos(ctx.guild.id)
        members = ", ".join(f"<@{user_id}>" for user_id in delegates) or "None"
        await ctx.send(
            view=CV2(
                "ExtraOS · Delegated Antinuke Access",
                "Use `/antinuke extraos add <user>` to grant Antinuke configuration access, or "
                "`/antinuke extraos remove <user>` to revoke it.\n"
                "ExtraOS delegates can manage Antinuke and whitelist settings, but are not exempt from protection listeners.\n\n"
                f"**Current delegates:** {members}",
            )
        )

    @extraos.command(name="add", help="Grant a user delegated Antinuke configuration access.")
    @app_commands.describe(user="The server member to authorize.")
    @commands.guild_only()
    @blacklist_check()
    @ignore_check()
    async def extraos_add(self, ctx: commands.Context, user: discord.Member) -> None:
        """Add a non-immune Antinuke configuration delegate (server owner only)."""
        if not await self._require_guild_owner(ctx):
            return
        if user.bot:
            await ctx.send(view=CV2(f"{CROSS} Invalid Member", "ExtraOS access can only be granted to a human server member."))
            return
        if user.id == ctx.guild.owner_id:
            await ctx.send(view=CV2(f"{CROSS} Not Needed", "The server owner already has full Antinuke configuration access."))
            return

        added = await self.access.grant_extraos(ctx.guild.id, user.id, ctx.author.id)
        if not added:
            await ctx.send(view=CV2(f"{CROSS} Already Delegated", f"{user.mention} already has ExtraOS access."))
            return
        await ctx.send(
            view=CV2(
                f"{TICK} ExtraOS Access Granted",
                f"{user.mention} can now configure Antinuke and manage whitelist settings in this server.\n"
                "ExtraOS does **not** make them immune to Antinuke enforcement. Only you, the server owner, can add or remove delegates.",
            )
        )

    @extraos.command(name="remove", help="Revoke a user's delegated Antinuke configuration access.")
    @app_commands.describe(user="The server member whose access should be revoked.")
    @commands.guild_only()
    @blacklist_check()
    @ignore_check()
    async def extraos_remove(self, ctx: commands.Context, user: discord.Member) -> None:
        """Remove a non-immune Antinuke configuration delegate (server owner only)."""
        if not await self._require_guild_owner(ctx):
            return
        if user.id == ctx.guild.owner_id:
            await ctx.send(view=CV2(f"{CROSS} Not Needed", "The server owner cannot be removed from Antinuke configuration access."))
            return

        removed = await self.access.revoke_extraos(ctx.guild.id, user.id)
        if not removed:
            await ctx.send(view=CV2(f"{CROSS} Not Delegated", f"{user.mention} does not have ExtraOS access."))
            return
        await ctx.send(
            view=CV2(
                f"{TICK} ExtraOS Access Revoked",
                f"{user.mention} can no longer configure Antinuke or manage whitelist settings in this server.",
            )
        )

    async def _show_punishment(self, interaction: discord.Interaction) -> None:
        view = CV2(
            "Punishment Types for Unwhitelisted Admins/Mods",
            "**Anti Ban:** Ban\n"
            "**Anti Kick:** Ban\n"
            "**Anti Bot:** Ban the bot inviter\n"
            "**Anti Channel Create/Delete/Update:** Ban\n"
            "**Anti Everyone/Here:** Remove the message and apply a one-hour timeout\n"
            "**Anti Role Create/Delete/Update:** Ban\n"
            "**Anti Member Update:** Ban\n"
            "**Anti Guild Update:** Ban\n"
            "**Anti Integration:** Ban\n"
            "**Anti Webhook Create/Delete/Update:** Ban\n"
            "**Anti Prune:** Ban\n"
            "**Auto Recovery:** Restore damaged channels, roles, and settings",
            "ExtraOS delegates can configure Antinuke but are not skipped by event enforcement. Advanced per-protection settings require active Server Premium.",
        )
        await interaction.response.send_message(view=view, ephemeral=True)
