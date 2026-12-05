# ╔══════════════════════════════════════════════════════════════════╗
# ║   Xypher AI Agent V2 — Channel Management Tools                  ║
# ║   © 2026 ShadowGamerIND — MIT License                            ║
# ╚══════════════════════════════════════════════════════════════════╝

from __future__ import annotations

import asyncio
from typing import Any, Dict, List

import discord

from ..context import ServerContextBuilder
from ..models import RiskLevel, StepStatus, ToolContext, ToolDefinition, ToolResult
from ..permissions import PermissionChecker
from ..security import sanitize_channel_name
from ..tool_registry import ToolRegistry


def _get_category_checked(guild: Any, category_id: Any) -> tuple[Any, str | None]:
    if not category_id:
        return None, None
    cat = guild.get_channel(int(category_id))
    if cat is None:
        return None, f"Category `{category_id}` not found in this server."
    iso = PermissionChecker.check_resource_belongs_to_guild(guild, cat, "category")
    if not iso.allowed:
        return None, iso.reason
    return cat, None


async def create_channel(ctx: ToolContext, args: Dict[str, Any]) -> ToolResult:
    ch_type = (args.get("channel_type") or "text").strip().lower()
    raw_name = args["name"]
    is_text = ch_type in ("text", "announcement", "forum")
    name = sanitize_channel_name(raw_name, is_text=is_text)
    cat, err = _get_category_checked(ctx.guild, args.get("category_id"))
    if err:
        return ToolResult(tool_name="create_channel", success=False, summary=err, error=err, status=StepStatus.FAILED)

    reason = f"Xypher AI Agent: requested by {ctx.author}"
    if ch_type == "voice":
        kwargs: Dict[str, Any] = {"name": name, "category": cat, "reason": reason}
        if args.get("user_limit") is not None:
            kwargs["user_limit"] = int(args["user_limit"])
        if args.get("bitrate") is not None:
            kwargs["bitrate"] = int(args["bitrate"])
        created = await ctx.guild.create_voice_channel(**kwargs)
    elif ch_type == "forum":
        kwargs = {"name": name, "category": cat, "reason": reason}
        if args.get("topic") is not None:
            kwargs["topic"] = str(args["topic"])[:1024]
        if args.get("slowmode_delay") is not None:
            kwargs["slowmode_delay"] = int(args["slowmode_delay"])
        if args.get("nsfw") is not None:
            kwargs["nsfw"] = bool(args["nsfw"])
        created = await ctx.guild.create_forum(**kwargs)
    elif ch_type == "stage":
        created = await ctx.guild.create_stage_channel(name=name, category=cat, reason=reason)
    else:
        kwargs = {"name": name, "category": cat, "reason": reason}
        if args.get("topic") is not None:
            kwargs["topic"] = str(args["topic"])[:1024]
        if args.get("slowmode_delay") is not None:
            kwargs["slowmode_delay"] = int(args["slowmode_delay"])
        if args.get("nsfw") is not None:
            kwargs["nsfw"] = bool(args["nsfw"])
        if ch_type == "announcement":
            kwargs["news"] = True
        created = await ctx.guild.create_text_channel(**kwargs)

    verified = ctx.guild.get_channel(created.id) is not None or created.id is not None
    serialized = ServerContextBuilder.serialize_channel(created)
    return ToolResult(
        tool_name="create_channel",
        success=True,
        summary=f"Created {ch_type} channel `#{created.name}` (`{created.id}`)"
        + (f" in category `{cat.name}`." if cat else "."),
        data=serialized,
        target_ids=[created.id],
        new_state=serialized,
        reversible=True,
        verified=verified,
        entities_referenced=[{"type": "channel", "id": str(created.id), "name": created.name, "relation": "created"}],
    )


