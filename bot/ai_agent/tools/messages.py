# ╔══════════════════════════════════════════════════════════════════╗
# ║   Xypher AI Agent V2 — Message & Embed Management Tools          ║
# ║   © 2026 ShadowGamerIND — MIT License                            ║
# ╚══════════════════════════════════════════════════════════════════╝

from __future__ import annotations

from typing import Any, Dict, List

import discord

from ..models import RiskLevel, StepStatus, ToolContext, ToolDefinition, ToolResult
from ..permissions import PermissionChecker
from ..security import redact_secrets
from ..tool_registry import ToolRegistry


def _get_text_channel(guild: Any, channel_id: Any) -> tuple[Any, str | None]:
    ch = guild.get_channel(int(channel_id))
    iso = PermissionChecker.check_resource_belongs_to_guild(guild, ch, "channel")
    if not iso.allowed:
        return None, iso.reason
    if not hasattr(ch, "send"):
        return None, f"Channel `{ch.name}` cannot receive text messages."
    return ch, None


async def send_message(ctx: ToolContext, args: Dict[str, Any]) -> ToolResult:
    ch, err = _get_text_channel(ctx.guild, args["channel_id"])
    if err:
        return ToolResult(tool_name="send_message", success=False, summary=err, error=err, status=StepStatus.FAILED)

    content = redact_secrets(str(args["content"]))[:2000]
    msg = await ch.send(
        content=content,
        allowed_mentions=discord.AllowedMentions(everyone=False, roles=False, users=True),
    )
    return ToolResult(
        tool_name="send_message",
        success=True,
        summary=f"Sent message (`{msg.id}`) to `#{ch.name}` (`{ch.id}`).",
        data={"message_id": str(msg.id), "channel_id": str(ch.id)},
        target_ids=[msg.id],
        new_state={"channel_id": str(ch.id), "message_id": str(msg.id)},
        reversible=False,
        verified=True,
        entities_referenced=[{"type": "message", "id": str(msg.id), "name": f"msg in #{ch.name}", "relation": "created"}],
    )


async def send_embed(ctx: ToolContext, args: Dict[str, Any]) -> ToolResult:
    ch, err = _get_text_channel(ctx.guild, args["channel_id"])
    if err:
        return ToolResult(tool_name="send_embed", success=False, summary=err, error=err, status=StepStatus.FAILED)

    color_val = 0x5865F2
    if args.get("color"):
        try:
            color_val = int(str(args["color"]).strip().lstrip("#"), 16)
        except ValueError:
            color_val = 0x5865F2

    embed = discord.Embed(
        title=redact_secrets(str(args.get("title") or ""))[:256] or None,
        description=redact_secrets(str(args.get("description") or ""))[:4096] or None,
        color=color_val,
    )
    for field in (args.get("fields") or [])[:15]:
        if isinstance(field, dict) and field.get("name") and field.get("value"):
            embed.add_field(
                name=redact_secrets(str(field["name"]))[:256],
                value=redact_secrets(str(field["value"]))[:1024],
                inline=bool(field.get("inline", False)),
            )
    if args.get("footer"):
        embed.set_footer(text=redact_secrets(str(args["footer"]))[:2048])

    msg = await ch.send(embed=embed)
    return ToolResult(
        tool_name="send_embed",
        success=True,
        summary=f"Sent embed (`{msg.id}`) to `#{ch.name}` (`{ch.id}`).",
        data={"message_id": str(msg.id), "channel_id": str(ch.id)},
        target_ids=[msg.id],
        new_state={"channel_id": str(ch.id), "message_id": str(msg.id)},
        reversible=False,
        verified=True,
        entities_referenced=[{"type": "message", "id": str(msg.id), "name": f"embed in #{ch.name}", "relation": "created"}],
    )


async def edit_message(ctx: ToolContext, args: Dict[str, Any]) -> ToolResult:
    ch, err = _get_text_channel(ctx.guild, args["channel_id"])
    if err:
        return ToolResult(tool_name="edit_message", success=False, summary=err, error=err, status=StepStatus.FAILED)

    msg = await ch.fetch_message(int(args["message_id"]))
    bot_user = getattr(ctx.guild, "me", None)
    if bot_user and getattr(getattr(msg, "author", None), "id", None) != bot_user.id:
        err = "Discord only allows editing messages authored by the bot itself."
        return ToolResult(tool_name="edit_message", success=False, summary=err, error=err, status=StepStatus.DENIED)

    prev = {"channel_id": str(ch.id), "content": msg.content}
    new_content = redact_secrets(str(args["content"]))[:2000]
    await msg.edit(content=new_content)
    return ToolResult(
        tool_name="edit_message",
        success=True,
        summary=f"Edited message `{msg.id}` in `#{ch.name}`.",
        data={"message_id": str(msg.id), "channel_id": str(ch.id)},
        target_ids=[msg.id],
        previous_state=prev,
        new_state={"content": new_content},
        reversible=False,
        verified=True,
    )


