# ╔══════════════════════════════════════════════════════════════════╗
# ║   Xypher AI Agent V2 — Audit Logging & Operation Rollback        ║
# ║   © 2026 ShadowGamerIND — MIT License                            ║
# ╚══════════════════════════════════════════════════════════════════╝

from __future__ import annotations

import json
import logging
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

import discord

from .database import AgentDatabase
from .models import OperationRecord, RiskLevel, ToolResult
from .permissions import PermissionChecker
from .security import redact_secrets

logger = logging.getLogger("xypher.ai_agent.audit")


class AuditLogger:
    """Immutable security and execution audit log backed by SQLite."""

    def __init__(self, database: AgentDatabase):
        self.db = database

    async def log(
        self,
        guild_id: int,
        user_id: int,
        action: str,
        risk_level: RiskLevel | str,
        status: str,
        details: Optional[Dict[str, Any]] = None,
    ) -> None:
        conn = await self.db.conn()
        risk_str = risk_level.value if isinstance(risk_level, RiskLevel) else str(risk_level)
        safe_details = redact_secrets(json.dumps(details or {}, default=str))
        now_iso = datetime.now(timezone.utc).isoformat()
        await conn.execute(
            """
            INSERT INTO agent_audit_log (guild_id, user_id, action, risk_level, status, details, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (guild_id, user_id, action, risk_str, status, safe_details, now_iso),
        )
        await conn.commit()

    async def list_logs(self, guild_id: int, limit: int = 50) -> List[Dict[str, Any]]:
        conn = await self.db.conn()
        async with conn.execute(
            """
            SELECT id, guild_id, user_id, action, risk_level, status, details, created_at
            FROM agent_audit_log
            WHERE guild_id = ?
            ORDER BY id DESC LIMIT ?
            """,
            (guild_id, max(1, min(limit, 200))),
        ) as cur:
            rows = await cur.fetchall()
        results = []
        for row in rows:
            try:
                parsed_details = json.loads(row["details"] or "{}")
            except json.JSONDecodeError:
                parsed_details = {"raw": row["details"]}
            results.append(
                {
                    "id": row["id"],
                    "guild_id": str(row["guild_id"]),
                    "user_id": str(row["user_id"]),
                    "action": row["action"],
                    "risk_level": row["risk_level"],
                    "status": row["status"],
                    "details": parsed_details,
                    "created_at": row["created_at"],
                }
            )
        return results


class OperationHistoryManager:
    """Records all mutating operations and executes safe rollbacks for reversible actions."""

    def __init__(self, database: AgentDatabase, audit_logger: Optional[AuditLogger] = None):
        self.db = database
        self.audit = audit_logger

    async def record_operation(
        self,
        plan_id: str,
        guild_id: int,
        user_id: int,
        result: ToolResult,
        approval_id: Optional[str] = None,
    ) -> str:
        op_id = f"op_{uuid.uuid4().hex[:12]}"
        now_iso = datetime.now(timezone.utc).isoformat()
        conn = await self.db.conn()
        await conn.execute(
            """
            INSERT INTO agent_operation_history (
                operation_id, plan_id, guild_id, user_id, tool_name,
                target_ids, previous_state, new_state, reversible, rolled_back,
                approval_id, status, result_summary, error, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?, ?, ?, ?)
            """,
            (
                op_id,
                plan_id,
                guild_id,
                user_id,
                result.tool_name,
                json.dumps([int(i) for i in result.target_ids]),
                json.dumps(result.previous_state, default=str) if result.previous_state is not None else None,
                json.dumps(result.new_state, default=str) if result.new_state is not None else None,
                1 if result.reversible else 0,
                approval_id,
                result.status.value,
                redact_secrets(result.summary),
                redact_secrets(result.error) if result.error else None,
                now_iso,
            ),
        )
        await conn.commit()
        result.operation_id = op_id
        return op_id

    async def get_operation(self, guild_id: int, operation_id: str) -> Optional[OperationRecord]:
        conn = await self.db.conn()
        async with conn.execute(
            "SELECT * FROM agent_operation_history WHERE guild_id = ? AND operation_id = ?",
            (guild_id, operation_id),
        ) as cur:
            row = await cur.fetchone()
        return self._row_to_record(row) if row else None

    async def get_latest_operation(self, guild_id: int, only_reversible: bool = False) -> Optional[OperationRecord]:
        conn = await self.db.conn()
        sql = "SELECT * FROM agent_operation_history WHERE guild_id = ? AND status = 'success' AND rolled_back = 0"
        if only_reversible:
            sql += " AND reversible = 1"
        sql += " ORDER BY created_at DESC LIMIT 1"
        async with conn.execute(sql, (guild_id,)) as cur:
            row = await cur.fetchone()
        return self._row_to_record(row) if row else None

    async def list_operations(self, guild_id: int, limit: int = 20) -> List[OperationRecord]:
        conn = await self.db.conn()
        async with conn.execute(
            """
            SELECT * FROM agent_operation_history
            WHERE guild_id = ?
            ORDER BY created_at DESC LIMIT ?
            """,
            (guild_id, max(1, min(limit, 100))),
        ) as cur:
            rows = await cur.fetchall()
        return [self._row_to_record(r) for r in rows]

    async def mark_rolled_back(self, operation_id: str) -> None:
        conn = await self.db.conn()
        await conn.execute(
            "UPDATE agent_operation_history SET rolled_back = 1 WHERE operation_id = ?",
            (operation_id,),
        )
        await conn.commit()

    async def rollback_operation(
        self,
        guild: Any,
        actor: Any,
        operation_id: Optional[str] = None,
    ) -> Tuple[bool, str, Optional[OperationRecord]]:
        """Safely rollback a recorded operation if reversible and authorized."""
        record = (
            await self.get_operation(guild.id, operation_id)
            if operation_id
            else await self.get_latest_operation(guild.id, only_reversible=False)
        )
        if not record:
            return False, "No matching operation found in this server's history.", None

        if record.guild_id != guild.id:
            return False, "Security violation: cannot rollback an operation from another server.", None

        if record.rolled_back:
            return False, f"Operation `{record.operation_id}` (`{record.tool_name}`) was already rolled back.", record

        if not record.reversible:
            return (
                False,
                f"Operation `{record.operation_id}` (`{record.tool_name}`) is irreversible and cannot be safely undone.",
                record,
            )

        tool = record.tool_name
        prev = record.previous_state or {}
        reason = f"Xypher AI Agent rollback of {record.operation_id} by {actor}"

        try:
            ok, msg = await self._execute_rollback(guild, actor, record, tool, prev, reason)
        except discord.Forbidden as exc:
            ok, msg = False, f"Discord permission denied while rolling back `{tool}`: {exc}"
        except discord.HTTPException as exc:
            ok, msg = False, f"Discord API error while rolling back `{tool}`: {exc}"
        except Exception as exc:
            logger.exception("Rollback failed for %s", record.operation_id)
            ok, msg = False, f"Rollback failed: {exc}"

        if ok:
            await self.mark_rolled_back(record.operation_id)
            record.rolled_back = True

        if self.audit:
            await self.audit.log(
                guild_id=guild.id,
                user_id=actor.id,
                action=f"rollback:{tool}",
                risk_level=RiskLevel.MEDIUM,
                status="success" if ok else "failed",
                details={"operation_id": record.operation_id, "message": msg},
            )
        return ok, msg, record

    async def _execute_rollback(
        self,
        guild: Any,
        actor: Any,
        record: OperationRecord,
        tool: str,
        prev: Dict[str, Any],
        reason: str,
    ) -> Tuple[bool, str]:
        # Channel rename / edit / move
        if tool in ("rename_channel", "edit_channel", "move_channel"):
            ok, missing = PermissionChecker.has_guild_permissions(actor, guild, ["manage_channels"])
            if not ok:
                return False, f"You need `{', '.join(missing)}` permission to rollback this channel operation."
            if not record.target_ids:
                return False, "Missing target channel ID in operation history."
            ch = guild.get_channel(record.target_ids[0])
            if not ch:
                return False, f"Channel `{record.target_ids[0]}` no longer exists."
            kwargs: Dict[str, Any] = {"reason": reason}
            if "name" in prev:
                kwargs["name"] = prev["name"]
            if "topic" in prev and hasattr(ch, "topic"):
                kwargs["topic"] = prev["topic"]
            if "slowmode_delay" in prev and hasattr(ch, "slowmode_delay"):
                kwargs["slowmode_delay"] = prev["slowmode_delay"]
            if "nsfw" in prev and hasattr(ch, "nsfw"):
                kwargs["nsfw"] = prev["nsfw"]
            if "position" in prev:
                kwargs["position"] = prev["position"]
            if "category_id" in prev:
                cat_id = prev["category_id"]
                kwargs["category"] = guild.get_channel(int(cat_id)) if cat_id else None
            await ch.edit(**kwargs)
            return True, f"Restored channel `{ch.name}` (`{ch.id}`) to its previous configuration."

        # Category rename
        if tool == "rename_category":
            ok, missing = PermissionChecker.has_guild_permissions(actor, guild, ["manage_channels"])
            if not ok:
                return False, f"You need `{', '.join(missing)}` permission to rollback this category rename."
            cat = guild.get_channel(record.target_ids[0]) if record.target_ids else None
            if not cat:
                return False, "Target category no longer exists."
            await cat.edit(name=prev["name"], reason=reason)
            return True, f"Restored category name to `{prev['name']}` (`{cat.id}`)."

        # Bulk channel move / reorder / reorganize
        if tool in ("move_channels_to_category", "reorder_channels", "reorganize_category"):
            ok, missing = PermissionChecker.has_guild_permissions(actor, guild, ["manage_channels"])
            if not ok:
                return False, f"You need `{', '.join(missing)}` permission to rollback channel organization."
            restored = 0
            for entry in prev.get("channels", []):
                ch = guild.get_channel(int(entry["id"]))
                if not ch:
                    continue
                kwargs = {"reason": reason}
                if "category_id" in entry:
                    kwargs["category"] = guild.get_channel(int(entry["category_id"])) if entry["category_id"] else None
                if "position" in entry:
                    kwargs["position"] = int(entry["position"])
                if "name" in entry:
                    kwargs["name"] = entry["name"]
                await ch.edit(**kwargs)
                restored += 1
            return True, f"Restored previous layout for {restored} channel(s)."

        # Channel / category creation -> delete created resource(s)
        if tool in ("create_channel", "clone_channel", "create_category", "bulk_create_channels", "clone_category_layout"):
            ok, missing = PermissionChecker.has_guild_permissions(actor, guild, ["manage_channels"])
            if not ok:
                return False, f"You need `{', '.join(missing)}` permission to undo channel/category creation."
            deleted = 0
            for tid in reversed(record.target_ids):
                ch = guild.get_channel(tid)
                if ch:
                    await ch.delete(reason=reason)
                    deleted += 1
            return True, f"Removed {deleted} resource(s) created by `{tool}`."

        # Channel deletion -> recreate from captured metadata (with clear caveat)
        if tool == "delete_channel":
            ok, missing = PermissionChecker.has_guild_permissions(actor, guild, ["manage_channels"])
            if not ok:
                return False, f"You need `{', '.join(missing)}` permission to recreate deleted channel."
            if not prev or not prev.get("name"):
                return False, "Insufficient metadata stored to recreate the deleted channel."
            cat = guild.get_channel(int(prev["category_id"])) if prev.get("category_id") else None
            ch_type = (prev.get("type") or "text").lower()
            if ch_type == "voice":
                recreated = await guild.create_voice_channel(name=prev["name"], category=cat, reason=reason)
            elif ch_type == "forum":
                recreated = await guild.create_forum(name=prev["name"], category=cat, reason=reason)
            else:
                recreated = await guild.create_text_channel(
                    name=prev["name"],
                    category=cat,
                    topic=prev.get("topic"),
                    slowmode_delay=prev.get("slowmode_delay") or 0,
                    nsfw=bool(prev.get("nsfw", False)),
                    reason=reason,
                )
            return (
                True,
                f"Recreated channel `#{recreated.name}` (new ID `{recreated.id}`). "
                "Note: Discord cannot restore previous message history or original channel ID.",
            )

        # Role creation -> delete role
        if tool == "create_role":
            ok, missing = PermissionChecker.has_guild_permissions(actor, guild, ["manage_roles"])
            if not ok:
                return False, f"You need `{', '.join(missing)}` permission to undo role creation."
            role = guild.get_role(record.target_ids[0]) if record.target_ids else None
            if not role:
                return False, "Created role no longer exists."
            hier = PermissionChecker.check_role_hierarchy(guild, actor, role, "delete role")
            if not hier.allowed:
                return False, hier.reason or "Hierarchy check failed."
            await role.delete(reason=reason)
            return True, f"Deleted role `{role.name}` created by `{record.operation_id}`."

        # Role edit / move position
        if tool in ("edit_role", "move_role_position"):
            ok, missing = PermissionChecker.has_guild_permissions(actor, guild, ["manage_roles"])
            if not ok:
                return False, f"You need `{', '.join(missing)}` permission to rollback role edit."
            role = guild.get_role(record.target_ids[0]) if record.target_ids else None
            if not role:
                return False, "Target role no longer exists."
            hier = PermissionChecker.check_role_hierarchy(guild, actor, role, "restore role")
            if not hier.allowed:
                return False, hier.reason or "Hierarchy check failed."
            kwargs = {"reason": reason}
            if "name" in prev:
                kwargs["name"] = prev["name"]
            if "color" in prev:
                kwargs["colour"] = discord.Colour(int(prev["color"]))
            if "hoist" in prev:
                kwargs["hoist"] = bool(prev["hoist"])
            if "mentionable" in prev:
                kwargs["mentionable"] = bool(prev["mentionable"])
            if "permissions_value" in prev:
                kwargs["permissions"] = discord.Permissions(int(prev["permissions_value"]))
            if "position" in prev:
                kwargs["position"] = int(prev["position"])
            await role.edit(**kwargs)
            return True, f"Restored role `{role.name}` (`{role.id}`) to its previous configuration."

        # Role assign / remove
        if tool in ("assign_role", "remove_role"):
            ok, missing = PermissionChecker.has_guild_permissions(actor, guild, ["manage_roles"])
            if not ok:
                return False, f"You need `{', '.join(missing)}` permission to rollback role assignment."
            member = guild.get_member(int(prev["member_id"])) if prev.get("member_id") else None
            role = guild.get_role(int(prev["role_id"])) if prev.get("role_id") else None
            if not member or not role:
                return False, "Member or role no longer exists in this server."
            hier = PermissionChecker.check_role_hierarchy(guild, actor, role, "modify role membership")
            if not hier.allowed:
                return False, hier.reason or "Hierarchy check failed."
            if tool == "assign_role":
                await member.remove_roles(role, reason=reason)
                return True, f"Removed role `{role.name}` from `{member}`."
            await member.add_roles(role, reason=reason)
            return True, f"Re-assigned role `{role.name}` to `{member}`."

        # Channel permission overwrites
        if tool in ("set_channel_permissions", "reset_channel_permissions", "configure_channel_visibility"):
            ok, missing = PermissionChecker.has_guild_permissions(actor, guild, ["manage_channels", "manage_roles"])
            if not ok:
                return False, f"You need `{', '.join(missing)}` permission to rollback permission overwrites."
            ch = guild.get_channel(record.target_ids[0]) if record.target_ids else None
            if not ch:
                return False, "Target channel/category no longer exists."
            restored = 0
            for entry in prev.get("overwrites", []):
                target = (
                    guild.get_role(int(entry["target_id"]))
                    if entry["target_type"] == "role"
                    else guild.get_member(int(entry["target_id"]))
                )
                if not target:
                    continue
                if entry.get("existed"):
                    ow = discord.PermissionOverwrite.from_pair(
                        discord.Permissions(int(entry["allow"])),
                        discord.Permissions(int(entry["deny"])),
                    )
                    await ch.set_permissions(target, overwrite=ow, reason=reason)
                else:
                    await ch.set_permissions(target, overwrite=None, reason=reason)
                restored += 1
            return True, f"Restored {restored} permission overwrite(s) on `{ch.name}`."

        # Pin / unpin
        if tool in ("pin_message", "unpin_message"):
            ok, missing = PermissionChecker.has_guild_permissions(actor, guild, ["manage_messages"])
            if not ok:
                return False, f"You need `{', '.join(missing)}` permission to rollback pin action."
            ch = guild.get_channel(int(prev["channel_id"])) if prev.get("channel_id") else None
            if not ch:
                return False, "Channel no longer exists."
            msg = await ch.fetch_message(int(prev["message_id"]))
            if tool == "pin_message":
                await msg.unpin(reason=reason)
                return True, f"Unpinned message `{msg.id}`."
            await msg.pin(reason=reason)
            return True, f"Re-pinned message `{msg.id}`."

        # Nickname change
        if tool == "edit_member_nickname":
            ok, missing = PermissionChecker.has_guild_permissions(actor, guild, ["manage_nicknames"])
            if not ok:
                return False, f"You need `{', '.join(missing)}` permission to restore nickname."
            member = guild.get_member(record.target_ids[0]) if record.target_ids else None
            if not member:
                return False, "Member is no longer in this server."
            await member.edit(nick=prev.get("nick"), reason=reason)
            return True, f"Restored nickname of `{member}` to `{prev.get('nick') or member.name}`."

        # Ban -> unban
        if tool == "ban_member":
            ok, missing = PermissionChecker.has_guild_permissions(actor, guild, ["ban_members"])
            if not ok:
                return False, f"You need `{', '.join(missing)}` permission to unban."
            if not record.target_ids:
                return False, "Missing banned user ID."
            await guild.unban(discord.Object(id=record.target_ids[0]), reason=reason)
            return True, f"Unbanned user ID `{record.target_ids[0]}`."

        # Timeout -> remove timeout
        if tool == "timeout_member":
            ok, missing = PermissionChecker.has_guild_permissions(actor, guild, ["moderate_members"])
            if not ok:
                return False, f"You need `{', '.join(missing)}` permission to remove timeout."
            member = guild.get_member(record.target_ids[0]) if record.target_ids else None
            if not member:
                return False, "Member is no longer in this server."
            await member.edit(timed_out_until=None, reason=reason)
            return True, f"Removed timeout from `{member}`."

        return False, f"Rollback is not supported for operation type `{tool}`."

    @staticmethod
    def _row_to_record(row: Any) -> OperationRecord:
        return OperationRecord(
            operation_id=row["operation_id"],
            plan_id=row["plan_id"],
            guild_id=int(row["guild_id"]),
            user_id=int(row["user_id"]),
            tool_name=row["tool_name"],
            target_ids=[int(i) for i in json.loads(row["target_ids"] or "[]")],
            previous_state=json.loads(row["previous_state"]) if row["previous_state"] else None,
            new_state=json.loads(row["new_state"]) if row["new_state"] else None,
            reversible=bool(row["reversible"]),
            rolled_back=bool(row["rolled_back"]),
            approval_id=row["approval_id"],
            status=row["status"],
            result_summary=row["result_summary"],
            error=row["error"],
            created_at=row["created_at"],
        )
