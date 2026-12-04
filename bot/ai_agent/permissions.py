# ╔══════════════════════════════════════════════════════════════════╗
# ║   Xypher AI Agent V2 — Permissions & Hierarchy Enforcement       ║
# ║   © 2026 ShadowGamerIND — MIT License                            ║
# ╚══════════════════════════════════════════════════════════════════╝

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Optional, Tuple

import discord

from .models import GuildAgentConfig, ToolDefinition


# Sensitive permissions that should never be granted lightly and elevate role risk
SENSITIVE_PERMISSION_FLAGS = {
    "administrator",
    "manage_guild",
    "manage_roles",
    "manage_channels",
    "manage_webhooks",
    "ban_members",
    "kick_members",
    "moderate_members",
    "manage_messages",
    "mention_everyone",
    "manage_nicknames",
    "manage_expressions",
    "manage_emojis_and_stickers",
    "manage_threads",
    "manage_events",
}


# Human-readable labels for Discord permission flags
_PERMISSION_LABELS: Dict[str, str] = {
    "administrator": "Administrator",
    "manage_guild": "Manage Server",
    "manage_roles": "Manage Roles",
    "manage_channels": "Manage Channels",
    "manage_webhooks": "Manage Webhooks",
    "ban_members": "Ban Members",
    "kick_members": "Kick Members",
    "moderate_members": "Timeout Members (Moderate Members)",
    "manage_messages": "Manage Messages",
    "read_message_history": "Read Message History",
    "send_messages": "Send Messages",
    "embed_links": "Embed Links",
    "add_reactions": "Add Reactions",
    "mention_everyone": "Mention Everyone",
    "manage_nicknames": "Manage Nicknames",
    "manage_expressions": "Manage Expressions",
    "manage_emojis_and_stickers": "Manage Emojis & Stickers",
    "manage_threads": "Manage Threads",
    "manage_events": "Manage Events",
    "move_members": "Move Members",
    "create_instant_invite": "Create Invite",
    "view_channel": "View Channel",
}

KEY_AUDIT_PERMISSIONS: Tuple[str, ...] = (
    "administrator",
    "manage_guild",
    "manage_channels",
    "manage_roles",
    "manage_messages",
    "kick_members",
    "ban_members",
    "moderate_members",
    "manage_webhooks",
    "manage_nicknames",
    "move_members",
    "send_messages",
    "embed_links",
    "read_message_history",
)


def format_permission_name(perm: str) -> str:
    low = (perm or "").strip().lower()
    return _PERMISSION_LABELS.get(low, low.replace("_", " ").title())


def format_permission_list(perms: Iterable[str]) -> str:
    return ", ".join(f"**{format_permission_name(p)}** (`{p}`)" for p in perms)


@dataclass
class PermissionCheckResult:
    allowed: bool
    reason: Optional[str] = None
    missing_user_permissions: List[str] = None  # type: ignore[assignment]
    missing_bot_permissions: List[str] = None  # type: ignore[assignment]

    def __post_init__(self) -> None:
        if self.missing_user_permissions is None:
            self.missing_user_permissions = []
        if self.missing_bot_permissions is None:
            self.missing_bot_permissions = []