async def bulk_create_channels(ctx: ToolContext, args: Dict[str, Any]) -> ToolResult:
    specs = args.get("channels") or []
    cat, err = _get_category_checked(ctx.guild, args.get("category_id"))
    if err:
        return ToolResult(tool_name="bulk_create_channels", success=False, summary=err, error=err, status=StepStatus.FAILED)

    created_items: List[Dict[str, Any]] = []
    created_ids: List[int] = []
    entities: List[Dict[str, Any]] = []
    reason = f"Xypher AI Agent bulk create by {ctx.author}"

    for spec in specs:
        ch_type = (spec.get("channel_type") or "text").strip().lower()
        name = sanitize_channel_name(spec["name"], is_text=ch_type in ("text", "announcement", "forum"))
        if ch_type == "voice":
            ch = await ctx.guild.create_voice_channel(name=name, category=cat, reason=reason)
        elif ch_type == "forum":
            ch = await ctx.guild.create_forum(name=name, category=cat, topic=spec.get("topic"), reason=reason)
        else:
            kwargs: Dict[str, Any] = {"name": name, "category": cat, "reason": reason}
            if spec.get("topic"):
                kwargs["topic"] = str(spec["topic"])[:1024]
            if spec.get("slowmode_delay") is not None:
                kwargs["slowmode_delay"] = int(spec["slowmode_delay"])
            if spec.get("nsfw") is not None:
                kwargs["nsfw"] = bool(spec["nsfw"])
            if ch_type == "announcement":
                kwargs["news"] = True
            ch = await ctx.guild.create_text_channel(**kwargs)
        created_ids.append(ch.id)
        created_items.append(ServerContextBuilder.serialize_channel(ch))
        entities.append({"type": "channel", "id": str(ch.id), "name": ch.name, "relation": "created"})
        await asyncio.sleep(0.05)

    return ToolResult(
        tool_name="bulk_create_channels",
        success=True,
        summary=f"Created {len(created_items)} channel(s)" + (f" inside `{cat.name}`." if cat else "."),
        data={"channels": created_items},
        target_ids=created_ids,
        new_state={"channels": created_items},
        reversible=True,
        verified=True,
        entities_referenced=entities,
    )


async def delete_channel(ctx: ToolContext, args: Dict[str, Any]) -> ToolResult:
    ch = ctx.guild.get_channel(int(args["channel_id"]))
    iso = PermissionChecker.check_resource_belongs_to_guild(ctx.guild, ch, "channel")
    if not iso.allowed:
        return ToolResult(tool_name="delete_channel", success=False, summary=iso.reason or "Not found", error=iso.reason, status=StepStatus.FAILED)

    snapshot = ServerContextBuilder.serialize_channel(ch)
    ch_id, ch_name = ch.id, ch.name
    await ch.delete(reason=f"Xypher AI Agent: requested by {ctx.author} ({args.get('reason') or 'no reason'})")
    verified = ctx.guild.get_channel(ch_id) is None

    return ToolResult(
        tool_name="delete_channel",
        success=True,
        summary=f"Deleted channel `#{ch_name}` (`{ch_id}`).",
        data={"deleted_channel": snapshot},
        target_ids=[ch_id],
        previous_state=snapshot,
        new_state={"deleted": True},
        reversible=True,  # Can recreate metadata (with caveat on message history)
        verified=verified,
    )


async def bulk_delete_channels(ctx: ToolContext, args: Dict[str, Any]) -> ToolResult:
    channel_ids = [int(cid) for cid in (args.get("channel_ids") or [])]
    deleted: List[Dict[str, Any]] = []
    errors: List[str] = []
    deleted_ids: List[int] = []

    for cid in channel_ids:
        ch = ctx.guild.get_channel(cid)
        iso = PermissionChecker.check_resource_belongs_to_guild(ctx.guild, ch, "channel")
        if not iso.allowed:
            errors.append(f"{cid}: {iso.reason}")
            continue
        snap = ServerContextBuilder.serialize_channel(ch)
        await ch.delete(reason=f"Xypher AI Agent bulk delete by {ctx.author}")
        deleted.append(snap)
        deleted_ids.append(cid)
        await asyncio.sleep(0.05)

    return ToolResult(
        tool_name="bulk_delete_channels",
        success=len(deleted) > 0,
        summary=f"Deleted {len(deleted)}/{len(channel_ids)} channel(s)." + (f" Errors: {'; '.join(errors)}" if errors else ""),
        data={"deleted": deleted, "errors": errors},
        target_ids=deleted_ids,
        previous_state={"channels": deleted},
        new_state={"deleted_count": len(deleted)},
        reversible=False,
        verified=True,
        error="; ".join(errors) if errors and not deleted else None,
        status=StepStatus.SUCCESS if deleted else StepStatus.FAILED,
    )


