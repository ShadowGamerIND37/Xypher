# ╔══════════════════════════════════════════════════════════════════╗
# ║   Xypher AI Agent V2 — Server, Webhooks, Invites, Rollback Tools ║
# ║   © 2026 ShadowGamerIND — MIT License                            ║
# ╚══════════════════════════════════════════════════════════════════╝

from __future__ import annotations

from typing import Any, Dict

import discord

from ..models import RiskLevel, StepStatus, ToolContext, ToolDefinition, ToolResult
from ..permissions import PermissionChecker
from ..security import sanitize_untrusted_text
from ..tool_registry import ToolRegistry


async def list_webhooks(ctx: ToolContext, args: Dict[str, Any]) -> ToolResult:
    ch = ctx.guild.get_channel(int(args["channel_id"]))
    iso = PermissionChecker.check_resource_belongs_to_guild(ctx.guild, ch, "channel")
    if not iso.allowed:
        return ToolResult(tool_name="list_webhooks", success=False, summary=iso.reason or "Not found", error=iso.reason, status=StepStatus.FAILED)

    hooks = await ch.webhooks()
    # Never expose webhook tokens/URLs to the LLM!
    items = [{"id": str(h.id), "name": sanitize_untrusted_text(h.name, 80)} for h in hooks]
    return ToolResult(
        tool_name="list_webhooks",
        success=True,
        summary=f"Found {len(items)} webhook(s) in `#{ch.name}`.",
        data={"channel_id": str(ch.id), "webhooks": items},
        verified=True,
    )


async def create_webhook(ctx: ToolContext, args: Dict[str, Any]) -> ToolResult:
    ch = ctx.guild.get_channel(int(args["channel_id"]))
    iso = PermissionChecker.check_resource_belongs_to_guild(ctx.guild, ch, "channel")
    if not iso.allowed:
        return ToolResult(tool_name="create_webhook", success=False, summary=iso.reason or "Not found", error=iso.reason, status=StepStatus.FAILED)

    name = str(args["name"]).strip()[:80]
    hook = await ch.create_webhook(name=name, reason=f"Xypher AI Agent create webhook by {ctx.author}")
    # Never include raw webhook token/URL in LLM payload!
    return ToolResult(
        tool_name="create_webhook",
        success=True,
        summary=f"Created webhook `{hook.name}` (`{hook.id}`) in `#{ch.name}` (token withheld for security).",
        data={"id": str(hook.id), "name": hook.name, "channel_id": str(ch.id)},
        target_ids=[hook.id],
        reversible=False,
        verified=True,
    )


async def delete_webhook(ctx: ToolContext, args: Dict[str, Any]) -> ToolResult:
    ch = ctx.guild.get_channel(int(args["channel_id"]))
    iso = PermissionChecker.check_resource_belongs_to_guild(ctx.guild, ch, "channel")
    if not iso.allowed:
        return ToolResult(tool_name="delete_webhook", success=False, summary=iso.reason or "Not found", error=iso.reason, status=StepStatus.FAILED)

    wid = int(args["webhook_id"])
    hooks = await ch.webhooks()
    target = next((h for h in hooks if h.id == wid), None)
    if target is None:
        return ToolResult(tool_name="delete_webhook", success=False, summary=f"Webhook `{wid}` not found in `#{ch.name}`.", error="Not found.", status=StepStatus.FAILED)

    await target.delete(reason=f"Xypher AI Agent delete webhook by {ctx.author}")
    return ToolResult(
        tool_name="delete_webhook",
        success=True,
        summary=f"Deleted webhook `{target.name}` (`{wid}`).",
        data={"webhook_id": str(wid)},
        target_ids=[wid],
        reversible=False,
        verified=True,
    )


async def list_emojis(ctx: ToolContext, args: Dict[str, Any]) -> ToolResult:
    emojis = [
        {"id": str(e.id), "name": sanitize_untrusted_text(e.name, 60), "animated": bool(getattr(e, "animated", False))}
        for e in getattr(ctx.guild, "emojis", [])
    ]
    return ToolResult(
        tool_name="list_emojis",
        success=True,
        summary=f"Found {len(emojis)} custom emoji(s).",
        data={"emojis": emojis[:100]},
        verified=True,
    )


