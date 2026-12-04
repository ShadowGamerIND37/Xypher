# ╔══════════════════════════════════════════════════════════════════╗
# ║   Xypher AI Agent V2 — Category Management Tools                 ║
# ║   © 2026 ShadowGamerIND — MIT License                            ║
# ╚══════════════════════════════════════════════════════════════════╝

from __future__ import annotations

import asyncio
from typing import Any, Dict, List

from ..context import ServerContextBuilder
from ..models import RiskLevel, StepStatus, ToolContext, ToolDefinition, ToolResult
from ..permissions import PermissionChecker
from ..tool_registry import ToolRegistry


async def create_category(ctx: ToolContext, args: Dict[str, Any]) -> ToolResult:
    name = str(args["name"]).strip()[:100]
    kwargs: Dict[str, Any] = {"name": name, "reason": f"Xypher AI Agent create category by {ctx.author}"}
    if args.get("position") is not None:
        kwargs["position"] = int(args["position"])
    cat = await ctx.guild.create_category(**kwargs)

    data = {"id": str(cat.id), "name": cat.name, "position": getattr(cat, "position", 0)}
    return ToolResult(
        tool_name="create_category",
        success=True,
        summary=f"Created category `{cat.name}` (`{cat.id}`).",
        data=data,
        target_ids=[cat.id],
        new_state=data,
        reversible=True,
        verified=True,
        entities_referenced=[{"type": "category", "id": str(cat.id), "name": cat.name, "relation": "created"}],
    )


async def rename_category(ctx: ToolContext, args: Dict[str, Any]) -> ToolResult:
    cat = ctx.guild.get_channel(int(args["category_id"]))
    iso = PermissionChecker.check_resource_belongs_to_guild(ctx.guild, cat, "category")
    if not iso.allowed:
        return ToolResult(tool_name="rename_category", success=False, summary=iso.reason or "Not found", error=iso.reason, status=StepStatus.FAILED)

    prev = {"name": cat.name}
    new_name = str(args["new_name"]).strip()[:100]
    await cat.edit(name=new_name, reason=f"Xypher AI Agent rename category by {ctx.author}")

    return ToolResult(
        tool_name="rename_category",
        success=True,
        summary=f"Renamed category `{prev['name']}` → `{cat.name}` (`{cat.id}`).",
        data={"id": str(cat.id), "name": cat.name},
        target_ids=[cat.id],
        previous_state=prev,
        new_state={"name": cat.name},
        reversible=True,
        verified=cat.name == new_name,
        entities_referenced=[{"type": "category", "id": str(cat.id), "name": cat.name, "relation": "renamed"}],
    )


async def delete_category(ctx: ToolContext, args: Dict[str, Any]) -> ToolResult:
    cat = ctx.guild.get_channel(int(args["category_id"]))
    iso = PermissionChecker.check_resource_belongs_to_guild(ctx.guild, cat, "category")
    if not iso.allowed:
        return ToolResult(tool_name="delete_category", success=False, summary=iso.reason or "Not found", error=iso.reason, status=StepStatus.FAILED)

    delete_children = bool(args.get("delete_channels", False))
    children = list(getattr(cat, "channels", []))
    deleted_children: List[Dict[str, Any]] = []
    target_ids: List[int] = [cat.id]
    reason = f"Xypher AI Agent delete category by {ctx.author}"

    if delete_children:
        for child in children:
            deleted_children.append(ServerContextBuilder.serialize_channel(child))
            target_ids.append(child.id)
            await child.delete(reason=reason)
            await asyncio.sleep(0.05)

    cat_name = cat.name
    await cat.delete(reason=reason)

    return ToolResult(
        tool_name="delete_category",
        success=True,
        summary=f"Deleted category `{cat_name}` (`{target_ids[0]}`)"
        + (f" and {len(deleted_children)} child channel(s)." if delete_children else "."),
        data={"deleted_category_id": str(target_ids[0]), "deleted_children": deleted_children},
        target_ids=target_ids,
        previous_state={"name": cat_name, "children": deleted_children},
        new_state={"deleted": True},
        reversible=False,
        verified=ctx.guild.get_channel(target_ids[0]) is None,
    )