async def rename_channel(ctx: ToolContext, args: Dict[str, Any]) -> ToolResult:
    ch = ctx.guild.get_channel(int(args["channel_id"]))
    iso = PermissionChecker.check_resource_belongs_to_guild(ctx.guild, ch, "channel")
    if not iso.allowed:
        return ToolResult(tool_name="rename_channel", success=False, summary=iso.reason or "Not found", error=iso.reason, status=StepStatus.FAILED)

    prev = {"name": ch.name}
    is_text = getattr(getattr(ch, "type", None), "name", "text") in ("text", "news", "forum")
    new_name = sanitize_channel_name(args["new_name"], is_text=is_text)
    await ch.edit(name=new_name, reason=f"Xypher AI Agent rename by {ctx.author}")
    verified = ch.name == new_name

    return ToolResult(
        tool_name="rename_channel",
        success=True,
        summary=f"Renamed channel `{prev['name']}` → `#{ch.name}` (`{ch.id}`).",
        data=ServerContextBuilder.serialize_channel(ch),
        target_ids=[ch.id],
        previous_state=prev,
        new_state={"name": ch.name},
        reversible=True,
        verified=verified,
        entities_referenced=[{"type": "channel", "id": str(ch.id), "name": ch.name, "relation": "renamed"}],
    )


async def edit_channel(ctx: ToolContext, args: Dict[str, Any]) -> ToolResult:
    ch = ctx.guild.get_channel(int(args["channel_id"]))
    iso = PermissionChecker.check_resource_belongs_to_guild(ctx.guild, ch, "channel")
    if not iso.allowed:
        return ToolResult(tool_name="edit_channel", success=False, summary=iso.reason or "Not found", error=iso.reason, status=StepStatus.FAILED)

    prev: Dict[str, Any] = {}
    kwargs: Dict[str, Any] = {"reason": f"Xypher AI Agent edit by {ctx.author}"}
    if args.get("name") is not None:
        prev["name"] = ch.name
        is_text = getattr(getattr(ch, "type", None), "name", "text") in ("text", "news", "forum")
        kwargs["name"] = sanitize_channel_name(args["name"], is_text=is_text)
    if args.get("topic") is not None and hasattr(ch, "topic"):
        prev["topic"] = ch.topic
        kwargs["topic"] = str(args["topic"])[:1024]
    if args.get("slowmode_delay") is not None and hasattr(ch, "slowmode_delay"):
        prev["slowmode_delay"] = ch.slowmode_delay
        kwargs["slowmode_delay"] = int(args["slowmode_delay"])
    if args.get("nsfw") is not None and hasattr(ch, "nsfw"):
        prev["nsfw"] = ch.nsfw
        kwargs["nsfw"] = bool(args["nsfw"])
    if args.get("position") is not None:
        prev["position"] = ch.position
        kwargs["position"] = int(args["position"])
    if args.get("user_limit") is not None and hasattr(ch, "user_limit"):
        prev["user_limit"] = ch.user_limit
        kwargs["user_limit"] = int(args["user_limit"])

    if len(kwargs) <= 1:
        return ToolResult(tool_name="edit_channel", success=False, summary="No editable attributes specified.", error="No changes provided.", status=StepStatus.FAILED)

    await ch.edit(**kwargs)
    serialized = ServerContextBuilder.serialize_channel(ch)
    return ToolResult(
        tool_name="edit_channel",
        success=True,
        summary=f"Updated channel `#{ch.name}` (`{ch.id}`).",
        data=serialized,
        target_ids=[ch.id],
        previous_state=prev,
        new_state=serialized,
        reversible=True,
        verified=True,
        entities_referenced=[{"type": "channel", "id": str(ch.id), "name": ch.name, "relation": "edited"}],
    )


