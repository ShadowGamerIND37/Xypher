# ╔══════════════════════════════════════════════════════════════════╗
# ║   Xypher AI Agent V2 — Live Server Inspection Tools              ║
# ║   © 2026 ShadowGamerIND — MIT License                            ║
# ╚══════════════════════════════════════════════════════════════════╝

from __future__ import annotations

from typing import Any, Dict, List

import discord

from ..context import ServerContextBuilder
from ..models import RiskLevel, StepStatus, ToolContext, ToolDefinition, ToolResult
from ..permissions import PermissionChecker
from ..security import sanitize_untrusted_text
from ..tool_registry import ToolRegistry


def _resolve_channel(guild: Any, channel_id: Any = None, name: str = None) -> Any:
    if channel_id:
        ch = guild.get_channel(int(channel_id))
        if ch:
            return ch
    if name:
        low = name.strip().lower().lstrip("#")
        for ch in guild.channels:
            if ch.name.lower() == low:
                return ch
        for ch in guild.channels:
            if low in ch.name.lower():
                return ch
    return None


def _resolve_role(guild: Any, role_id: Any = None, name: str = None) -> Any:
    if role_id:
        role = guild.get_role(int(role_id))
        if role:
            return role
    if name:
        low = name.strip().lower().lstrip("@")
        for role in guild.roles:
            if role.name.lower() == low:
                return role
        for role in guild.roles:
            if low in role.name.lower():
                return role
    return None


async def get_server_info(ctx: ToolContext, args: Dict[str, Any]) -> ToolResult:
    g = ctx.guild
    info = {
        "id": str(g.id),
        "name": sanitize_untrusted_text(g.name, 100),
        "description": sanitize_untrusted_text(getattr(g, "description", "") or "", 250),
        "owner_id": str(getattr(g, "owner_id", "")),
        "member_count": getattr(g, "member_count", len(getattr(g, "members", []))),
        "category_count": len(getattr(g, "categories", [])),
        "channel_count": len(getattr(g, "channels", [])),
        "role_count": len(getattr(g, "roles", [])),
        "verification_level": str(getattr(g, "verification_level", "unknown")),
        "premium_tier": int(getattr(g, "premium_tier", 0)),
        "afk_timeout": int(getattr(g, "afk_timeout", 0)),
        "features": list(getattr(g, "features", []))[:20],
    }
    return ToolResult(
        tool_name="get_server_info",
        success=True,
        summary=f"Inspected server `{info['name']}` ({info['channel_count']} channels, {info['role_count']} roles).",
        data=info,
        verified=True,
    )


async def list_categories(ctx: ToolContext, args: Dict[str, Any]) -> ToolResult:
    cats = sorted(getattr(ctx.guild, "categories", []), key=lambda c: getattr(c, "position", 0))
    items = [
        {
            "id": str(c.id),
            "name": sanitize_untrusted_text(c.name, 100),
            "position": getattr(c, "position", 0),
            "channel_count": len(getattr(c, "channels", [])),
        }
        for c in cats
    ]
    return ToolResult(
        tool_name="list_categories",
        success=True,
        summary=f"Found {len(items)} category(ies) in server.",
        data={"categories": items},
        verified=True,
    )


async def list_channels(ctx: ToolContext, args: Dict[str, Any]) -> ToolResult:
    filter_type = (args.get("channel_type") or "").strip().lower()
    category_id = args.get("category_id")
    channels = sorted(getattr(ctx.guild, "channels", []), key=lambda c: getattr(c, "position", 0))

    items = []
    for ch in channels:
        ch_type = getattr(getattr(ch, "type", None), "name", str(getattr(ch, "type", ""))).lower()
        if ch_type == "category" and filter_type != "category":
            continue
        if filter_type and filter_type != "all":
            if filter_type == "announcement" and ch_type != "news":
                continue
            elif filter_type != "announcement" and ch_type != filter_type:
                continue
        if category_id and str(getattr(ch, "category_id", "")) != str(category_id):
            continue
        items.append(ServerContextBuilder.serialize_channel(ch))

    return ToolResult(
        tool_name="list_channels",
        success=True,
        summary=f"Found {len(items)} matching channel(s).",
        data={"channels": items[:80], "total": len(items)},
        verified=True,
    )


