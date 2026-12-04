# ╔══════════════════════════════════════════════════════════════════╗
# ║   Xypher AI Agent V2 — Role Management Tools                     ║
# ║   © 2026 ShadowGamerIND — MIT License                            ║
# ╚══════════════════════════════════════════════════════════════════╝

from __future__ import annotations

from typing import Any, Dict, Optional

import discord

from ..context import ServerContextBuilder
from ..models import RiskLevel, StepStatus, ToolContext, ToolDefinition, ToolResult
from ..permissions import SENSITIVE_PERMISSION_FLAGS, PermissionChecker
from ..tool_registry import ToolRegistry


def _parse_color(hex_str: Optional[str]) -> Optional[discord.Colour]:
    if not hex_str:
        return None
    cleaned = str(hex_str).strip().lstrip("#")
    if len(cleaned) != 6:
        raise ValueError(f"Invalid hex color: {hex_str!r}. Expected format like #5865F2.")
    return discord.Colour(int(cleaned, 16))


def _has_sensitive_perms(perms_dict: Optional[Dict[str, Any]]) -> bool:
    if not isinstance(perms_dict, dict):
        return False
    return any(bool(v) and k in SENSITIVE_PERMISSION_FLAGS for k, v in perms_dict.items())


def _create_role_risk(args: Dict[str, Any]) -> RiskLevel:
    return RiskLevel.HIGH if _has_sensitive_perms(args.get("permissions")) else RiskLevel.LOW


def _edit_role_risk(args: Dict[str, Any]) -> RiskLevel:
    if args.get("permissions"):
        return RiskLevel.HIGH
    return RiskLevel.LOW


async def create_role(ctx: ToolContext, args: Dict[str, Any]) -> ToolResult:
    name = str(args["name"]).strip()[:100]
    perms_dict = args.get("permissions") or {}

    if perms_dict:
        auth = PermissionChecker.check_permission_grant_authority(ctx.guild, ctx.author, perms_dict)
        if not auth.allowed:
            return ToolResult(tool_name="create_role", success=False, summary=auth.reason or "Denied", error=auth.reason, status=StepStatus.DENIED)

    try:
        colour = _parse_color(args.get("color")) or discord.Colour.default()
    except ValueError as exc:
        return ToolResult(tool_name="create_role", success=False, summary=str(exc), error=str(exc), status=StepStatus.FAILED)

    permissions = discord.Permissions(**{k: bool(v) for k, v in perms_dict.items()}) if perms_dict else discord.Permissions.none()
    role = await ctx.guild.create_role(
        name=name,
        colour=colour,
        hoist=bool(args.get("hoist", False)),
        mentionable=bool(args.get("mentionable", False)),
        permissions=permissions,
        reason=f"Xypher AI Agent create role by {ctx.author}",
    )

    serialized = ServerContextBuilder.serialize_role(role)
    return ToolResult(
        tool_name="create_role",
        success=True,
        summary=f"Created role `{role.name}` (`{role.id}`).",
        data=serialized,
        target_ids=[role.id],
        new_state=serialized,
        reversible=True,
        verified=True,
        entities_referenced=[{"type": "role", "id": str(role.id), "name": role.name, "relation": "created"}],
    )


async def delete_role(ctx: ToolContext, args: Dict[str, Any]) -> ToolResult:
    role = ctx.guild.get_role(int(args["role_id"]))
    hier = PermissionChecker.check_role_hierarchy(ctx.guild, ctx.author, role, "delete role")
    if not hier.allowed:
        return ToolResult(tool_name="delete_role", success=False, summary=hier.reason or "Denied", error=hier.reason, status=StepStatus.DENIED)

    snap = ServerContextBuilder.serialize_role(role)
    rid, rname = role.id, role.name
    await role.delete(reason=f"Xypher AI Agent delete role by {ctx.author}")

    return ToolResult(
        tool_name="delete_role",
        success=True,
        summary=f"Deleted role `{rname}` (`{rid}`).",
        data={"deleted_role": snap},
        target_ids=[rid],
        previous_state=snap,
        new_state={"deleted": True},
        reversible=False,
        verified=ctx.guild.get_role(rid) is None,
    )


