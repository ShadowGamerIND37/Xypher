# ╔══════════════════════════════════════════════════════════════════╗
# ║   Xypher AI V5 — Media Generation & Version/Changelog Tools      ║
# ║   © 2026 ShadowGamerIND — MIT License                            ║
# ╚══════════════════════════════════════════════════════════════════╝

from __future__ import annotations

from typing import Any, Dict

from ..generators.media_generator import (
    generate_banner,
    generate_gif,
    generate_image,
    generate_logo,
)
from ..models import RiskLevel, ToolContext, ToolDefinition, ToolResult
from ..release_info import (
    AI_ENGINE_VERSION,
    BOT_FULL_VERSION,
    BOT_VERSION,
    RELEASES,
    format_changelog_markdown,
    get_release,
)
from ..tool_registry import ToolRegistry


def _attach(ctx: ToolContext, attachment) -> None:
    if not hasattr(ctx, "_generated_attachments") or ctx._generated_attachments is None:
        ctx._generated_attachments = []
    ctx._generated_attachments.append(attachment)


async def generate_banner_tool(ctx: ToolContext, args: Dict[str, Any]) -> ToolResult:
    title = str(args.get("title") or "Xypher").strip()
    subtitle = str(args.get("subtitle") or "").strip()
    color = str(args.get("color") or "cyber").strip()
    width = int(args.get("width") or 960)
    height = int(args.get("height") or 540)
    badge = str(args.get("badge") or "").strip()
    style = str(args.get("style") or "modern").strip()

    res = await generate_banner(
        title=title,
        subtitle=subtitle,
        color=color,
        width=width,
        height=height,
        badge=badge,
        style=style,
    )
    _attach(ctx, res.to_attachment())
    return ToolResult(
        tool_name="generate_banner",
        success=True,
        summary=res.summary,
        data={
            "filename": res.filename,
            "width": res.width,
            "height": res.height,
            "color": color,
            "size_kb": round(len(res.content) / 1024, 1),
            "attached_to_discord": True,
        },
        verified=True,
    )


async def generate_logo_tool(ctx: ToolContext, args: Dict[str, Any]) -> ToolResult:
    brand = str(args.get("brand") or "Xypher").strip()
    tagline = str(args.get("tagline") or "").strip()
    color = str(args.get("color") or "cyber").strip()
    shape = str(args.get("shape") or "hexagon").strip()
    size = int(args.get("size") or 512)
    transparent = bool(args.get("transparent", False))

    res = await generate_logo(
        brand=brand,
        tagline=tagline,
        color=color,
        shape=shape,
        size=size,
        transparent=transparent,
    )
    _attach(ctx, res.to_attachment())
    return ToolResult(
        tool_name="generate_logo",
        success=True,
        summary=res.summary,
        data={
            "filename": res.filename,
            "size": res.width,
            "shape": shape,
            "color": color,
            "transparent": transparent,
            "size_kb": round(len(res.content) / 1024, 1),
            "attached_to_discord": True,
        },
        verified=True,
    )


async def generate_gif_tool(ctx: ToolContext, args: Dict[str, Any]) -> ToolResult:
    text = str(args.get("text") or "XYPHER").strip()
    subtitle = str(args.get("subtitle") or "").strip()
    style = str(args.get("style") or "neon_pulse").strip()
    color = str(args.get("color") or "cyber").strip()
    width = int(args.get("width") or 640)
    height = int(args.get("height") or 280)

    res = await generate_gif(
        text=text,
        subtitle=subtitle,
        style=style,
        color=color,
        width=width,
        height=height,
    )
    _attach(ctx, res.to_attachment())
    return ToolResult(
        tool_name="generate_gif",
        success=True,
        summary=res.summary,
        data={
            "filename": res.filename,
            "width": res.width,
            "height": res.height,
            "style": style,
            "color": color,
            "size_kb": round(len(res.content) / 1024, 1),
            "attached_to_discord": True,
        },
        verified=True,
    )


async def generate_image_tool(ctx: ToolContext, args: Dict[str, Any]) -> ToolResult:
    prompt = str(args.get("prompt") or "Xypher visual").strip()
    width = int(args.get("width") or 960)
    height = int(args.get("height") or 540)
    color = args.get("color")

    res = await generate_image(
        prompt=prompt,
        width=width,
        height=height,
        color=str(color) if color else None,
        prefer_ai=True,
    )
    _attach(ctx, res.to_attachment())
    return ToolResult(
        tool_name="generate_image",
        success=True,
        summary=res.summary,
        data={
            "filename": res.filename,
            "width": res.width,
            "height": res.height,
            "engine": res.engine,
            "size_kb": round(len(res.content) / 1024, 1),
            "attached_to_discord": True,
        },
        verified=True,
    )


async def get_bot_version_and_changelog_tool(ctx: ToolContext, args: Dict[str, Any]) -> ToolResult:
    version = args.get("version")
    rel = get_release(str(version) if version else None)
    md = format_changelog_markdown(rel.version)
    return ToolResult(
        tool_name="get_bot_version_and_changelog",
        success=True,
        summary=f"Retrieved `{BOT_FULL_VERSION}` release info & changelog (`{rel.full_version} — {rel.codename}`).",
        data={
            "bot_version": BOT_VERSION,
            "bot_full_version": BOT_FULL_VERSION,
            "ai_engine": f"Xypher AI {AI_ENGINE_VERSION}",
            "release_version": rel.full_version,
            "codename": rel.codename,
            "release_date": rel.release_date,
            "available_versions": [r.version for r in RELEASES],
            "formatted_changelog": md,
        },
        verified=True,
    )