async def delete_message(ctx: ToolContext, args: Dict[str, Any]) -> ToolResult:
    ch, err = _get_text_channel(ctx.guild, args["channel_id"])
    if err:
        return ToolResult(tool_name="delete_message", success=False, summary=err, error=err, status=StepStatus.FAILED)

    msg = await ch.fetch_message(int(args["message_id"]))
    await msg.delete()
    return ToolResult(
        tool_name="delete_message",
        success=True,
        summary=f"Deleted message `{msg.id}` in `#{ch.name}`.",
        data={"message_id": str(msg.id), "channel_id": str(ch.id)},
        target_ids=[msg.id],
        reversible=False,
        verified=True,
    )


async def purge_messages(ctx: ToolContext, args: Dict[str, Any]) -> ToolResult:
    ch, err = _get_text_channel(ctx.guild, args["channel_id"])
    if err:
        return ToolResult(tool_name="purge_messages", success=False, summary=err, error=err, status=StepStatus.FAILED)

    limit = max(1, min(int(args["limit"]), 100))
    filter_user_id = int(args["user_id"]) if args.get("user_id") else None

    def _check(m: Any) -> bool:
        if filter_user_id is not None:
            return getattr(getattr(m, "author", None), "id", None) == filter_user_id
        return True

    deleted = await ch.purge(limit=limit, check=_check, reason=f"Xypher AI Agent purge by {ctx.author}")
    return ToolResult(
        tool_name="purge_messages",
        success=True,
        summary=f"Bulk deleted {len(deleted)} message(s) in `#{ch.name}` (`{ch.id}`).",
        data={"channel_id": str(ch.id), "deleted_count": len(deleted)},
        target_ids=[ch.id],
        reversible=False,
        verified=True,
    )


async def pin_message(ctx: ToolContext, args: Dict[str, Any]) -> ToolResult:
    ch, err = _get_text_channel(ctx.guild, args["channel_id"])
    if err:
        return ToolResult(tool_name="pin_message", success=False, summary=err, error=err, status=StepStatus.FAILED)

    msg = await ch.fetch_message(int(args["message_id"]))
    await msg.pin(reason=f"Xypher AI Agent pin by {ctx.author}")
    return ToolResult(
        tool_name="pin_message",
        success=True,
        summary=f"Pinned message `{msg.id}` in `#{ch.name}`.",
        data={"message_id": str(msg.id), "channel_id": str(ch.id)},
        target_ids=[msg.id],
        previous_state={"channel_id": str(ch.id), "message_id": str(msg.id), "pinned": False},
        new_state={"pinned": True},
        reversible=True,
        verified=True,
    )


async def unpin_message(ctx: ToolContext, args: Dict[str, Any]) -> ToolResult:
    ch, err = _get_text_channel(ctx.guild, args["channel_id"])
    if err:
        return ToolResult(tool_name="unpin_message", success=False, summary=err, error=err, status=StepStatus.FAILED)

    msg = await ch.fetch_message(int(args["message_id"]))
    await msg.unpin(reason=f"Xypher AI Agent unpin by {ctx.author}")
    return ToolResult(
        tool_name="unpin_message",
        success=True,
        summary=f"Unpinned message `{msg.id}` in `#{ch.name}`.",
        data={"message_id": str(msg.id), "channel_id": str(ch.id)},
        target_ids=[msg.id],
        previous_state={"channel_id": str(ch.id), "message_id": str(msg.id), "pinned": True},
        new_state={"pinned": False},
        reversible=True,
        verified=True,
    )


