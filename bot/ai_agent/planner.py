# ╔══════════════════════════════════════════════════════════════════╗
# ║   Xypher AI Agent V2 — Plan Validator & Resource Inspector       ║
# ║   © 2026 ShadowGamerIND — MIT License                            ║
# ╚══════════════════════════════════════════════════════════════════╝

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from .approvals import requires_confirmation
from .models import (
    ExecutionPolicy,
    GuildAgentConfig,
    PlannedStep,
    RiskLevel,
    ToolCallRequest,
    ToolContext,
)
from .permissions import PermissionChecker
from .security import sanitize_untrusted_text
from .tool_registry import ToolRegistry


@dataclass
class StepValidationResult:
    valid: bool
    step: Optional[PlannedStep] = None
    cleaned_args: Dict[str, Any] = field(default_factory=dict)
    errors: List[str] = field(default_factory=list)
    blocked_by_policy: bool = False
    requires_approval: bool = False


class PlanValidator:
    """Validates tool calls and multi-step plans before execution or user confirmation."""

    def __init__(self, registry: ToolRegistry):
        self.registry = registry

    def validate_step(
        self,
        call: ToolCallRequest,
        step_index: int,
        ctx: ToolContext,
        guild_config: GuildAgentConfig,
    ) -> StepValidationResult:
        if call.parse_error:
            return StepValidationResult(valid=False, errors=[call.parse_error])

        tool = self.registry.get(call.tool_name)
        if tool is None:
            return StepValidationResult(
                valid=False,
                errors=[f"Tool `{call.tool_name}` is not registered."],
            )

        # Schema & argument validation
        ok_args, cleaned_args, arg_errors = self.registry.validate_arguments(call.tool_name, call.arguments)
        if not ok_args:
            return StepValidationResult(valid=False, errors=arg_errors)

        # Policy read-only check
        if tool.mutating and guild_config.execution_policy == ExecutionPolicy.READ_ONLY:
            return StepValidationResult(
                valid=False,
                blocked_by_policy=True,
                errors=[f"Blocked by server policy (`read_only`): `{tool.name}` cannot mutate server state."],
            )

        # User & bot permissions check
        perm_result = PermissionChecker.check_tool_permissions(
            tool=tool,
            guild=ctx.guild,
            actor=ctx.author,
            guild_config=guild_config,
            channel=ctx.channel,
        )
        if not perm_result.allowed:
            return StepValidationResult(
                valid=False,
                blocked_by_policy=True,
                errors=[perm_result.reason or f"Permission denied for `{tool.name}`."],
            )

        risk_level = tool.evaluate_risk(cleaned_args)
        needs_approval = requires_confirmation(risk_level, guild_config.execution_policy, tool.mutating)

        affected = self._extract_affected_resources(ctx.guild, tool.name, cleaned_args)
        description = self._describe_step(tool.name, cleaned_args, affected)

        step = PlannedStep(
            step_index=step_index,
            tool_name=tool.name,
            arguments=cleaned_args,
            risk_level=risk_level,
            description=description,
            affected_resources=affected,
            requires_approval=needs_approval,
            call_id=call.call_id,
        )

        return StepValidationResult(
            valid=True,
            step=step,
            cleaned_args=cleaned_args,
            requires_approval=needs_approval,
        )

    @staticmethod
    def _extract_affected_resources(guild: Any, tool_name: str, args: Dict[str, Any]) -> List[Dict[str, str]]:
        resources: List[Dict[str, str]] = []
        if guild is None:
            return resources

        def add_channel(cid: Any, label: str = "channel") -> None:
            if not cid:
                return
            try:
                ch = guild.get_channel(int(cid))
            except (TypeError, ValueError):
                ch = None
            if ch:
                resources.append({"type": label, "id": str(ch.id), "name": sanitize_untrusted_text(ch.name, 60)})
            else:
                resources.append({"type": label, "id": str(cid), "name": f"ID:{cid}"})

        def add_role(rid: Any) -> None:
            if not rid:
                return
            try:
                role = guild.get_role(int(rid))
            except (TypeError, ValueError):
                role = None
            if role:
                resources.append({"type": "role", "id": str(role.id), "name": sanitize_untrusted_text(role.name, 60)})
            else:
                resources.append({"type": "role", "id": str(rid), "name": f"ID:{rid}"})

        def add_member(uid: Any) -> None:
            if not uid:
                return
            try:
                member = guild.get_member(int(uid))
            except (TypeError, ValueError):
                member = None
            if member:
                resources.append({"type": "member", "id": str(member.id), "name": sanitize_untrusted_text(str(member), 60)})
            else:
                resources.append({"type": "user", "id": str(uid), "name": f"ID:{uid}"})

        for key in ("channel_id", "target_channel_id", "source_channel_id"):
            if args.get(key):
                add_channel(args[key], "channel")
        for key in ("category_id", "target_category_id", "source_category_id"):
            if args.get(key):
                add_channel(args[key], "category")
                # If deleting category with children, list affected child channels too!
                if tool_name == "delete_category" and args.get("delete_channels"):
                    try:
                        cat = guild.get_channel(int(args[key]))
                        for child in getattr(cat, "channels", []):
                            resources.append({"type": "channel", "id": str(child.id), "name": sanitize_untrusted_text(child.name, 60)})
                    except Exception:
                        pass
        for cid in args.get("channel_ids") or []:
            add_channel(cid, "channel")
        if args.get("role_id"):
            add_role(args["role_id"])
        if args.get("relative_to_role_id"):
            add_role(args["relative_to_role_id"])
        for key in ("member_id", "user_id"):
            if args.get(key):
                add_member(args[key])
        if args.get("target_id") and args.get("target_type") == "role":
            add_role(args["target_id"])
        elif args.get("target_id") and args.get("target_type") == "member":
            add_member(args["target_id"])

        return resources

    @staticmethod
    def _describe_step(tool_name: str, args: Dict[str, Any], affected: List[Dict[str, str]]) -> str:
        names = ", ".join(f"{r['name']} (`{r['id']}`)" for r in affected[:4])
        if len(affected) > 4:
            names += f" (+{len(affected) - 4} more)"

        if tool_name == "delete_channel":
            return f"Delete channel {names or args.get('channel_id')}"
        if tool_name == "bulk_delete_channels":
            return f"Bulk delete {len(args.get('channel_ids', []))} channel(s): {names}"
        if tool_name == "delete_category":
            extra = " AND all channels inside it" if args.get("delete_channels") else " (keep child channels)"
            return f"Delete category {names}{extra}"
        if tool_name == "delete_role":
            return f"Delete role {names or args.get('role_id')}"
        if tool_name == "kick_member":
            return f"Kick {names or args.get('member_id')} (reason: {args.get('reason', 'none')})"
        if tool_name == "ban_member":
            return f"Ban {names or args.get('user_id')} (reason: {args.get('reason', 'none')})"
        if tool_name == "unban_member":
            return f"Unban user `{args.get('user_id')}`"
        if tool_name == "timeout_member":
            return f"Timeout {names or args.get('member_id')} for {args.get('duration_minutes')} min"
        if tool_name == "purge_messages":
            return f"Bulk delete up to {args.get('limit')} messages in {names or args.get('channel_id')}"
        if tool_name == "delete_message":
            return f"Delete message `{args.get('message_id')}` in {names or args.get('channel_id')}"
        if tool_name == "set_channel_permissions":
            return f"Update permission overwrites on {names}"
        if tool_name == "move_role_position":
            moved_role = affected[0]["name"] if affected else f"ID:{args.get('role_id')}"
            if args.get("relative_to_role_id") and len(affected) > 1:
                reference_role = affected[1]["name"]
                placement = "below" if args.get("placement") == "below" else "above"
                return f"Move role {moved_role} immediately {placement} {reference_role}"
            return f"Move role {moved_role} to position {args.get('position')}"
        if tool_name == "edit_role":
            return f"Edit role {names or args.get('role_id')}"
        if tool_name == "edit_server_settings":
            fields = ", ".join(k for k in ("name", "description", "afk_timeout", "verification_level") if args.get(k) is not None)
            return f"Update server settings ({fields})"
        return f"Execute `{tool_name}`" + (f" on {names}" if names else "")
