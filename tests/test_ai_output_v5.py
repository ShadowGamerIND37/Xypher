# ╔══════════════════════════════════════════════════════════════════╗
# ║   Tests for Xypher AI V5 Output Engine & Interactive Studio UI   ║
# ╚══════════════════════════════════════════════════════════════════╝

from __future__ import annotations

import zipfile
import pytest

from ai_agent.models import AgentResponse, GeneratedAttachment, ToolResult
from ai_agent.output_engine import (
    AIChatOutputView,
    build_output_embeds,
    classify_response,
    convert_markdown_tables,
    extract_code_blocks,
    format_ai_output,
    humanize_latex_math,
    package_code_blocks_as_file,
    paginate_markdown,
    should_use_rich_embed,
    strip_markdown_for_plain_copy,
)
from ai_agent.report_ui import AgentReportView, should_show_execution_report


def test_format_ai_output_tables_latex_headings_and_code_preservation():
    raw = (
        "<think>secret internal chain of thought</think>\n"
        "#### Quick Summary\n\n"
        "| Language | Speed | Typing |\n"
        "| --- | --- | --- |\n"
        "| **Python** | Fast dev | Dynamic |\n"
        "| `Rust` | Blazing | Static |\n\n"
        "Formula: \\(\\frac{a}{b} \\times \\sqrt{x^2} \\le \\pi\\)\n\n"
        "```python\n"
        "# Code fences must remain 100% untouched!\n"
        "expr = r'\\frac{1}{2} | a | b'\n"
        "```\n"
    )
    out = format_ai_output(raw)
    # Thought tags stripped
    assert "secret internal" not in out
    assert "<think>" not in out
    # Deep heading downgraded to bold for Discord
    assert "**Quick Summary**" in out
    assert "#### Quick Summary" not in out
    # Markdown table rendered as clean monospace ASCII table
    assert "```text\n" in out
    assert "-+-" in out
    assert "Python" in out and "Rust" in out
    # LaTeX humanized cleanly outside code fences
    assert "(a)/(b)" in out
    assert "×" in out
    assert "√(x²)" in out
    assert "≤" in out
    assert "π" in out
    # Code fence verbatim
    assert "expr = r'\\frac{1}{2} | a | b'" in out


def test_extract_and_package_code_blocks_single_and_zip():
    single_md = "Here is a script:\n```python\nprint('hello')\n```"
    blocks1 = extract_code_blocks(single_md)
    assert len(blocks1) == 1
    assert blocks1[0].filename == "snippet_1.py"
    f1 = package_code_blocks_as_file(blocks1)
    assert f1 is not None and f1.filename == "snippet_1.py"

    multi_md = (
        "```html\n<h1>Hi</h1>\n```\n\n"
        "```js\nconsole.log('hi');\n```"
    )
    blocks2 = extract_code_blocks(multi_md)
    assert [b.filename for b in blocks2] == ["snippet_1.html", "snippet_2.js"]
    f2 = package_code_blocks_as_file(blocks2, base_name="demo_site")
    assert f2 is not None and f2.filename == "demo_site.zip"
    with zipfile.ZipFile(f2.fp, "r") as zf:
        assert sorted(zf.namelist()) == ["snippet_1.html", "snippet_2.js"]


def test_paginate_markdown_preserves_balanced_code_fences():
    big_code = "# Guide\n\n```python\n" + "\n".join(f"val_{i} = {i} ** 2" for i in range(300)) + "\n```\n\nDone!"
    pages = paginate_markdown(big_code, page_limit=1200)
    assert len(pages) >= 3
    for p in pages:
        assert len(p) <= 1220
        assert p.count("```") % 2 == 0, f"Unbalanced fence in page:\n{p}"


def test_should_use_rich_embed_modes_and_plain_strip():
    assert should_use_rich_embed("Hey there!", mode="auto") is False
    assert should_use_rich_embed("Hey there!", mode="embed") is True
    assert should_use_rich_embed("# Heading\n```py\nx=1\n```", mode="plain") is False
    assert should_use_rich_embed("# Heading\n```py\nx=1\n```", mode="compact") is False
    assert should_use_rich_embed("Here is code:\n```py\nprint(1)\n```", mode="auto") is True
    assert should_use_rich_embed("A" * 500, mode="auto") is True

    plain = strip_markdown_for_plain_copy("### World\n**Hello** <:tick:123456>\n```py\nx = 1\n```")
    assert "**" not in plain
    assert "<:tick:" not in plain
    assert "###" not in plain
    assert "Hello" in plain and "x = 1" in plain


