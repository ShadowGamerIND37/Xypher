# ╔══════════════════════════════════════════════════════════════════╗
# ║   Xypher AI Agent V2 — Moderation Tools (Integrated w/ Warn Cog) ║
# ║   © 2026 ShadowGamerIND — MIT License                            ║
# ╚══════════════════════════════════════════════════════════════════╝

from __future__ import annotations

import os
from datetime import timedelta
from pathlib import Path
from typing import Any, Dict, List

import aiosqlite
import discord

from ..models import RiskLevel, StepStatus, ToolContext, ToolDefinition, ToolResult
from ..permissions import PermissionChecker
from ..tool_registry import ToolRegistry


def _warn_db_path() -> str:
    if os.path.exists("db/warn.db") or os.path.isdir("db"):
        return "db/warn.db"
    return str(Path(__file__).resolve().parent.parent.parent / "db" / "warn.db")


async def _add_warn_integrated(ctx: ToolContext, guild_id: int, user_id: int) -> int:
    """Reuse Xypher's existing Warn cog when loaded, otherwise use the exact same db/warn.db schema."""
    warn_cog = ctx.bot.get_cog("Warn") if ctx.bot and hasattr(ctx.bot, "get_cog") else None
    if warn_cog and hasattr(warn_cog, "add_warn") and hasattr(warn_cog, "get_total_warns"):
        await warn_cog.add_warn(guild_id, user_id)
        return int(await warn_cog.get_total_warns(guild_id, user_id))

    db_path = _warn_db_path()
    os.makedirs(os.path.dirname(db_path) or ".", exist_ok=True)
    async with aiosqlite.connect(db_path) as db:
        await db.execute(
            "CREATE TABLE IF NOT EXISTS warns (guild_id INTEGER, user_id INTEGER, warns INTEGER, PRIMARY KEY (guild_id, user_id))"
        )
        await db.execute("INSERT OR IGNORE INTO warns (guild_id, user_id, warns) VALUES (?, ?, 0)", (guild_id, user_id))
        await db.execute("UPDATE warns SET warns = warns + 1 WHERE guild_id = ? AND user_id = ?", (guild_id, user_id))
        await db.commit()
        async with db.execute("SELECT warns FROM warns WHERE guild_id = ? AND user_id = ?", (guild_id, user_id)) as cur:
            row = await cur.fetchone()
            return int(row[0]) if row else 1


async def _get_warns_integrated(ctx: ToolContext, guild_id: int, user_id: int) -> int:
    warn_cog = ctx.bot.get_cog("Warn") if ctx.bot and hasattr(ctx.bot, "get_cog") else None
    if warn_cog and hasattr(warn_cog, "get_total_warns"):
        return int(await warn_cog.get_total_warns(guild_id, user_id))

    db_path = _warn_db_path()
    if not os.path.exists(db_path):
        return 0
    async with aiosqlite.connect(db_path) as db:
        await db.execute(
            "CREATE TABLE IF NOT EXISTS warns (guild_id INTEGER, user_id INTEGER, warns INTEGER, PRIMARY KEY (guild_id, user_id))"
        )
        async with db.execute("SELECT warns FROM warns WHERE guild_id = ? AND user_id = ?", (guild_id, user_id)) as cur:
            row = await cur.fetchone()
            return int(row[0]) if row else 0


async def _reset_warns_integrated(ctx: ToolContext, guild_id: int, user_id: int) -> None:
    warn_cog = ctx.bot.get_cog("Warn") if ctx.bot and hasattr(ctx.bot, "get_cog") else None
    if warn_cog and hasattr(warn_cog, "reset_warns"):
        await warn_cog.reset_warns(guild_id, user_id)
        return

    db_path = _warn_db_path()
    if not os.path.exists(db_path):
        return
    async with aiosqlite.connect(db_path) as db:
        await db.execute("UPDATE warns SET warns = 0 WHERE guild_id = ? AND user_id = ?", (guild_id, user_id))
        await db.commit()


