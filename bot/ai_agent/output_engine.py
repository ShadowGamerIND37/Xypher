# ╔══════════════════════════════════════════════════════════════════╗
# ║   Xypher AI V5 — Rich Output Formatting & Interactive UI Engine  ║
# ║   © 2026 ShadowGamerIND — MIT License                            ║
# ╚══════════════════════════════════════════════════════════════════╝

from __future__ import annotations

import io
import re
import zipfile
from dataclasses import dataclass
from typing import Any, Awaitable, Callable, Dict, List, Optional, Tuple

import discord
from discord.ui.media_gallery import MediaGalleryItem

from .emojis import (
    ARROWRED,
    CHANNEL,
    CODEBASE,
    CROSS,
    DELETE_ALT1,
    INFO,
    LOCK,
    MESSAGE,
    STAR,
    SYSTEM,
    THUNDER,
    TICK,
    XYPHERLINKS,
    ZAI,
    ZARROW,
    ZBAN,
    ZPEOPLE,
    ZROCKET,
    ZSAFE,
    ZSETTINGS,
    ZWARNING,
)
from .models import AgentResponse, GeneratedAttachment
from .release_info import BOT_FULL_VERSION
from .security import redact_secrets


# ── Helpers ──────────────────────────────────────────────────────────

def _partial_emoji(raw: str) -> Optional[discord.PartialEmoji]:
    if not raw:
        return None
    try:
        return discord.PartialEmoji.from_str(raw)
    except Exception:
        return None


_CODE_FENCE_SPLIT_RE = re.compile(r"(```[\s\S]*?```)", re.MULTILINE)
_CODE_BLOCK_RE = re.compile(r"```([a-zA-Z0-9_+#.-]*)\r?\n([\s\S]*?)```", re.MULTILINE)
_THINK_TAG_RE = re.compile(r"<(?:think|thinking|reasoning|analysis)>[\s\S]*?</(?:think|thinking|reasoning|analysis)>", re.IGNORECASE)
_STRAY_TAG_RE = re.compile(r"</?(?:think|thinking|reasoning|final|output|response)>", re.IGNORECASE)
_DEEP_HEADING_RE = re.compile(r"(?m)^#{4,6}\s+(.+?)\s*$")
_MULTI_BLANK_RE = re.compile(r"\n{3,}")

_LANG_TO_EXT: Dict[str, str] = {
    "python": "py",
    "py": "py",
    "javascript": "js",
    "js": "js",
    "typescript": "ts",
    "ts": "ts",
    "tsx": "tsx",
    "jsx": "jsx",
    "html": "html",
    "css": "css",
    "scss": "scss",
    "json": "json",
    "yaml": "yml",
    "yml": "yml",
    "toml": "toml",
    "bash": "sh",
    "sh": "sh",
    "shell": "sh",
    "powershell": "ps1",
    "sql": "sql",
    "rust": "rs",
    "rs": "rs",
    "go": "go",
    "java": "java",
    "kotlin": "kt",
    "cpp": "cpp",
    "c++": "cpp",
    "c": "c",
    "csharp": "cs",
    "cs": "cs",
    "php": "php",
    "ruby": "rb",
    "swift": "swift",
    "markdown": "md",
    "md": "md",
    "xml": "xml",
    "dockerfile": "Dockerfile",
    "txt": "txt",
    "text": "txt",
}

_LATEX_SYMBOLS: List[Tuple[str, str]] = [
    (r"\\times\b", "×"),
    (r"\\cdot\b", "·"),
    (r"\\div\b", "÷"),
    (r"\\pm\b", "±"),
    (r"\\mp\b", "∓"),
    (r"\\le\b|\\leq\b", "≤"),
    (r"\\ge\b|\\geq\b", "≥"),
    (r"\\ne\b|\\neq\b", "≠"),
    (r"\\approx\b", "≈"),
    (r"\\equiv\b", "≡"),
    (r"\\infty\b", "∞"),
    (r"\\pi\b", "π"),
    (r"\\theta\b", "θ"),
    (r"\\alpha\b", "α"),
    (r"\\beta\b", "β"),
    (r"\\gamma\b", "γ"),
    (r"\\delta\b", "δ"),
    (r"\\Delta\b", "Δ"),
    (r"\\lambda\b", "λ"),
    (r"\\mu\b", "μ"),
    (r"\\sigma\b", "σ"),
    (r"\\omega\b", "ω"),
    (r"\\Omega\b", "Ω"),
    (r"\\sum\b", "∑"),
    (r"\\prod\b", "∏"),
    (r"\\int\b", "∫"),
    (r"\\rightarrow\b|\\to\b", "→"),
    (r"\\leftarrow\b", "←"),
    (r"\\Rightarrow\b", "⇒"),
    (r"\\leftrightarrow\b", "↔"),
    (r"\\degree\b|\\circ\b", "°"),
    (r"\\in\b", "∈"),
    (r"\\notin\b", "∉"),
    (r"\\subset\b", "⊂"),
    (r"\\forall\b", "∀"),
    (r"\\exists\b", "∃"),
]

_SUPERSCRIPT_MAP = str.maketrans("0123456789+-", "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻")


@dataclass
class ExtractedCodeBlock:
    language: str
    code: str
    filename: str
    index: int


@dataclass
class OutputTheme:
    category: str
    title: str
    emoji: str
    color: int


# ── Markdown Table & LaTeX Post-Processing ───────────────────────────

def _is_table_separator(line: str) -> bool:
    s = line.strip()
    if "|" not in s:
        return False
    cells = [c.strip() for c in s.strip("|").split("|")]
    if not cells:
        return False
    return all(bool(re.match(r"^:?-{2,}:?$", c)) for c in cells if c != "")


def _split_table_row(line: str) -> List[str]:
    s = line.strip().strip("|")
    return [c.strip() for c in s.split("|")]


def _render_ascii_table(rows: List[List[str]], max_col_width: int = 24) -> str:
    if not rows:
        return ""
    ncols = max(len(r) for r in rows)
    norm = [r + [""] * (ncols - len(r)) for r in rows]

    def _clean_cell(val: str) -> str:
        # Strip inline markdown bold/code inside monospace table for clean alignment
        val = re.sub(r"`([^`]+)`", r"\1", val)
        val = re.sub(r"\*\*([^*]+)\*\*", r"\1", val)
        if len(val) > max_col_width:
            val = val[: max_col_width - 1] + "…"
        return val

    cleaned = [[_clean_cell(c) for c in r] for r in norm]
    widths = [max(len(r[i]) for r in cleaned) for i in range(ncols)]
    widths = [max(w, 3) for w in widths]

    def _fmt_row(r: List[str]) -> str:
        return " | ".join(r[i].ljust(widths[i]) for i in range(ncols))

    header = _fmt_row(cleaned[0])
    divider = "-+-".join("-" * w for w in widths)
    body = [_fmt_row(r) for r in cleaned[1:]]
    lines = [header, divider] + body
    return "```text\n" + "\n".join(lines) + "\n```"


def convert_markdown_tables(text: str) -> str:
    """Convert GitHub-style Markdown tables (unsupported by Discord) into crisp aligned code-block tables."""
    lines = text.splitlines()
    out: List[str] = []
    i = 0
    n = len(lines)

    while i < n:
        line = lines[i]
        if "|" in line and i + 1 < n and _is_table_separator(lines[i + 1]):
            header = _split_table_row(line)
            if len(header) >= 2:
                rows = [header]
                j = i + 2
                while j < n and "|" in lines[j] and lines[j].strip():
                    rows.append(_split_table_row(lines[j]))
                    j += 1
                out.append(_render_ascii_table(rows))
                i = j
                continue
        out.append(line)
        i += 1
    return "\n".join(out)