def test_verified_read_only_tools_do_not_select_server_mutation_theme():
    response = AgentResponse(
        text="Inspected the role position.",
        request_id="req_read_only_theme",
        results=[
            ToolResult(
                tool_name="inspect_role",
                success=True,
                summary="Role is at position 26.",
                verified=True,
            )
        ],
    )

    assert classify_response(response.text, response).category == "inspection"
    assert should_show_execution_report(response) is False

    mutating_response = AgentResponse(
        text="Moved the role.",
        request_id="req_role_mutation_theme",
        results=[
            ToolResult(
                tool_name="move_role_position",
                success=True,
                summary="Moved role below Bots.",
                verified=True,
                operation_id="op_role_move",
            )
        ],
    )
    assert classify_response(mutating_response.text, mutating_response).category == "role_management"
    assert should_show_execution_report(mutating_response) is True


@pytest.mark.parametrize(
    ("tool_name", "expected_category"),
    [
        ("generate_image", "media"),
        ("get_crypto_price", "live_data"),
        ("analyze_dataset", "data"),
        ("generate_chart", "data"),
        ("deep_web_research", "research"),
        ("run_code_sandbox", "code"),
        ("ban_member", "moderation"),
        ("move_role_position", "role_management"),
        ("create_channel", "server_setup"),
        ("purge_messages", "message_tools"),
        ("edit_server_settings", "server_admin"),
        ("inspect_role", "inspection"),
        ("recall_memory", "memory"),
    ],
)
def test_registered_ai_tool_families_get_distinct_card_themes(tool_name, expected_category):
    response = AgentResponse(
        text="Tool result.",
        request_id=f"req_{tool_name}",
        results=[ToolResult(tool_name=tool_name, success=True, summary="Done.", operation_id="op_test")],
    )

    assert classify_response(response.text, response).category == expected_category


def test_standalone_ai_command_titles_choose_a_matching_card_theme():
    assert classify_response("Rows analyzed", title_override="Data Analysis — sales").category == "data"
    assert classify_response("Research brief", title_override="GitHub Analysis — owner/repo").category == "research"
    assert classify_response("Patch output", title_override="Xypher AI V5 Debug Report").category == "code"
    assert classify_response("Archive contents", title_override="ZIP Archive Analysis — demo.zip").category == "project"


def test_every_registered_ai_tool_has_a_specific_card_theme():
    from ai_agent.tool_registry import ToolRegistry
    from ai_agent.tools import register_all_tools

    registry = ToolRegistry()
    register_all_tools(registry)
    for tool in registry.list_tools():
        response = AgentResponse(
            text="Tool output.",
            request_id=f"theme_{tool.name}",
            results=[
                ToolResult(
                    tool_name=tool.name,
                    success=True,
                    summary="Completed.",
                    operation_id="op_theme" if tool.mutating else None,
                )
            ],
        )
        theme = classify_response(response.text, response)
        assert theme.category != "general", f"{tool.name} in {tool.category} has no card theme"