class PermissionChecker:
    """Enforces guild isolation, user authority, bot permissions, and Discord role hierarchy."""

    @staticmethod
    def is_guild_owner(guild: Any, member: Any) -> bool:
        if guild is None or member is None:
            return False
        owner_id = getattr(guild, "owner_id", None)
        if owner_id is not None and getattr(member, "id", None) == owner_id:
            return True
        owner = getattr(guild, "owner", None)
        return owner is not None and getattr(owner, "id", None) == getattr(member, "id", None)

    @staticmethod
    def has_guild_permissions(member: Any, guild: Any, perms: Iterable[str], channel: Optional[Any] = None) -> Tuple[bool, List[str]]:
        perm_list = list(perms)
        if not perm_list:
            return True, []
        if PermissionChecker.is_guild_owner(guild, member):
            return True, []
        member_perms = getattr(member, "guild_permissions", None)
        if member_perms is None:
            return False, perm_list
        if getattr(member_perms, "administrator", False):
            return True, []

        # Also check channel-level overwrites when running against a real Discord channel
        chan_perms = None
        if channel is not None and callable(getattr(channel, "permissions_for", None)):
            try:
                cp = channel.permissions_for(member)
                if isinstance(cp, discord.Permissions):
                    chan_perms = cp
            except Exception:
                chan_perms = None

        missing: List[str] = []
        for p in perm_list:
            has_guild_p = bool(getattr(member_perms, p, False))
            has_chan_p = bool(getattr(chan_perms, p, False)) if chan_perms is not None else has_guild_p
            if not (has_guild_p or has_chan_p):
                missing.append(p)
        return len(missing) == 0, missing

    @classmethod
    def summarize_member_permissions(cls, guild: Any, member: Any) -> Dict[str, Any]:
        """Return a structured summary of a member's key Discord permissions & highest role."""
        is_owner = cls.is_guild_owner(guild, member)
        perms = getattr(member, "guild_permissions", None)
        is_admin = is_owner or bool(perms and getattr(perms, "administrator", False))
        granted: List[str] = []
        missing: List[str] = []
        for flag in KEY_AUDIT_PERMISSIONS:
            if is_admin or bool(perms and getattr(perms, flag, False)):
                granted.append(flag)
            else:
                missing.append(flag)
        top_role = getattr(member, "top_role", None)
        return {
            "is_owner": is_owner,
            "is_admin": is_admin,
            "top_role": getattr(top_role, "name", "@everyone"),
            "top_role_position": getattr(top_role, "position", 0),
            "granted": granted,
            "missing": missing,
        }

    @staticmethod
    def check_tool_allowed_by_guild_config(
        tool: ToolDefinition,
        member: Any,
        guild: Any,
        guild_config: Optional[GuildAgentConfig],
    ) -> PermissionCheckResult:
        if guild_config is None:
            return PermissionCheckResult(True)
        if not guild_config.enabled:
            return PermissionCheckResult(False, "AI Agent is disabled for this server.")
        if tool.name in guild_config.disabled_tools:
            return PermissionCheckResult(False, f"Tool `{tool.name}` is disabled by server configuration.")
        if guild_config.allowed_tools and tool.name not in guild_config.allowed_tools:
            return PermissionCheckResult(False, f"Tool `{tool.name}` is not in the server's allowlist.")

        # Optional role restriction for mutating tools (guild owner / admins always allowed)
        if tool.mutating and guild_config.allowed_roles:
            if not PermissionChecker.is_guild_owner(guild, member):
                perms = getattr(member, "guild_permissions", None)
                if not (perms and getattr(perms, "administrator", False)):
                    member_role_ids = {getattr(r, "id", None) for r in getattr(member, "roles", [])}
                    if not member_role_ids.intersection(set(guild_config.allowed_roles)):
                        return PermissionCheckResult(
                            False,
                            "You do not have an authorized AI Agent role configured for this server.",
                        )
        return PermissionCheckResult(True)

    @classmethod
    def check_tool_permissions(
        cls,
        tool: ToolDefinition,
        guild: Any,
        actor: Any,
        guild_config: Optional[GuildAgentConfig] = None,
        channel: Optional[Any] = None,
    ) -> PermissionCheckResult:
        """Verify guild config, actor permissions, and bot permissions for a tool."""
        cfg_check = cls.check_tool_allowed_by_guild_config(tool, actor, guild, guild_config)
        if not cfg_check.allowed:
            return cfg_check

        # Verify actor belongs to this guild
        actor_guild = getattr(actor, "guild", None)
        if actor_guild is not None and getattr(actor_guild, "id", None) != getattr(guild, "id", None):
            return PermissionCheckResult(False, "Cross-guild action rejected: actor does not belong to target guild.")

        ok_user, missing_user = cls.has_guild_permissions(actor, guild, tool.user_permissions, channel=channel)
        if not ok_user:
            pretty = format_permission_list(missing_user)
            return PermissionCheckResult(
                False,
                (
                    f"Insufficient Permissions: You need the {pretty} permission(s) to use `{tool.name}`. "
                    "Please ask a server administrator to grant you this permission."
                ),
                missing_user_permissions=missing_user,
            )

        bot_member = getattr(guild, "me", None)
        if bot_member is None:
            return PermissionCheckResult(False, "Bot member context is unavailable in this guild.")

        ok_bot, missing_bot = cls.has_guild_permissions(bot_member, guild, tool.bot_permissions, channel=channel)
        if not ok_bot:
            pretty = format_permission_list(missing_bot)
            return PermissionCheckResult(
                False,
                (
                    f"Bot Missing Permissions: I need the {pretty} permission(s) to run `{tool.name}`. "
                    "Please update my role permissions in Server Settings."
                ),
                missing_bot_permissions=missing_bot,
            )

        if channel is not None and tool.mutating:
            chan_guild = getattr(channel, "guild", None)
            if chan_guild is not None and getattr(chan_guild, "id", None) != getattr(guild, "id", None):
                return PermissionCheckResult(False, "Cross-guild channel access rejected.")

        return PermissionCheckResult(True)

    @classmethod
    def check_resource_belongs_to_guild(cls, guild: Any, resource: Any, resource_label: str = "resource") -> PermissionCheckResult:
        """Strict guild isolation guard for channels, categories, roles, and members."""
        if resource is None:
            return PermissionCheckResult(False, f"Target {resource_label} not found in this server.")
        res_guild = getattr(resource, "guild", None)
        if res_guild is not None and getattr(res_guild, "id", None) != getattr(guild, "id", None):
            return PermissionCheckResult(
                False,
                f"Security violation blocked: {resource_label} belongs to a different server.",
            )
        return PermissionCheckResult(True)

    @classmethod
    def check_member_hierarchy(
        cls,
        guild: Any,
        actor: Any,
        target_member: Any,
        action_name: str = "moderate",
    ) -> PermissionCheckResult:
        """Enforce Discord role hierarchy for actions targeting another member."""
        iso = cls.check_resource_belongs_to_guild(guild, target_member, "member")
        if not iso.allowed:
            return iso

        if getattr(target_member, "id", None) == getattr(actor, "id", None):
            return PermissionCheckResult(False, f"You cannot {action_name} yourself.")

        bot_member = getattr(guild, "me", None)
        if bot_member is not None and getattr(target_member, "id", None) == getattr(bot_member, "id", None):
            return PermissionCheckResult(False, f"I cannot {action_name} myself.")

        if cls.is_guild_owner(guild, target_member):
            return PermissionCheckResult(False, f"Cannot {action_name} the server owner.")

        actor_top = getattr(getattr(actor, "top_role", None), "position", -1)
        target_top = getattr(getattr(target_member, "top_role", None), "position", -1)
        bot_top = getattr(getattr(bot_member, "top_role", None), "position", -1)

        if not cls.is_guild_owner(guild, actor) and target_top >= actor_top:
            return PermissionCheckResult(
                False,
                f"You cannot {action_name} a member with a role equal to or higher than yours.",
            )

        if target_top >= bot_top:
            return PermissionCheckResult(
                False,
                f"I cannot {action_name} a member with a role equal to or higher than my highest role.",
            )

        return PermissionCheckResult(True)

    @classmethod
    def check_role_hierarchy(
        cls,
        guild: Any,
        actor: Any,
        target_role: Any,
        action_name: str = "manage role",
    ) -> PermissionCheckResult:
        """Enforce Discord role hierarchy for editing, deleting, positioning, or assigning a role."""
        iso = cls.check_resource_belongs_to_guild(guild, target_role, "role")
        if not iso.allowed:
            return iso

        if getattr(target_role, "managed", False):
            return PermissionCheckResult(
                False,
                f"Cannot {action_name} `{target_role.name}` because it is managed by an integration.",
            )

        bot_member = getattr(guild, "me", None)
        actor_top = getattr(getattr(actor, "top_role", None), "position", -1)
        bot_top = getattr(getattr(bot_member, "top_role", None), "position", -1)
        target_pos = getattr(target_role, "position", 0)

        if not cls.is_guild_owner(guild, actor) and target_pos >= actor_top:
            return PermissionCheckResult(
                False,
                f"You cannot {action_name} `{target_role.name}` (position {target_pos}) because it is at or above your highest role.",
            )

        if target_pos >= bot_top:
            return PermissionCheckResult(
                False,
                f"I cannot {action_name} `{target_role.name}` (position {target_pos}) because it is at or above my highest role.",
            )

        return PermissionCheckResult(True)

    @classmethod
    def check_permission_grant_authority(
        cls,
        guild: Any,
        actor: Any,
        requested_permissions: Dict[str, Optional[bool]],
    ) -> PermissionCheckResult:
        """Ensure neither actor nor bot can grant permissions they do not themselves possess."""
        valid_flags = set(discord.Permissions.VALID_FLAGS.keys())
        unknown = [k for k in requested_permissions if k not in valid_flags]
        if unknown:
            return PermissionCheckResult(
                False,
                f"Unknown Discord permission name(s): {', '.join(unknown)}.",
            )

        bot_member = getattr(guild, "me", None)
        bot_perms = getattr(bot_member, "guild_permissions", None)
        actor_perms = getattr(actor, "guild_permissions", None)
        actor_is_owner = cls.is_guild_owner(guild, actor)
        actor_is_admin = actor_is_owner or bool(actor_perms and getattr(actor_perms, "administrator", False))
        bot_is_admin = bool(bot_perms and getattr(bot_perms, "administrator", False))

        # Only check permissions being explicitly GRANTED (True)
        to_grant = [perm for perm, val in requested_permissions.items() if val is True]
        if not to_grant:
            return PermissionCheckResult(True)

        if not actor_is_admin:
            actor_missing = [p for p in to_grant if not (actor_perms and getattr(actor_perms, p, False))]
            if actor_missing:
                return PermissionCheckResult(
                    False,
                    f"Privilege escalation blocked: you cannot grant permission(s) you do not hold: {', '.join(actor_missing)}.",
                )

        if not bot_is_admin:
            bot_missing = [p for p in to_grant if not (bot_perms and getattr(bot_perms, p, False))]
            if bot_missing:
                return PermissionCheckResult(
                    False,
                    f"Privilege escalation blocked: bot cannot grant permission(s) it does not hold: {', '.join(bot_missing)}.",
                )

        return PermissionCheckResult(True)
