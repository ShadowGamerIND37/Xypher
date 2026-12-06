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
    ANTINUKE_ADVANCED_PROTECTIONS,
    ANTINUKE_CORE_PROTECTIONS,
    ANTINUKE_PROTECTIONS,
    AntinukeAccess,
    ServerPremiumRequired,
    get_antinuke_access,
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


def _normalize_protection_name(value: str) -> str:
    return " ".join(value.casefold().replace("_", " ").replace("-", " ").split())


def _resolve_protection_key(value: str) -> str | None:
    """Accept either a canonical protection key or its displayed autocomplete label."""
    normalized = _normalize_protection_name(value)
    for key, label in ANTINUKE_PROTECTIONS.items():
        if normalized in {
            _normalize_protection_name(key),
            _normalize_protection_name(label),
        }:
            return key
    return None


async def _protection_autocomplete(
    interaction: discord.Interaction,
    current: str,
) -> list[app_commands.Choice[str]]:
    """Offer up to Discord's 25-choice limit while supporting all 51 controls."""
    query = _normalize_protection_name(current)
    query_words = query.split()
    matches: list[tuple[int, int, str, str]] = []
    for index, (key, label) in enumerate(ANTINUKE_PROTECTIONS.items()):
        normalized_key = _normalize_protection_name(key)
        normalized_label = _normalize_protection_name(label)
        searchable = f"{normalized_key} {normalized_label}"
        if query_words and not all(word in searchable for word in query_words):
            continue

        # Keep exact and prefix matches ahead of broader token matches so the
        # 25 visible choices are useful even though the catalog has 51 entries.
        if query and query in {normalized_key, normalized_label}:
            rank = 0
        elif query and (normalized_key.startswith(query) or normalized_label.startswith(query)):
            rank = 1
        else:
            rank = 2
        matches.append((rank, index, key, label))

    matches.sort(key=lambda item: (item[0], item[1]))
    return [
        app_commands.Choice(name=label, value=key)
        for _, _, key, label in matches[:25]
    ]


