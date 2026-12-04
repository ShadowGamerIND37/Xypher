# ╔══════════════════════════════════════════════════════════════════╗
# ║   Xypher AI Agent V2 — Live Server Context Builder               ║
# ║   © 2026 ShadowGamerIND — MIT License                            ║
# ╚══════════════════════════════════════════════════════════════════╝

from __future__ import annotations

from typing import Any, Dict, List

from .permissions import PermissionChecker
from .security import sanitize_untrusted_text


class ServerContextBuilder:
    """Builds a fresh, sanitized snapshot of the live Discord guild state for LLM reasoning."""

    MAX_CATEGORIES_INLINE = 20
    MAX_CHANNELS_PER_CATEGORY_INLINE = 15
    MAX_ROLES_INLINE = 35

    @classmethod
    def build_guild_snapshot(cls, guild: Any, channel: Any, actor: Any) -> str:
        """Return a structured, prompt-injection-safe live summary of the Discord server."""
        if guild is None:
            return "Direct Message context (no Discord server)."

        guild_name = sanitize_untrusted_text(getattr(guild, "name", "Unknown Server"), 100)
        guild_id = getattr(guild, "id", 0)
        member_count = getattr(guild, "member_count", None) or len(getattr(guild, "members", []))

        categories = sorted(getattr(guild, "categories", []), key=lambda c: getattr(c, "position", 0))
        all_channels = list(getattr(guild, "channels", []))
        roles = sorted(getattr(guild, "roles", []), key=lambda r: getattr(r, "position", 0), reverse=True)

        lines: List[str] = [
            f"LIVE SERVER SNAPSHOT (guild_id={guild_id}, members={member_count})",
            f'<untrusted_data source="guild_name">{guild_name}</untrusted_data>',
            f"Current channel: #{sanitize_untrusted_text(getattr(channel, 'name', 'unknown'), 80)} (id={getattr(channel, 'id', 0)})",
        ]

        # Actor & Bot authority summary
        actor_is_owner = PermissionChecker.is_guild_owner(guild, actor)
        actor_top = getattr(getattr(actor, "top_role", None), "name", "none")
        actor_top_pos = getattr(getattr(actor, "top_role", None), "position", 0)
        actor_perms = getattr(actor, "guild_permissions", None)
        actor_admin = actor_is_owner or bool(actor_perms and getattr(actor_perms, "administrator", False))

        bot_member = getattr(guild, "me", None)
        bot_top = getattr(getattr(bot_member, "top_role", None), "name", "none")
        bot_top_pos = getattr(getattr(bot_member, "top_role", None), "position", 0)
        bot_perms = getattr(bot_member, "guild_permissions", None)
        bot_admin = bool(bot_perms and getattr(bot_perms, "administrator", False))

        lines.append(
            f"Requesting user: id={getattr(actor, 'id', 0)}, owner={actor_is_owner}, admin={actor_admin}, "
            f"top_role_pos={actor_top_pos} ({sanitize_untrusted_text(actor_top, 50)})"
        )
        lines.append(
            f"Bot authority: admin={bot_admin}, top_role_pos={bot_top_pos} ({sanitize_untrusted_text(bot_top, 50)})"
        )

        # Categories & Channels tree
        lines.append(f"\nCategories ({len(categories)} total) and Channels ({len(all_channels)} total):")
        uncategorized = [
            c for c in all_channels
            if getattr(c, "category_id", None) is None and getattr(c, "type", None) != getattr(__import__("discord").ChannelType, "category", None)
            and not hasattr(c, "channels")
        ]
        if uncategorized:
            ch_list = ", ".join(
                f"{sanitize_untrusted_text(c.name, 40)}[{cls._short_type(c)}:{c.id}]"
                for c in uncategorized[:15]
            )
            lines.append(f"  [No Category]: {ch_list}")

        for cat in categories[: cls.MAX_CATEGORIES_INLINE]:
            cat_name = sanitize_untrusted_text(cat.name, 50)
            cat_channels = sorted(getattr(cat, "channels", []), key=lambda c: getattr(c, "position", 0))
            ch_entries = [
                f"{sanitize_untrusted_text(c.name, 40)}[{cls._short_type(c)}:{c.id}]"
                for c in cat_channels[: cls.MAX_CHANNELS_PER_CATEGORY_INLINE]
            ]
            overflow = f" (+{len(cat_channels) - cls.MAX_CHANNELS_PER_CATEGORY_INLINE} more)" if len(cat_channels) > cls.MAX_CHANNELS_PER_CATEGORY_INLINE else ""
            lines.append(f"  Category '{cat_name}' (id={cat.id}, pos={getattr(cat, 'position', 0)}): {', '.join(ch_entries) or '(empty)'}{overflow}")

        if len(categories) > cls.MAX_CATEGORIES_INLINE:
            lines.append(f"  ... (+{len(categories) - cls.MAX_CATEGORIES_INLINE} more categories; use list_categories/find_resource tools)")

        # Roles summary
        role_entries = [
            f"{sanitize_untrusted_text(r.name, 40)}(id={r.id},pos={r.position})"
            for r in roles[: cls.MAX_ROLES_INLINE]
        ]
        role_overflow = f" (+{len(roles) - cls.MAX_ROLES_INLINE} more)" if len(roles) > cls.MAX_ROLES_INLINE else ""
        lines.append(f"\nRoles ({len(roles)} total): {', '.join(role_entries)}{role_overflow}")

        return "\n".join(lines)

    @staticmethod
    def _short_type(channel: Any) -> str:
        ch_type = getattr(channel, "type", None)
        name = getattr(ch_type, "name", str(ch_type)).lower()
        mapping = {
            "text": "txt",
            "voice": "vc",
            "news": "ann",
            "announcement": "ann",
            "forum": "forum",
            "stage_voice": "stage",
            "category": "cat",
        }
        return mapping.get(name, name[:5])

    @staticmethod
    def serialize_channel(channel: Any) -> Dict[str, Any]:
        return {
            "id": str(getattr(channel, "id", "")),
            "name": sanitize_untrusted_text(getattr(channel, "name", ""), 100),
            "type": getattr(getattr(channel, "type", None), "name", str(getattr(channel, "type", "unknown"))),
            "category_id": str(channel.category_id) if getattr(channel, "category_id", None) else None,
            "category_name": sanitize_untrusted_text(getattr(getattr(channel, "category", None), "name", ""), 80) if getattr(channel, "category", None) else None,
            "position": getattr(channel, "position", 0),
            "topic": sanitize_untrusted_text(getattr(channel, "topic", None) or "", 200) if hasattr(channel, "topic") else None,
            "slowmode_delay": getattr(channel, "slowmode_delay", None) if hasattr(channel, "slowmode_delay") else None,
            "nsfw": getattr(channel, "nsfw", None) if hasattr(channel, "nsfw") else None,
        }

    @staticmethod
    def serialize_role(role: Any) -> Dict[str, Any]:
        color_obj = getattr(role, "color", None)
        color_hex = f"#{color_obj.value:06x}" if color_obj is not None and hasattr(color_obj, "value") else "#000000"
        return {
            "id": str(getattr(role, "id", "")),
            "name": sanitize_untrusted_text(getattr(role, "name", ""), 100),
            "color": color_hex,
            "position": getattr(role, "position", 0),
            "hoist": bool(getattr(role, "hoist", False)),
            "mentionable": bool(getattr(role, "mentionable", False)),
            "managed": bool(getattr(role, "managed", False)),
            "permissions_value": int(getattr(getattr(role, "permissions", None), "value", 0)),
        }