def _humanize_math_expr(expr: str) -> str:
    s = expr.strip()
    # \frac{a}{b} -> (a)/(b)
    for _ in range(3):
        s = re.sub(r"\\frac\{([^{}]+)\}\{([^{}]+)\}", r"(\1)/(\2)", s)
    # \sqrt{x} -> √(x)
    s = re.sub(r"\\sqrt\{([^{}]+)\}", r"√(\1)", s)
    # \text{...} or \mathrm{...} -> ...
    s = re.sub(r"\\(?:text|mathrm|mathbf|mathit)\{([^{}]+)\}", r"\1", s)
    # Common symbols
    for pattern, repl in _LATEX_SYMBOLS:
        s = re.sub(pattern, repl, s)
    # Simple numeric superscripts: x^2 or x^{10}
    s = re.sub(r"\^\{([0-9+-]{1,4})\}", lambda m: m.group(1).translate(_SUPERSCRIPT_MAP), s)
    s = re.sub(r"\^([0-9])", lambda m: m.group(1).translate(_SUPERSCRIPT_MAP), s)
    s = s.replace(r"\left", "").replace(r"\right", "").replace(r"\,", " ")
    return s.strip()


def humanize_latex_math(text: str) -> str:
    """Convert raw LaTeX expressions into clean Unicode math outside code blocks."""
    # Display math \[ ... \] or $$ ... $$
    text = re.sub(r"\\\[([\s\S]*?)\\\]", lambda m: f"`{_humanize_math_expr(m.group(1))}`", text)
    text = re.sub(r"\$\$([\s\S]*?)\$\$", lambda m: f"`{_humanize_math_expr(m.group(1))}`", text)
    # Inline math \( ... \)
    text = re.sub(r"\\\((.+?)\\\)", lambda m: f"`{_humanize_math_expr(m.group(1))}`", text)
    return text


def format_ai_output(raw_text: str) -> str:
    """
    Upgrade raw LLM output for Discord rendering:
    - Strip stray reasoning/thought tags
    - Convert Markdown tables to clean monospace tables (outside code fences)
    - Convert raw LaTeX math to readable Unicode math (outside code fences)
    - Downgrade ####/#####/###### headings (unsupported in Discord) to **bold**
    - Normalize excessive blank lines
    """
    if not raw_text:
        return ""
    text = _THINK_TAG_RE.sub("", raw_text)
    text = _STRAY_TAG_RE.sub("", text)
    text = redact_secrets(text)

    # Process ONLY non-code-fence segments so source code stays 100% untouched!
    parts = _CODE_FENCE_SPLIT_RE.split(text)
    rebuilt: List[str] = []
    for part in parts:
        if part.startswith("```") and part.endswith("```"):
            rebuilt.append(part)
            continue
        seg = convert_markdown_tables(part)
        seg = humanize_latex_math(seg)
        seg = _DEEP_HEADING_RE.sub(r"**\1**", seg)
        rebuilt.append(seg)

    cleaned = "".join(rebuilt)
    cleaned = _MULTI_BLANK_RE.sub("\n\n", cleaned).strip()
    return cleaned


def strip_markdown_for_plain_copy(text: str) -> str:
    """Produce a clean, copy-paste-friendly plain text version without Discord markup noise."""
    s = re.sub(r"```[a-zA-Z0-9_+#.-]*\r?\n?", "", text or "")
    s = s.replace("```", "")
    s = re.sub(r"<a?:[a-zA-Z0-9_]+:\d+>", "", s)
    s = re.sub(r"\*\*([^*]+)\*\*", r"\1", s)
    s = re.sub(r"__([^_]+)__", r"\1", s)
    s = re.sub(r"(?m)^#{1,6}\s+", "", s)
    s = re.sub(r"\n{3,}", "\n\n", s)
    return s.strip()


def extract_code_blocks(text: str) -> List[ExtractedCodeBlock]:
    """Extract all fenced code blocks from formatted AI output with sensible filenames."""
    blocks: List[ExtractedCodeBlock] = []
    if not text:
        return blocks
    for idx, match in enumerate(_CODE_BLOCK_RE.finditer(text), 1):
        lang = (match.group(1) or "txt").strip().lower()
        code = (match.group(2) or "").strip("\r\n")
        if not code.strip():
            continue
        # Skip rendered ASCII tables generated by convert_markdown_tables
        if lang == "text" and "-+-" in code:
            continue
        ext = _LANG_TO_EXT.get(lang, lang if lang.isalnum() and len(lang) <= 8 else "txt")
        fname = "Dockerfile" if ext == "Dockerfile" else f"snippet_{idx}.{ext}"
        blocks.append(ExtractedCodeBlock(language=lang or "text", code=code, filename=fname, index=idx))
    return blocks


def package_code_blocks_as_file(blocks: List[ExtractedCodeBlock], base_name: str = "xypher_code") -> Optional[discord.File]:
    """Return a single discord.File (source file if 1 block, or .zip archive if 2+ blocks)."""
    if not blocks:
        return None
    if len(blocks) == 1:
        b = blocks[0]
        return discord.File(io.BytesIO(b.code.encode("utf-8")), filename=b.filename)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for b in blocks:
            zf.writestr(b.filename, b.code.encode("utf-8"))
    buf.seek(0)
    safe_base = re.sub(r"[^a-zA-Z0-9_-]+", "_", base_name).strip("_")[:40] or "xypher_code"
    return discord.File(buf, filename=f"{safe_base}.zip")


# ── Smart Theme Detection & Pagination ───────────────────────────────