async def move_channels_to_category(ctx: ToolContext, args: Dict[str, Any]) -> ToolResult:
    cat = ctx.guild.get_channel(int(args["category_id"]))
    iso = PermissionChecker.check_resource_belongs_to_guild(ctx.guild, cat, "category")
    if not iso.allowed:
        return ToolResult(tool_name="move_channels_to_category", success=False, summary=iso.reason or "Not found", error=iso.reason, status=StepStatus.FAILED)

    prev_entries: List[Dict[str, Any]] = []
    moved: List[Dict[str, Any]] = []
    moved_ids: List[int] = []
    entities: List[Dict[str, Any]] = [{"type": "category", "id": str(cat.id), "name": cat.name, "relation": "referenced"}]

    for cid_str in args["channel_ids"]:
        ch = ctx.guild.get_channel(int(cid_str))
        c_iso = PermissionChecker.check_resource_belongs_to_guild(ctx.guild, ch, "channel")
        if not c_iso.allowed:
            return ToolResult(tool_name="move_channels_to_category", success=False, summary=c_iso.reason or f"Channel {cid_str} not found", error=c_iso.reason, status=StepStatus.FAILED)
        prev_entries.append(
            {
                "id": str(ch.id),
                "category_id": str(ch.category_id) if getattr(ch, "category_id", None) else None,
                "position": getattr(ch, "position", 0),
            }
        )
        await ch.edit(category=cat, reason=f"Xypher AI Agent move channels by {ctx.author}")
        moved.append(ServerContextBuilder.serialize_channel(ch))
        moved_ids.append(ch.id)
        entities.append({"type": "channel", "id": str(ch.id), "name": ch.name, "relation": "moved"})

    return ToolResult(
        tool_name="move_channels_to_category",
        success=True,
        summary=f"Moved {len(moved)} channel(s) into category `{cat.name}` (`{cat.id}`).",
        data={"category_id": str(cat.id), "channels": moved},
        target_ids=moved_ids,
        previous_state={"channels": prev_entries},
        new_state={"category_id": str(cat.id), "channel_ids": [str(i) for i in moved_ids]},
        reversible=True,
        verified=True,
        entities_referenced=entities,
    )


async def reorganize_category(ctx: ToolContext, args: Dict[str, Any]) -> ToolResult:
    cat = ctx.guild.get_channel(int(args["category_id"]))
    iso = PermissionChecker.check_resource_belongs_to_guild(ctx.guild, cat, "category")
    if not iso.allowed:
        return ToolResult(tool_name="reorganize_category", success=False, summary=iso.reason or "Not found", error=iso.reason, status=StepStatus.FAILED)

    prev_entries: List[Dict[str, Any]] = []
    updated_ids: List[int] = []
    reason = f"Xypher AI Agent reorganize category by {ctx.author}"

    if args.get("new_name"):
        await cat.edit(name=str(args["new_name"]).strip()[:100], reason=reason)

    ordered_ids = [int(c) for c in (args.get("ordered_channel_ids") or [])]
    for pos, cid in enumerate(ordered_ids):
        ch = ctx.guild.get_channel(cid)
        if not ch or not PermissionChecker.check_resource_belongs_to_guild(ctx.guild, ch, "channel").allowed:
            continue
        prev_entries.append(
            {
                "id": str(ch.id),
                "category_id": str(ch.category_id) if getattr(ch, "category_id", None) else None,
                "position": getattr(ch, "position", 0),
            }
        )
        await ch.edit(category=cat, position=pos, reason=reason)
        updated_ids.append(ch.id)

    return ToolResult(
        tool_name="reorganize_category",
        success=True,
        summary=f"Reorganized category `{cat.name}` (`{cat.id}`) with {len(updated_ids)} channel(s).",
        data={"category_id": str(cat.id), "category_name": cat.name, "ordered_channel_ids": [str(i) for i in updated_ids]},
        target_ids=updated_ids or [cat.id],
        previous_state={"channels": prev_entries},
        new_state={"category_id": str(cat.id), "ordered_channel_ids": [str(i) for i in updated_ids]},
        reversible=True,
        verified=True,
        entities_referenced=[{"type": "category", "id": str(cat.id), "name": cat.name, "relation": "reorganized"}],
    )


async def clone_category_layout(ctx: ToolContext, args: Dict[str, Any]) -> ToolResult:
    source_cat = ctx.guild.get_channel(int(args["source_category_id"]))
    iso = PermissionChecker.check_resource_belongs_to_guild(ctx.guild, source_cat, "category")
    if not iso.allowed:
        return ToolResult(tool_name="clone_category_layout", success=False, summary=iso.reason or "Source category not found", error=iso.reason, status=StepStatus.FAILED)

    new_name = str(args["new_category_name"]).strip()[:100]
    prefix = str(args.get("channel_prefix") or "").strip()
    reason = f"Xypher AI Agent clone category layout by {ctx.author}"

    new_cat = await ctx.guild.create_category(name=new_name, reason=reason)
    created_ids: List[int] = [new_cat.id]
    created_channels: List[Dict[str, Any]] = []
    entities: List[Dict[str, Any]] = [{"type": "category", "id": str(new_cat.id), "name": new_cat.name, "relation": "created"}]

    children = sorted(getattr(source_cat, "channels", []), key=lambda c: getattr(c, "position", 0))
    for child in children[:20]:
        ch_type = getattr(getattr(child, "type", None), "name", "text").lower()
        target_name = f"{prefix}{child.name}"[:100]
        if ch_type == "voice":
            created = await ctx.guild.create_voice_channel(name=target_name, category=new_cat, reason=reason)
        elif ch_type == "forum":
            created = await ctx.guild.create_forum(name=target_name, category=new_cat, topic=getattr(child, "topic", None), reason=reason)
        else:
            created = await ctx.guild.create_text_channel(
                name=target_name,
                category=new_cat,
                topic=getattr(child, "topic", None),
                slowmode_delay=getattr(child, "slowmode_delay", 0) or 0,
                nsfw=bool(getattr(child, "nsfw", False)),
                reason=reason,
            )
        created_ids.append(created.id)
        created_channels.append(ServerContextBuilder.serialize_channel(created))
        entities.append({"type": "channel", "id": str(created.id), "name": created.name, "relation": "created"})
        await asyncio.sleep(0.05)

    return ToolResult(
        tool_name="clone_category_layout",
        success=True,
        summary=f"Recreated structure of `{source_cat.name}` into new category `{new_cat.name}` (`{new_cat.id}`) with {len(created_channels)} channel(s).",
        data={"category_id": str(new_cat.id), "category_name": new_cat.name, "channels": created_channels},
        target_ids=created_ids,
        new_state={"category_id": str(new_cat.id), "channels": created_channels},
        reversible=True,
        verified=True,
        entities_referenced=entities,
    )