async def inspect_category(ctx: ToolContext, args: Dict[str, Any]) -> ToolResult:
    cat = _resolve_channel(ctx.guild, args.get("category_id"), args.get("name"))
    if cat is None or getattr(getattr(cat, "type", None), "name", "") != "category" and not isinstance(cat, discord.CategoryChannel):
        return ToolResult(
            tool_name="inspect_category",
            success=False,
            summary="Category not found.",
            error="No matching category found in this server.",
            status=StepStatus.FAILED,
        )
    iso = PermissionChecker.check_resource_belongs_to_guild(ctx.guild, cat, "category")
    if not iso.allowed:
        return ToolResult(tool_name="inspect_category", success=False, summary=iso.reason or "Forbidden", error=iso.reason, status=StepStatus.DENIED)

    children = sorted(getattr(cat, "channels", []), key=lambda c: getattr(c, "position", 0))
    data = {
        "id": str(cat.id),
        "name": sanitize_untrusted_text(cat.name, 100),
        "position": getattr(cat, "position", 0),
        "channels": [ServerContextBuilder.serialize_channel(c) for c in children],
    }
    return ToolResult(
        tool_name="inspect_category",
        success=True,
        summary=f"Category `{data['name']}` (`{cat.id}`) contains {len(children)} channel(s).",
        data=data,
        target_ids=[cat.id],
        verified=True,
        entities_referenced=[{"type": "category", "id": str(cat.id), "name": cat.name, "relation": "inspected"}],
    )


async def list_roles(ctx: ToolContext, args: Dict[str, Any]) -> ToolResult:
    roles = sorted(getattr(ctx.guild, "roles", []), key=lambda r: getattr(r, "position", 0), reverse=True)
    items = [ServerContextBuilder.serialize_role(r) for r in roles]
    return ToolResult(
        tool_name="list_roles",
        success=True,
        summary=f"Found {len(items)} role(s) in server.",
        data={"roles": items[:80], "total": len(items)},
        verified=True,
    )


async def inspect_role(ctx: ToolContext, args: Dict[str, Any]) -> ToolResult:
    role = _resolve_role(ctx.guild, args.get("role_id"), args.get("name"))
    if role is None:
        return ToolResult(
            tool_name="inspect_role",
            success=False,
            summary="Role not found.",
            error="No matching role found in this server.",
            status=StepStatus.FAILED,
        )
    perms_obj = getattr(role, "permissions", None)
    enabled_perms = [perm for perm, val in perms_obj if val] if perms_obj else []
    data = ServerContextBuilder.serialize_role(role)
    data["enabled_permissions"] = enabled_perms
    data["member_count"] = len(getattr(role, "members", []))
    return ToolResult(
        tool_name="inspect_role",
        success=True,
        summary=f"Inspected role `{data['name']}` (`{role.id}`, pos {data['position']}, {len(enabled_perms)} perms).",
        data=data,
        target_ids=[role.id],
        verified=True,
        entities_referenced=[{"type": "role", "id": str(role.id), "name": role.name, "relation": "inspected"}],
    )