def classify_response(
    text: str,
    response: Optional[AgentResponse] = None,
    title_override: Optional[str] = None,
) -> OutputTheme:
    """Select a readable, tool-aware card theme for every AI output family."""
    def theme(category: str, title: str, emoji: str, color: int) -> OutputTheme:
        return OutputTheme(category, title_override or title, emoji, color)

    if response and response.error:
        return theme("error", "Xypher AI • Notice", ZWARNING, 0xEF4444)

    tool_names = {
        result.tool_name
        for result in (list(response.results) + list(response.failed_steps))
    } if response else set()
    attachments = list(response.attachments or []) if response else []

    if any(item.filename.lower().endswith(".zip") for item in attachments):
        return theme("project", "Xypher AI • Project Archive", ZROCKET, 0x6366F1)

    if tool_names & {"generate_banner", "generate_logo", "generate_gif", "generate_image"}:
        return theme("media", "Xypher AI • Media Studio", ZROCKET, 0xEC4899)
    if tool_names & {"get_bot_version_and_changelog"}:
        return theme("release", f"{BOT_FULL_VERSION} • Release Notes", STAR, 0x5865F2)
    if tool_names & {
        "get_weather", "get_live_weather", "get_world_time", "convert_currency",
        "get_crypto_price", "get_live_news", "get_news_headlines", "get_wikipedia_summary",
        "wikipedia_lookup",
    }:
        return theme("live_data", "Xypher AI • Live Intelligence", THUNDER, 0x0EA5E9)
    if tool_names & {
        "analyze_dataset", "analyze_data_table", "generate_chart", "generate_chart_image",
        "scientific_calculate", "convert_units", "convert_data_format", "text_crypto_utility",
    }:
        return theme("data", "Xypher AI • Data & Analytics", STAR, 0xF59E0B)
    if tool_names & {"deep_web_research", "analyze_github_repo", "web_search"}:
        return theme("research", "Xypher AI • Research Brief", XYPHERLINKS, 0x3B82F6)
    if tool_names & {"generate_project_zip", "generate_code_file", "run_code_sandbox"}:
        return theme("code", "Xypher AI • Code Studio", CODEBASE, 0x06B6D4)

    if tool_names & {
        "kick_member", "ban_member", "unban_member", "timeout_member", "remove_timeout",
        "warn_member", "clear_warnings", "get_moderation_history",
    }:
        return theme("moderation", "Xypher AI • Moderation", ZBAN, 0xEF4444)
    if tool_names & {"create_role", "delete_role", "edit_role", "move_role_position", "assign_role", "remove_role"}:
        return theme("role_management", "Xypher AI • Role Management", ZPEOPLE, 0x8B5CF6)
    if tool_names & {
        "create_channel", "bulk_create_channels", "delete_channel", "bulk_delete_channels",
        "rename_channel", "edit_channel", "move_channel", "clone_channel", "reorder_channels",
        "sync_channel_permissions", "create_category", "rename_category", "delete_category",
        "move_channels_to_category", "reorganize_category", "clone_category_layout",
        "set_channel_permissions", "reset_channel_permissions", "configure_channel_visibility",
    }:
        return theme("server_setup", "Xypher AI • Server Setup", CHANNEL, 0x14B8A6)
    if tool_names & {
        "send_message", "send_embed", "edit_message", "delete_message", "purge_messages",
        "fetch_recent_messages", "create_poll", "pin_message", "unpin_message",
    }:
        return theme("message_tools", "Xypher AI • Message Tools", MESSAGE, 0x2563EB)
    if tool_names & {
        "list_webhooks", "create_webhook", "delete_webhook", "list_emojis", "delete_emoji",
        "list_stickers", "delete_sticker", "list_invites", "create_invite", "delete_invite",
        "edit_server_settings", "edit_member_nickname", "move_voice_member", "undo_last_operation",
    }:
        return theme("server_admin", "Xypher AI • Server Controls", ZSETTINGS, 0xF97316)
    if tool_names & {
        "get_server_info", "list_categories", "list_channels", "inspect_category", "list_roles",
        "inspect_role", "inspect_channel_permissions", "find_resource", "list_recent_operations",
        "check_my_permissions",
    }:
        return theme("inspection", "Xypher AI • Server Insights", INFO, 0x64748B)
    if tool_names & {"recall_memory"}:
        return theme("memory", "Xypher AI • Memory", ZAI, 0x6366F1)

    # Standalone /ai commands do not always create AgentResponse tool records.
    # Their explicit titles still carry enough context for a useful themed card.
    title_hint = (title_override or "").casefold()
    if any(term in title_hint for term in ("data analysis", "dataset", "chart", "analytics")):
        return theme("data", "Xypher AI • Data & Analytics", STAR, 0xF59E0B)
    if any(term in title_hint for term in ("github", "research", "web search", "sources")):
        return theme("research", "Xypher AI • Research Brief", XYPHERLINKS, 0x3B82F6)
    if "zip archive" in title_hint or "project archive" in title_hint:
        return theme("project", "Xypher AI • Project Archive", ZROCKET, 0x6366F1)
    if any(term in title_hint for term in ("sandbox", "debug report", "code studio")):
        return theme("code", "Xypher AI • Code Studio", CODEBASE, 0x06B6D4)
    if any(term in title_hint for term in ("weather", "currency", "crypto", "wikipedia", "live news", "world time")):
        return theme("live_data", "Xypher AI • Live Intelligence", THUNDER, 0x0EA5E9)
    if any(term in title_hint for term in ("banner", "logo", "generated image", "media studio")):
        return theme("media", "Xypher AI • Media Studio", ZROCKET, 0xEC4899)
    if extract_code_blocks(text):
        return theme("code", "Xypher AI • Code Studio", CODEBASE, 0x06B6D4)

    if any(item.filename.lower().endswith((".png", ".gif", ".jpg", ".jpeg", ".webp")) for item in attachments):
        return theme("media", "Xypher AI • Media Studio", ZROCKET, 0xEC4899)
    if response and any(result.operation_id for result in response.results):
        return theme("server_ops", "Xypher AI • Server Agent", ZSAFE, 0x10B981)
    return theme("general", "Xypher AI", ZAI, 0x5865F2)


def should_use_rich_embed(
    text: str,
    mode: str = "auto",
    response: Optional[AgentResponse] = None,
) -> bool:
    """
    Decide whether to render a conversational AI reply as a rich interactive embed card.
    - 'embed'   -> always rich embed + action bar
    - 'plain'   -> always clean plain text
    - 'compact' -> always compact plain text
    - 'auto'    -> rich embed for code, structured headings, tables, long replies (>= 420 chars), or attachments;
                   snappy plain text for short casual chat replies!
    """
    m = (mode or "auto").strip().lower()
    if m == "embed":
        return True
    if m in ("plain", "compact"):
        return False

    if response and (response.attachments or response.error):
        return True
    if not text:
        return False
    if len(text) >= 420:
        return True
    if "```" in text:
        return True
    if re.search(r"(?m)^#{1,3}\s+", text):
        return True
    # Multi-bullet structured responses (3+ bullets)
    if len(re.findall(r"(?m)^(?:\s*[-*•]|\s*\d+\.)\s+", text)) >= 3:
        return True
    return False


def _extract_page_label(page_text: str, page_num: int) -> str:
    """Extract a crisp short label from the first heading or non-empty line of a page."""
    for raw_line in (page_text or "").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("```") or line.startswith("> ▸"):
            continue
        line = re.sub(r"^#{1,6}\s+", "", line)
        line = re.sub(r"<a?:[a-zA-Z0-9_]+:\d+>", "", line)
        line = re.sub(r"\*\*([^*]+)\*\*", r"\1", line)
        line = re.sub(r"`([^`]+)`", r"\1", line)
        line = re.sub(r"\s+", " ", line).strip(" •-—:>|")
        if len(line) >= 3:
            if len(line) > 58:
                line = line[:55].rstrip() + "..."
            return f"Page {page_num} — {line}"
    return f"Page {page_num}"