@pytest.mark.asyncio
async def test_output_embeds_themes_and_interactive_chat_output_view():
    resp = AgentResponse(
        text="Here is your script:\n```python\nprint('ok')\n```\n\n```js\nconsole.log(1)\n```\n" + ("Detail line.\n" * 180),
        request_id="req_v5_1",
        model_used="openai/gpt-oss-120b",
        elapsed_ms=1450,
        tokens_used=820,
        instruction="Write a python and js demo",
        requester_id=99,
    )
    embeds, theme, blocks = build_output_embeds(resp.text, response=resp, prompt_preview=resp.instruction, page_limit=1400)
    assert theme.category == "code"
    assert len(embeds) >= 2
    assert len(blocks) == 2
    assert "Page 1/" in (embeds[0].footer.text or "")
    assert "gpt-oss-120b" in (embeds[0].footer.text or "")
    assert "1.4s" in (embeds[0].footer.text or "")

    async def dummy_transform(interaction, kind):
        pass

    async def dummy_regen(interaction):
        pass

    view = AIChatOutputView(
        embeds=embeds,
        full_text=resp.text,
        requester_id=99,
        code_blocks=blocks,
        on_transform=dummy_transform,
        on_regenerate=dummy_regen,
    )
    labels = [getattr(c, "label", "") for c in view.children]
    assert any("Prev" in lb for lb in labels) and any("Next" in lb for lb in labels)
    assert "Read All" in labels
    assert "Export Code (.zip)" in labels
    assert "TL;DR" in labels and "Deep Dive" in labels
    assert "Save .md" in labels and "Plain Text" in labels
    assert "Regenerate" in labels and "Dismiss" in labels

    # Also verify AgentReportView includes Save .md button
    rep_resp = AgentResponse(
        text="Created channel #general",
        request_id="req_rep_1",
        results=[ToolResult(tool_name="create_text_channel", success=True, summary="Created #general", verified=True, operation_id="op_general")],
        attachments=[GeneratedAttachment(filename="proj.zip", content=b"PK\x05\x06" + b"\x00" * 18, content_type="application/zip")],
    )
    rview = AgentReportView(response=rep_resp, requester_id=99)
    rlabels = [getattr(c, "label", "") for c in rview.children]
    assert "Download ZIP" in rlabels
    assert "Save .md" in rlabels
    assert "Export JSON" in rlabels


@pytest.mark.asyncio
async def test_zero_truncation_long_output_pagination_page_jump_and_report_embeds():
    """Verify ultra-long (12,000+ char) responses NEVER cut off in embeds, reports, or plain-text splits."""
    import discord
    from ai_agent.models import AgentResponse, ToolResult
    from ai_agent.output_engine import (
        AIChatOutputView,
        build_output_embeds,
        split_plain_markdown,
    )
    from ai_agent.report_ui import AgentReportView, build_result_embeds

    sections = []
    for i in range(1, 9):
        sections.append(
            f"## Section {i}: Deep Architecture Guide\n"
            + (f"Sentence number {i}.1 explains how Xypher handles long responses cleanly without dropping words. " * 22)
            + f"\n```python\ndef section_{i}_handler(x):\n    return x * {i}\n```\n"
        )
    sentinel_end = "FINAL_SENTINEL_MARKER_NEVER_CUT_OFF_999"
    huge_text = "\n\n".join(sections) + f"\n\n### Closing\n{sentinel_end}"
    assert len(huge_text) > 10_000

    # 0. A 3,700-char structured response with headings MUST stay in ONE full-size embed (never shrunk to tiny pages)
    medium_text = "\n\n".join(
        f"## Part {i}\n" + ("Detailed full-width explanation text here for Xypher AI. " * 14)
        for i in range(1, 5)
    )
    assert 3100 < len(medium_text) < 3850
    med_embeds, _, _ = build_output_embeds(medium_text)
    assert len(med_embeds) == 1

    # 1. Embed pagination preserves 100% of text, fills embeds densely (>=70%), obeys Discord limits, and adds continuation banners
    embeds, _theme, blocks = build_output_embeds(huge_text, prompt_preview="Write a complete deep guide")
    assert len(embeds) >= 3
    assert len(embeds[0].description or "") >= 2700
    assert len(blocks) == 8
    for idx, emb in enumerate(embeds):
        assert len(emb.description or "") <= 4096
        assert len(emb) <= 6000
        if idx < len(embeds) - 1:
            assert "Continued on next page" in (emb.description or "")
        else:
            assert sentinel_end in (emb.description or "")
            assert "End of response" in (emb.description or "")
    assert "words" in (embeds[0].footer.text or "")

    # 2. AIChatOutputView on 3+ pages has First/Prev/Next/Last, Page Jump select, Read All, and valid Discord row counts
    view = AIChatOutputView(embeds=embeds, full_text=huge_text, requester_id=42, code_blocks=blocks)
    has_select = any(isinstance(c, discord.ui.Select) for c in view.children)
    labels = [getattr(c, "label", "") for c in view.children if isinstance(c, discord.ui.Button)]
    assert has_select is True
    assert "⏮" in labels and "⏭" in labels
    assert "Read All" in labels
    # Verify Discord's 5-items-per-row constraint
    row_counts = {}
    for item in view.children:
        r = item.row if item.row is not None else 0
        row_counts[r] = row_counts.get(r, 0) + (5 if isinstance(item, discord.ui.Select) else 1)
    assert all(cnt <= 5 for cnt in row_counts.values())

    # 3. Plain-text splitter preserves sentinel & balances fences within 2000 chars
    plain_chunks = split_plain_markdown(huge_text, limit=1900)
    assert len(plain_chunks) >= 6
    assert all(len(ch) <= 2000 for ch in plain_chunks)
    assert all(ch.count("```") % 2 == 0 for ch in plain_chunks)
    assert sentinel_end in plain_chunks[-1]

    # 4. Execution Reports (build_result_embeds) NEVER truncate long summaries at 2200 chars!
    long_report_resp = AgentResponse(
        text=huge_text,
        request_id="req_long_report",
        results=[ToolResult(tool_name="create_text_channel", success=True, summary="Created #guide", verified=True, operation_id="op_guide")],
    )
    rep_embeds = build_result_embeds(long_report_resp)
    assert len(rep_embeds) >= 4
    assert all(len(e) <= 6000 for e in rep_embeds)
    assert sentinel_end in (rep_embeds[-1].description or "")
    rview = AgentReportView(response=long_report_resp, requester_id=42, embeds=rep_embeds)
    rlabels = [getattr(c, "label", "") for c in rview.children]
    assert "Read All" in rlabels and any("Next" in lb for lb in rlabels)


