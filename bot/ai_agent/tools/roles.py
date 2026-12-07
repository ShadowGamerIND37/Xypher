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
    try:
        role_id = int(args.get("role_id"))
    except (TypeError, ValueError):
        err = "A valid role_id is required to reposition a role."
        return ToolResult(tool_name="move_role_position", success=False, summary=err, error=err, status=StepStatus.FAILED)

    role = ctx.guild.get_role(role_id)
    if role is None:
        err = f"Role `{role_id}` was not found in this server."
        return ToolResult(tool_name="move_role_position", success=False, summary=err, error=err, status=StepStatus.FAILED)

    is_default = bool(
        getattr(role, "position", None) == 0
        or getattr(role, "name", None) == "@everyone"
        or (callable(getattr(role, "is_default", None)) and role.is_default())
    )
    if is_default:
        err = "The @everyone role is fixed at the bottom of the hierarchy and cannot be moved."
        return ToolResult(tool_name="move_role_position", success=False, summary=err, error=err, status=StepStatus.DENIED)

    hier = PermissionChecker.check_role_hierarchy(ctx.guild, ctx.author, role, "reposition role")
    if not hier.allowed:
        return ToolResult(tool_name="move_role_position", success=False, summary=hier.reason or "Denied", error=hier.reason, status=StepStatus.DENIED)

    position_arg = args.get("position")
    relative_role_id = args.get("relative_to_role_id")
    placement = str(args.get("placement") or "").strip().lower()
    target_role = None

    if relative_role_id is not None:
        if position_arg is not None:
            err = "Provide either an absolute `position` or a relative role placement, not both."
            return ToolResult(tool_name="move_role_position", success=False, summary=err, error=err, status=StepStatus.FAILED)
        if placement not in {"above", "below"}:
            err = "Relative role placement requires `placement` to be `above` or `below`."
            return ToolResult(tool_name="move_role_position", success=False, summary=err, error=err, status=StepStatus.FAILED)
        try:
            target_id = int(relative_role_id)
        except (TypeError, ValueError):
            err = "A valid `relative_to_role_id` is required for relative placement."
            return ToolResult(tool_name="move_role_position", success=False, summary=err, error=err, status=StepStatus.FAILED)
        target_role = ctx.guild.get_role(target_id)
        if target_role is None:
            err = f"Reference role `{target_id}` was not found in this server."
            return ToolResult(tool_name="move_role_position", success=False, summary=err, error=err, status=StepStatus.FAILED)
        if target_role.id == role.id:
            err = "A role cannot be positioned above or below itself."
            return ToolResult(tool_name="move_role_position", success=False, summary=err, error=err, status=StepStatus.FAILED)

        ordered_roles = sorted(getattr(ctx.guild, "roles", []), key=lambda item: getattr(item, "position", 0))
        if not any(item.id == role.id for item in ordered_roles) or not any(item.id == target_role.id for item in ordered_roles):
            err = "The moved role or reference role is missing from the current server role list."
            return ToolResult(tool_name="move_role_position", success=False, summary=err, error=err, status=StepStatus.FAILED)

        current_role_index = next(index for index, item in enumerate(ordered_roles) if item.id == role.id)
        current_target_index = next(index for index, item in enumerate(ordered_roles) if item.id == target_role.id)
        already_adjacent = (
            current_role_index + 1 == current_target_index
            if placement == "below"
            else current_target_index + 1 == current_role_index
        )
        if already_adjacent:
            current_position = int(role.position)
            return ToolResult(
                tool_name="move_role_position",
                success=True,
                summary=f"Role `{role.name}` is already immediately {placement} `{target_role.name}`; no change was needed.",
                data={
                    "role_id": str(role.id),
                    "position": current_position,
                    "relative_to_role_id": str(target_role.id),
                    "placement": placement,
                    "changed": False,
                },
                target_ids=[role.id, target_role.id],
                previous_state={"position": current_position},
                new_state={"position": current_position},
                reversible=False,
                verified=True,
                entities_referenced=[
                    {"type": "role", "id": str(role.id), "name": role.name, "relation": "already positioned"},
                    {"type": "role", "id": str(target_role.id), "name": target_role.name, "relation": "position reference"},
                ],
            )

        ordered_without_role = [item for item in ordered_roles if item.id != role.id]
        target_index = next(index for index, item in enumerate(ordered_without_role) if item.id == target_role.id)
        target_pos = target_index if placement == "below" else target_index + 1
        if placement == "below" and target_pos < 1:
            err = "A role cannot be placed below @everyone; that role is fixed at position 0."
            return ToolResult(tool_name="move_role_position", success=False, summary=err, error=err, status=StepStatus.DENIED)
    else:
        if placement:
            err = "`placement` requires a `relative_to_role_id`; otherwise provide an absolute `position`."
            return ToolResult(tool_name="move_role_position", success=False, summary=err, error=err, status=StepStatus.FAILED)
        if position_arg is None:
            err = "Provide either an absolute `position` or both `relative_to_role_id` and `placement`."
            return ToolResult(tool_name="move_role_position", success=False, summary=err, error=err, status=StepStatus.FAILED)
        try:
            target_pos = int(position_arg)
        except (TypeError, ValueError):
            err = "`position` must be an integer."
            return ToolResult(tool_name="move_role_position", success=False, summary=err, error=err, status=StepStatus.FAILED)
        max_position = max(0, len(getattr(ctx.guild, "roles", [])) - 1)
        if target_pos < 1 or target_pos > max_position:
            err = f"Position {target_pos} is outside the valid role range 1–{max_position}."
            return ToolResult(tool_name="move_role_position", success=False, summary=err, error=err, status=StepStatus.FAILED)

    bot_top = getattr(getattr(ctx.guild.me, "top_role", None), "position", 1)
    actor_top = getattr(getattr(ctx.author, "top_role", None), "position", 1)
    if target_pos >= bot_top:
        err = f"Cannot move role to position {target_pos}; the bot's highest role is at position {bot_top}."
        return ToolResult(tool_name="move_role_position", success=False, summary=err, error=err, status=StepStatus.DENIED)
    if not PermissionChecker.is_guild_owner(ctx.guild, ctx.author) and target_pos >= actor_top:
        err = f"Cannot move role to position {target_pos}; your highest role is at position {actor_top}."
        return ToolResult(tool_name="move_role_position", success=False, summary=err, error=err, status=StepStatus.DENIED)

    previous_position = int(role.position)
    reason = f"Xypher AI Agent move role position by {ctx.author}"
    updated_roles = await ctx.guild.edit_role_positions({role: target_pos}, reason=reason)
    fresh_roles = list(updated_roles or [])
    updated_role = next((item for item in fresh_roles if item.id == role.id), None)
    updated_target = next((item for item in fresh_roles if target_role and item.id == target_role.id), None)
    if updated_role is None and not target_role:
        updated_role = ctx.guild.get_role(role.id)
    if target_role and updated_target is None:
        updated_target = ctx.guild.get_role(target_role.id)

    if updated_role is None or (target_role is not None and updated_target is None):
        err = "Discord accepted the role position request, but did not return enough fresh role data to verify the result."
        return ToolResult(
            tool_name="move_role_position",
            success=False,
            summary=err,
            error=err,
            target_ids=[role.id] + ([target_role.id] if target_role else []),
            previous_state={"position": previous_position},
            status=StepStatus.FAILED,
        )

    actual_position = int(updated_role.position)
    verified = actual_position == target_pos
    if target_role is not None:
        final_order = sorted(fresh_roles, key=lambda item: getattr(item, "position", 0))
        if not final_order:
            final_order = sorted(getattr(ctx.guild, "roles", []), key=lambda item: getattr(item, "position", 0))
        role_index = next((index for index, item in enumerate(final_order) if item.id == role.id), None)
        reference_index = next((index for index, item in enumerate(final_order) if item.id == target_role.id), None)
        verified = verified and (
            role_index is not None
            and reference_index is not None
            and (role_index + 1 == reference_index if placement == "below" else reference_index + 1 == role_index)
        )

    if not verified:
        err = (
            f"Discord did not confirm the requested role order. The moved role is at position {actual_position}; "
            "the requested position could not be verified."
        )
        return ToolResult(
            tool_name="move_role_position",
            success=False,
            summary=err,
            error=err,
            data={"role_id": str(role.id), "position": actual_position},
            target_ids=[role.id] + ([target_role.id] if target_role else []),
            previous_state={"position": previous_position},
            new_state={"position": actual_position},
            status=StepStatus.FAILED,
        )

    if target_role is not None:
        target_position = int(updated_target.position)
        summary = (
            f"Moved role `{role.name}` immediately {placement} `{target_role.name}` "
            f"(position {actual_position}; reference position {target_position})."
        )
        data = {
            "role_id": str(role.id),
            "position": actual_position,
            "relative_to_role_id": str(target_role.id),
            "relative_to_position": target_position,
            "placement": placement,
            "changed": True,
        }
        entities = [
            {"type": "role", "id": str(role.id), "name": role.name, "relation": "repositioned"},
            {"type": "role", "id": str(target_role.id), "name": target_role.name, "relation": "position reference"},
        ]
        target_ids = [role.id, target_role.id]
    else:
        summary = f"Moved role `{role.name}` (`{role.id}`) to position {actual_position}."
        data = {"role_id": str(role.id), "position": actual_position, "changed": actual_position != previous_position}
        entities = [{"type": "role", "id": str(role.id), "name": role.name, "relation": "repositioned"}]
        target_ids = [role.id]

    return ToolResult(
        tool_name="move_role_position",
        success=True,
        summary=summary,
        data=data,
        target_ids=target_ids,
        previous_state={"position": previous_position},
        new_state={"position": actual_position},
        reversible=actual_position != previous_position,
        verified=True,
        entities_referenced=entities,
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
            description=(
                "Move a role to an absolute position, or place it immediately above/below another role. "
                "For relative requests, pass relative_to_role_id and placement=above|below; do not guess an absolute position. "
                "Discord role order and bot/user hierarchy are checked, and the returned position is verified."
            ),
            category="roles",
            parameters={
                "type": "object",
                "properties": {
                    "role_id": {"type": "string", "x-snowflake": True},
                    "position": {"type": "integer", "minimum": 1, "maximum": 250},
                    "relative_to_role_id": {"type": "string", "x-snowflake": True},
                    "placement": {"type": "string", "enum": ["above", "below"]},
                },
                "required": ["role_id"],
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