async def inspect_channel_permissions(ctx: ToolContext, args: Dict[str, Any]) -> ToolResult:
    ch = _resolve_channel(ctx.guild, args.get("channel_id"), args.get("name"))
    if ch is None:
        return ToolResult(
            tool_name="inspect_channel_permissions",
            success=False,
            summary="Channel or category not found.",
            error="Channel or category not found in this server.",
            status=StepStatus.FAILED,
        )
    iso = PermissionChecker.check_resource_belongs_to_guild(ctx.guild, ch, "channel")
    if not iso.allowed:
        return ToolResult(tool_name="inspect_channel_permissions", success=False, summary=iso.reason or "Forbidden", error=iso.reason, status=StepStatus.DENIED)

    overwrites = []
    for target, overwrite in getattr(ch, "overwrites", {}).items():
        allow, deny = overwrite.pair()
        t_type = "role" if isinstance(target, discord.Role) or hasattr(target, "position") else "member"
        overwrites.append(
            {
                "target_type": t_type,
                "target_id": str(target.id),
                "target_name": sanitize_untrusted_text(getattr(target, "name", str(target)), 80),
                "allow": [p for p, v in allow if v],
                "deny": [p for p, v in deny if v],
            }
        )
    return ToolResult(
        tool_name="inspect_channel_permissions",
        success=True,
        summary=f"Inspected {len(overwrites)} permission overwrite(s) on `{ch.name}` (`{ch.id}`).",
        data={
            "channel_id": str(ch.id),
            "channel_name": sanitize_untrusted_text(ch.name, 100),
            "permissions_synced": getattr(ch, "permissions_synced", None),
            "overwrites": overwrites,
        },
        target_ids=[ch.id],
        verified=True,
    )


async def find_resource(ctx: ToolContext, args: Dict[str, Any]) -> ToolResult:
    query = (args.get("query") or "").strip().lower()
    rtype = (args.get("resource_type") or "all").strip().lower()
    matches: Dict[str, List[Dict[str, Any]]] = {"categories": [], "channels": [], "roles": [], "members": []}

    if rtype in ("all", "category", "categories"):
        for cat in getattr(ctx.guild, "categories", []):
            if query in cat.name.lower() or query == str(cat.id):
                matches["categories"].append({"id": str(cat.id), "name": sanitize_untrusted_text(cat.name, 80)})

    if rtype in ("all", "channel", "channels"):
        for ch in getattr(ctx.guild, "channels", []):
            if getattr(getattr(ch, "type", None), "name", "") == "category":
                continue
            if query in ch.name.lower() or query == str(ch.id):
                matches["channels"].append(ServerContextBuilder.serialize_channel(ch))

    if rtype in ("all", "role", "roles"):
        for role in getattr(ctx.guild, "roles", []):
            if query in role.name.lower() or query == str(role.id):
                matches["roles"].append(ServerContextBuilder.serialize_role(role))

    if rtype in ("all", "member", "members"):
        for member in getattr(ctx.guild, "members", []):
            disp = getattr(member, "display_name", "").lower()
            name = getattr(member, "name", "").lower()
            if query in name or query in disp or query == str(member.id):
                matches["members"].append(
                    {
                        "id": str(member.id),
                        "name": sanitize_untrusted_text(member.name, 80),
                        "display_name": sanitize_untrusted_text(getattr(member, "display_name", member.name), 80),
                        "top_role": sanitize_untrusted_text(getattr(getattr(member, "top_role", None), "name", ""), 60),
                    }
                )
            if len(matches["members"]) >= 15:
                break

    total = sum(len(v) for v in matches.values())
    return ToolResult(
        tool_name="find_resource",
        success=True,
        summary=f"Found {total} match(es) for `{query}`.",
        data=matches,
        verified=True,
    )


async def list_recent_operations(ctx: ToolContext, args: Dict[str, Any]) -> ToolResult:
    limit = int(args.get("limit") or 10)
    if ctx.history_manager is None:
        return ToolResult(tool_name="list_recent_operations", success=False, summary="History manager unavailable.", error="Unavailable", status=StepStatus.FAILED)
    ops = await ctx.history_manager.list_operations(ctx.guild.id, limit=min(limit, 25))
    items = [
        {
            "operation_id": op.operation_id,
            "tool_name": op.tool_name,
            "status": op.status,
            "reversible": op.reversible,
            "rolled_back": op.rolled_back,
            "summary": op.result_summary,
            "target_ids": [str(i) for i in op.target_ids],
            "created_at": op.created_at,
        }
        for op in ops
    ]
    return ToolResult(
        tool_name="list_recent_operations",
        success=True,
        summary=f"Retrieved {len(items)} recent operation(s).",
        data={"operations": items},
        verified=True,
    )


