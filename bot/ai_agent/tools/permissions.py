# ╔══════════════════════════════════════════════════════════════════╗
# ║   Xypher AI Agent V2 — Channel & Category Permission Tools       ║
# ║   © 2026 ShadowGamerIND — MIT License                            ║
# ╚══════════════════════════════════════════════════════════════════╝

from __future__ import annotations

from typing import Any, Dict, List

import discord

from ..models import RiskLevel, StepStatus, ToolContext, ToolDefinition, ToolResult
from ..permissions import SENSITIVE_PERMISSION_FLAGS, PermissionChecker
from ..tool_registry import ToolRegistry


def _resolve_target(guild: Any, target_type: str, target_id: str) -> Any:
    tid = int(target_id)
    if target_type == "role":
        return guild.get_role(tid)
    return guild.get_member(tid)


def _snapshot_overwrite(ch: Any, target: Any, target_type: str) -> Dict[str, Any]:
    existing = ch.overwrites_for(target)
    allow, deny = existing.pair()
    existed = target in getattr(ch, "overwrites", {})
    return {
        "target_type": target_type,
        "target_id": str(target.id),
        "existed": existed,
        "allow": int(allow.value),
        "deny": int(deny.value),
    }


def _set_perm_risk(args: Dict[str, Any]) -> RiskLevel:
    perms = args.get("permissions") or {}
    if not isinstance(perms, dict):
        return RiskLevel.HIGH
    # Granting sensitive perms or denying view_channel/send_messages broadly is HIGH risk
    for k, v in perms.items():
        if v is True and k in SENSITIVE_PERMISSION_FLAGS:
            return RiskLevel.HIGH
    # Modifying @everyone or revoking permissions requires confirmation
    if any(v is False for v in perms.values()):
        return RiskLevel.MEDIUM
    return RiskLevel.LOW


async def set_channel_permissions(ctx: ToolContext, args: Dict[str, Any]) -> ToolResult:
    ch = ctx.guild.get_channel(int(args["channel_id"]))
    iso = PermissionChecker.check_resource_belongs_to_guild(ctx.guild, ch, "channel/category")
    if not iso.allowed:
        return ToolResult(tool_name="set_channel_permissions", success=False, summary=iso.reason or "Not found", error=iso.reason, status=StepStatus.FAILED)

    target_type = str(args["target_type"]).lower()
    target = _resolve_target(ctx.guild, target_type, args["target_id"])
    t_iso = PermissionChecker.check_resource_belongs_to_guild(ctx.guild, target, target_type)
    if not t_iso.allowed:
        return ToolResult(tool_name="set_channel_permissions", success=False, summary=t_iso.reason or "Target not found", error=t_iso.reason, status=StepStatus.FAILED)

    perms_map: Dict[str, Any] = args.get("permissions") or {}
    if not perms_map:
        return ToolResult(tool_name="set_channel_permissions", success=False, summary="No permissions specified.", error="Empty permissions map.", status=StepStatus.FAILED)

    # Enforce strict anti-privilege-escalation check
    auth = PermissionChecker.check_permission_grant_authority(ctx.guild, ctx.author, perms_map)
    if not auth.allowed:
        return ToolResult(tool_name="set_channel_permissions", success=False, summary=auth.reason or "Denied", error=auth.reason, status=StepStatus.DENIED)

    prev_snap = _snapshot_overwrite(ch, target, target_type)
    overwrite = ch.overwrites_for(target)
    for perm_name, perm_val in perms_map.items():
        if perm_val is None:
            setattr(overwrite, perm_name, None)
        else:
            setattr(overwrite, perm_name, bool(perm_val))

    await ch.set_permissions(target, overwrite=overwrite, reason=f"Xypher AI Agent permission update by {ctx.author}")

    return ToolResult(
        tool_name="set_channel_permissions",
        success=True,
        summary=f"Updated permissions on `{ch.name}` (`{ch.id}`) for {target_type} `{getattr(target, 'name', target)}` (`{target.id}`).",
        data={
            "channel_id": str(ch.id),
            "target_type": target_type,
            "target_id": str(target.id),
            "applied": perms_map,
        },
        target_ids=[ch.id],
        previous_state={"overwrites": [prev_snap]},
        new_state={"target_id": str(target.id), "applied": perms_map},
        reversible=True,
        verified=True,
    )


async def reset_channel_permissions(ctx: ToolContext, args: Dict[str, Any]) -> ToolResult:
    ch = ctx.guild.get_channel(int(args["channel_id"]))
    iso = PermissionChecker.check_resource_belongs_to_guild(ctx.guild, ch, "channel/category")
    if not iso.allowed:
        return ToolResult(tool_name="reset_channel_permissions", success=False, summary=iso.reason or "Not found", error=iso.reason, status=StepStatus.FAILED)

    target_type = str(args["target_type"]).lower()
    target = _resolve_target(ctx.guild, target_type, args["target_id"])
    t_iso = PermissionChecker.check_resource_belongs_to_guild(ctx.guild, target, target_type)
    if not t_iso.allowed:
        return ToolResult(tool_name="reset_channel_permissions", success=False, summary=t_iso.reason or "Target not found", error=t_iso.reason, status=StepStatus.FAILED)

    prev_snap = _snapshot_overwrite(ch, target, target_type)
    await ch.set_permissions(target, overwrite=None, reason=f"Xypher AI Agent reset permissions by {ctx.author}")

    return ToolResult(
        tool_name="reset_channel_permissions",
        success=True,
        summary=f"Removed permission overwrites on `{ch.name}` (`{ch.id}`) for {target_type} `{getattr(target, 'name', target)}`.",
        data={"channel_id": str(ch.id), "target_id": str(target.id)},
        target_ids=[ch.id],
        previous_state={"overwrites": [prev_snap]},
        new_state={"reset": True},
        reversible=True,
        verified=True,
    )