def _find_clean_cut_index(text: str, max_body: int) -> int:
    """
    Choose the cleanest split point <= max_body without ever losing content
    and WITHOUT shrinking embeds prematurely:
    headings (>=72% full) > closed fences/paragraphs (>=75% full) > newlines (>=80%)
    > sentence ends (>=82%) > spaces (>=85%) > hard cut.
    """
    if len(text) <= max_body:
        return len(text)

    # 1. Prefer splitting cleanly before a Markdown heading only once the embed is mostly full (>= 72%)
    min_heading = int(max_body * 0.72)
    for sep in ("\n### ", "\n## ", "\n# "):
        pos = text.rfind(sep, 0, max_body)
        if pos >= min_heading:
            return pos

    # 2. Prefer splitting after a closed code fence or at a paragraph break (>= 75% full)
    min_para = int(max_body * 0.75)
    for sep in ("\n```\n", "\n\n"):
        pos = text.rfind(sep, 0, max_body)
        if pos >= min_para:
            return pos + (len("\n```") if sep == "\n```\n" else 0)

    # 3. Line break (>= 80% full)
    min_line = int(max_body * 0.80)
    pos = text.rfind("\n", 0, max_body)
    if pos >= min_line:
        return pos

    # 4. Sentence boundary so prose never stops mid-sentence (>= 82% full)
    min_sent = int(max_body * 0.82)
    best_sent = -1
    for sep in (". ", "! ", "? ", ".\n", "!\n", "?\n"):
        p = text.rfind(sep, 0, max_body)
        if p > best_sent:
            best_sent = p + 1
    if best_sent >= min_sent:
        return best_sent

    # 5. Word boundary (>= 85% full)
    min_word = int(max_body * 0.85)
    pos = text.rfind(" ", 0, max_body)
    if pos >= min_word:
        return pos

    # 6. Last resort for giant unbroken strings
    return max_body


def split_plain_markdown(text: str, limit: int = 1900) -> List[str]:
    """
    Split arbitrarily long Markdown text into Discord-message-safe chunks (<= limit)
    with ZERO dropped characters and balanced ```lang code fences across chunks.
    """
    return paginate_markdown(text, page_limit=min(max(limit, 400), 1980))


def paginate_markdown(text: str, page_limit: int = 3900) -> List[str]:
    """
    Split formatted Markdown cleanly into Discord-embed-safe pages (<= page_limit)
    while preserving 100% of characters, avoiding mid-sentence cuts, and balancing
    open ```lang code fences across every page boundary.
    """
    content = text or ""
    if not content:
        return ["Done!"]
    if len(content) <= page_limit:
        return [content]

    pages: List[str] = []
    remaining = content
    open_fence_lang: Optional[str] = None

    while remaining:
        prefix = f"```{open_fence_lang}\n" if open_fence_lang is not None else ""
        # Reserve room for closing ``` if we end mid-fence
        max_body = max(200, page_limit - len(prefix) - 8)
        if len(remaining) <= max_body:
            pages.append(prefix + remaining)
            break

        cut = _find_clean_cut_index(remaining, max_body)
        if cut <= 0:
            cut = max_body

        # Keep every source character, including the whitespace around page boundaries.
        segment = remaining[:cut]
        remaining = remaining[cut:]

        # Safety guard: ensure forward progress even on pathological input
        if not segment:
            segment = tail[:max_body]
            remaining = tail[max_body:]

        fence_state = open_fence_lang
        for line in segment.splitlines():
            stripped = line.strip()
            if stripped.startswith("```"):
                if fence_state is None:
                    fence_state = stripped[3:].strip()
                else:
                    fence_state = None

        page_text = prefix + segment
        if fence_state is not None:
            page_text += "\n```"
        pages.append(page_text)
        open_fence_lang = fence_state

    return pages or [content[:page_limit]]


def _format_telemetry_footer(
    response: Optional[AgentResponse],
    page_idx: int,
    total_pages: int,
    extra_note: Optional[str] = None,
    word_count: int = 0,
) -> str:
    parts: List[str] = []
    if total_pages > 1:
        parts.append(f"Page {page_idx + 1}/{total_pages}")
    if word_count >= 120:
        mins = max(1, round(word_count / 220))
        parts.append(f"{word_count:,} words (~{mins}m read)")
    if response:
        if response.model_used:
            short_model = response.model_used.split("/")[-1]
            parts.append(short_model)
        if response.elapsed_ms:
            latency = f"{response.elapsed_ms / 1000:.1f}s" if response.elapsed_ms >= 1000 else f"{response.elapsed_ms}ms"
            parts.append(latency)
        if response.tokens_used:
            parts.append(f"{response.tokens_used:,} tok")
    if extra_note:
        parts.append(extra_note)
    parts.append("Xypher AI V5")
    return " • ".join(parts)


def build_output_embeds(
    text: str,
    *,
    response: Optional[AgentResponse] = None,
    title_override: Optional[str] = None,
    prompt_preview: Optional[str] = None,
    page_limit: int = 3900,
) -> Tuple[List[discord.Embed], OutputTheme, List[ExtractedCodeBlock]]:
    """
    Build full-sized, themed, zero-truncation paginated Discord embeds from formatted AI output.
    - Uses Discord's full ~3900-char embed description height so embeds are spacious and never prematurely cut small.
    - Guarantees every embed strictly obeys Discord's 4096 description & 6000 total char limits.
    - Adds a clear visual continuation banner on multi-page outputs so users never think text was cut off.
    """
    formatted = format_ai_output(text)
    theme = classify_response(formatted, response=response, title_override=title_override)
    code_blocks = extract_code_blocks(formatted)
    # Use Discord's full spacious embed description capacity (leaving room for the ~115-char continuation banner)
    safe_page_limit = min(max(page_limit, 1200), 3920)
    pages = paginate_markdown(formatted, page_limit=safe_page_limit)
    word_count = len(formatted.split())

    embeds: List[discord.Embed] = []
    total = len(pages)
    attachments = list(response.attachments) if (response and response.attachments) else []

    for idx, page_body in enumerate(pages):
        desc = page_body
        if total > 1:
            if idx < total - 1:
                banner = (
                    f"\n\n> {ZARROW} **Page {idx + 1} of {total}** • "
                    f"*Continued on next page — press **Next** or **Read All** below*"
                )
            else:
                banner = f"\n\n> {TICK} **Page {idx + 1} of {total}** • *End of response*"
            if len(desc) + len(banner) <= 4096:
                desc += banner

        title_text = f"{theme.emoji} {theme.title}"
        if total > 1:
            title_text = f"{title_text} ({idx + 1}/{total})"

        embed = discord.Embed(
            title=title_text[:256],
            description=desc[:4096],
            color=theme.color,
            timestamp=discord.utils.utcnow(),
        )
        if idx == 0 and prompt_preview:
            clean_prompt = prompt_preview.strip().replace("\n", " ")
            if len(clean_prompt) > 120:
                clean_prompt = clean_prompt[:117] + "..."
            embed.set_author(name=f"Prompt: {clean_prompt}")

        # Show inline image/GIF preview & attachment highlight on the first page
        if idx == 0 and attachments:
            has_zip = any(a.filename.lower().endswith(".zip") for a in attachments)
            img_att = next(
                (a for a in attachments if a.filename.lower().endswith((".png", ".gif", ".jpg", ".jpeg", ".webp"))),
                None,
            )
            if img_att is not None:
                embed.set_image(url=f"attachment://{img_att.filename}")
            att_lines = [
                f"{ZROCKET if a.filename.lower().endswith(('.zip', '.png', '.gif')) else CODEBASE} **`{a.filename}`** (`{a.size_bytes / 1024:.1f} KB`)"
                for a in attachments[:6]
            ]
            btn_name = (
                "Download ZIP"
                if has_zip
                else ("Download GIF" if (img_att and img_att.filename.lower().endswith(".gif")) else ("Download PNG" if img_att else "Download Files"))
            )
            att_lines.append(
                f"{ZARROW} *Click the attached file or press **`{btn_name}`** below!*"
            )
            embed.add_field(
                name=f"{ZROCKET if (has_zip or img_att) else CODEBASE} {'Downloadable ZIP Ready' if has_zip else ('Generated Media Ready' if img_att else 'Attached Files')} ({len(attachments)})",
                value="\n".join(att_lines)[:1024],
                inline=False,
            )

        extra_note = f"{len(code_blocks)} code block{'s' if len(code_blocks) != 1 else ''}" if code_blocks else None
        embed.set_footer(
            text=_format_telemetry_footer(
                response,
                idx,
                total,
                extra_note=extra_note,
                word_count=word_count if idx == 0 else 0,
            )[:2048]
        )
        embeds.append(embed)

    return embeds, theme, code_blocks