async def edit_role(ctx: ToolContext, args: Dict[str, Any]) -> ToolResult:
    role = ctx.guild.get_role(int(args["role_id"]))
    hier = PermissionChecker.check_role_hierarchy(ctx.guild, ctx.author, role, "edit role")
    if not hier.allowed:
        return ToolResult(tool_name="edit_role", success=False, summary=hier.reason or "Denied", error=hier.reason, status=StepStatus.DENIED)

    perms_dict = args.get("permissions")
    if perms_dict:
        auth = PermissionChecker.check_permission_grant_authority(ctx.guild, ctx.author, perms_dict)
        if not auth.allowed:
            return ToolResult(tool_name="edit_role", success=False, summary=auth.reason or "Denied", error=auth.reason, status=StepStatus.DENIED)

    prev: Dict[str, Any] = {
        "name": role.name,
        "color": role.color.value if hasattr(role.color, "value") else 0,
        "hoist": role.hoist,
        "mentionable": role.mentionable,
        "permissions_value": role.permissions.value,
    }
    kwargs: Dict[str, Any] = {"reason": f"Xypher AI Agent edit role by {ctx.author}"}
    if args.get("name") is not None:
        kwargs["name"] = str(args["name"]).strip()[:100]
    if args.get("color") is not None:
        try:
            kwargs["colour"] = _parse_color(args["color"])
        except ValueError as exc:
            return ToolResult(tool_name="edit_role", success=False, summary=str(exc), error=str(exc), status=StepStatus.FAILED)
    if args.get("hoist") is not None:
        kwargs["hoist"] = bool(args["hoist"])
    if args.get("mentionable") is not None:
        kwargs["mentionable"] = bool(args["mentionable"])
    if perms_dict:
        updated_perms = discord.Permissions(role.permissions.value)
        updated_perms.update(**{k: bool(v) for k, v in perms_dict.items()})
        kwargs["permissions"] = updated_perms

    await role.edit(**kwargs)
    serialized = ServerContextBuilder.serialize_role(role)
    return ToolResult(
        tool_name="edit_role",
        success=True,
        summary=f"Updated role `{role.name}` (`{role.id}`).",
        data=serialized,
        target_ids=[role.id],
        previous_state=prev,
        new_state=serialized,
        reversible=True,
        verified=True,
        entities_referenced=[{"type": "role", "id": str(role.id), "name": role.name, "relation": "edited"}],
    )


async def move_role_position(ctx: ToolContext, args: Dict[str, Any]) -> ToolResult:
    role = ctx.guild.get_role(int(args["role_id"]))
    hier = PermissionChecker.check_role_hierarchy(ctx.guild, ctx.author, role, "reposition role")
    if not hier.allowed:
        return ToolResult(tool_name="move_role_position", success=False, summary=hier.reason or "Denied", error=hier.reason, status=StepStatus.DENIED)

    target_pos = int(args["position"])
    bot_top = getattr(getattr(ctx.guild.me, "top_role", None), "position", 1)
    actor_top = getattr(getattr(ctx.author, "top_role", None), "position", 1)

    if target_pos >= bot_top:
        err = f"Cannot move role to position {target_pos}; bot's highest role is at position {bot_top}."
        return ToolResult(tool_name="move_role_position", success=False, summary=err, error=err, status=StepStatus.DENIED)
    if not PermissionChecker.is_guild_owner(ctx.guild, ctx.author) and target_pos >= actor_top:
        err = f"Cannot move role to position {target_pos}; your highest role is at position {actor_top}."
        return ToolResult(tool_name="move_role_position", success=False, summary=err, error=err, status=StepStatus.DENIED)

    prev = {"position": role.position}
    await role.edit(position=target_pos, reason=f"Xypher AI Agent move role position by {ctx.author}")
    return ToolResult(
        tool_name="move_role_position",
        success=True,
        summary=f"Moved role `{role.name}` (`{role.id}`) to position {target_pos}.",
        data={"role_id": str(role.id), "position": role.position},
        target_ids=[role.id],
        previous_state=prev,
        new_state={"position": role.position},
        reversible=True,
        verified=True,
    )


async def assign_role(ctx: ToolContext, args: Dict[str, Any]) -> ToolResult:
    member = ctx.guild.get_member(int(args["member_id"]))
    role = ctx.guild.get_role(int(args["role_id"]))

    m_iso = PermissionChecker.check_resource_belongs_to_guild(ctx.guild, member, "member")
    if not m_iso.allowed:
        return ToolResult(tool_name="assign_role", success=False, summary=m_iso.reason or "Member not found", error=m_iso.reason, status=StepStatus.FAILED)

    hier = PermissionChecker.check_role_hierarchy(ctx.guild, ctx.author, role, "assign role")
    if not hier.allowed:
        return ToolResult(tool_name="assign_role", success=False, summary=hier.reason or "Denied", error=hier.reason, status=StepStatus.DENIED)

    await member.add_roles(role, reason=f"Xypher AI Agent assign role by {ctx.author}")
    return ToolResult(
        tool_name="assign_role",
        success=True,
        summary=f"Assigned role `{role.name}` (`{role.id}`) to `{member}` (`{member.id}`).",
        data={"member_id": str(member.id), "role_id": str(role.id), "role_name": role.name},
        target_ids=[member.id, role.id],
        previous_state={"member_id": str(member.id), "role_id": str(role.id)},
        new_state={"assigned": True},
        reversible=True,
        verified=True,
    )


