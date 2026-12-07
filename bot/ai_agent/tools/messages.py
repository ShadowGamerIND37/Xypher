# ╔══════════════════════════════════════════════════════════════════╗
# ║   Xypher AI Agent V2 — Message & Embed Management Tools          ║
# ║   © 2026 ShadowGamerIND — MIT License                            ║
# ╚══════════════════════════════════════════════════════════════════╝

from __future__ import annotations

from typing import Any, Dict, List

import discord

from ..models import RiskLevel, StepStatus, ToolContext, ToolDefinition, ToolResult
from ..permissions import PermissionChecker
from ..security import redact_secrets, sanitize_untrusted_text
from ..tool_registry import ToolRegistry

_POLL_EMOJIS = ("1️⃣", "2️⃣", "3️⃣", "4️⃣", "5️⃣", "6️⃣", "7️⃣", "8️⃣", "9️⃣", "🔟")


def _get_text_channel(guild: Any, channel_id: Any, fallback_channel: Any = None) -> tuple[Any, str | None]:
    raw = str(channel_id or "").strip().lower()
    if not raw or raw in ("current", "this", "here"):
        ch = fallback_channel
        if ch is None:
            return None, "No target channel specified."
    else:
        ch = guild.get_channel(int(channel_id))
    iso = PermissionChecker.check_resource_belongs_to_guild(guild, ch, "channel")
    if not iso.allowed:
        return None, iso.reason
    if not hasattr(ch, "send"):
        return None, f"Channel `{ch.name}` cannot receive text messages."
    return ch, None


async def send_message(ctx: ToolContext, args: Dict[str, Any]) -> ToolResult:
    ch, err = _get_text_channel(ctx.guild, args.get("channel_id"), fallback_channel=ctx.channel)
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
    from utils.cv2 import CV2Embed

    ch, err = _get_text_channel(ctx.guild, args.get("channel_id"), fallback_channel=ctx.channel)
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

    msg = await ch.send(view=CV2Embed.from_embed(embed))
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
    ch, err = _get_text_channel(ctx.guild, args.get("channel_id"), fallback_channel=ctx.channel)
    if err:
        return ToolResult(tool_name="purge_messages", success=False, summary=err, error=err, status=StepStatus.FAILED)

    limit = max(1, min(int(args["limit"]), 200))
    filter_user_id = int(args["user_id"]) if args.get("user_id") else None
    contains_kw = str(args.get("contains") or "").strip().lower()
    bots_only = bool(args.get("bots_only", False))
    humans_only = bool(args.get("humans_only", False))
    exclude_pinned = bool(args.get("exclude_pinned", True))

    def _check(m: Any) -> bool:
        if exclude_pinned and getattr(m, "pinned", False):
            return False
        author = getattr(m, "author", None)
        if filter_user_id is not None and getattr(author, "id", None) != filter_user_id:
            return False
        if bots_only and not getattr(author, "bot", False):
            return False
        if humans_only and getattr(author, "bot", False):
            return False
        if contains_kw and contains_kw not in str(getattr(m, "content", "") or "").lower():
            return False
        return True

    deleted = await ch.purge(limit=limit, check=_check, reason=f"Xypher AI Agent purge by {ctx.author}")
    filters_desc: List[str] = []
    if filter_user_id:
        filters_desc.append(f"user `{filter_user_id}`")
    if bots_only:
        filters_desc.append("bots only")
    if humans_only:
        filters_desc.append("humans only")
    if contains_kw:
        filters_desc.append(f"containing `{contains_kw}`")
    filter_note = f" (filter: {', '.join(filters_desc)})" if filters_desc else ""
    return ToolResult(
        tool_name="purge_messages",
        success=True,
        summary=f"Bulk deleted {len(deleted)} message(s) in `#{ch.name}` (`{ch.id}`){filter_note}.",
        data={"channel_id": str(ch.id), "deleted_count": len(deleted), "limit": limit},
        target_ids=[ch.id],
        reversible=False,
        verified=True,
    )


async def fetch_recent_messages(ctx: ToolContext, args: Dict[str, Any]) -> ToolResult:
    ch, err = _get_text_channel(ctx.guild, args.get("channel_id"), fallback_channel=ctx.channel)
    if err:
        return ToolResult(tool_name="fetch_recent_messages", success=False, summary=err, error=err, status=StepStatus.FAILED)

    limit = max(1, min(int(args.get("limit", 25)), 50))
    if not hasattr(ch, "history"):
        return ToolResult(
            tool_name="fetch_recent_messages",
            success=False,
            summary=f"Channel `#{ch.name}` does not support message history reading.",
            error="channel.history unavailable",
            status=StepStatus.FAILED,
        )

    rows: List[Dict[str, Any]] = []
    async for msg in ch.history(limit=limit):
        author = getattr(msg, "author", None)
        author_name = getattr(author, "display_name", None) or getattr(author, "name", "Unknown")
        body = redact_secrets(str(getattr(msg, "content", "") or ""))[:400]
        if not body and getattr(msg, "embeds", None):
            body = f"[{len(msg.embeds)} embed(s)]"
        rows.append(
            {
                "id": str(getattr(msg, "id", "")),
                "author": str(author_name)[:60],
                "is_bot": bool(getattr(author, "bot", False)),
                "content": sanitize_untrusted_text(body, max_length=360),
            }
        )
    rows.reverse()  # chronological order
    return ToolResult(
        tool_name="fetch_recent_messages",
        success=True,
        summary=f"Read {len(rows)} recent message(s) from `#{ch.name}` (`{ch.id}`).",
        data={"channel_id": str(ch.id), "channel_name": ch.name, "messages": rows},
        verified=True,
    )


