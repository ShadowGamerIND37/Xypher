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
from ai_agent.report_ui import AgentReportView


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
    assert "Prev" in labels and "Next" in labels
    assert "Export Code (.zip)" in labels
    assert "TL;DR" in labels and "Deep Dive" in labels
    assert "Save .md" in labels and "Plain Text" in labels
    assert "Regenerate" in labels and "Dismiss" in labels

    # Also verify AgentReportView includes Save .md button
    rep_resp = AgentResponse(
        text="Created channel #general",
        request_id="req_rep_1",
        results=[ToolResult(tool_name="create_text_channel", success=True, summary="Created #general", verified=True)],
        attachments=[GeneratedAttachment(filename="proj.zip", content=b"PK\x05\x06" + b"\x00" * 18, content_type="application/zip")],
    )
    rview = AgentReportView(response=rep_resp, requester_id=99)
    rlabels = [getattr(c, "label", "") for c in rview.children]
    assert "Download ZIP" in rlabels
    assert "Save .md" in rlabels
    assert "Export JSON" in rlabels