def register_message_tools(registry: ToolRegistry) -> None:
    registry.register(
        ToolDefinition(
            name="send_message",
            description="Send a plain text message to a specified text channel (never pings @everyone/@here).",
            category="messages",
            parameters={
                "type": "object",
                "properties": {
                    "channel_id": {"type": "string", "x-snowflake": True},
                    "content": {"type": "string", "minLength": 1, "maxLength": 2000},
                },
                "required": ["channel_id", "content"],
            },
            handler=send_message,
            risk=RiskLevel.LOW,
            user_permissions=["send_messages"],
            bot_permissions=["send_messages"],
            reversible=False,
            mutating=True,
        )
    )
    registry.register(
        ToolDefinition(
            name="send_embed",
            description="Create and send a rich Discord embed message to a specified text channel.",
            category="messages",
            parameters={
                "type": "object",
                "properties": {
                    "channel_id": {"type": "string", "x-snowflake": True},
                    "title": {"type": "string", "maxLength": 256},
                    "description": {"type": "string", "maxLength": 4096},
                    "color": {"type": "string", "maxLength": 7},
                    "footer": {"type": "string", "maxLength": 256},
                    "fields": {"type": "array", "maxItems": 15},
                },
                "required": ["channel_id"],
            },
            handler=send_embed,
            risk=RiskLevel.LOW,
            user_permissions=["send_messages"],
            bot_permissions=["send_messages", "embed_links"],
            reversible=False,
            mutating=True,
        )
    )
    registry.register(
        ToolDefinition(
            name="edit_message",
            description="Edit a bot-authored message in a text channel.",
            category="messages",
            parameters={
                "type": "object",
                "properties": {
                    "channel_id": {"type": "string", "x-snowflake": True},
                    "message_id": {"type": "string", "x-snowflake": True},
                    "content": {"type": "string", "minLength": 1, "maxLength": 2000},
                },
                "required": ["channel_id", "message_id", "content"],
            },
            handler=edit_message,
            risk=RiskLevel.LOW,
            user_permissions=["manage_messages"],
            bot_permissions=["send_messages"],
            reversible=False,
            mutating=True,
        )
    )
    registry.register(
        ToolDefinition(
            name="delete_message",
            description="Delete a specific message in a channel (destructive — requires confirmation).",
            category="messages",
            parameters={
                "type": "object",
                "properties": {
                    "channel_id": {"type": "string", "x-snowflake": True},
                    "message_id": {"type": "string", "x-snowflake": True},
                },
                "required": ["channel_id", "message_id"],
            },
            handler=delete_message,
            risk=RiskLevel.HIGH,
            user_permissions=["manage_messages"],
            bot_permissions=["manage_messages"],
            reversible=False,
            mutating=True,
        )
    )
    registry.register(
        ToolDefinition(
            name="purge_messages",
            description="Bulk delete up to 100 messages in a channel, optionally filtered by user_id (destructive — requires confirmation).",
            category="messages",
            parameters={
                "type": "object",
                "properties": {
                    "channel_id": {"type": "string", "x-snowflake": True},
                    "limit": {"type": "integer", "minimum": 1, "maximum": 100},
                    "user_id": {"type": "string", "x-snowflake": True},
                },
                "required": ["channel_id", "limit"],
            },
            handler=purge_messages,
            risk=RiskLevel.CRITICAL,
            user_permissions=["manage_messages"],
            bot_permissions=["manage_messages", "read_message_history"],
            reversible=False,
            mutating=True,
        )
    )
    registry.register(
        ToolDefinition(
            name="pin_message",
            description="Pin a message in a text channel.",
            category="messages",
            parameters={
                "type": "object",
                "properties": {
                    "channel_id": {"type": "string", "x-snowflake": True},
                    "message_id": {"type": "string", "x-snowflake": True},
                },
                "required": ["channel_id", "message_id"],
            },
            handler=pin_message,
            risk=RiskLevel.LOW,
            user_permissions=["manage_messages"],
            bot_permissions=["manage_messages"],
            reversible=True,
            mutating=True,
        )
    )
    registry.register(
        ToolDefinition(
            name="unpin_message",
            description="Unpin a message in a text channel.",
            category="messages",
            parameters={
                "type": "object",
                "properties": {
                    "channel_id": {"type": "string", "x-snowflake": True},
                    "message_id": {"type": "string", "x-snowflake": True},
                },
                "required": ["channel_id", "message_id"],
            },
            handler=unpin_message,
            risk=RiskLevel.LOW,
            user_permissions=["manage_messages"],
            bot_permissions=["manage_messages"],
            reversible=True,
            mutating=True,
        )
    )