async def delete_emoji(ctx: ToolContext, args: Dict[str, Any]) -> ToolResult:
    eid = int(args["emoji_id"])
    emoji = next((e for e in getattr(ctx.guild, "emojis", []) if e.id == eid), None)
    if emoji is None:
        return ToolResult(tool_name="delete_emoji", success=False, summary=f"Emoji `{eid}` not found.", error="Not found.", status=StepStatus.FAILED)
    await emoji.delete(reason=f"Xypher AI Agent delete emoji by {ctx.author}")
    return ToolResult(
        tool_name="delete_emoji",
        success=True,
        summary=f"Deleted emoji `{emoji.name}` (`{eid}`).",
        target_ids=[eid],
        reversible=False,
        verified=True,
    )


async def list_stickers(ctx: ToolContext, args: Dict[str, Any]) -> ToolResult:
    stickers = [
        {"id": str(s.id), "name": sanitize_untrusted_text(s.name, 60)}
        for s in getattr(ctx.guild, "stickers", [])
    ]
    return ToolResult(
        tool_name="list_stickers",
        success=True,
        summary=f"Found {len(stickers)} custom sticker(s).",
        data={"stickers": stickers[:60]},
        verified=True,
    )


async def delete_sticker(ctx: ToolContext, args: Dict[str, Any]) -> ToolResult:
    sid = int(args["sticker_id"])
    sticker = next((s for s in getattr(ctx.guild, "stickers", []) if s.id == sid), None)
    if sticker is None:
        return ToolResult(tool_name="delete_sticker", success=False, summary=f"Sticker `{sid}` not found.", error="Not found.", status=StepStatus.FAILED)
    await sticker.delete(reason=f"Xypher AI Agent delete sticker by {ctx.author}")
    return ToolResult(
        tool_name="delete_sticker",
        success=True,
        summary=f"Deleted sticker `{sticker.name}` (`{sid}`).",
        target_ids=[sid],
        reversible=False,
        verified=True,
    )


async def list_invites(ctx: ToolContext, args: Dict[str, Any]) -> ToolResult:
    invites = await ctx.guild.invites()
    items = [
        {
            "code": inv.code,
            "channel": sanitize_untrusted_text(getattr(getattr(inv, "channel", None), "name", "unknown"), 60),
            "uses": getattr(inv, "uses", 0),
            "max_uses": getattr(inv, "max_uses", 0),
        }
        for inv in invites[:40]
    ]
    return ToolResult(
        tool_name="list_invites",
        success=True,
        summary=f"Found {len(items)} invite(s).",
        data={"invites": items},
        verified=True,
    )


async def create_invite(ctx: ToolContext, args: Dict[str, Any]) -> ToolResult:
    ch = ctx.guild.get_channel(int(args["channel_id"]))
    iso = PermissionChecker.check_resource_belongs_to_guild(ctx.guild, ch, "channel")
    if not iso.allowed:
        return ToolResult(tool_name="create_invite", success=False, summary=iso.reason or "Not found", error=iso.reason, status=StepStatus.FAILED)

    max_age = max(0, min(int(args.get("max_age") or 86400), 604800))
    max_uses = max(0, min(int(args.get("max_uses") or 0), 100))
    inv = await ch.create_invite(
        max_age=max_age,
        max_uses=max_uses,
        unique=True,
        reason=f"Xypher AI Agent create invite by {ctx.author}",
    )
    return ToolResult(
        tool_name="create_invite",
        success=True,
        summary=f"Created invite `{inv.url}` for `#{ch.name}`.",
        data={"code": inv.code, "url": inv.url, "channel_id": str(ch.id)},
        target_ids=[ch.id],
        reversible=False,
        verified=True,
    )


async def delete_invite(ctx: ToolContext, args: Dict[str, Any]) -> ToolResult:
    code = str(args["code"]).strip()
    invites = await ctx.guild.invites()
    target = next((i for i in invites if i.code == code), None)
    if target is None:
        return ToolResult(tool_name="delete_invite", success=False, summary=f"Invite `{code}` not found.", error="Not found.", status=StepStatus.FAILED)
    await target.delete(reason=f"Xypher AI Agent revoke invite by {ctx.author}")
    return ToolResult(
        tool_name="delete_invite",
        success=True,
        summary=f"Revoked invite `{code}`.",
        data={"code": code},
        reversible=False,
        verified=True,
    )