async def move_channel(ctx: ToolContext, args: Dict[str, Any]) -> ToolResult:
    ch = ctx.guild.get_channel(int(args["channel_id"]))
    iso = PermissionChecker.check_resource_belongs_to_guild(ctx.guild, ch, "channel")
    if not iso.allowed:
        return ToolResult(tool_name="move_channel", success=False, summary=iso.reason or "Not found", error=iso.reason, status=StepStatus.FAILED)

    cat, err = _get_category_checked(ctx.guild, args.get("category_id"))
    if err:
        return ToolResult(tool_name="move_channel", success=False, summary=err, error=err, status=StepStatus.FAILED)

    prev = {"category_id": str(ch.category_id) if getattr(ch, "category_id", None) else None, "position": getattr(ch, "position", 0)}
    kwargs: Dict[str, Any] = {"category": cat, "reason": f"Xypher AI Agent move by {ctx.author}"}
    if args.get("position") is not None:
        kwargs["position"] = int(args["position"])
    if args.get("sync_permissions") is not None:
        kwargs["sync_permissions"] = bool(args["sync_permissions"])

    await ch.edit(**kwargs)
    return ToolResult(
        tool_name="move_channel",
        success=True,
        summary=f"Moved channel `#{ch.name}` (`{ch.id}`) to " + (f"category `{cat.name}`." if cat else "uncategorized."),
        data=ServerContextBuilder.serialize_channel(ch),
        target_ids=[ch.id],
        previous_state=prev,
        new_state={"category_id": str(cat.id) if cat else None, "position": getattr(ch, "position", 0)},
        reversible=True,
        verified=True,
        entities_referenced=[{"type": "channel", "id": str(ch.id), "name": ch.name, "relation": "moved"}],
    )


async def clone_channel(ctx: ToolContext, args: Dict[str, Any]) -> ToolResult:
    raw_cid = args.get("channel_id")
    if raw_cid is None or str(raw_cid).strip() == "":
        ch = ctx.channel
    else:
        ch = ctx.guild.get_channel(int(raw_cid))
    iso = PermissionChecker.check_resource_belongs_to_guild(ctx.guild, ch, "channel")
    if not iso.allowed:
        return ToolResult(tool_name="clone_channel", success=False, summary=iso.reason or "Not found", error=iso.reason, status=StepStatus.FAILED)

    new_name = args.get("new_name") or f"{ch.name}-clone"
    cloned = await ch.clone(name=new_name, reason=f"Xypher AI Agent clone by {ctx.author}")
    if args.get("category_id"):
        cat, err = _get_category_checked(ctx.guild, args["category_id"])
        if not err and cat:
            await cloned.edit(category=cat, reason=f"Xypher AI Agent clone category by {ctx.author}")

    serialized = ServerContextBuilder.serialize_channel(cloned)
    return ToolResult(
        tool_name="clone_channel",
        success=True,
        summary=f"Cloned `#{ch.name}` → `#{cloned.name}` (`{cloned.id}`).",
        data=serialized,
        target_ids=[cloned.id],
        new_state=serialized,
        reversible=True,
        verified=True,
        entities_referenced=[{"type": "channel", "id": str(cloned.id), "name": cloned.name, "relation": "created"}],
    )


async def reorder_channels(ctx: ToolContext, args: Dict[str, Any]) -> ToolResult:
    ordered_ids = [int(cid) for cid in (args.get("ordered_channel_ids") or [])]
    prev_entries: List[Dict[str, Any]] = []
    moved_ids: List[int] = []

    for pos, cid in enumerate(ordered_ids):
        ch = ctx.guild.get_channel(cid)
        iso = PermissionChecker.check_resource_belongs_to_guild(ctx.guild, ch, "channel")
        if not iso.allowed:
            return ToolResult(tool_name="reorder_channels", success=False, summary=iso.reason or f"Channel {cid} not found", error=iso.reason, status=StepStatus.FAILED)
        prev_entries.append({"id": str(ch.id), "position": getattr(ch, "position", 0), "category_id": str(ch.category_id) if getattr(ch, "category_id", None) else None})
        await ch.edit(position=pos, reason=f"Xypher AI Agent reorder by {ctx.author}")
        moved_ids.append(ch.id)

    return ToolResult(
        tool_name="reorder_channels",
        success=True,
        summary=f"Reordered {len(moved_ids)} channel(s).",
        data={"ordered_channel_ids": [str(i) for i in moved_ids]},
        target_ids=moved_ids,
        previous_state={"channels": prev_entries},
        new_state={"ordered_channel_ids": [str(i) for i in moved_ids]},
        reversible=True,
        verified=True,
    )