async def configure_channel_visibility(ctx: ToolContext, args: Dict[str, Any]) -> ToolResult:
    ch = ctx.guild.get_channel(int(args["channel_id"]))
    iso = PermissionChecker.check_resource_belongs_to_guild(ctx.guild, ch, "channel/category")
    if not iso.allowed:
        return ToolResult(tool_name="configure_channel_visibility", success=False, summary=iso.reason or "Not found", error=iso.reason, status=StepStatus.FAILED)

    mode = str(args["mode"]).lower()
    allow_role_ids = [int(r) for r in (args.get("allow_role_ids") or [])]
    allow_member_ids = [int(m) for m in (args.get("allow_member_ids") or [])]
    read_only = bool(args.get("read_only", False))

    prev_snaps: List[Dict[str, Any]] = []
    reason = f"Xypher AI Agent visibility ({mode}) by {ctx.author}"

    everyone = ctx.guild.default_role
    prev_snaps.append(_snapshot_overwrite(ch, everyone, "role"))
    ev_ow = ch.overwrites_for(everyone)
    if mode == "private":
        ev_ow.view_channel = False
    elif mode == "public":
        ev_ow.view_channel = True
        if read_only:
            ev_ow.send_messages = False
    await ch.set_permissions(everyone, overwrite=ev_ow, reason=reason)

    granted_names: List[str] = []
    for rid in allow_role_ids:
        role = ctx.guild.get_role(rid)
        if not role:
            continue
        prev_snaps.append(_snapshot_overwrite(ch, role, "role"))
        ow = ch.overwrites_for(role)
        ow.view_channel = True
        ow.send_messages = not read_only
        await ch.set_permissions(role, overwrite=ow, reason=reason)
        granted_names.append(role.name)

    for mid in allow_member_ids:
        member = ctx.guild.get_member(mid)
        if not member:
            continue
        prev_snaps.append(_snapshot_overwrite(ch, member, "member"))
        ow = ch.overwrites_for(member)
        ow.view_channel = True
        ow.send_messages = not read_only
        await ch.set_permissions(member, overwrite=ow, reason=reason)
        granted_names.append(str(member))

    return ToolResult(
        tool_name="configure_channel_visibility",
        success=True,
        summary=f"Configured `{ch.name}` (`{ch.id}`) visibility as `{mode}`"
        + (f" with access for: {', '.join(granted_names)}." if granted_names else "."),
        data={"channel_id": str(ch.id), "mode": mode, "granted": granted_names},
        target_ids=[ch.id],
        previous_state={"overwrites": prev_snaps},
        new_state={"mode": mode, "granted": granted_names},
        reversible=True,
        verified=True,
    )


def register_permission_tools(registry: ToolRegistry) -> None:
    registry.register(
        ToolDefinition(
            name="set_channel_permissions",
            description="Grant, revoke, or inherit specific Discord permissions for a role or member on a channel or category.",
            category="permissions",
            parameters={
                "type": "object",
                "properties": {
                    "channel_id": {"type": "string", "x-snowflake": True},
                    "target_type": {"type": "string", "enum": ["role", "member"]},
                    "target_id": {"type": "string", "x-snowflake": True},
                    "permissions": {
                        "type": "object",
                        "description": "Map of Discord permission flag names (e.g. view_channel, send_messages, connect) to true, false, or null.",
                    },
                },
                "required": ["channel_id", "target_type", "target_id", "permissions"],
            },
            handler=set_channel_permissions,
            risk=_set_perm_risk,
            user_permissions=["manage_channels", "manage_roles"],
            bot_permissions=["manage_channels", "manage_roles"],
            reversible=True,
            mutating=True,
        )
    )
    registry.register(
        ToolDefinition(
            name="reset_channel_permissions",
            description="Clear/remove all permission overwrites for a role or member on a channel or category.",
            category="permissions",
            parameters={
                "type": "object",
                "properties": {
                    "channel_id": {"type": "string", "x-snowflake": True},
                    "target_type": {"type": "string", "enum": ["role", "member"]},
                    "target_id": {"type": "string", "x-snowflake": True},
                },
                "required": ["channel_id", "target_type", "target_id"],
            },
            handler=reset_channel_permissions,
            risk=RiskLevel.HIGH,
            user_permissions=["manage_channels", "manage_roles"],
            bot_permissions=["manage_channels", "manage_roles"],
            reversible=True,
            mutating=True,
        )
    )
    registry.register(
        ToolDefinition(
            name="configure_channel_visibility",
            description="Make a channel or category private or public, optionally granting view/send access to specific roles or members.",
            category="permissions",
            parameters={
                "type": "object",
                "properties": {
                    "channel_id": {"type": "string", "x-snowflake": True},
                    "mode": {"type": "string", "enum": ["private", "public"]},
                    "allow_role_ids": {
                        "type": "array",
                        "maxItems": 20,
                        "items": {"type": "string", "x-snowflake": True},
                    },
                    "allow_member_ids": {
                        "type": "array",
                        "maxItems": 20,
                        "items": {"type": "string", "x-snowflake": True},
                    },
                    "read_only": {"type": "boolean"},
                },
                "required": ["channel_id", "mode"],
            },
            handler=configure_channel_visibility,
            risk=RiskLevel.MEDIUM,
            user_permissions=["manage_channels", "manage_roles"],
            bot_permissions=["manage_channels", "manage_roles"],
            reversible=True,
            mutating=True,
        )
    )
