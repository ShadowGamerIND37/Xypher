# ╔══════════════════════════════════════════════════════════════════╗
# ║   Xypher AI Agent V2 — Smart Confirmation & Approval Manager     ║
# ║   © 2026 ShadowGamerIND — MIT License                            ║
# ╚══════════════════════════════════════════════════════════════════╝

from __future__ import annotations

import json
import logging
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Awaitable, Callable, Dict, List, Optional, Tuple

import discord

from .audit import AuditLogger
from .database import AgentDatabase
from .emojis import ARROWRED, CROSS, INDEX, TICK, TIME, ZHUMAN, ZMODULE, ZWARNING
from .models import (
    ApprovalRequest,
    ApprovalStatus,
    ExecutionPlan,
    ExecutionPolicy,
    PlannedStep,
    RiskLevel,
)
from .permissions import PermissionChecker
from .security import compute_plan_hash, sanitize_untrusted_text

logger = logging.getLogger("xypher.ai_agent.approvals")


def requires_confirmation(risk: RiskLevel, policy: ExecutionPolicy, mutating: bool) -> bool:
    """Determine whether an action requires explicit user confirmation under the active policy."""
    if not mutating or risk == RiskLevel.READ:
        return False
    if policy == ExecutionPolicy.READ_ONLY:
        return True  # Blocked separately before confirmation
    if policy == ExecutionPolicy.ALWAYS_CONFIRM:
        return True
    # SMART confirmation (default): auto-execute LOW, require approval for MEDIUM / HIGH / CRITICAL
    return risk in (RiskLevel.MEDIUM, RiskLevel.HIGH, RiskLevel.CRITICAL)