async def kick_member(ctx: ToolContext, args: Dict[str, Any]) -> ToolResult:
    member = ctx.guild.get_member(int(args["member_id"]))
    hier = PermissionChecker.check_member_hierarchy(ctx.guild, ctx.author, member, "kick")
    if not hier.allowed:
        return ToolResult(tool_name="kick_member", success=False, summary=hier.reason or "Denied", error=hier.reason, status=StepStatus.DENIED)

    reason = str(args.get("reason") or "No reason provided")[:300]
    await member.kick(reason=f"Xypher AI Agent kick by {ctx.author}: {reason}")
    return ToolResult(
        tool_name="kick_member",
        success=True,
        summary=f"Kicked member `{member}` (`{member.id}`). Reason: {reason}",
        data={"member_id": str(member.id), "reason": reason},
        target_ids=[member.id],
        reversible=False,
        verified=True,
    )


async def ban_member(ctx: ToolContext, args: Dict[str, Any]) -> ToolResult:
    uid = int(args["user_id"])
    member = ctx.guild.get_member(uid)
    if member is not None:
        hier = PermissionChecker.check_member_hierarchy(ctx.guild, ctx.author, member, "ban")
        if not hier.allowed:
            return ToolResult(tool_name="ban_member", success=False, summary=hier.reason or "Denied", error=hier.reason, status=StepStatus.DENIED)
        target = member
    else:
        target = discord.Object(id=uid)

    reason = str(args.get("reason") or "No reason provided")[:300]
    del_seconds = max(0, min(int(args.get("delete_message_seconds") or 0), 604800))
    await ctx.guild.ban(
        target,
        reason=f"Xypher AI Agent ban by {ctx.author}: {reason}",
        delete_message_seconds=del_seconds,
    )
    return ToolResult(
        tool_name="ban_member",
        success=True,
        summary=f"Banned user `{member or uid}` (`{uid}`). Reason: {reason}",
        data={"user_id": str(uid), "reason": reason},
        target_ids=[uid],
        reversible=True,  # Can be unbanned
        verified=True,
    )


async def unban_member(ctx: ToolContext, args: Dict[str, Any]) -> ToolResult:
    uid = int(args["user_id"])
    reason = str(args.get("reason") or "No reason provided")[:300]
    await ctx.guild.unban(discord.Object(id=uid), reason=f"Xypher AI Agent unban by {ctx.author}: {reason}")
    return ToolResult(
        tool_name="unban_member",
        success=True,
        summary=f"Unbanned user ID `{uid}`.",
        data={"user_id": str(uid), "reason": reason},
        target_ids=[uid],
        reversible=False,
        verified=True,
    )


async def timeout_member(ctx: ToolContext, args: Dict[str, Any]) -> ToolResult:
    member = ctx.guild.get_member(int(args["member_id"]))
    hier = PermissionChecker.check_member_hierarchy(ctx.guild, ctx.author, member, "timeout")
    if not hier.allowed:
        return ToolResult(tool_name="timeout_member", success=False, summary=hier.reason or "Denied", error=hier.reason, status=StepStatus.DENIED)

    minutes = max(1, min(int(args["duration_minutes"]), 40320))  # Max 28 days
    reason = str(args.get("reason") or "No reason provided")[:300]
    until = discord.utils.utcnow() + timedelta(minutes=minutes)
    await member.edit(timed_out_until=until, reason=f"Xypher AI Agent timeout by {ctx.author}: {reason}")

    return ToolResult(
        tool_name="timeout_member",
        success=True,
        summary=f"Timed out `{member}` (`{member.id}`) for {minutes} minute(s). Reason: {reason}",
        data={"member_id": str(member.id), "duration_minutes": minutes, "until": until.isoformat()},
        target_ids=[member.id],
        previous_state={"timed_out_until": None},
        new_state={"timed_out_until": until.isoformat()},
        reversible=True,
        verified=True,
    )


async def remove_timeout(ctx: ToolContext, args: Dict[str, Any]) -> ToolResult:
    member = ctx.guild.get_member(int(args["member_id"]))
    hier = PermissionChecker.check_member_hierarchy(ctx.guild, ctx.author, member, "remove timeout from")
    if not hier.allowed:
        return ToolResult(tool_name="remove_timeout", success=False, summary=hier.reason or "Denied", error=hier.reason, status=StepStatus.DENIED)

    reason = str(args.get("reason") or "Timeout removed")[:300]
    await member.edit(timed_out_until=None, reason=f"Xypher AI Agent remove timeout by {ctx.author}: {reason}")
    return ToolResult(
        tool_name="remove_timeout",
        success=True,
        summary=f"Removed timeout from `{member}` (`{member.id}`).",
        data={"member_id": str(member.id)},
        target_ids=[member.id],
        reversible=False,
        verified=True,
    )