class Antinuke(commands.Cog):
    """Core Antinuke controls and Server-Premium per-protection settings."""

    def __init__(self, bot: commands.Bot, access: AntinukeAccess | None = None) -> None:
        self.bot = bot
        self.access = access or get_antinuke_access()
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
                "Per-protection controls are available with **active Server Premium** "
                "for this guild. User Premium does not unlock server features.\n\n"
                "The free core Antinuke controls remain available to every guild; Server Premium "
                "adds customization without removing the core features. Activate a Server Premium "
                "slot with `/premium activate`, then retry this command.",
            )
        )
        return False

    @staticmethod
    def _protection_lines(
        protections: dict[str, str],
        states: dict[str, bool],
    ) -> str:
        return "\n".join(
            f"{ENABLE if states[key] else DISABLE} **{label}:** {'On' if states[key] else 'Off'}"
            for key, label in protections.items()
        )

    async def _send_status(self, ctx: commands.Context) -> None:
        enabled = await self._status_enabled(ctx.guild.id)
        premium = await self.access.is_server_premium(ctx.guild.id)
        states = await self.access.protection_states(ctx.guild.id)
        access_users = await self.access.list_extraos(ctx.guild.id)
        log_channel_id, owner_notifications = await self.access.get_antinuke_alert_settings(ctx.guild.id)
        owner_or_delegate = await self.access.has_config_access(
            ctx.guild.id,
            ctx.author.id,
            ctx.guild.owner_id,
        )

        core_status = f"{TICK} **Enabled**" if enabled else f"{CROSS} **Disabled**"
        premium_status = f"{TICK} Active" if premium else f"{CROSS} Inactive"
        enabled_count = sum(states.values())
        advanced_line = (
            "Server Premium keeps the free core protections and unlocks per-protection customization."
            if premium
            else "Per-protection customization is locked; free guilds retain the default-on protection behavior."
        )
        if owner_or_delegate:
            visible_delegates = access_users[:5]
            delegation_line = ", ".join(f"<@{user_id}>" for user_id in visible_delegates) or "No ExtraOS delegates"
            if len(access_users) > len(visible_delegates):
                delegation_line += f", and {len(access_users) - len(visible_delegates)} more"
        else:
            delegation_line = "Visible to the server owner and authorized Antinuke operators only"

        description = (
            f"**Status:** {core_status}\n"
            f"**{enabled_count} of {len(ANTINUKE_PROTECTIONS)} protections are on**\n\n"
            f"**Core**\n{self._protection_lines(ANTINUKE_CORE_PROTECTIONS, states)}\n\n"
            f"**Advanced**\n{self._protection_lines(ANTINUKE_ADVANCED_PROTECTIONS, states)}\n\n"
            f"**Server Premium:** {premium_status} · {advanced_line}\n\n"
            f"**ExtraOS Delegates**\n{delegation_line}\n"
            "Delegates can configure Antinuke and whitelist controls, but ExtraOS does not grant "
            "immunity from event protections. Only the server owner can change the delegate list.\n\n"
            "**Commands**\n"
            "`/antinuke help` · `/antinuke enable` · `/antinuke disable` · `/antinuke protections`\n"
            "`/antinuke protection <protection> <enabled>` · `/antinuke logs` · `/antinuke notify`\n"
            "`/antinuke extraos add/remove <user>`"
        )
        if owner_or_delegate:
            log_destination = f"<#{log_channel_id}>" if log_channel_id else "Disabled"
            dm_status = "Enabled" if owner_notifications else "Disabled"
            description += (
                "\n\n**Alert Routing**\n"
                f"Private log channel: {log_destination}\n"
                f"Owner DM alerts: {dm_status}"
            )
        else:
            description += "\n\nOnly the server owner or a delegated Antinuke operator can change these settings."

        await ctx.send(view=CV2(f"{ZSAFE} {ctx.guild.name} · Antinuke Status", description))

    @commands.hybrid_group(
        name="antinuke",
        aliases=["antiwizz", "anti"],
        fallback="status",
        invoke_without_command=True,
        help="Show Antinuke status and all 51 protection switches; per-protection controls require Server Premium.",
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
                    "Use `/antinuke protections` to review all 51 controls, or `/antinuke disable` to turn protection off.",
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

        protection_states = await self.access.protection_states(ctx.guild.id)
        enabled_count = sum(protection_states.values())
        modules = (
            "**Core**\n"
            + self._protection_lines(ANTINUKE_CORE_PROTECTIONS, protection_states)
            + "\n\n**Advanced**\n"
            + self._protection_lines(ANTINUKE_ADVANCED_PROTECTIONS, protection_states)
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
                    f"**Core Protection:** Enabled\n{enabled_count} of {len(ANTINUKE_PROTECTIONS)} protection switches are on for this guild."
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

    @antinuke.command(name="protections", help="View Core and Advanced groups for all 51 protections.")
    @commands.guild_only()
    @blacklist_check()
    @ignore_check()
    async def protections(self, ctx: commands.Context) -> None:
        """Show all 51 protection switches in the screenshot's Core/Advanced groups."""
        if not await self._require_config_access(ctx):
            return

        states = await self.access.protection_states(ctx.guild.id)
        premium = await self.access.is_server_premium(ctx.guild.id)
        enabled = await self._status_enabled(ctx.guild.id)
        enabled_count = sum(states.values())
        sections = [
            f"**{enabled_count} of {len(ANTINUKE_PROTECTIONS)} protections are on**",
            f"**Core**\n{self._protection_lines(ANTINUKE_CORE_PROTECTIONS, states)}",
            f"**Advanced**\n{self._protection_lines(ANTINUKE_ADVANCED_PROTECTIONS, states)}",
        ]
        if not premium:
            sections.append(
                f"{LOCK} **Premium controls locked.** Protection switches use their default-on state without active Server Premium; saved overrides resume if the guild's Server Premium becomes active again."
            )
        if not enabled:
            sections.insert(0, f"{CROSS} **Core Antinuke is disabled.** Enable it with `/antinuke enable`.")
        sections.append(
            "Set one switch with `/antinuke protection <protection> <enabled>`. "
            "Active Server Premium adds per-protection customization while retaining free core controls; free guilds keep core enable/disable and default-on protection behavior."
        )
        await ctx.send(
            view=CV2(
                f"{ZBAN} Antinuke Protection Controls · {ctx.guild.name}",
                "\n\n".join(sections),
            )
        )

    @antinuke.command(
        name="logs",
        help="Set a private Antinuke log channel, or disable channel logging.",
        description="Set or disable the private Antinuke log channel.",
    )
    @app_commands.describe(
        channel="Private text channel for Antinuke event logs; leave empty to disable."
    )
    @commands.guild_only()
    @blacklist_check()
    @ignore_check()
    async def antinuke_logs(
        self,
        ctx: commands.Context,
        channel: discord.TextChannel | None = None,
    ) -> None:
        """Configure where Antinuke enforcement alerts are sent."""
        if not await self._require_config_access(ctx):
            return

        if channel is None:
            await self.access.set_antinuke_log_channel(ctx.guild.id, None)
            await ctx.send(
                view=CV2(
                    f"{ZSETTINGS} Antinuke Logs Disabled",
                    "Private Antinuke channel logging is now disabled. Owner DM alerts are unchanged.",
                )
            )
            return

        if channel.guild.id != ctx.guild.id:
            await ctx.send(view=CV2(f"{CROSS} Invalid Channel", "Choose a text channel from this server."))
            return
        bot_member = ctx.guild.me
        if bot_member is None and self.bot.user is not None:
            bot_member = ctx.guild.get_member(self.bot.user.id)
        if bot_member is None:
            await ctx.send(view=CV2(f"{CROSS} Channel Unavailable", "I couldn't verify my permissions for that channel."))
            return
        permissions = channel.permissions_for(bot_member)
        if not (permissions.view_channel and permissions.send_messages and permissions.embed_links):
            await ctx.send(
                view=CV2(
                    f"{CROSS} Missing Channel Permissions",
                    "I need **View Channel**, **Send Messages**, and **Embed Links** in the selected channel to post Antinuke logs.",
                )
            )
            return

        await self.access.set_antinuke_log_channel(ctx.guild.id, channel.id)
        await ctx.send(
            view=CV2(
                f"{TICK} Antinuke Logs Updated",
                f"Private Antinuke enforcement alerts will be sent to {channel.mention}. Disable them with `/antinuke logs` and no channel.",
            )
        )

    @antinuke.command(
        name="notify",
        help="Enable or disable direct-message Antinuke alerts to the server owner.",
        description="Enable or disable direct-message alerts to the server owner.",
    )
    @app_commands.describe(enabled="Whether to DM the current server owner for Antinuke alerts.")
    @commands.guild_only()
    @blacklist_check()
    @ignore_check()
    async def antinuke_notify(self, ctx: commands.Context, enabled: bool) -> None:
        """Toggle direct-message Antinuke alerts for the current server owner."""
        if not await self._require_config_access(ctx):
            return

        await self.access.set_antinuke_owner_notifications(ctx.guild.id, enabled)
        if enabled:
            message = "Direct-message alerts are enabled. I will DM the current server owner when Antinuke enforcement triggers."
            title = f"{TICK} Antinuke Owner Alerts Enabled"
        else:
            message = "Direct-message alerts to the server owner are now disabled."
            title = f"{ZSETTINGS} Antinuke Owner Alerts Disabled"
        await ctx.send(view=CV2(title, message))

    @antinuke.command(
        name="protection",
        help="Search and set one protection; use /antinuke protections to browse all 51.",
        description="Set one Server Premium protection switch.",
    )
    @app_commands.describe(
        protection="Search by protection name (type to filter the 51-item catalog).",
        enabled="Turn this protection on or off.",
    )
    @app_commands.autocomplete(protection=_protection_autocomplete)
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

        protection_key = _resolve_protection_key(protection)
        if protection_key is None:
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
            "**Anti Prune / Mass Delete:** Ban\n"
            "**Anti Raid / Alt:** Kick suspicious arrivals\n"
            "**Anti Message / Mention / Role Ping:** Delete the violating message and timeout spam\n"
            "**Anti Links / Invites:** Delete the message or unauthorized invite\n"
            "**Anti Voice Move / Disconnect:** Ban the actor and move the member back\n"
            "**Emoji / Sticker / Soundboard / Thread / Stage / Event / AutoMod tampering:** Ban; restore or remove the change when supported\n"
            "**Invite Create/Delete / Vanity / Onboarding / External App / Webhook Spam / Log Tamper:** Ban and recover supported settings\n"
            "**Dangerous Role Grant / Permission Escalation / Permission Overwrite:** Ban and revert the change\n"
            "**Anti Unban:** Ban the actor and re-ban the target\n"
            "**Auto Recovery:** Restore supported deleted resources and settings",
            "ExtraOS delegates can configure Antinuke but are not skipped by event enforcement. Per-protection switches require active Server Premium.",
        )
        await interaction.response.send_message(view=view, ephemeral=True)
