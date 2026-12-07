# ╔══════════════════════════════════════════════════════════════════╗
# ║   Tests for Xypher v3.0B Version/Changelogs & Media Studio       ║
# ╚══════════════════════════════════════════════════════════════════╝

from __future__ import annotations

import io
from types import SimpleNamespace
from unittest.mock import AsyncMock

import discord
import pytest
from PIL import Image

from ai_agent.generators.media_generator import (
    generate_banner,
    generate_gif,
    generate_image,
    generate_logo,
)
from ai_agent.models import AgentResponse, ToolContext
from ai_agent.output_engine import AIChatOutputView, build_output_embeds
from ai_agent.release_info import (
    BOT_FULL_VERSION,
    BOT_VERSION,
    ChangelogBrowserView,
    build_changelog_embed,
    build_version_embed,
    format_changelog_markdown,
    get_release,
)
from ai_agent.report_ui import AgentReportView, build_result_embed
from ai_agent.tool_registry import ToolRegistry
from ai_agent.tools import register_all_tools


@pytest.mark.asyncio
async def test_bot_version_v30b_and_interactive_changelogs():
    assert BOT_VERSION == "v3.0B"
    assert BOT_FULL_VERSION == "Xypher v3.0B"

    md = format_changelog_markdown()
    assert "Xypher v3.0B" in md
    assert "<:" in md or "<a:" in md  # uses Xypher custom emojis

    rel_previous = get_release("v2.3B")
    assert rel_previous.version == "v2.3B"
    assert rel_previous.badge == "STABLE"
    rel_old = get_release("v2.2")
    assert rel_old.version == "v2.2"

    c_embed = build_changelog_embed()
    assert "Xypher v3.0B" in (c_embed.title or "")
    v_embed = build_version_embed(tool_count=89)
    assert "Xypher v3.0B" in (v_embed.title or "")

    view = ChangelogBrowserView(current_version=BOT_VERSION, requester_id=1)
    assert view.has_components_v2()
    assert any(
        isinstance(component, discord.ui.Select) and len(component.options) >= 4
        for component in view.walk_children()
    )
    assert {button.label for button in view.walk_children() if isinstance(button, discord.ui.Button)} == {
        "Bot Version Info",
        "Dismiss",
    }
    view.to_components()

    release_select = view.release_select
    release_select._values = ["v2.2"]
    interaction = SimpleNamespace(response=SimpleNamespace(edit_message=AsyncMock()))
    await release_select.callback(interaction)
    assert view.current_version == "v2.2"
    assert any(option.value == "v2.2" and option.default for option in view.release_select.options)
    edit_kwargs = interaction.response.edit_message.await_args.kwargs
    assert edit_kwargs["content"] is None
    assert edit_kwargs["embeds"] == []
    assert edit_kwargs["attachments"] == []
    assert edit_kwargs["view"].has_components_v2()


@pytest.mark.asyncio
async def test_media_studio_generates_real_banner_logo_gif_and_image():
    # 1) Exact user test case: 960x540 red banner with "test" centered
    banner = await generate_banner(title="test", color="red", width=960, height=540)
    assert banner.filename.endswith(".png")
    with Image.open(io.BytesIO(banner.content)) as im:
        assert im.format == "PNG"
        assert im.size == (960, 540)

    # 2) Transparent 512x512 hexagon logo
    logo = await generate_logo(brand="Xypher", tagline="v3.0B", shape="hexagon", color="cyber", size=512, transparent=True)
    assert logo.filename.endswith(".png")
    with Image.open(io.BytesIO(logo.content)) as im:
        assert im.format == "PNG"
        assert im.size == (512, 512)
        assert im.mode == "RGBA"

    # 3) Real multi-frame animated GIF (test multiple styles)
    for style in ("neon_pulse", "wave", "typing", "matrix", "rainbow", "sparkle"):
        gif = await generate_gif(text="XYPHER", style=style, color="neon", width=480, height=200, frames=10)
        assert gif.filename.endswith(".gif")
        with Image.open(io.BytesIO(gif.content)) as im:
            assert im.format == "GIF"
            assert getattr(im, "is_animated", False) is True
            assert getattr(im, "n_frames", 1) == 10

    # 4) Universal image generator zero-failure studio render
    img = await generate_image('960x540 red banner with the text "test" centered', width=960, height=540, prefer_ai=False)
    assert img.filename.endswith(".png")
    with Image.open(io.BytesIO(img.content)) as im:
        assert im.format == "PNG"
        assert im.size == (960, 540)


@pytest.mark.asyncio
async def test_tool_registry_routes_media_and_changelog_and_attaches_inline_preview():
    reg = register_all_tools(ToolRegistry())
    assert len(reg.list_tools()) >= 89

    # Version & changelog queries route directly to get_bot_version_and_changelog
    for q in ("what is your bot version?", "show me the latest changelogs", "what upgrades and updates are new?"):
        schemas = reg.get_openai_schemas(instruction=q, compact=True)
        names = {s["function"]["name"] for s in schemas}
        assert "get_bot_version_and_changelog" in names, f"Failed routing for query: {q}"

    # Media generation queries pin all 4 media tools
    for q in (
        'create a 960x540 red banner with the text "test" centered',
        "generate a cyber hexagon logo for Xypher",
        "make an animated neon gif saying hello",
        "draw a futuristic poster image",
    ):
        schemas = reg.get_openai_schemas(instruction=q, compact=True)
        names = {s["function"]["name"] for s in schemas}
        assert {"generate_banner", "generate_logo", "generate_gif", "generate_image"}.issubset(names), f"Missing media tools for: {q}"

    # Execute generate_banner tool & get_bot_version_and_changelog tool end-to-end
    ctx = ToolContext(bot=None, guild=None, channel=None, author=None, request_id="req_media_1")
    banner_tool = reg.get("generate_banner")
    assert banner_tool is not None
    res = await banner_tool.handler(ctx, {"title": "test", "color": "red", "width": 960, "height": 540})
    assert res.success is True
    assert len(ctx._generated_attachments) == 1
    att = ctx._generated_attachments[0]
    assert att.filename.endswith(".png")

    ver_tool = reg.get("get_bot_version_and_changelog")
    assert ver_tool is not None
    vres = await ver_tool.handler(ctx, {})
    assert vres.success is True
    assert vres.data["bot_full_version"] == "Xypher v3.0B"
    assert "Xypher v3.0B" in vres.data["formatted_changelog"]

    # Embeds display the PNG inline via attachment:// AND show Download PNG button!
    agent_resp = AgentResponse(
        text="Here is your 960x540 red banner!",
        request_id="req_media_1",
        results=[res],
        attachments=[att],
    )
    rep_embed = build_result_embed(agent_resp)
    assert rep_embed is not None
    assert rep_embed.image.url == f"attachment://{att.filename}"
    rep_view = AgentReportView(response=agent_resp, requester_id=1)
    assert any(getattr(c, "label", "") == "Download PNG" for c in rep_view.children)

    out_embeds, theme, _ = build_output_embeds(agent_resp.text, response=agent_resp)
    assert theme.category == "media"
    assert out_embeds[0].image.url == f"attachment://{att.filename}"
    chat_view = AIChatOutputView(embeds=out_embeds, full_text=agent_resp.text, requester_id=1, attachments=[att])
    assert any(getattr(c, "label", "") == "Download PNG" for c in chat_view.children)