async def warn_member(ctx: ToolContext, args: Dict[str, Any]) -> ToolResult:
    member = ctx.guild.get_member(int(args["member_id"]))
    hier = PermissionChecker.check_member_hierarchy(ctx.guild, ctx.author, member, "warn")
    if not hier.allowed:
        return ToolResult(tool_name="warn_member", success=False, summary=hier.reason or "Denied", error=hier.reason, status=StepStatus.DENIED)

    reason = str(args.get("reason") or "No reason provided")[:300]
    total_warns = await _add_warn_integrated(ctx, ctx.guild.id, member.id)
    return ToolResult(
        tool_name="warn_member",
        success=True,
        summary=f"Warned `{member}` (`{member.id}`). Total warnings: {total_warns}. Reason: {reason}",
        data={"member_id": str(member.id), "total_warnings": total_warns, "reason": reason},
        target_ids=[member.id],
        reversible=False,
        verified=True,
    )


async def clear_warnings(ctx: ToolContext, args: Dict[str, Any]) -> ToolResult:
    member = ctx.guild.get_member(int(args["member_id"]))
    if member is not None:
        hier = PermissionChecker.check_member_hierarchy(ctx.guild, ctx.author, member, "clear warnings for")
        if not hier.allowed:
            return ToolResult(tool_name="clear_warnings", success=False, summary=hier.reason or "Denied", error=hier.reason, status=StepStatus.DENIED)
    uid = int(args["member_id"])
    prev_count = await _get_warns_integrated(ctx, ctx.guild.id, uid)
    await _reset_warns_integrated(ctx, ctx.guild.id, uid)
    return ToolResult(
        tool_name="clear_warnings",
        success=True,
        summary=f"Cleared warnings for user `{uid}` (previous count: {prev_count}).",
        data={"user_id": str(uid), "previous_warnings": prev_count, "current_warnings": 0},
        target_ids=[uid],
        reversible=False,
        verified=True,
    )


async def get_moderation_history(ctx: ToolContext, args: Dict[str, Any]) -> ToolResult:
    uid = int(args["user_id"])
    warns = await _get_warns_integrated(ctx, ctx.guild.id, uid)
    member = ctx.guild.get_member(uid)
    timed_out = bool(member and hasattr(member, "is_timed_out") and member.is_timed_out())

    agent_ops: List[Dict[str, Any]] = []
    if ctx.history_manager:
        recent = await ctx.history_manager.list_operations(ctx.guild.id, limit=30)
        for op in recent:
            if uid in op.target_ids:
                agent_ops.append(
                    {
                        "operation_id": op.operation_id,
                        "tool": op.tool_name,
                        "summary": op.result_summary,
                        "created_at": op.created_at,
                    }
                )

    return ToolResult(
        tool_name="get_moderation_history",
        success=True,
        summary=f"User `{uid}` has {warns} warning(s), timed_out={timed_out}, {len(agent_ops)} agent moderation record(s).",
        data={
            "user_id": str(uid),
            "in_server": member is not None,
            "warnings": warns,
            "timed_out": timed_out,
            "recent_agent_actions": agent_ops[:10],
        },
        target_ids=[uid],
        verified=True,
    )