class ApprovalManager:
    """Manages cryptographically bound, expiring, single-use approval requests."""

    def __init__(self, database: AgentDatabase, audit_logger: Optional[AuditLogger] = None):
        self.db = database
        self.audit = audit_logger
        self._active_cache: Dict[str, ApprovalRequest] = {}

    @staticmethod
    def serialize_plan_for_hash(plan: ExecutionPlan) -> List[Dict[str, Any]]:
        return [
            {
                "step_index": s.step_index,
                "tool_name": s.tool_name,
                "arguments": s.arguments,
                "risk_level": s.risk_level.value,
            }
            for s in plan.steps
        ]

    async def create_approval(
        self,
        plan: ExecutionPlan,
        summary: str,
        ttl_seconds: int = 300,
    ) -> ApprovalRequest:
        approval_id = f"apr_{uuid.uuid4().hex[:12]}"
        now = datetime.now(timezone.utc)
        expires_at = now + timedelta(seconds=max(30, min(ttl_seconds, 3600)))

        steps_for_hash = self.serialize_plan_for_hash(plan)
        plan_hash = compute_plan_hash(plan.guild_id, plan.requester_id, steps_for_hash)

        affected: List[Dict[str, str]] = []
        seen = set()
        for step in plan.steps:
            for res in step.affected_resources:
                key = (res.get("type", ""), res.get("id", ""), res.get("name", ""))
                if key not in seen:
                    seen.add(key)
                    affected.append(res)

        req = ApprovalRequest(
            approval_id=approval_id,
            guild_id=plan.guild_id,
            channel_id=plan.channel_id,
            requester_id=plan.requester_id,
            plan_hash=plan_hash,
            plan=plan,
            summary=summary,
            affected_resources=affected,
            status=ApprovalStatus.PENDING,
            created_at=now,
            expires_at=expires_at,
        )

        plan_payload = {
            "plan_id": plan.plan_id,
            "instruction": plan.instruction,
            "steps": [
                {
                    "step_index": s.step_index,
                    "tool_name": s.tool_name,
                    "arguments": s.arguments,
                    "risk_level": s.risk_level.value,
                    "description": s.description,
                    "affected_resources": s.affected_resources,
                    "requires_approval": s.requires_approval,
                }
                for s in plan.steps
            ],
        }

        conn = await self.db.conn()
        await conn.execute(
            """
            INSERT INTO agent_approvals (
                approval_id, guild_id, channel_id, requester_id, plan_hash,
                plan_json, summary, affected_resources, status, created_at, expires_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                approval_id,
                plan.guild_id,
                plan.channel_id,
                plan.requester_id,
                plan_hash,
                json.dumps(plan_payload),
                summary,
                json.dumps(affected),
                ApprovalStatus.PENDING.value,
                now.isoformat(),
                expires_at.isoformat(),
            ),
        )
        await conn.commit()
        self._active_cache[approval_id] = req

        if self.audit:
            await self.audit.log(
                guild_id=plan.guild_id,
                user_id=plan.requester_id,
                action="approval_created",
                risk_level=plan.max_risk,
                status="pending",
                details={
                    "approval_id": approval_id,
                    "plan_hash": plan_hash,
                    "step_count": len(plan.steps),
                    "tools": [s.tool_name for s in plan.steps],
                },
            )
        return req

    async def get_approval(self, approval_id: str) -> Optional[ApprovalRequest]:
        if approval_id in self._active_cache:
            return self._active_cache[approval_id]
        conn = await self.db.conn()
        async with conn.execute("SELECT * FROM agent_approvals WHERE approval_id = ?", (approval_id,)) as cur:
            row = await cur.fetchone()
        if not row:
            return None
        return self._row_to_approval(row)

    async def verify_and_claim_approval(
        self,
        approval_id: str,
        guild: Any,
        approver: Any,
    ) -> Tuple[bool, str, Optional[ApprovalRequest]]:
        """Atomically verify authorization, expiry, plan hash integrity, and single-use replay protection."""
        req = await self.get_approval(approval_id)
        if not req:
            return False, "Approval request not found.", None

        # Guild isolation
        if req.guild_id != guild.id:
            return False, "Security violation: approval request belongs to a different server.", req

        # Replay prevention
        if req.status != ApprovalStatus.PENDING:
            return False, f"This approval request has already been finalized (`{req.status.value}`).", req

        # Expiry enforcement
        now = datetime.now(timezone.utc)
        if now > req.expires_at:
            await self._update_status(approval_id, ApprovalStatus.EXPIRED, None)
            req.status = ApprovalStatus.EXPIRED
            return False, "This approval request has expired. Please issue the request again.", req

        # Approver authorization: requester OR server owner / administrator
        is_requester = approver.id == req.requester_id
        is_admin = PermissionChecker.is_guild_owner(guild, approver) or bool(
            getattr(getattr(approver, "guild_permissions", None), "administrator", False)
        )
        if not (is_requester or is_admin):
            return (
                False,
                "Only the requesting user or a server administrator can approve or cancel this action.",
                req,
            )

        # Plan hash integrity check (prevents modified plan reuse)
        recomputed_hash = compute_plan_hash(
            req.guild_id,
            req.requester_id,
            self.serialize_plan_for_hash(req.plan),
        )
        if recomputed_hash != req.plan_hash:
            await self._update_status(approval_id, ApprovalStatus.CANCELLED, approver.id)
            req.status = ApprovalStatus.CANCELLED
            return False, "Security violation: plan integrity hash mismatch. Execution aborted.", req

        # Atomic DB transition from pending -> approved (prevents double-click replay race!)
        conn = await self.db.conn()
        cur = await conn.execute(
            """
            UPDATE agent_approvals
            SET status = ?, approved_by = ?, resolved_at = ?
            WHERE approval_id = ? AND status = 'pending'
            """,
            (ApprovalStatus.APPROVED.value, approver.id, now.isoformat(), approval_id),
        )
        await conn.commit()
        if (cur.rowcount or 0) == 0:
            return False, "This approval request was already processed.", req

        req.status = ApprovalStatus.APPROVED
        req.approved_by = approver.id
        req.resolved_at = now
        self._active_cache[approval_id] = req

        if self.audit:
            await self.audit.log(
                guild_id=guild.id,
                user_id=approver.id,
                action="approval_approved",
                risk_level=req.plan.max_risk,
                status="approved",
                details={"approval_id": approval_id, "requester_id": req.requester_id},
            )
        return True, "Approved.", req

    async def cancel_approval(
        self,
        approval_id: str,
        guild: Any,
        actor: Any,
    ) -> Tuple[bool, str]:
        req = await self.get_approval(approval_id)
        if not req:
            return False, "Approval request not found."
        if req.guild_id != guild.id:
            return False, "Security violation: approval request belongs to another server."
        if req.status != ApprovalStatus.PENDING:
            return False, f"Approval request is already `{req.status.value}`."

        is_requester = actor.id == req.requester_id
        is_admin = PermissionChecker.is_guild_owner(guild, actor) or bool(
            getattr(getattr(actor, "guild_permissions", None), "administrator", False)
        )
        if not (is_requester or is_admin):
            return False, "Only the requesting user or a server administrator can cancel this action."

        await self._update_status(approval_id, ApprovalStatus.CANCELLED, actor.id)
        req.status = ApprovalStatus.CANCELLED
        req.approved_by = actor.id
        req.resolved_at = datetime.now(timezone.utc)
        self._active_cache[approval_id] = req

        if self.audit:
            await self.audit.log(
                guild_id=guild.id,
                user_id=actor.id,
                action="approval_cancelled",
                risk_level=req.plan.max_risk,
                status="cancelled",
                details={"approval_id": approval_id},
            )
        return True, "Action plan cancelled. No destructive changes were made."

    async def mark_execution_outcome(self, approval_id: str, succeeded: bool) -> None:
        status = ApprovalStatus.EXECUTED if succeeded else ApprovalStatus.FAILED
        await self._update_status(approval_id, status, None, preserve_approver=True)
        if approval_id in self._active_cache:
            self._active_cache[approval_id].status = status

    async def list_approvals(self, guild_id: int, limit: int = 30) -> List[Dict[str, Any]]:
        conn = await self.db.conn()
        async with conn.execute(
            """
            SELECT approval_id, guild_id, channel_id, requester_id, plan_hash,
                   summary, affected_resources, status, approved_by, created_at, expires_at, resolved_at
            FROM agent_approvals
            WHERE guild_id = ?
            ORDER BY created_at DESC LIMIT ?
            """,
            (guild_id, max(1, min(limit, 100))),
        ) as cur:
            rows = await cur.fetchall()
        items = []
        for row in rows:
            items.append(
                {
                    "approval_id": row["approval_id"],
                    "guild_id": str(row["guild_id"]),
                    "channel_id": str(row["channel_id"]),
                    "requester_id": str(row["requester_id"]),
                    "plan_hash": row["plan_hash"][:16],
                    "summary": row["summary"],
                    "affected_resources": json.loads(row["affected_resources"] or "[]"),
                    "status": row["status"],
                    "approved_by": str(row["approved_by"]) if row["approved_by"] else None,
                    "created_at": row["created_at"],
                    "expires_at": row["expires_at"],
                    "resolved_at": row["resolved_at"],
                }
            )
        return items

    async def _update_status(
        self,
        approval_id: str,
        status: ApprovalStatus,
        actor_id: Optional[int],
        preserve_approver: bool = False,
    ) -> None:
        conn = await self.db.conn()
        now_iso = datetime.now(timezone.utc).isoformat()
        if preserve_approver:
            await conn.execute(
                "UPDATE agent_approvals SET status = ?, resolved_at = ? WHERE approval_id = ?",
                (status.value, now_iso, approval_id),
            )
        else:
            await conn.execute(
                "UPDATE agent_approvals SET status = ?, approved_by = ?, resolved_at = ? WHERE approval_id = ?",
                (status.value, actor_id, now_iso, approval_id),
            )
        await conn.commit()

    @staticmethod
    def _row_to_approval(row: Any) -> ApprovalRequest:
        plan_data = json.loads(row["plan_json"])
        steps = [
            PlannedStep(
                step_index=s["step_index"],
                tool_name=s["tool_name"],
                arguments=s["arguments"],
                risk_level=RiskLevel(s["risk_level"]),
                description=s["description"],
                affected_resources=s.get("affected_resources", []),
                requires_approval=s.get("requires_approval", True),
            )
            for s in plan_data.get("steps", [])
        ]
        plan = ExecutionPlan(
            plan_id=plan_data.get("plan_id", ""),
            guild_id=int(row["guild_id"]),
            channel_id=int(row["channel_id"]),
            requester_id=int(row["requester_id"]),
            instruction=plan_data.get("instruction", ""),
            steps=steps,
        )
        return ApprovalRequest(
            approval_id=row["approval_id"],
            guild_id=int(row["guild_id"]),
            channel_id=int(row["channel_id"]),
            requester_id=int(row["requester_id"]),
            plan_hash=row["plan_hash"],
            plan=plan,
            summary=row["summary"],
            affected_resources=json.loads(row["affected_resources"] or "[]"),
            status=ApprovalStatus(row["status"]),
            approved_by=int(row["approved_by"]) if row["approved_by"] else None,
            created_at=datetime.fromisoformat(row["created_at"]),
            expires_at=datetime.fromisoformat(row["expires_at"]),
            resolved_at=datetime.fromisoformat(row["resolved_at"]) if row["resolved_at"] else None,
        )

    @staticmethod
    def build_approval_embed(req: ApprovalRequest) -> discord.Embed:
        """Build a transparent Discord embed detailing exact actions, affected resources, and expiry."""
        risk_colors = {
            RiskLevel.MEDIUM: 0xF59E0B,
            RiskLevel.HIGH: 0xEF4444,
            RiskLevel.CRITICAL: 0x991B1B,
        }
        color = risk_colors.get(req.plan.max_risk, 0xF59E0B)
        embed = discord.Embed(
            title=f"{ZWARNING} Confirmation Required — Xypher AI Agent",
            description=req.summary[:2000],
            color=color,
            timestamp=req.created_at,
        )

        step_lines = []
        for s in req.plan.steps[:12]:
            step_lines.append(f"{ARROWRED} `{s.step_index + 1}.` **[{s.risk_level.value.upper()}]** {sanitize_untrusted_text(s.description, 160)}")
        if len(req.plan.steps) > 12:
            step_lines.append(f"*...and {len(req.plan.steps) - 12} more step(s)*")

        embed.add_field(
            name=f"{INDEX} Proposed Plan ({len(req.plan.steps)} operation(s))",
            value="\n".join(step_lines) or "No steps",
            inline=False,
        )

        if req.affected_resources:
            res_lines = [
                f"{ARROWRED} `{r.get('type', 'resource')}` **{sanitize_untrusted_text(r.get('name', 'unknown'), 60)}** (`{r.get('id', 'n/a')}`)"
                for r in req.affected_resources[:12]
            ]
            if len(req.affected_resources) > 12:
                res_lines.append(f"*...+{len(req.affected_resources) - 12} more resource(s)*")
            embed.add_field(name=f"{ZMODULE} Affected Resources", value="\n".join(res_lines), inline=False)

        exp_ts = int(req.expires_at.timestamp())
        embed.add_field(name=f"{ZHUMAN} Requested By", value=f"<@{req.requester_id}> (`{req.requester_id}`)", inline=True)
        embed.add_field(name=f"{TIME} Expires", value=f"<t:{exp_ts}:R>", inline=True)
        embed.set_footer(text=f"Approval ID: {req.approval_id} • Plan Hash: {req.plan_hash[:12]}")
        return embed


class ApprovalView(discord.ui.View):
    """Interactive Discord Approve / Cancel buttons bound to a specific ApprovalRequest."""

    def __init__(
        self,
        approval: ApprovalRequest,
        on_approve: Callable[[discord.Interaction, str], Awaitable[None]],
        on_cancel: Callable[[discord.Interaction, str], Awaitable[None]],
        timeout: float = 300.0,
    ):
        super().__init__(timeout=timeout)
        self.approval = approval
        self._on_approve = on_approve
        self._on_cancel = on_cancel
        self.message: Optional[discord.Message] = None

    def _disable_all(self) -> None:
        for child in self.children:
            if isinstance(child, discord.ui.Button):
                child.disabled = True

    @discord.ui.button(label="Approve & Execute", style=discord.ButtonStyle.success, emoji=discord.PartialEmoji.from_str(TICK))
    async def approve_button(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        self._disable_all()
        await self._on_approve(interaction, self.approval.approval_id)

    @discord.ui.button(label="Cancel", style=discord.ButtonStyle.danger, emoji=discord.PartialEmoji.from_str(CROSS))
    async def cancel_button(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        self._disable_all()
        await self._on_cancel(interaction, self.approval.approval_id)

    async def on_timeout(self) -> None:
        self._disable_all()
        if self.message:
            try:
                await self.message.edit(view=self)
            except Exception:
                pass


class ApprovalLayoutView(discord.ui.LayoutView):
    """Native Components V2 confirmation card with explicit approve/cancel controls."""

    def __init__(
        self,
        approval: ApprovalRequest,
        on_approve: Callable[[discord.Interaction, str], Awaitable[None]],
        on_cancel: Callable[[discord.Interaction, str], Awaitable[None]],
        timeout: float = 300.0,
    ):
        from utils.cv2 import add_container_groups, create_container

        super().__init__(timeout=timeout)
        self.approval = approval
        self._on_approve = on_approve
        self._on_cancel = on_cancel
        self.message: Optional[discord.Message] = None
        risk_colors = {
            RiskLevel.MEDIUM: 0xFEE75C,
            RiskLevel.HIGH: 0xED4245,
            RiskLevel.CRITICAL: 0x991B1B,
        }
        accent = risk_colors.get(approval.plan.max_risk, 0xFEE75C)
        header = f"## ⚠️ Confirmation Required — Xypher AI Agent"
        plan_lines = []
        for step in approval.plan.steps[:12]:
            plan_lines.append(
                f"{ARROWRED} `{step.step_index + 1}.` **[{step.risk_level.value.upper()}]** "
                f"{sanitize_untrusted_text(step.description, 160)}"
            )
        if len(approval.plan.steps) > 12:
            plan_lines.append(f"…and {len(approval.plan.steps) - 12} more step(s)")
        expires_at = int(approval.expires_at.timestamp())
        sections: List[discord.ui.Item[Any] | str] = [
            discord.ui.TextDisplay(header),
            discord.ui.Separator(visible=True),
            discord.ui.TextDisplay(sanitize_untrusted_text(approval.summary, 3500)),
            discord.ui.Separator(visible=True),
            discord.ui.TextDisplay(
                f"**{INDEX} Proposed plan ({len(approval.plan.steps)} operation(s))**\n"
                + ("\n".join(plan_lines) or "No steps")
            ),
        ]
        if approval.affected_resources:
            resource_lines = [
                f"{ARROWRED} `{resource.get('type', 'resource')}` "
                f"**{sanitize_untrusted_text(resource.get('name', 'unknown'), 60)}** "
                f"(`{resource.get('id', 'n/a')}`)"
                for resource in approval.affected_resources[:12]
            ]
            if len(approval.affected_resources) > 12:
                resource_lines.append(f"…and {len(approval.affected_resources) - 12} more resource(s)")
            sections.extend((
                discord.ui.Separator(visible=True),
                discord.ui.TextDisplay(f"**{ZMODULE} Affected resources**\n" + "\n".join(resource_lines)),
            ))
        sections.extend((
            discord.ui.Separator(visible=True),
            discord.ui.TextDisplay(
                f"**{ZHUMAN} Requested by** <@{approval.requester_id}> (`{approval.requester_id}`)\n"
                f"**{TIME} Expires** <t:{expires_at}:R>\n"
                f"-# Approval ID: `{approval.approval_id}` · Plan hash: `{approval.plan_hash[:12]}`"
            ),
        ))
        add_container_groups(self, sections, accent_color=accent)

        suffix = uuid.uuid4().hex[:10]
        self.approve_button = discord.ui.Button(
            label="Approve & Execute",
            style=discord.ButtonStyle.success,
            emoji=discord.PartialEmoji.from_str(TICK),
            custom_id=f"approval:{approval.approval_id}:{suffix}:approve",
        )
        self.cancel_button = discord.ui.Button(
            label="Cancel",
            style=discord.ButtonStyle.danger,
            emoji=discord.PartialEmoji.from_str(CROSS),
            custom_id=f"approval:{approval.approval_id}:{suffix}:cancel",
        )
        self.approve_button.callback = self._approve
        self.cancel_button.callback = self._cancel
        controls = create_container(
            discord.ui.TextDisplay("## Choose an action"),
            discord.ui.ActionRow(self.approve_button, self.cancel_button),
            accent_color=accent,
        )
        self.add_item(controls)

    def _disable_all(self) -> None:
        self.approve_button.disabled = True
        self.cancel_button.disabled = True

    async def _acknowledge_and_disable(self, interaction: discord.Interaction) -> None:
        self._disable_all()
        await interaction.response.defer()
        if interaction.message:
            try:
                await interaction.message.edit(view=self)
            except (discord.NotFound, discord.HTTPException):
                pass

    async def _approve(self, interaction: discord.Interaction) -> None:
        await self._acknowledge_and_disable(interaction)
        await self._on_approve(interaction, self.approval.approval_id)

    async def _cancel(self, interaction: discord.Interaction) -> None:
        await self._acknowledge_and_disable(interaction)
        await self._on_cancel(interaction, self.approval.approval_id)

    async def on_timeout(self) -> None:
        self._disable_all()
        if self.message:
            try:
                await self.message.edit(view=self)
            except (discord.NotFound, discord.HTTPException):
                pass