async def web_search_tool(ctx: ToolContext, args: Dict[str, Any]) -> ToolResult:
    from .research import WebResearchEngine

    allow = ctx.guild_config.internet_access if ctx.guild_config is not None else True
    if allow is False:
        msg = "Internet access is disabled by configuration for this server."
        return ToolResult(
            tool_name="web_search",
            success=False,
            summary=msg,
            error=msg,
            status=StepStatus.DENIED,
        )

    query = str(args.get("query", "")).strip()
    max_results = max(1, min(int(args.get("max_results") or 5), 10))
    engine = WebResearchEngine()
    hits, err = await engine.search_web(query, max_results=max_results)
    if not hits:
        return ToolResult(
            tool_name="web_search",
            success=False,
            summary=err or "No search results found.",
            error=err or "No search results found.",
            status=StepStatus.FAILED,
        )

    formatted = "\n".join(
        f"[{i}] {h.title}\nURL: {h.url}\n{h.snippet}"
        for i, h in enumerate(hits, start=1)
    )
    return ToolResult(
        tool_name="web_search",
        success=True,
        summary=f"Found {len(hits)} live result(s) for `{query[:60]}`.",
        data={
            "results": formatted,
            "sources": [{"title": h.title, "url": h.url, "snippet": h.snippet, "source": h.source} for h in hits],
        },
        verified=True,
    )


async def check_my_permissions(ctx: ToolContext, args: Dict[str, Any]) -> ToolResult:
    """Audit the requesting member's (or specified member's) AND bot's Discord permissions cleanly."""
    from ..permissions import format_permission_name

    target_id = args.get("user_id")
    member = ctx.author
    if target_id:
        found = ctx.guild.get_member(int(target_id))
        if found is None:
            return ToolResult(
                tool_name="check_my_permissions",
                success=False,
                summary=f"Member `{target_id}` not found in this server.",
                error="member not found",
                status=StepStatus.FAILED,
            )
        member = found

    user_summary = PermissionChecker.summarize_member_permissions(ctx.guild, member)
    bot_member = getattr(ctx.guild, "me", None)
    bot_summary = PermissionChecker.summarize_member_permissions(ctx.guild, bot_member) if bot_member else None

    granted_labels = [format_permission_name(p) for p in user_summary["granted"]]
    missing_labels = [format_permission_name(p) for p in user_summary["missing"]]
    role_tag = "Server Owner" if user_summary["is_owner"] else ("Administrator" if user_summary["is_admin"] else user_summary["top_role"])
    summary = (
        f"Permissions for **{getattr(member, 'display_name', getattr(member, 'name', 'User'))}** (`{role_tag}`): "
        f"{len(granted_labels)} granted, {len(missing_labels)} missing."
    )
    return ToolResult(
        tool_name="check_my_permissions",
        success=True,
        summary=summary,
        data={
            "member": getattr(member, "display_name", getattr(member, "name", "User")),
            "user_permissions": {
                **user_summary,
                "granted_labels": granted_labels,
                "missing_labels": missing_labels,
            },
            "bot_permissions": bot_summary,
        },
        verified=True,
    )