async def create_poll(ctx: ToolContext, args: Dict[str, Any]) -> ToolResult:
    from utils.cv2 import CV2Embed

    ch, err = _get_text_channel(ctx.guild, args.get("channel_id"), fallback_channel=ctx.channel)
    if err:
        return ToolResult(tool_name="create_poll", success=False, summary=err, error=err, status=StepStatus.FAILED)

    question = redact_secrets(str(args.get("question") or "")).strip()[:256]
    raw_opts = [redact_secrets(str(o)).strip()[:120] for o in (args.get("options") or []) if str(o).strip()]
    if not question or len(raw_opts) < 2:
        return ToolResult(
            tool_name="create_poll",
            success=False,
            summary="A poll requires a question and at least 2 options.",
            error="invalid poll specification",
            status=StepStatus.FAILED,
        )
    options = raw_opts[:10]
    lines = [f"{_POLL_EMOJIS[i]}  {opt}" for i, opt in enumerate(options)]
    embed = discord.Embed(
        title=f"📊 {question}",
        description="\n\n".join(lines),
        color=0x5865F2,
        timestamp=discord.utils.utcnow(),
    )
    author_name = getattr(ctx.author, "display_name", None) or getattr(ctx.author, "name", "User")
    embed.set_footer(text=f"Poll by {author_name} • React below to vote • Xypher AI V4")
    msg = await ch.send(view=CV2Embed.from_embed(embed))
    for i in range(len(options)):
        if hasattr(msg, "add_reaction"):
            try:
                await msg.add_reaction(_POLL_EMOJIS[i])
            except Exception:
                break
    return ToolResult(
        tool_name="create_poll",
        success=True,
        summary=f"Created poll `{question[:60]}` ({len(options)} options) in `#{ch.name}`.",
        data={"message_id": str(msg.id), "channel_id": str(ch.id), "options": options},
        target_ids=[msg.id],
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
            description=(
                "Bulk delete up to 200 messages in a channel (defaults to current channel if channel_id omitted). "
                "Supports optional filters: user_id, contains keyword, bots_only, humans_only, exclude_pinned (destructive — requires confirmation)."
            ),
            category="messages",
            parameters={
                "type": "object",
                "properties": {
                    "channel_id": {"type": "string", "x-snowflake": True, "description": "Target channel ID (optional — defaults to current channel)."},
                    "limit": {"type": "integer", "minimum": 1, "maximum": 200},
                    "user_id": {"type": "string", "x-snowflake": True},
                    "contains": {"type": "string", "maxLength": 100, "description": "Only delete messages containing this substring."},
                    "bots_only": {"type": "boolean", "description": "Only delete bot messages."},
                    "humans_only": {"type": "boolean", "description": "Only delete human member messages."},
                    "exclude_pinned": {"type": "boolean", "description": "Skip pinned messages (default true)."},
                },
                "required": ["limit"],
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
            name="fetch_recent_messages",
            description="Read up to 50 recent messages from a text channel (defaults to current channel) for summarization, recap, or finding info.",
            category="messages",
            parameters={
                "type": "object",
                "properties": {
                    "channel_id": {"type": "string", "x-snowflake": True, "description": "Channel ID (optional — defaults to current channel)."},
                    "limit": {"type": "integer", "minimum": 1, "maximum": 50, "description": "Number of recent messages to read (default 25)."},
                },
            },
            handler=fetch_recent_messages,
            risk=RiskLevel.READ,
            user_permissions=["read_message_history"],
            bot_permissions=["read_message_history"],
            reversible=False,
            mutating=False,
        )
    )
    registry.register(
        ToolDefinition(
            name="create_poll",
            description="Create a styled Discord reaction poll embed with 2–10 numbered choices in a text channel (defaults to current channel).",
            category="messages",
            parameters={
                "type": "object",
                "properties": {
                    "channel_id": {"type": "string", "x-snowflake": True, "description": "Channel ID (optional — defaults to current channel)."},
                    "question": {"type": "string", "minLength": 2, "maxLength": 256},
                    "options": {
                        "type": "array",
                        "items": {"type": "string"},
                        "minItems": 2,
                        "maxItems": 10,
                    },
                },
                "required": ["question", "options"],
            },
            handler=create_poll,
            risk=RiskLevel.LOW,
            user_permissions=["send_messages"],
            bot_permissions=["send_messages", "embed_links", "add_reactions"],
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
