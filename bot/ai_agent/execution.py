# ╔══════════════════════════════════════════════════════════════════╗
# ║   Xypher AI Agent V2 — Tool Execution & Verification Engine      ║
# ║   © 2026 ShadowGamerIND — MIT License                            ║
# ╚══════════════════════════════════════════════════════════════════╝

from __future__ import annotations

import asyncio
import logging
from typing import Any, Dict, List, Optional

import discord

from .audit import AuditLogger, OperationHistoryManager
from .memory import AgentMemory
from .models import (
    ExecutionPlan,
    GuildAgentConfig,
    PlannedStep,
    RiskLevel,
    StepStatus,
    ToolContext,
    ToolResult,
)
from .permissions import PermissionChecker, format_permission_list
from .security import GuildLockManager, IdempotencyGuard, redact_secrets
from .tool_registry import ToolRegistry

logger = logging.getLogger("xypher.ai_agent.execution")


class ToolExecutor:
    """Executes validated tools with rate-limit retries, guild locks, verification, and auditing."""

    def __init__(
        self,
        registry: ToolRegistry,
        audit: AuditLogger,
        history: OperationHistoryManager,
        memory: AgentMemory,
        lock_manager: Optional[GuildLockManager] = None,
        idempotency: Optional[IdempotencyGuard] = None,
    ):
        self.registry = registry
        self.audit = audit
        self.history = history
        self.memory = memory
        self.locks = lock_manager or GuildLockManager()
        self.idempotency = idempotency or IdempotencyGuard(ttl_seconds=20)

    async def execute_step(
        self,
        step: PlannedStep,
        ctx: ToolContext,
        guild_config: GuildAgentConfig,
        plan_id: str,
        bypass_idempotency: bool = False,
    ) -> ToolResult:
        """Execute a single validated PlannedStep with safety guards and post-verification."""
        tool = self.registry.get(step.tool_name)
        if tool is None:
            return ToolResult(
                tool_name=step.tool_name,
                success=False,
                summary=f"Unknown tool `{step.tool_name}`.",
                error="Tool not found in registry.",
                status=StepStatus.FAILED,
            )

        # Revalidate permissions right before execution
        perm_check = PermissionChecker.check_tool_permissions(
            tool=tool,
            guild=ctx.guild,
            actor=ctx.author,
            guild_config=guild_config,
            channel=ctx.channel,
        )
        if not perm_check.allowed:
            result = ToolResult(
                tool_name=tool.name,
                success=False,
                summary=perm_check.reason or "Permission denied.",
                error=perm_check.reason,
                status=StepStatus.DENIED,
            )
            await self.audit.log(
                guild_id=ctx.guild.id,
                user_id=ctx.author.id,
                action=f"tool:{tool.name}",
                risk_level=step.risk_level,
                status="denied",
                details={"reason": perm_check.reason},
            )
            return result

        # Idempotency protection for accidental duplicate mutations
        idem_key = None
        if tool.mutating and not bypass_idempotency:
            idem_key = self.idempotency.make_key(ctx.guild.id, ctx.author.id, tool.name, step.arguments)
            if self.idempotency.is_duplicate(idem_key):
                return ToolResult(
                    tool_name=tool.name,
                    success=False,
                    summary=f"Skipped duplicate `{tool.name}` invocation within idempotency window.",
                    error="Duplicate mutation prevented.",
                    status=StepStatus.SKIPPED,
                )

        async def _run_with_retries() -> ToolResult:
            max_retries = max(0, guild_config.max_retries)
            for attempt in range(max_retries + 1):
                try:
                    result = await asyncio.wait_for(
                        tool.handler(ctx, step.arguments),
                        timeout=min(45.0, float(guild_config.max_execution_seconds)),
                    )
                    return result
                except discord.Forbidden as exc:
                    details = redact_secrets(str(exc))
                    if tool.name == "move_role_position":
                        hint = (
                            "Discord denied the role move. Confirm the bot has Manage Roles and that its "
                            "highest role is above the role being moved and the requested position."
                        )
                    elif tool.bot_permissions:
                        hint = f"Discord denied this action. Check the bot's required permission(s): {format_permission_list(tool.bot_permissions)}."
                    else:
                        hint = "Discord denied this action because the bot lacks permission."
                    message = f"{hint} Discord reported: {details}"
                    return ToolResult(
                        tool_name=tool.name,
                        success=False,
                        summary=message,
                        error=message,
                        status=StepStatus.DENIED,
                    )
                except discord.HTTPException as exc:
                    status_code = getattr(exc, "status", None)
                    if status_code == 429 and attempt < max_retries:
                        retry_after = getattr(exc, "retry_after", None) or min(1.5 * (2 ** attempt), 10.0)
                        logger.warning("Discord rate limit (429) on %s; retrying in %.2fs", tool.name, retry_after)
                        await asyncio.sleep(min(float(retry_after), 15.0))
                        continue
                    if status_code in (500, 502, 503, 504) and attempt < max_retries:
                        await asyncio.sleep(min(1.0 * (2 ** attempt), 6.0))
                        continue
                    return ToolResult(
                        tool_name=tool.name,
                        success=False,
                        summary=f"Discord API error during `{tool.name}`: {redact_secrets(str(exc))}",
                        error=redact_secrets(str(exc)),
                        status=StepStatus.FAILED,
                    )
                except asyncio.TimeoutError:
                    return ToolResult(
                        tool_name=tool.name,
                        success=False,
                        summary=f"Operation `{tool.name}` timed out.",
                        error="Operation timed out.",
                        status=StepStatus.FAILED,
                    )
                except Exception as exc:
                    logger.exception("Unhandled error executing tool %s", tool.name)
                    return ToolResult(
                        tool_name=tool.name,
                        success=False,
                        summary=f"Error executing `{tool.name}`: {redact_secrets(str(exc))}",
                        error=redact_secrets(str(exc)),
                        status=StepStatus.FAILED,
                    )
            return ToolResult(
                tool_name=tool.name,
                success=False,
                summary=f"Tool `{tool.name}` failed after retries.",
                error="Retries exhausted.",
                status=StepStatus.FAILED,
            )

        if tool.mutating:
            async with self.locks.get_lock(ctx.guild.id):
                result = await _run_with_retries()
        else:
            result = await _run_with_retries()

        if result.success and idem_key:
            self.idempotency.record(idem_key)

        # Record operation history for mutating tools
        if tool.mutating:
            await self.history.record_operation(
                plan_id=plan_id,
                guild_id=ctx.guild.id,
                user_id=ctx.author.id,
                result=result,
                approval_id=ctx.approval_id,
            )

        # Record referenced/created entities into scoped memory
        if result.success and guild_config.memory_enabled and result.entities_referenced:
            for ent in result.entities_referenced:
                await self.memory.record_entity(
                    guild_id=ctx.guild.id,
                    user_id=ctx.author.id,
                    entity_type=str(ent.get("type", "resource")),
                    entity_id=ent.get("id", ""),
                    entity_name=str(ent.get("name", "unknown")),
                    relation=str(ent.get("relation", "referenced")),
                    metadata=ent.get("metadata") if isinstance(ent.get("metadata"), dict) else None,
                )

        # Audit log
        await self.audit.log(
            guild_id=ctx.guild.id,
            user_id=ctx.author.id,
            action=f"tool:{tool.name}",
            risk_level=step.risk_level,
            status=result.status.value,
            details={
                "plan_id": plan_id,
                "approval_id": ctx.approval_id,
                "target_ids": [str(i) for i in result.target_ids],
                "verified": result.verified,
                "summary": result.summary[:240],
                "error": result.error[:240] if result.error else None,
            },
        )
        return result

    async def execute_plan(
        self,
        plan: ExecutionPlan,
        ctx: ToolContext,
        guild_config: GuildAgentConfig,
        bypass_idempotency: bool = True,
    ) -> List[ToolResult]:
        """Execute all steps in an approved ExecutionPlan sequentially, returning all results."""
        results: List[ToolResult] = []
        for step in plan.steps[: guild_config.max_plan_steps]:
            res = await self.execute_step(
                step=step,
                ctx=ctx,
                guild_config=guild_config,
                plan_id=plan.plan_id,
                bypass_idempotency=bypass_idempotency,
            )
            results.append(res)
        return results
