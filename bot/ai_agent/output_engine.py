# ╔══════════════════════════════════════════════════════════════════╗
# ║   Xypher AI V5 — Rich Output Formatting & Interactive UI Engine  ║
# ║   © 2026 ShadowGamerIND — MIT License                            ║
# ╚══════════════════════════════════════════════════════════════════╝

from __future__ import annotations

import io
import re
import zipfile
from dataclasses import dataclass
from typing import Awaitable, Callable, Dict, List, Optional, Tuple

import discord

from .emojis import (
    ARROWRED,
    CODEBASE,
    CROSS,
    DELETE_ALT1,
    INFO,
    STAR,
    SYSTEM,
    THUNDER,
    TICK,
    XYPHERLINKS,
    ZAI,
    ZARROW,
    ZROCKET,
    ZSAFE,
    ZWARNING,
)
from .models import AgentResponse, GeneratedAttachment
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
    """Select an appropriate Discord visual theme (category, title, custom emoji, accent color)."""
    if response and response.error:
        return OutputTheme("error", title_override or "Xypher AI • Notice", ZWARNING, 0xEF4444)

    tool_names = set()
    if response:
        for r in list(response.results) + list(response.failed_steps):
            tool_names.add(r.tool_name)
        if any(a.filename.lower().endswith(".zip") for a in (response.attachments or [])):
            return OutputTheme("project", title_override or "Xypher AI • Project Archive", ZROCKET, 0x6366F1)

    if tool_names & {"generate_banner", "generate_logo", "generate_gif", "generate_image"}:
        return OutputTheme("media", title_override or "Xypher AI • Media Studio", ZROCKET, 0xEC4899)
    if tool_names & {"get_bot_version_and_changelog"}:
        return OutputTheme("release", title_override or "Xypher v2.3B • Release Notes", STAR, 0x5865F2)
    if tool_names & {"get_weather", "get_live_weather", "get_world_time", "convert_currency", "get_crypto_price", "get_live_news", "get_news_headlines", "get_wikipedia_summary", "wikipedia_lookup"}:
        return OutputTheme("live_data", title_override or "Xypher AI • Live Intelligence", THUNDER, 0x0EA5E9)
    if tool_names & {"analyze_data_table", "generate_chart_image", "scientific_calculate", "convert_units", "convert_data_format"}:
        return OutputTheme("data", title_override or "Xypher AI • Data & Analytics", STAR, 0xF59E0B)
    if tool_names & {"deep_web_research", "analyze_github_repo"}:
        return OutputTheme("research", title_override or "Xypher AI • Research Brief", XYPHERLINKS, 0x3B82F6)
    if tool_names & {"generate_project_zip", "generate_code_file", "run_code_sandbox"} or extract_code_blocks(text):
        return OutputTheme("code", title_override or "Xypher AI • Code Studio", CODEBASE, 0x06B6D4)
    if response and any(r.operation_id or r.verified for r in response.results):
        return OutputTheme("server_ops", title_override or "Xypher AI • Server Agent", ZSAFE, 0x10B981)
    return OutputTheme("general", title_override or "Xypher AI", ZAI, 0x5865F2)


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
    content = (text or "").strip()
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

        segment = remaining[:cut].rstrip()
        tail = remaining[cut:]
        # Avoid eating meaningful whitespace/chars; only trim leading blank newlines between pages
        remaining = tail.lstrip("\r\n") if tail.startswith(("\n", "\r")) else tail.lstrip(" ")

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


# ── Interactive Conversational AI Action Bar ─────────────────────────

TransformCallback = Callable[[discord.Interaction, str], Awaitable[None]]
RegenerateCallback = Callable[[discord.Interaction], Awaitable[None]]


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