async def edit_server_settings(ctx: ToolContext, args: Dict[str, Any]) -> ToolResult:
    kwargs: Dict[str, Any] = {"reason": f"Xypher AI Agent server settings update by {ctx.author}"}
    prev: Dict[str, Any] = {}
    if args.get("name") is not None:
        prev["name"] = ctx.guild.name
        kwargs["name"] = str(args["name"]).strip()[:100]
    if args.get("description") is not None:
        prev["description"] = getattr(ctx.guild, "description", None)
        kwargs["description"] = str(args["description"]).strip()[:300]
    if args.get("afk_timeout") is not None:
        prev["afk_timeout"] = getattr(ctx.guild, "afk_timeout", 300)
        kwargs["afk_timeout"] = int(args["afk_timeout"])
    if args.get("verification_level") is not None:
        vmap = {
            "none": discord.VerificationLevel.none,
            "low": discord.VerificationLevel.low,
            "medium": discord.VerificationLevel.medium,
            "high": discord.VerificationLevel.high,
            "highest": discord.VerificationLevel.highest,
        }
        level = vmap.get(str(args["verification_level"]).lower())
        if level is not None:
            prev["verification_level"] = str(getattr(ctx.guild, "verification_level", "none"))
            kwargs["verification_level"] = level

    if len(kwargs) <= 1:
        return ToolResult(tool_name="edit_server_settings", success=False, summary="No server settings specified.", error="No changes provided.", status=StepStatus.FAILED)

    await ctx.guild.edit(**kwargs)
    return ToolResult(
        tool_name="edit_server_settings",
        success=True,
        summary=f"Updated server settings for `{ctx.guild.name}`.",
        data={"updated_fields": [k for k in kwargs if k != "reason"]},
        target_ids=[ctx.guild.id],
        previous_state=prev,
        new_state={k: str(v) for k, v in kwargs.items() if k != "reason"},
        reversible=False,
        verified=True,
    )


async def edit_member_nickname(ctx: ToolContext, args: Dict[str, Any]) -> ToolResult:
    member = ctx.guild.get_member(int(args["member_id"]))
    hier = PermissionChecker.check_member_hierarchy(ctx.guild, ctx.author, member, "change nickname of")
    if not hier.allowed:
        return ToolResult(tool_name="edit_member_nickname", success=False, summary=hier.reason or "Denied", error=hier.reason, status=StepStatus.DENIED)

    prev = {"nick": getattr(member, "nick", None)}
    new_nick = str(args["nickname"]).strip()[:32] if args.get("nickname") else None
    await member.edit(nick=new_nick, reason=f"Xypher AI Agent nickname update by {ctx.author}")
    return ToolResult(
        tool_name="edit_member_nickname",
        success=True,
        summary=f"Updated nickname of `{member}` (`{member.id}`) to `{new_nick or '(cleared)'}`.",
        data={"member_id": str(member.id), "nickname": new_nick},
        target_ids=[member.id],
        previous_state=prev,
        new_state={"nick": new_nick},
        reversible=True,
        verified=True,
    )


async def move_voice_member(ctx: ToolContext, args: Dict[str, Any]) -> ToolResult:
    member = ctx.guild.get_member(int(args["member_id"]))
    iso_m = PermissionChecker.check_resource_belongs_to_guild(ctx.guild, member, "member")
    if not iso_m.allowed:
        return ToolResult(tool_name="move_voice_member", success=False, summary=iso_m.reason or "Not found", error=iso_m.reason, status=StepStatus.FAILED)

    target_vc = ctx.guild.get_channel(int(args["channel_id"])) if args.get("channel_id") else None
    if target_vc is not None:
        iso_c = PermissionChecker.check_resource_belongs_to_guild(ctx.guild, target_vc, "voice channel")
        if not iso_c.allowed:
            return ToolResult(tool_name="move_voice_member", success=False, summary=iso_c.reason or "Not found", error=iso_c.reason, status=StepStatus.FAILED)

    await member.move_to(target_vc, reason=f"Xypher AI Agent voice move by {ctx.author}")
    dest = f"`{target_vc.name}`" if target_vc else "disconnected"
    return ToolResult(
        tool_name="move_voice_member",
        success=True,
        summary=f"Moved `{member}` to {dest}.",
        data={"member_id": str(member.id), "channel_id": str(target_vc.id) if target_vc else None},
        target_ids=[member.id],
        reversible=False,
        verified=True,
    )