async def sync_channel_permissions(ctx: ToolContext, args: Dict[str, Any]) -> ToolResult:
    ch = ctx.guild.get_channel(int(args["channel_id"]))
    iso = PermissionChecker.check_resource_belongs_to_guild(ctx.guild, ch, "channel")
    if not iso.allowed:
        return ToolResult(tool_name="sync_channel_permissions", success=False, summary=iso.reason or "Not found", error=iso.reason, status=StepStatus.FAILED)
    if not getattr(ch, "category", None):
        return ToolResult(tool_name="sync_channel_permissions", success=False, summary="Channel has no parent category to sync with.", error="No parent category.", status=StepStatus.FAILED)

    await ch.edit(sync_permissions=True, reason=f"Xypher AI Agent sync permissions by {ctx.author}")
    return ToolResult(
        tool_name="sync_channel_permissions",
        success=True,
        summary=f"Synchronized permissions of `#{ch.name}` (`{ch.id}`) with category `{ch.category.name}`.",
        data=ServerContextBuilder.serialize_channel(ch),
        target_ids=[ch.id],
        reversible=False,
        verified=True,
    )


def register_channel_tools(registry: ToolRegistry) -> None:
    registry.register(
        ToolDefinition(
            name="create_channel",
            description="Create a new text, voice, announcement, forum, or stage channel, optionally inside a category.",
            category="channels",
            parameters={
                "type": "object",
                "properties": {
                    "name": {"type": "string", "minLength": 1, "maxLength": 100},
                    "channel_type": {"type": "string", "enum": ["text", "voice", "announcement", "forum", "stage"]},
                    "category_id": {"type": "string", "x-snowflake": True},
                    "topic": {"type": "string", "maxLength": 1024},
                    "slowmode_delay": {"type": "integer", "minimum": 0, "maximum": 21600},
                    "nsfw": {"type": "boolean"},
                    "user_limit": {"type": "integer", "minimum": 0, "maximum": 99},
                    "bitrate": {"type": "integer", "minimum": 8000, "maximum": 384000},
                },
                "required": ["name"],
            },
            handler=create_channel,
            risk=RiskLevel.LOW,
            user_permissions=["manage_channels"],
            bot_permissions=["manage_channels"],
            reversible=True,
            mutating=True,
        )
    )
    registry.register(
        ToolDefinition(
            name="bulk_create_channels",
            description="Create multiple channels at once (up to 15), optionally inside a specified category.",
            category="channels",
            parameters={
                "type": "object",
                "properties": {
                    "category_id": {"type": "string", "x-snowflake": True},
                    "channels": {
                        "type": "array",
                        "minItems": 1,
                        "maxItems": 15,
                        "items": {
                            "type": "object",
                            "properties": {
                                "name": {"type": "string", "minLength": 1, "maxLength": 100},
                                "channel_type": {"type": "string", "enum": ["text", "voice", "announcement", "forum"]},
                                "topic": {"type": "string", "maxLength": 1024},
                                "slowmode_delay": {"type": "integer", "minimum": 0, "maximum": 21600},
                                "nsfw": {"type": "boolean"},
                            },
                            "required": ["name"],
                        },
                    },
                },
                "required": ["channels"],
            },
            handler=bulk_create_channels,
            risk=RiskLevel.LOW,
            user_permissions=["manage_channels"],
            bot_permissions=["manage_channels"],
            reversible=True,
            mutating=True,
        )
    )
    registry.register(
        ToolDefinition(
            name="delete_channel",
            description="Delete an existing channel by ID (destructive — requires confirmation).",
            category="channels",
            parameters={
                "type": "object",
                "properties": {
                    "channel_id": {"type": "string", "x-snowflake": True},
                    "reason": {"type": "string", "maxLength": 200},
                },
                "required": ["channel_id"],
            },
            handler=delete_channel,
            risk=RiskLevel.HIGH,
            user_permissions=["manage_channels"],
            bot_permissions=["manage_channels"],
            reversible=True,
            mutating=True,
        )
    )
    registry.register(
        ToolDefinition(
            name="bulk_delete_channels",
            description="Delete multiple channels by IDs (destructive — requires confirmation).",
            category="channels",
            parameters={
                "type": "object",
                "properties": {
                    "channel_ids": {
                        "type": "array",
                        "minItems": 1,
                        "maxItems": 25,
                        "items": {"type": "string", "x-snowflake": True},
                    },
                    "reason": {"type": "string", "maxLength": 200},
                },
                "required": ["channel_ids"],
            },
            handler=bulk_delete_channels,
            risk=RiskLevel.CRITICAL,
            user_permissions=["manage_channels"],
            bot_permissions=["manage_channels"],
            reversible=False,
            mutating=True,
        )
    )
    registry.register(
        ToolDefinition(
            name="rename_channel",
            description="Rename an existing channel.",
            category="channels",
            parameters={
                "type": "object",
                "properties": {
                    "channel_id": {"type": "string", "x-snowflake": True},
                    "new_name": {"type": "string", "minLength": 1, "maxLength": 100},
                },
                "required": ["channel_id", "new_name"],
            },
            handler=rename_channel,
            risk=RiskLevel.LOW,
            user_permissions=["manage_channels"],
            bot_permissions=["manage_channels"],
            reversible=True,
            mutating=True,
        )
    )
    registry.register(
        ToolDefinition(
            name="edit_channel",
            description="Edit channel topic, slowmode_delay, NSFW flag, name, position, or voice user_limit.",
            category="channels",
            parameters={
                "type": "object",
                "properties": {
                    "channel_id": {"type": "string", "x-snowflake": True},
                    "name": {"type": "string", "minLength": 1, "maxLength": 100},
                    "topic": {"type": "string", "maxLength": 1024},
                    "slowmode_delay": {"type": "integer", "minimum": 0, "maximum": 21600},
                    "nsfw": {"type": "boolean"},
                    "position": {"type": "integer", "minimum": 0, "maximum": 500},
                    "user_limit": {"type": "integer", "minimum": 0, "maximum": 99},
                },
                "required": ["channel_id"],
            },
            handler=edit_channel,
            risk=RiskLevel.LOW,
            user_permissions=["manage_channels"],
            bot_permissions=["manage_channels"],
            reversible=True,
            mutating=True,
        )
    )
    registry.register(
        ToolDefinition(
            name="move_channel",
            description="Move a channel into another category (or remove from category if category_id omitted) and/or change position.",
            category="channels",
            parameters={
                "type": "object",
                "properties": {
                    "channel_id": {"type": "string", "x-snowflake": True},
                    "category_id": {"type": "string", "x-snowflake": True},
                    "position": {"type": "integer", "minimum": 0, "maximum": 500},
                    "sync_permissions": {"type": "boolean"},
                },
                "required": ["channel_id"],
            },
            handler=move_channel,
            risk=RiskLevel.LOW,
            user_permissions=["manage_channels"],
            bot_permissions=["manage_channels"],
            reversible=True,
            mutating=True,
        )
    )
    registry.register(
        ToolDefinition(
            name="clone_channel",
            description="Clone, duplicate, or copy an existing channel (defaults to the current channel if channel_id is omitted), preserving its permissions and optionally giving it a new name or moving it to another category.",
            category="channels",
            parameters={
                "type": "object",
                "properties": {
                    "channel_id": {"type": "string", "x-snowflake": True},
                    "new_name": {"type": "string", "minLength": 1, "maxLength": 100},
                    "category_id": {"type": "string", "x-snowflake": True},
                },
                "required": [],
            },
            handler=clone_channel,
            risk=RiskLevel.LOW,
            user_permissions=["manage_channels"],
            bot_permissions=["manage_channels"],
            reversible=True,
            mutating=True,
        )
    )
    registry.register(
        ToolDefinition(
            name="reorder_channels",
            description="Reorder channels according to an explicit list of channel IDs.",
            category="channels",
            parameters={
                "type": "object",
                "properties": {
                    "ordered_channel_ids": {
                        "type": "array",
                        "minItems": 1,
                        "maxItems": 30,
                        "items": {"type": "string", "x-snowflake": True},
                    }
                },
                "required": ["ordered_channel_ids"],
            },
            handler=reorder_channels,
            risk=RiskLevel.LOW,
            user_permissions=["manage_channels"],
            bot_permissions=["manage_channels"],
            reversible=True,
            mutating=True,
        )
    )
    registry.register(
        ToolDefinition(
            name="sync_channel_permissions",
            description="Synchronize a channel's permission overwrites with its parent category.",
            category="channels",
            parameters={
                "type": "object",
                "properties": {
                    "channel_id": {"type": "string", "x-snowflake": True},
                },
                "required": ["channel_id"],
            },
            handler=sync_channel_permissions,
            risk=RiskLevel.MEDIUM,
            user_permissions=["manage_channels", "manage_roles"],
            bot_permissions=["manage_channels", "manage_roles"],
            reversible=False,
            mutating=True,
        )
    )