def register_moderation_tools(registry: ToolRegistry) -> None:
    registry.register(
        ToolDefinition(
            name="kick_member",
            description="Kick a member from the server (destructive — requires confirmation).",
            category="moderation",
            parameters={
                "type": "object",
                "properties": {
                    "member_id": {"type": "string", "x-snowflake": True},
                    "reason": {"type": "string", "maxLength": 300},
                },
                "required": ["member_id"],
            },
            handler=kick_member,
            risk=RiskLevel.HIGH,
            user_permissions=["kick_members"],
            bot_permissions=["kick_members"],
            reversible=False,
            mutating=True,
        )
    )
    registry.register(
        ToolDefinition(
            name="ban_member",
            description="Ban a user from the server (destructive — requires confirmation).",
            category="moderation",
            parameters={
                "type": "object",
                "properties": {
                    "user_id": {"type": "string", "x-snowflake": True},
                    "reason": {"type": "string", "maxLength": 300},
                    "delete_message_seconds": {"type": "integer", "minimum": 0, "maximum": 604800},
                },
                "required": ["user_id"],
            },
            handler=ban_member,
            risk=RiskLevel.CRITICAL,
            user_permissions=["ban_members"],
            bot_permissions=["ban_members"],
            reversible=True,
            mutating=True,
        )
    )
    registry.register(
        ToolDefinition(
            name="unban_member",
            description="Unban a previously banned user by user ID (requires confirmation).",
            category="moderation",
            parameters={
                "type": "object",
                "properties": {
                    "user_id": {"type": "string", "x-snowflake": True},
                    "reason": {"type": "string", "maxLength": 300},
                },
                "required": ["user_id"],
            },
            handler=unban_member,
            risk=RiskLevel.HIGH,
            user_permissions=["ban_members"],
            bot_permissions=["ban_members"],
            reversible=False,
            mutating=True,
        )
    )
    registry.register(
        ToolDefinition(
            name="timeout_member",
            description="Timeout (mute) a member for a duration in minutes up to 28 days (requires confirmation).",
            category="moderation",
            parameters={
                "type": "object",
                "properties": {
                    "member_id": {"type": "string", "x-snowflake": True},
                    "duration_minutes": {"type": "integer", "minimum": 1, "maximum": 40320},
                    "reason": {"type": "string", "maxLength": 300},
                },
                "required": ["member_id", "duration_minutes"],
            },
            handler=timeout_member,
            risk=RiskLevel.HIGH,
            user_permissions=["moderate_members"],
            bot_permissions=["moderate_members"],
            reversible=True,
            mutating=True,
        )
    )
    registry.register(
        ToolDefinition(
            name="remove_timeout",
            description="Remove an active timeout from a member.",
            category="moderation",
            parameters={
                "type": "object",
                "properties": {
                    "member_id": {"type": "string", "x-snowflake": True},
                    "reason": {"type": "string", "maxLength": 300},
                },
                "required": ["member_id"],
            },
            handler=remove_timeout,
            risk=RiskLevel.LOW,
            user_permissions=["moderate_members"],
            bot_permissions=["moderate_members"],
            reversible=False,
            mutating=True,
        )
    )
    registry.register(
        ToolDefinition(
            name="warn_member",
            description="Issue a warning to a member using Xypher's warning database.",
            category="moderation",
            parameters={
                "type": "object",
                "properties": {
                    "member_id": {"type": "string", "x-snowflake": True},
                    "reason": {"type": "string", "maxLength": 300},
                },
                "required": ["member_id"],
            },
            handler=warn_member,
            risk=RiskLevel.LOW,
            user_permissions=["moderate_members"],
            bot_permissions=[],
            reversible=False,
            mutating=True,
        )
    )
    registry.register(
        ToolDefinition(
            name="clear_warnings",
            description="Clear all warnings for a member (requires confirmation).",
            category="moderation",
            parameters={
                "type": "object",
                "properties": {
                    "member_id": {"type": "string", "x-snowflake": True},
                },
                "required": ["member_id"],
            },
            handler=clear_warnings,
            risk=RiskLevel.HIGH,
            user_permissions=["moderate_members"],
            bot_permissions=[],
            reversible=False,
            mutating=True,
        )
    )
    registry.register(
        ToolDefinition(
            name="get_moderation_history",
            description="Inspect a user's warnings count, timeout status, and recent AI moderation actions.",
            category="moderation",
            parameters={
                "type": "object",
                "properties": {
                    "user_id": {"type": "string", "x-snowflake": True},
                },
                "required": ["user_id"],
            },
            handler=get_moderation_history,
            risk=RiskLevel.READ,
            user_permissions=["moderate_members"],
            bot_permissions=[],
            reversible=False,
            mutating=False,
        )
    )