async def remove_role(ctx: ToolContext, args: Dict[str, Any]) -> ToolResult:
    member = ctx.guild.get_member(int(args["member_id"]))
    role = ctx.guild.get_role(int(args["role_id"]))

    m_iso = PermissionChecker.check_resource_belongs_to_guild(ctx.guild, member, "member")
    if not m_iso.allowed:
        return ToolResult(tool_name="remove_role", success=False, summary=m_iso.reason or "Member not found", error=m_iso.reason, status=StepStatus.FAILED)

    hier = PermissionChecker.check_role_hierarchy(ctx.guild, ctx.author, role, "remove role")
    if not hier.allowed:
        return ToolResult(tool_name="remove_role", success=False, summary=hier.reason or "Denied", error=hier.reason, status=StepStatus.DENIED)

    await member.remove_roles(role, reason=f"Xypher AI Agent remove role by {ctx.author}")
    return ToolResult(
        tool_name="remove_role",
        success=True,
        summary=f"Removed role `{role.name}` (`{role.id}`) from `{member}` (`{member.id}`).",
        data={"member_id": str(member.id), "role_id": str(role.id), "role_name": role.name},
        target_ids=[member.id, role.id],
        previous_state={"member_id": str(member.id), "role_id": str(role.id)},
        new_state={"assigned": False},
        reversible=True,
        verified=True,
    )


def register_role_tools(registry: ToolRegistry) -> None:
    registry.register(
        ToolDefinition(
            name="create_role",
            description="Create a new role with optional hex color, hoist, mentionable, and permissions map.",
            category="roles",
            parameters={
                "type": "object",
                "properties": {
                    "name": {"type": "string", "minLength": 1, "maxLength": 100},
                    "color": {"type": "string", "maxLength": 7},
                    "hoist": {"type": "boolean"},
                    "mentionable": {"type": "boolean"},
                    "permissions": {"type": "object"},
                },
                "required": ["name"],
            },
            handler=create_role,
            risk=_create_role_risk,
            user_permissions=["manage_roles"],
            bot_permissions=["manage_roles"],
            reversible=True,
            mutating=True,
        )
    )
    registry.register(
        ToolDefinition(
            name="delete_role",
            description="Delete an existing role by ID (destructive — requires confirmation).",
            category="roles",
            parameters={
                "type": "object",
                "properties": {"role_id": {"type": "string", "x-snowflake": True}},
                "required": ["role_id"],
            },
            handler=delete_role,
            risk=RiskLevel.HIGH,
            user_permissions=["manage_roles"],
            bot_permissions=["manage_roles"],
            reversible=False,
            mutating=True,
        )
    )
    registry.register(
        ToolDefinition(
            name="edit_role",
            description="Edit a role's name, hex color, hoist, mentionable, or permissions (permission edits require confirmation).",
            category="roles",
            parameters={
                "type": "object",
                "properties": {
                    "role_id": {"type": "string", "x-snowflake": True},
                    "name": {"type": "string", "minLength": 1, "maxLength": 100},
                    "color": {"type": "string", "maxLength": 7},
                    "hoist": {"type": "boolean"},
                    "mentionable": {"type": "boolean"},
                    "permissions": {"type": "object"},
                },
                "required": ["role_id"],
            },
            handler=edit_role,
            risk=_edit_role_risk,
            user_permissions=["manage_roles"],
            bot_permissions=["manage_roles"],
            reversible=True,
            mutating=True,
        )
    )
    registry.register(
        ToolDefinition(
            name="move_role_position",
            description="Change a role's hierarchy position where permitted by Discord hierarchy.",
            category="roles",
            parameters={
                "type": "object",
                "properties": {
                    "role_id": {"type": "string", "x-snowflake": True},
                    "position": {"type": "integer", "minimum": 1, "maximum": 250},
                },
                "required": ["role_id", "position"],
            },
            handler=move_role_position,
            risk=RiskLevel.MEDIUM,
            user_permissions=["manage_roles"],
            bot_permissions=["manage_roles"],
            reversible=True,
            mutating=True,
        )
    )
    registry.register(
        ToolDefinition(
            name="assign_role",
            description="Assign a role to a server member.",
            category="roles",
            parameters={
                "type": "object",
                "properties": {
                    "member_id": {"type": "string", "x-snowflake": True},
                    "role_id": {"type": "string", "x-snowflake": True},
                },
                "required": ["member_id", "role_id"],
            },
            handler=assign_role,
            risk=RiskLevel.LOW,
            user_permissions=["manage_roles"],
            bot_permissions=["manage_roles"],
            reversible=True,
            mutating=True,
        )
    )
    registry.register(
        ToolDefinition(
            name="remove_role",
            description="Remove a role from a server member.",
            category="roles",
            parameters={
                "type": "object",
                "properties": {
                    "member_id": {"type": "string", "x-snowflake": True},
                    "role_id": {"type": "string", "x-snowflake": True},
                },
                "required": ["member_id", "role_id"],
            },
            handler=remove_role,
            risk=RiskLevel.LOW,
            user_permissions=["manage_roles"],
            bot_permissions=["manage_roles"],
            reversible=True,
            mutating=True,
        )
    )