def _delete_category_risk(args: Dict[str, Any]) -> RiskLevel:
    return RiskLevel.CRITICAL if args.get("delete_channels") else RiskLevel.HIGH


def register_category_tools(registry: ToolRegistry) -> None:
    registry.register(
        ToolDefinition(
            name="create_category",
            description="Create a new channel category in the server.",
            category="categories",
            parameters={
                "type": "object",
                "properties": {
                    "name": {"type": "string", "minLength": 1, "maxLength": 100},
                    "position": {"type": "integer", "minimum": 0, "maximum": 500},
                },
                "required": ["name"],
            },
            handler=create_category,
            risk=RiskLevel.LOW,
            user_permissions=["manage_channels"],
            bot_permissions=["manage_channels"],
            reversible=True,
            mutating=True,
        )
    )
    registry.register(
        ToolDefinition(
            name="rename_category",
            description="Rename an existing category.",
            category="categories",
            parameters={
                "type": "object",
                "properties": {
                    "category_id": {"type": "string", "x-snowflake": True},
                    "new_name": {"type": "string", "minLength": 1, "maxLength": 100},
                },
                "required": ["category_id", "new_name"],
            },
            handler=rename_category,
            risk=RiskLevel.LOW,
            user_permissions=["manage_channels"],
            bot_permissions=["manage_channels"],
            reversible=True,
            mutating=True,
        )
    )
    registry.register(
        ToolDefinition(
            name="delete_category",
            description="Delete a category and optionally all channels inside it (destructive — requires confirmation).",
            category="categories",
            parameters={
                "type": "object",
                "properties": {
                    "category_id": {"type": "string", "x-snowflake": True},
                    "delete_channels": {"type": "boolean"},
                },
                "required": ["category_id"],
            },
            handler=delete_category,
            risk=_delete_category_risk,
            user_permissions=["manage_channels"],
            bot_permissions=["manage_channels"],
            reversible=False,
            mutating=True,
        )
    )
    registry.register(
        ToolDefinition(
            name="move_channels_to_category",
            description="Move multiple channels into a target category.",
            category="categories",
            parameters={
                "type": "object",
                "properties": {
                    "category_id": {"type": "string", "x-snowflake": True},
                    "channel_ids": {
                        "type": "array",
                        "minItems": 1,
                        "maxItems": 25,
                        "items": {"type": "string", "x-snowflake": True},
                    },
                },
                "required": ["category_id", "channel_ids"],
            },
            handler=move_channels_to_category,
            risk=RiskLevel.LOW,
            user_permissions=["manage_channels"],
            bot_permissions=["manage_channels"],
            reversible=True,
            mutating=True,
        )
    )
    registry.register(
        ToolDefinition(
            name="reorganize_category",
            description="Reorganize a category's name and/or the order of channels inside it.",
            category="categories",
            parameters={
                "type": "object",
                "properties": {
                    "category_id": {"type": "string", "x-snowflake": True},
                    "new_name": {"type": "string", "minLength": 1, "maxLength": 100},
                    "ordered_channel_ids": {
                        "type": "array",
                        "maxItems": 30,
                        "items": {"type": "string", "x-snowflake": True},
                    },
                },
                "required": ["category_id"],
            },
            handler=reorganize_category,
            risk=RiskLevel.LOW,
            user_permissions=["manage_channels"],
            bot_permissions=["manage_channels"],
            reversible=True,
            mutating=True,
        )
    )
    registry.register(
        ToolDefinition(
            name="clone_category_layout",
            description="Recreate the channel structure of an existing category under a brand new category name.",
            category="categories",
            parameters={
                "type": "object",
                "properties": {
                    "source_category_id": {"type": "string", "x-snowflake": True},
                    "new_category_name": {"type": "string", "minLength": 1, "maxLength": 100},
                    "channel_prefix": {"type": "string", "maxLength": 20},
                },
                "required": ["source_category_id", "new_category_name"],
            },
            handler=clone_category_layout,
            risk=RiskLevel.LOW,
            user_permissions=["manage_channels"],
            bot_permissions=["manage_channels"],
            reversible=True,
            mutating=True,
        )
    )