# ── Native Components V2 AI Output & Interactive Action Bar ──────────

TransformCallback = Callable[[discord.Interaction, str], Awaitable[None]]
RegenerateCallback = Callable[[discord.Interaction], Awaitable[None]]


class V2PagedOutputView(discord.ui.LayoutView):
    """Markdown-capable, paginated Components V2 output with wired controls.

    The class deliberately builds buttons/selects explicitly: discord.py's classic
    ``@ui.button`` decorators populate ``View`` but are not instantiated by
    ``LayoutView``. All controls live in native ActionRows nested in a Container.
    """

    def __init__(
        self,
        *,
        title: str,
        full_text: str,
        requester_id: int,
        attachments: Optional[List[GeneratedAttachment]] = None,
        code_blocks: Optional[List[ExtractedCodeBlock]] = None,
        accent_color: int = 0x5865F2,
        metadata: str = "",
        footer: str = "",
        attachment_details: Optional[str] = None,
        on_transform: Optional[TransformCallback] = None,
        on_regenerate: Optional[RegenerateCallback] = None,
        extra_actions: Optional[List[Tuple[str, discord.ButtonStyle, Optional[str], Callable[[discord.Interaction], Awaitable[None]]]]] = None,
        timeout: float = 420.0,
    ) -> None:
        from utils.cv2 import MAX_CONTAINER_CHILDREN, add_action_rows, create_container

        super().__init__(timeout=timeout)
        self.title = (title or "Xypher AI")[:250]
        self.full_text = full_text or ""
        self.requester_id = requester_id
        self.attachments = list(attachments or [])
        self.code_blocks = list(code_blocks or [])
        self.accent_color = accent_color
        self.metadata = (metadata or "").strip()[:240]
        self.footer = footer
        self.attachment_details = attachment_details
        self.on_transform = on_transform
        self.on_regenerate = on_regenerate
        self.message: Optional[discord.Message] = None
        self.index = 0
        self._custom_id_prefix = f"xyv2:{id(self):x}"
        self.pages = paginate_markdown(self.full_text or "Done!", page_limit=3500)
        self._extra_actions = list(extra_actions or [])
        self._buttons: Dict[str, discord.ui.Button] = {}
        self._page_select: Optional[discord.ui.Select] = None

        header_text = f"## {self.title}"
        if self.metadata:
            header_text += f"\n-# {self.metadata}"
        self._title_display = discord.ui.TextDisplay(header_text)
        self._body_display = discord.ui.TextDisplay(self.pages[0])
        self._file_display: Optional[discord.ui.TextDisplay] = None
        self._footer_display = discord.ui.TextDisplay("")
        base_items: List[discord.ui.Item[Any]] = [
            self._title_display,
            discord.ui.Separator(visible=True),
            self._body_display,
        ]
        preview = self._make_attachment_preview()
        if preview is not None:
            base_items.append(preview)
        details = self._make_attachment_details()
        if details:
            self._file_display = discord.ui.TextDisplay(details)
            base_items.append(self._file_display)
        self._footer_display.content = self._page_footer()
        base_items.append(self._footer_display)
        container = create_container(*base_items, accent_color=accent_color)
        self.container = container
        self.add_item(container)

        nav_buttons: List[discord.ui.Item[Any]] = []
        if len(self.pages) > 1:
            nav_buttons.extend(
                [
                    self._make_button("first", "⏮", discord.ButtonStyle.secondary, self._go_first),
                    self._make_button("prev", "◀ Prev", discord.ButtonStyle.secondary, self._go_prev),
                    self._make_button("page", "1 / 1", discord.ButtonStyle.secondary, self._page_noop, disabled=True),
                    self._make_button("next", "Next ▶", discord.ButtonStyle.secondary, self._go_next),
                    self._make_button("last", "⏭", discord.ButtonStyle.secondary, self._go_last),
                ]
            )
            add_action_rows(container, nav_buttons)

        if len(self.pages) >= 3:
            options = [
                discord.SelectOption(
                    label=f"Page {idx + 1}: {_extract_page_label(page, idx + 1)}"[:100],
                    value=str(idx),
                    default=idx == 0,
                )
                for idx, page in enumerate(self.pages[:25])
            ]
            self._page_select = discord.ui.Select(
                placeholder="Jump to page...",
                min_values=1,
                max_values=1,
                options=options,
                custom_id=f"{self._custom_id_prefix}:jump",
            )
            self._page_select.callback = self._jump_to_page
            add_action_rows(container, [self._page_select])

        action_buttons: List[discord.ui.Item[Any]] = [
            self._make_button("read_all", "Read All", discord.ButtonStyle.primary, self._read_all, emoji=_partial_emoji(ZAI)),
        ]
        if self.attachments or self.code_blocks:
            action_buttons.append(self._make_button("download", self._download_label(), discord.ButtonStyle.success, self._download, emoji=_partial_emoji(ZROCKET if self.attachments else CODEBASE)))
        if self.on_transform is not None:
            action_buttons.append(self._make_button("tldr", "TL;DR", discord.ButtonStyle.primary, self._tldr, emoji=_partial_emoji(THUNDER)))
            action_buttons.append(self._make_button("deep_dive", "Deep Dive", discord.ButtonStyle.secondary, self._deep_dive, emoji=_partial_emoji(STAR)))
        action_buttons.append(self._make_button("save_md", "Save .md", discord.ButtonStyle.secondary, self._save_markdown, emoji=_partial_emoji(SYSTEM)))
        action_buttons.append(self._make_button("plain_text", "Plain Text", discord.ButtonStyle.secondary, self._plain_text, emoji=_partial_emoji(INFO)))
        if self.on_regenerate is not None:
            action_buttons.append(self._make_button("regenerate", "Regenerate", discord.ButtonStyle.secondary, self._regenerate, emoji=_partial_emoji(ZROCKET)))
        for idx, (label, style, emoji, callback) in enumerate(self._extra_actions[:8]):
            key = f"extra_{idx}"
            action_buttons.append(
                self._make_button(key, label[:80], style, callback, emoji=_partial_emoji(emoji) if emoji else None)
            )
        action_buttons.append(self._make_button("dismiss", "Dismiss", discord.ButtonStyle.secondary, self._dismiss, emoji=_partial_emoji(DELETE_ALT1)))
        add_action_rows(container, action_buttons)

        if len(container.children) > MAX_CONTAINER_CHILDREN:
            raise ValueError(
                "AI output controls exceed the Components V2 Container limit; "
                "reduce optional actions or split the message into a separate control panel."
            )
        self._sync_controls()

    def _make_button(
        self,
        key: str,
        label: str,
        style: discord.ButtonStyle,
        callback: Callable[[discord.Interaction], Awaitable[None]],
        *,
        emoji: Optional[discord.PartialEmoji] = None,
        disabled: bool = False,
    ) -> discord.ui.Button:
        button = discord.ui.Button(
            label=label,
            style=style,
            emoji=emoji,
            disabled=disabled,
            custom_id=f"{self._custom_id_prefix}:{key}",
        )
        button.callback = callback
        self._buttons[key] = button
        return button

    def _make_attachment_details(self) -> str:
        if self.attachment_details:
            return self.attachment_details[:3500]
        if not self.attachments:
            return ""
        lines = ["**Files attached**"]
        for attachment in self.attachments[:10]:
            size = max(0, int(getattr(attachment, "size_bytes", 0)))
            desc = getattr(attachment, "description", None)
            line = f"• `{attachment.filename}` · {size / 1024:.1f} KB"
            if desc:
                line += f" — {str(desc)[:240]}"
            lines.append(line)
        if len(self.attachments) > 10:
            lines.append(f"…and {len(self.attachments) - 10} more file(s)")
        lines.append("Use the download action below to re-send the files privately.")
        return "\n".join(lines)[:3500]

    def _make_attachment_preview(self) -> Optional[discord.ui.Item[Any]]:
        """Render uploaded AI artifacts inside the card instead of leaving orphaned attachments."""
        if not self.attachments:
            return None

        image_items = []
        first_file = None
        image_suffixes = (".png", ".jpg", ".jpeg", ".webp", ".gif")
        # Every current V2 sender attaches at least the first five artifacts; only reference those here.
        for attachment in self.attachments[:5]:
            filename = str(getattr(attachment, "filename", "") or "")
            if not filename:
                continue
            if filename.lower().endswith(image_suffixes):
                description = str(getattr(attachment, "description", "") or "").strip()[:256] or None
                image_items.append(
                    MediaGalleryItem(f"attachment://{filename}", description=description)
                )
            elif first_file is None:
                first_file = filename

        if image_items:
            return discord.ui.MediaGallery(*image_items)
        if first_file is not None:
            return discord.ui.File(f"attachment://{first_file}")
        return None

    def _download_label(self) -> str:
        if self.attachments:
            zipped = any(item.filename.lower().endswith(".zip") for item in self.attachments)
            if zipped:
                return "Download ZIP"
            if len(self.attachments) == 1:
                return f"Download {self.attachments[0].filename}"[:80]
            return f"Download ({len(self.attachments)})"
        if len(self.code_blocks) > 1:
            return "Export Code (.zip)"
        return f"Download {self.code_blocks[0].filename}"[:80]

    def _page_footer(self) -> str:
        parts = []
        if len(self.pages) > 1:
            parts.append(f"Page {self.index + 1}/{len(self.pages)}")
        if self.footer:
            parts.append(self.footer[:1200])
        return "-# " + " • ".join(parts) if parts else "-# Xypher AI • Components V2"

    def _sync_controls(self) -> None:
        if "first" in self._buttons:
            self._buttons["first"].disabled = self.index <= 0
            self._buttons["prev"].disabled = self.index <= 0
            self._buttons["next"].disabled = self.index >= len(self.pages) - 1
            self._buttons["last"].disabled = self.index >= len(self.pages) - 1
            self._buttons["page"].label = f"{self.index + 1} / {len(self.pages)}"
        if self._page_select is not None:
            for option in self._page_select.options:
                option.default = option.value == str(self.index)
        self._body_display.content = self.pages[self.index]
        self._footer_display.content = self._page_footer()

    async def _edit_page(self, interaction: discord.Interaction, page: int) -> None:
        self.index = max(0, min(page, len(self.pages) - 1))
        self._sync_controls()
        await interaction.response.edit_message(view=self)

    async def _go_first(self, interaction: discord.Interaction) -> None:
        await self._edit_page(interaction, 0)

    async def _go_prev(self, interaction: discord.Interaction) -> None:
        await self._edit_page(interaction, self.index - 1)

    async def _go_next(self, interaction: discord.Interaction) -> None:
        await self._edit_page(interaction, self.index + 1)

    async def _go_last(self, interaction: discord.Interaction) -> None:
        await self._edit_page(interaction, len(self.pages) - 1)

    async def _page_noop(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer()

    async def _jump_to_page(self, interaction: discord.Interaction) -> None:
        try:
            selected = int(self._page_select.values[0]) if self._page_select else 0
        except (TypeError, ValueError, IndexError):
            selected = 0
        await self._edit_page(interaction, selected)

    @staticmethod
    def _can_manage(interaction: discord.Interaction, requester_id: int) -> bool:
        if interaction.user.id == requester_id or requester_id == 0:
            return True
        perms = getattr(interaction.user, "guild_permissions", None)
        return bool(perms and (perms.administrator or perms.manage_messages))

    async def _send_v2_text(self, interaction: discord.Interaction, title: str, text: str) -> None:
        from utils.cv2 import create_info_box

        chunks = split_plain_markdown(text or "Done!", limit=1800)
        first = create_info_box(title, chunks[0], timeout=180.0)
        await interaction.response.send_message(view=first, ephemeral=True)
        for chunk in chunks[1:5]:
            await interaction.followup.send(view=create_info_box(title, chunk, timeout=180.0), ephemeral=True)
        if len(chunks) > 5:
            payload = text.encode("utf-8")
            file = discord.File(io.BytesIO(payload), filename="xypher_full_response.md")
            await interaction.followup.send(
                view=create_info_box("Full response attached", f"The complete response has {len(text):,} characters."),
                file=file,
                ephemeral=True,
            )

    async def _read_all(self, interaction: discord.Interaction) -> None:
        await self._send_v2_text(interaction, "Full AI response", self.full_text)

    async def _download(self, interaction: discord.Interaction) -> None:
        from utils.cv2 import create_success_box, create_warning_box

        if self.attachments:
            files = [discord.File(io.BytesIO(item.content), filename=item.filename) for item in self.attachments[:10]]
            names = ", ".join(f"`{item.filename}`" for item in self.attachments[:5])
            await interaction.response.send_message(
                view=create_success_box("Download ready", f"Re-sending: {names}"),
                files=files,
                ephemeral=True,
            )
            return
        dfile = package_code_blocks_as_file(self.code_blocks, base_name="xypher_code")
        if dfile is None:
            await interaction.response.send_message(view=create_warning_box("No downloadable files", "No code blocks were found."), ephemeral=True)
            return
        await interaction.response.send_message(
            view=create_success_box("Code export ready", f"Packaged {len(self.code_blocks)} code block(s) into `{dfile.filename}`."),
            file=dfile,
            ephemeral=True,
        )

    async def _tldr(self, interaction: discord.Interaction) -> None:
        if self.on_transform is None:
            await interaction.response.send_message("Summary action is unavailable.", ephemeral=True)
            return
        await self.on_transform(interaction, "tldr")

    async def _deep_dive(self, interaction: discord.Interaction) -> None:
        if self.on_transform is None:
            await interaction.response.send_message("Deep-dive action is unavailable.", ephemeral=True)
            return
        await self.on_transform(interaction, "deep_dive")

    async def _save_markdown(self, interaction: discord.Interaction) -> None:
        from utils.cv2 import create_success_box

        payload = self.full_text.encode("utf-8")
        file = discord.File(io.BytesIO(payload), filename="xypher_ai_response.md")
        await interaction.response.send_message(
            view=create_success_box("Markdown saved", f"Full response attached (`{len(payload) / 1024:.1f} KB`)."),
            file=file,
            ephemeral=True,
        )

    async def _plain_text(self, interaction: discord.Interaction) -> None:
        from utils.cv2 import create_info_box, create_success_box

        plain = strip_markdown_for_plain_copy(self.full_text)
        if len(plain) <= 1800:
            await interaction.response.send_message(view=create_info_box("Plain text", plain or "(empty)"), ephemeral=True)
            return
        file = discord.File(io.BytesIO(plain.encode("utf-8")), filename="xypher_ai_plain.txt")
        await interaction.response.send_message(
            view=create_success_box("Plain text attached", f"The response contains {len(plain):,} characters."),
            file=file,
            ephemeral=True,
        )

    async def _regenerate(self, interaction: discord.Interaction) -> None:
        from utils.cv2 import create_warning_box

        if not self._can_manage(interaction, self.requester_id):
            await interaction.response.send_message(view=create_warning_box("Not allowed", "Only the requester can regenerate this answer."), ephemeral=True)
            return
        if self.on_regenerate is None:
            await interaction.response.send_message(view=create_warning_box("Unavailable", "Regenerate is not available for this response."), ephemeral=True)
            return
        await self.on_regenerate(interaction)

    async def _dismiss(self, interaction: discord.Interaction) -> None:
        from utils.cv2 import create_warning_box

        if not self._can_manage(interaction, self.requester_id):
            await interaction.response.send_message(view=create_warning_box("Not allowed", "Only the requester or a moderator can dismiss this response."), ephemeral=True)
            return
        try:
            await interaction.response.defer()
            if interaction.message:
                await interaction.message.delete()
        except (discord.NotFound, discord.HTTPException):
            pass
        self.stop()

    async def on_timeout(self) -> None:
        for item in self.walk_children():
            if isinstance(item, (discord.ui.Button, discord.ui.Select)):
                item.disabled = True
        if self.message is not None:
            try:
                await self.message.edit(view=self)
            except (discord.NotFound, discord.HTTPException):
                pass


class AIChatOutputLayoutView(V2PagedOutputView):
    """Components V2 conversational AI response with pagination and retained actions."""

    def __init__(
        self,
        *,
        title: str,
        full_text: str,
        requester_id: int,
        attachments: Optional[List[GeneratedAttachment]] = None,
        code_blocks: Optional[List[ExtractedCodeBlock]] = None,
        accent_color: int = 0x5865F2,
        metadata: str = "",
        footer: str = "",
        on_transform: Optional[TransformCallback] = None,
        on_regenerate: Optional[RegenerateCallback] = None,
        timeout: float = 420.0,
    ) -> None:
        super().__init__(
            title=title,
            full_text=full_text,
            requester_id=requester_id,
            attachments=attachments,
            code_blocks=code_blocks,
            accent_color=accent_color,
            metadata=metadata,
            footer=footer,
            on_transform=on_transform,
            on_regenerate=on_regenerate,
            timeout=timeout,
        )


# ── Legacy embed-backed conversational AI action bar ─────────────────


class _PageJumpSelect(discord.ui.Select):
    """Quick page-jump dropdown shown automatically when a response spans 3+ pages."""

    def __init__(self, parent_view: "AIChatOutputView"):
        self.parent_view = parent_view
        options: List[discord.SelectOption] = []
        for idx, emb in enumerate(parent_view.embeds[:25]):
            label = _extract_page_label(emb.description or "", idx + 1)[:100]
            options.append(
                discord.SelectOption(
                    label=label,
                    value=str(idx),
                    default=(idx == parent_view.index),
                )
            )
        super().__init__(
            placeholder="Jump to page...",
            min_values=1,
            max_values=1,
            options=options,
            row=1,
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        try:
            target = int(self.values[0])
        except Exception:
            target = 0
        self.parent_view.index = max(0, min(target, len(self.parent_view.embeds) - 1))
        self.parent_view._sync_pagination_state()
        await interaction.response.edit_message(
            embed=self.parent_view.embeds[self.parent_view.index],
            view=self.parent_view,
        )


class AIChatOutputView(discord.ui.View):
    """
    Xypher AI V5.5 interactive zero-truncation output bar attached to rich AI responses:
    - First / Prev / Page / Next / Last pagination + Page Jump dropdown (3+ pages)
    - Read All (one-click view of the entire uncut response across clean chunks or .md file)
    - Download ZIP / Export Code (one-click download for attachments or embedded code blocks)
    - TL;DR / Deep Dive (optional instant ephemeral AI transforms)
    - Save .md (downloads 100% of formatted response as Markdown)
    - Plain Text (mobile copy-friendly ephemeral view)
    - Regenerate (optional re-run callback)
    - Dismiss (requester / admin only)
    """

    def __init__(
        self,
        *,
        embeds: List[discord.Embed],
        full_text: str,
        requester_id: int,
        attachments: Optional[List[GeneratedAttachment]] = None,
        code_blocks: Optional[List[ExtractedCodeBlock]] = None,
        on_transform: Optional[TransformCallback] = None,
        on_regenerate: Optional[RegenerateCallback] = None,
        timeout: float = 420.0,
    ):
        super().__init__(timeout=timeout)
        self.embeds = embeds or [discord.Embed(title=f"{ZAI} Xypher AI", description="Done!", color=0x5865F2)]
        self.full_text = full_text or ""
        self.requester_id = requester_id
        self.attachments = list(attachments or [])
        self.code_blocks = list(code_blocks or [])
        self.on_transform = on_transform
        self.on_regenerate = on_regenerate
        self.index = 0
        self.message: Optional[discord.Message] = None
        self._page_select: Optional[_PageJumpSelect] = None

        # Row 0: Pagination buttons ONLY if 2+ pages; First/Last + Page Jump dropdown if 3+ pages
        if len(self.embeds) <= 1:
            self.remove_item(self.first_button)
            self.remove_item(self.prev_button)
            self.remove_item(self.page_indicator)
            self.remove_item(self.next_button)
            self.remove_item(self.last_button)
            self.remove_item(self.read_all_button)
        else:
            if len(self.embeds) < 3:
                self.remove_item(self.first_button)
                self.remove_item(self.last_button)
            else:
                self._page_select = _PageJumpSelect(self)
                self.add_item(self._page_select)
            self._sync_pagination_state()

        # Download / Export Code button
        if self.attachments:
            has_zip = any(a.filename.lower().endswith(".zip") for a in self.attachments)
            has_gif = any(a.filename.lower().endswith(".gif") for a in self.attachments)
            has_img = any(a.filename.lower().endswith((".png", ".jpg", ".jpeg", ".webp")) for a in self.attachments)
            if has_zip:
                self.export_code_button.label = "Download ZIP"
                self.export_code_button.emoji = _partial_emoji(ZROCKET)
            elif has_gif:
                self.export_code_button.label = "Download GIF"
                self.export_code_button.emoji = _partial_emoji(ZROCKET)
            elif has_img:
                self.export_code_button.label = "Download PNG"
                self.export_code_button.emoji = _partial_emoji(ZROCKET)
            else:
                self.export_code_button.label = f"Download ({len(self.attachments)})"
                self.export_code_button.emoji = _partial_emoji(CODEBASE)
        elif self.code_blocks:
            n = len(self.code_blocks)
            self.export_code_button.label = "Export Code (.zip)" if n > 1 else f"Download {self.code_blocks[0].filename}"[:80]
            self.export_code_button.emoji = _partial_emoji(CODEBASE)
        else:
            self.remove_item(self.export_code_button)

        # Optional AI transform buttons (TL;DR / Deep Dive)
        if self.on_transform is None or len(self.full_text) < 180:
            self.remove_item(self.tldr_button)
        if self.on_transform is None:
            self.remove_item(self.deep_dive_button)

        # Optional Regenerate button
        if self.on_regenerate is None:
            self.remove_item(self.regenerate_button)

    def _sync_pagination_state(self) -> None:
        self.first_button.disabled = self.index <= 0
        self.prev_button.disabled = self.index <= 0
        self.next_button.disabled = self.index >= len(self.embeds) - 1
        self.last_button.disabled = self.index >= len(self.embeds) - 1
        self.page_indicator.label = f"{self.index + 1} / {len(self.embeds)}"
        if self._page_select is not None:
            for opt in self._page_select.options:
                opt.default = opt.value == str(self.index)

    def _can_manage(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id == self.requester_id or self.requester_id == 0:
            return True
        perms = getattr(interaction.user, "guild_permissions", None)
        return bool(perms and (perms.administrator or perms.manage_messages))

    @discord.ui.button(label="⏮", style=discord.ButtonStyle.secondary, row=0)
    async def first_button(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        self.index = 0
        self._sync_pagination_state()
        await interaction.response.edit_message(embed=self.embeds[self.index], view=self)

    @discord.ui.button(label="◀ Prev", style=discord.ButtonStyle.secondary, row=0)
    async def prev_button(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        self.index = max(0, self.index - 1)
        self._sync_pagination_state()
        await interaction.response.edit_message(embed=self.embeds[self.index], view=self)

    @discord.ui.button(label="1 / 1", style=discord.ButtonStyle.secondary, disabled=True, row=0)
    async def page_indicator(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        await interaction.response.defer()

    @discord.ui.button(label="Next ▶", style=discord.ButtonStyle.secondary, row=0)
    async def next_button(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        self.index = min(len(self.embeds) - 1, self.index + 1)
        self._sync_pagination_state()
        await interaction.response.edit_message(embed=self.embeds[self.index], view=self)

    @discord.ui.button(label="⏭", style=discord.ButtonStyle.secondary, row=0)
    async def last_button(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        self.index = len(self.embeds) - 1
        self._sync_pagination_state()
        await interaction.response.edit_message(embed=self.embeds[self.index], view=self)

    @discord.ui.button(label="Read All", style=discord.ButtonStyle.primary, emoji=_partial_emoji(ZAI), row=2)
    async def read_all_button(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        chunks = split_plain_markdown(self.full_text, limit=1900)
        if len(chunks) <= 5:
            await interaction.response.send_message(content=chunks[0], ephemeral=True)
            for chunk in chunks[1:]:
                await interaction.followup.send(content=chunk, ephemeral=True)
        else:
            payload = self.full_text.encode("utf-8")
            dfile = discord.File(io.BytesIO(payload), filename="xypher_full_response.md")
            await interaction.response.send_message(
                content=(
                    f"{TICK} Full uncut response (`{len(self.full_text):,}` chars, `{len(self.embeds)}` pages) "
                    f"attached as `xypher_full_response.md`:"
                ),
                file=dfile,
                ephemeral=True,
            )

    @discord.ui.button(label="Export Code", style=discord.ButtonStyle.success, emoji=_partial_emoji(CODEBASE), row=2)
    async def export_code_button(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        if self.attachments:
            files = [
                discord.File(io.BytesIO(a.content), filename=a.filename)
                for a in self.attachments[:10]
            ]
            names = ", ".join(f"`{a.filename}`" for a in self.attachments[:5])
            await interaction.response.send_message(
                content=f"{TICK} Here is your download: {names}",
                files=files,
                ephemeral=True,
            )
            return
        dfile = package_code_blocks_as_file(self.code_blocks, base_name="xypher_code")
        if dfile is None:
            await interaction.response.send_message(f"{INFO} No code blocks found to export.", ephemeral=True)
            return
        await interaction.response.send_message(
            content=f"{TICK} Packaged **{len(self.code_blocks)}** code block(s) into `{dfile.filename}`:",
            file=dfile,
            ephemeral=True,
        )

    @discord.ui.button(label="TL;DR", style=discord.ButtonStyle.primary, emoji=_partial_emoji(THUNDER), row=2)
    async def tldr_button(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        if self.on_transform is None:
            await interaction.response.send_message(f"{INFO} Quick summary is unavailable.", ephemeral=True)
            return
        await self.on_transform(interaction, "tldr")

    @discord.ui.button(label="Deep Dive", style=discord.ButtonStyle.secondary, emoji=_partial_emoji(STAR), row=2)
    async def deep_dive_button(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        if self.on_transform is None:
            await interaction.response.send_message(f"{INFO} Deep dive is unavailable.", ephemeral=True)
            return
        await self.on_transform(interaction, "deep_dive")

    @discord.ui.button(label="Save .md", style=discord.ButtonStyle.secondary, emoji=_partial_emoji(SYSTEM), row=2)
    async def save_md_button(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        payload = self.full_text.encode("utf-8")
        dfile = discord.File(io.BytesIO(payload), filename="xypher_ai_response.md")
        await interaction.response.send_message(
            content=f"{TICK} Saved full AI response as `xypher_ai_response.md` (`{len(payload) / 1024:.1f} KB`).",
            file=dfile,
            ephemeral=True,
        )

    @discord.ui.button(label="Plain Text", style=discord.ButtonStyle.secondary, emoji=_partial_emoji(INFO), row=3)
    async def plain_text_button(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        plain = strip_markdown_for_plain_copy(self.full_text)
        if len(plain) <= 1900:
            await interaction.response.send_message(content=plain or "(empty)", ephemeral=True)
        else:
            dfile = discord.File(io.BytesIO(plain.encode("utf-8")), filename="xypher_ai_plain.txt")
            await interaction.response.send_message(
                content=f"{INFO} Response is `{len(plain):,}` chars — attached clean plain text for easy copy-paste:",
                file=dfile,
                ephemeral=True,
            )

    @discord.ui.button(label="Regenerate", style=discord.ButtonStyle.secondary, emoji=_partial_emoji(ZROCKET), row=3)
    async def regenerate_button(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        if not self._can_manage(interaction):
            await interaction.response.send_message(f"{CROSS} Only the requester can regenerate this answer.", ephemeral=True)
            return
        if self.on_regenerate is None:
            await interaction.response.send_message(f"{INFO} Regenerate is unavailable for this reply.", ephemeral=True)
            return
        await self.on_regenerate(interaction)

    @discord.ui.button(label="Dismiss", style=discord.ButtonStyle.secondary, emoji=_partial_emoji(DELETE_ALT1), row=3)
    async def dismiss_button(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        if not self._can_manage(interaction):
            await interaction.response.send_message(f"{CROSS} Only the requester or a moderator can dismiss this.", ephemeral=True)
            return
        try:
            await interaction.response.defer()
            if interaction.message:
                await interaction.message.delete()
        except Exception:
            pass
        self.stop()

    async def on_timeout(self) -> None:
        for child in self.children:
            if isinstance(child, (discord.ui.Button, discord.ui.Select)):
                child.disabled = True
        if self.message is not None:
            try:
                await self.message.edit(view=self)
            except Exception:
                pass