async def undo_last_operation(ctx: ToolContext, args: Dict[str, Any]) -> ToolResult:
    if ctx.history_manager is None:
        return ToolResult(tool_name="undo_last_operation", success=False, summary="History manager unavailable.", error="Unavailable", status=StepStatus.FAILED)

    ok, msg, record = await ctx.history_manager.rollback_operation(
        guild=ctx.guild,
        actor=ctx.author,
        operation_id=args.get("operation_id"),
    )
    return ToolResult(
        tool_name="undo_last_operation",
        success=ok,
        summary=msg,
        data={"rolled_back_operation_id": record.operation_id if record else None},
        error=None if ok else msg,
        status=StepStatus.SUCCESS if ok else StepStatus.FAILED,
        reversible=False,
        verified=ok,
    )


def register_server_tools(registry: ToolRegistry) -> None:
    registry.register(
        ToolDefinition(
            name="list_webhooks",
            description="List webhooks in a text channel (names & IDs only; tokens are never exposed).",
            category="server",
            parameters={
                "type": "object",
                "properties": {"channel_id": {"type": "string", "x-snowflake": True}},
                "required": ["channel_id"],
            },
            handler=list_webhooks,
            risk=RiskLevel.READ,
            user_permissions=["manage_webhooks"],
            bot_permissions=["manage_webhooks"],
            mutating=False,
        )
    )
    registry.register(
        ToolDefinition(
            name="create_webhook",
            description="Create a webhook in a text channel.",
            category="server",
            parameters={
                "type": "object",
                "properties": {
                    "channel_id": {"type": "string", "x-snowflake": True},
                    "name": {"type": "string", "minLength": 1, "maxLength": 80},
                },
                "required": ["channel_id", "name"],
            },
            handler=create_webhook,
            risk=RiskLevel.MEDIUM,
            user_permissions=["manage_webhooks"],
            bot_permissions=["manage_webhooks"],
            mutating=True,
        )
    )
    registry.register(
        ToolDefinition(
            name="delete_webhook",
            description="Delete a webhook from a text channel (destructive — requires confirmation).",
            category="server",
            parameters={
                "type": "object",
                "properties": {
                    "channel_id": {"type": "string", "x-snowflake": True},
                    "webhook_id": {"type": "string", "x-snowflake": True},
                },
                "required": ["channel_id", "webhook_id"],
            },
            handler=delete_webhook,
            risk=RiskLevel.HIGH,
            user_permissions=["manage_webhooks"],
            bot_permissions=["manage_webhooks"],
            mutating=True,
        )
    )
    registry.register(
        ToolDefinition(
            name="list_emojis",
            description="List custom emojis in the server.",
            category="server",
            parameters={"type": "object", "properties": {}},
            handler=list_emojis,
            risk=RiskLevel.READ,
            mutating=False,
        )
    )
    registry.register(
        ToolDefinition(
            name="delete_emoji",
            description="Delete a custom emoji by ID (destructive — requires confirmation).",
            category="server",
            parameters={
                "type": "object",
                "properties": {"emoji_id": {"type": "string", "x-snowflake": True}},
                "required": ["emoji_id"],
            },
            handler=delete_emoji,
            risk=RiskLevel.HIGH,
            user_permissions=["manage_expressions"],
            bot_permissions=["manage_expressions"],
            mutating=True,
        )
    )
    registry.register(
        ToolDefinition(
            name="list_stickers",
            description="List custom stickers in the server.",
            category="server",
            parameters={"type": "object", "properties": {}},
            handler=list_stickers,
            risk=RiskLevel.READ,
            mutating=False,
        )
    )
    registry.register(
        ToolDefinition(
            name="delete_sticker",
            description="Delete a custom sticker by ID (destructive — requires confirmation).",
            category="server",
            parameters={
                "type": "object",
                "properties": {"sticker_id": {"type": "string", "x-snowflake": True}},
                "required": ["sticker_id"],
            },
            handler=delete_sticker,
            risk=RiskLevel.HIGH,
            user_permissions=["manage_expressions"],
            bot_permissions=["manage_expressions"],
            mutating=True,
        )
    )
    registry.register(
        ToolDefinition(
            name="list_invites",
            description="List active server invites.",
            category="server",
            parameters={"type": "object", "properties": {}},
            handler=list_invites,
            risk=RiskLevel.READ,
            user_permissions=["manage_guild"],
            bot_permissions=["manage_guild"],
            mutating=False,
        )
    )
    registry.register(
        ToolDefinition(
            name="create_invite",
            description="Create a server invite for a channel.",
            category="server",
            parameters={
                "type": "object",
                "properties": {
                    "channel_id": {"type": "string", "x-snowflake": True},
                    "max_age": {"type": "integer", "minimum": 0, "maximum": 604800},
                    "max_uses": {"type": "integer", "minimum": 0, "maximum": 100},
                },
                "required": ["channel_id"],
            },
            handler=create_invite,
            risk=RiskLevel.LOW,
            user_permissions=["create_instant_invite"],
            bot_permissions=["create_instant_invite"],
            mutating=True,
        )
    )
    registry.register(
        ToolDefinition(
            name="delete_invite",
            description="Revoke an existing server invite by code (requires confirmation).",
            category="server",
            parameters={
                "type": "object",
                "properties": {"code": {"type": "string", "minLength": 2, "maxLength": 32}},
                "required": ["code"],
            },
            handler=delete_invite,
            risk=RiskLevel.HIGH,
            user_permissions=["manage_guild"],
            bot_permissions=["manage_guild"],
            mutating=True,
        )
    )
    registry.register(
        ToolDefinition(
            name="edit_server_settings",
            description="Edit server name, description, AFK timeout, or verification level (requires confirmation).",
            category="server",
            parameters={
                "type": "object",
                "properties": {
                    "name": {"type": "string", "minLength": 2, "maxLength": 100},
                    "description": {"type": "string", "maxLength": 300},
                    "afk_timeout": {"type": "integer", "minimum": 60, "maximum": 3600},
                    "verification_level": {"type": "string", "enum": ["none", "low", "medium", "high", "highest"]},
                },
            },
            handler=edit_server_settings,
            risk=RiskLevel.HIGH,
            user_permissions=["manage_guild"],
            bot_permissions=["manage_guild"],
            mutating=True,
        )
    )
    registry.register(
        ToolDefinition(
            name="edit_member_nickname",
            description="Change or clear a member's server nickname (respects role hierarchy).",
            category="server",
            parameters={
                "type": "object",
                "properties": {
                    "member_id": {"type": "string", "x-snowflake": True},
                    "nickname": {"type": "string", "maxLength": 32},
                },
                "required": ["member_id"],
            },
            handler=edit_member_nickname,
            risk=RiskLevel.LOW,
            user_permissions=["manage_nicknames"],
            bot_permissions=["manage_nicknames"],
            reversible=True,
            mutating=True,
        )
    )
    registry.register(
        ToolDefinition(
            name="move_voice_member",
            description="Move a member in voice to another voice channel (or disconnect if channel_id omitted).",
            category="server",
            parameters={
                "type": "object",
                "properties": {
                    "member_id": {"type": "string", "x-snowflake": True},
                    "channel_id": {"type": "string", "x-snowflake": True},
                },
                "required": ["member_id"],
            },
            handler=move_voice_member,
            risk=RiskLevel.LOW,
            user_permissions=["move_members"],
            bot_permissions=["move_members"],
            mutating=True,
        )
    )
    registry.register(
        ToolDefinition(
            name="undo_last_operation",
            description="Safely undo/rollback the most recent reversible AI agent operation (or a specific operation_id).",
            category="server",
            parameters={
                "type": "object",
                "properties": {
                    "operation_id": {"type": "string", "maxLength": 40},
                },
            },
            handler=undo_last_operation,
            risk=RiskLevel.LOW,
            user_permissions=[],
            bot_permissions=[],
            reversible=False,
            mutating=True,
        )
    )