def register_media_and_release_tools(registry: ToolRegistry) -> None:
    registry.register(
        ToolDefinition(
            name="generate_banner",
            category="media",
            description=(
                "Generate and attach a real high-resolution PNG banner image (custom width×height like 960×540 or 1280×480, "
                "any color name or hex code like 'red' or '#ef4444', centered bold title, optional subtitle and pill badge)."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "title": {"type": "string", "description": "Main centered text on the banner (e.g. 'test', 'Welcome to Server')"},
                    "subtitle": {"type": "string", "description": "Optional subtitle below the main title"},
                    "color": {"type": "string", "description": "Color theme or hex code (red, crimson, blue, cyber, neon, purple, gold, emerald, dark, sunset, matrix, #ff0033)"},
                    "width": {"type": "integer", "description": "Banner width in pixels (default 960, max 1920)"},
                    "height": {"type": "integer", "description": "Banner height in pixels (default 540, max 1080)"},
                    "badge": {"type": "string", "description": "Optional small pill badge text above title (e.g. 'LIVE', 'OFFICIAL')"},
                    "style": {"type": "string", "enum": ["modern", "minimal"], "description": "Visual style"},
                },
                "required": ["title"],
            },
            handler=generate_banner_tool,
            risk=RiskLevel.LOW,
            mutating=False,
        )
    )

    registry.register(
        ToolDefinition(
            name="generate_logo",
            category="media",
            description=(
                "Generate and attach a real high-resolution PNG logo/emblem (default 512×512) with selectable geometric shape "
                "(hexagon, shield, circle, diamond, star), glowing rings, brand name/monogram, tagline, and optional transparent background."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "brand": {"type": "string", "description": "Brand or server name/initials for the logo"},
                    "tagline": {"type": "string", "description": "Optional short tagline below emblem"},
                    "color": {"type": "string", "description": "Color theme or hex code (cyber, red, blue, gold, purple, emerald, neon, dark, #5865f2)"},
                    "shape": {"type": "string", "enum": ["hexagon", "shield", "circle", "diamond", "ring", "star"], "description": "Emblem geometry"},
                    "size": {"type": "integer", "description": "Square PNG size in pixels (default 512, max 1024)"},
                    "transparent": {"type": "boolean", "description": "If true, render emblem on a transparent PNG background"},
                },
                "required": ["brand"],
            },
            handler=generate_logo_tool,
            risk=RiskLevel.LOW,
            mutating=False,
        )
    )

    registry.register(
        ToolDefinition(
            name="generate_gif",
            category="media",
            description=(
                "Generate and attach a real looping animated .gif banner/badge with smooth multi-frame animation "
                "(styles: neon_pulse, wave, typing, matrix, rainbow, sparkle)."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "text": {"type": "string", "description": "Main animated text"},
                    "subtitle": {"type": "string", "description": "Optional subtitle text"},
                    "style": {"type": "string", "enum": ["neon_pulse", "wave", "typing", "matrix", "rainbow", "sparkle"], "description": "Animation effect style"},
                    "color": {"type": "string", "description": "Color theme or hex code (cyber, red, neon, purple, matrix, gold, blue)"},
                    "width": {"type": "integer", "description": "GIF width in pixels (default 640, max 960)"},
                    "height": {"type": "integer", "description": "GIF height in pixels (default 280, max 540)"},
                },
                "required": ["text"],
            },
            handler=generate_gif_tool,
            risk=RiskLevel.LOW,
            mutating=False,
        )
    )

    registry.register(
        ToolDefinition(
            name="generate_image",
            category="media",
            description=(
                "Generate and attach a real PNG image, poster, card, thumbnail, or AI artwork directly to Discord from any natural-language prompt."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "prompt": {"type": "string", "description": "Detailed visual description of the image, poster, thumbnail, or artwork to create"},
                    "width": {"type": "integer", "description": "Image width in pixels (default 960)"},
                    "height": {"type": "integer", "description": "Image height in pixels (default 540)"},
                    "color": {"type": "string", "description": "Optional dominant color theme or hex code"},
                },
                "required": ["prompt"],
            },
            handler=generate_image_tool,
            risk=RiskLevel.LOW,
            mutating=False,
        )
    )

    registry.register(
        ToolDefinition(
            name="get_bot_version_and_changelog",
            category="utility",
            description=(
                f"Get Xypher's official bot version ({BOT_FULL_VERSION}), AI engine version, and latest custom-emoji changelogs/updates/upgrades."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "version": {"type": "string", "description": f"Optional specific release version (e.g. '{BOT_VERSION}', 'v2.3B', 'v2.2', 'latest')"},
                },
                "required": [],
            },
            handler=get_bot_version_and_changelog_tool,
            risk=RiskLevel.LOW,
            mutating=False,
        )
    )