def register_inspection_tools(registry: ToolRegistry) -> None:
    registry.register(
        ToolDefinition(
            name="get_server_info",
            description="Inspect live guild settings, member/channel/role counts, boost level, and verification level.",
            category="inspection",
            parameters={"type": "object", "properties": {}},
            handler=get_server_info,
            risk=RiskLevel.READ,
            mutating=False,
        )
    )
    registry.register(
        ToolDefinition(
            name="list_categories",
            description="List all categories in the server with their exact IDs, names, positions, and child counts.",
            category="inspection",
            parameters={"type": "object", "properties": {}},
            handler=list_categories,
            risk=RiskLevel.READ,
            mutating=False,
        )
    )
    registry.register(
        ToolDefinition(
            name="list_channels",
            description="List channels in the server, optionally filtered by channel_type or category_id.",
            category="inspection",
            parameters={
                "type": "object",
                "properties": {
                    "channel_type": {
                        "type": "string",
                        "enum": ["all", "text", "voice", "announcement", "forum", "stage_voice", "category"],
                    },
                    "category_id": {"type": "string", "x-snowflake": True},
                },
            },
            handler=list_channels,
            risk=RiskLevel.READ,
            mutating=False,
        )
    )
    registry.register(
        ToolDefinition(
            name="inspect_category",
            description="Inspect a specific category by category_id or name, returning all channels inside it.",
            category="inspection",
            parameters={
                "type": "object",
                "properties": {
                    "category_id": {"type": "string", "x-snowflake": True},
                    "name": {"type": "string", "maxLength": 100},
                },
            },
            handler=inspect_category,
            risk=RiskLevel.READ,
            mutating=False,
        )
    )
    registry.register(
        ToolDefinition(
            name="list_roles",
            description="List all roles in the server sorted by hierarchy position with IDs, colors, and permissions.",
            category="inspection",
            parameters={"type": "object", "properties": {}},
            handler=list_roles,
            risk=RiskLevel.READ,
            mutating=False,
        )
    )
    registry.register(
        ToolDefinition(
            name="inspect_role",
            description="Inspect a role by role_id or name to view its permissions, position, color, and member count.",
            category="inspection",
            parameters={
                "type": "object",
                "properties": {
                    "role_id": {"type": "string", "x-snowflake": True},
                    "name": {"type": "string", "maxLength": 100},
                },
            },
            handler=inspect_role,
            risk=RiskLevel.READ,
            mutating=False,
        )
    )
    registry.register(
        ToolDefinition(
            name="inspect_channel_permissions",
            description="Inspect all role and member permission overwrites on a channel or category.",
            category="inspection",
            parameters={
                "type": "object",
                "properties": {
                    "channel_id": {"type": "string", "x-snowflake": True},
                    "name": {"type": "string", "maxLength": 100},
                },
            },
            handler=inspect_channel_permissions,
            risk=RiskLevel.READ,
            mutating=False,
        )
    )
    registry.register(
        ToolDefinition(
            name="find_resource",
            description="Search for categories, channels, roles, or members in this server by partial name or ID.",
            category="inspection",
            parameters={
                "type": "object",
                "properties": {
                    "query": {"type": "string", "minLength": 1, "maxLength": 100},
                    "resource_type": {
                        "type": "string",
                        "enum": ["all", "category", "channel", "role", "member"],
                    },
                },
                "required": ["query"],
            },
            handler=find_resource,
            risk=RiskLevel.READ,
            mutating=False,
        )
    )
    registry.register(
        ToolDefinition(
            name="list_recent_operations",
            description="List recent AI agent operations performed in this server (including operation IDs for undo/rollback).",
            category="inspection",
            parameters={
                "type": "object",
                "properties": {
                    "limit": {"type": "integer", "minimum": 1, "maximum": 25},
                },
            },
            handler=list_recent_operations,
            risk=RiskLevel.READ,
            mutating=False,
        )
    )
    registry.register(
        ToolDefinition(
            name="check_my_permissions",
            description="Inspect and clearly list a user's (and Xypher bot's) Discord permissions and highest role in this server.",
            category="inspection",
            parameters={
                "type": "object",
                "properties": {
                    "user_id": {"type": "string", "x-snowflake": True, "description": "Optional member ID (defaults to requesting user)."},
                },
            },
            handler=check_my_permissions,
            risk=RiskLevel.READ,
            mutating=False,
        )
    )
    registry.register(
        ToolDefinition(
            name="web_search",
            description="Search the public internet for current information when internet access is enabled.",
            category="utility",
            parameters={
                "type": "object",
                "properties": {
                    "query": {"type": "string", "minLength": 1, "maxLength": 300},
                    "max_results": {"type": "integer", "minimum": 1, "maximum": 6},
                },
                "required": ["query"],
            },
            handler=web_search_tool,
            risk=RiskLevel.READ,
            mutating=False,
        )
    )