@pytest.mark.asyncio
async def test_agent_auto_continues_when_llm_hits_length_limit(tmp_path):
    """Verify XypherAgent automatically continues seamlessly when finish_reason == 'length' so replies never cut off mid-sentence."""
    from types import SimpleNamespace
    from ai_agent.agent import XypherAgent
    from ai_agent.config import AgentGlobalConfig
    from ai_agent.models import ProviderMessage
    from ai_agent.provider import LLMProvider

    class TruncatingThenFinishingProvider(LLMProvider):
        def __init__(self):
            self.calls = 0

        async def resolve_model(self, requested_model=None):
            return "test-model"

        async def supports_tool_calling(self, model):
            return True

        async def chat_completion(self, messages, tools=None, model=None, temperature=0.3, max_tokens=4096, timeout=45.0):
            self.calls += 1
            if self.calls == 1:
                assert max_tokens >= 4096
                return ProviderMessage(
                    content="Part one of a very long explanation that was about to get cut",
                    model="test-model",
                    finish_reason="length",
                    usage={"total_tokens": 500},
                )
            return ProviderMessage(
                content=" off, but seamlessly completed by Xypher Auto-Continue!",
                model="test-model",
                finish_reason="stop",
                usage={"total_tokens": 120},
            )

    cfg = AgentGlobalConfig(enabled=True, provider="groq", api_key="gsk_test", db_path=str(tmp_path / "agent.db"))
    prov = TruncatingThenFinishingProvider()
    agent = XypherAgent(bot=SimpleNamespace(user=SimpleNamespace(id=1)), global_config=cfg, provider=prov)
    await agent.initialize()
    try:
        guild = SimpleNamespace(
            id=101,
            name="TestGuild",
            owner_id=55,
            channels=[],
            categories=[],
            roles=[],
            members=[],
            me=SimpleNamespace(id=1, guild_permissions=SimpleNamespace(administrator=True)),
        )
        channel = SimpleNamespace(id=202, name="general")
        author = SimpleNamespace(id=55, name="tester", display_name="tester", guild_permissions=SimpleNamespace(administrator=True))

        resp = await agent.handle_instruction(
            instruction="Write an exhaustive multi-part guide",
            guild=guild,
            channel=channel,
            author=author,
        )
        assert prov.calls == 2
        assert "Part one of a very long explanation" in resp.text
        assert "seamlessly completed by Xypher Auto-Continue!" in resp.text
        assert resp.tokens_used == 620
    finally:
        await agent.close()

