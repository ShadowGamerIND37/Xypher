# ╔══════════════════════════════════════════════════════════════════╗
# ║   Xypher AI Agent V2 — Rich Execution Report & Interactive UI    ║
# ║   © 2026 ShadowGamerIND — MIT License                            ║
# ╚══════════════════════════════════════════════════════════════════╝

from __future__ import annotations

import io
import json
from typing import Any, Awaitable, Callable, Dict, List, Optional, Tuple

import discord

from .emojis import (
    ARROWRED,
    CHANNEL,
    CODEBASE,
    CROSS,
    DELETE_ALT1,
    INDEX,
    INFO,
    LOCK,
    MESSAGE,
    MUTE,
    PIN,
    REWIND_ALT1,
    SKIP,
    SWORD,
    SYSTEM,
    THUNDER,
    TICK,
    TIME,
    XYPHERLINKS,
    XYPHER_SEARCH,
    ZAI,
    ZARROW,
    ZBAN,
    ZMODULE,
    ZPEOPLE,
    ZROCKET,
    ZSAFE,
    ZSETTINGS,
    ZWARNING,
)
from .intent import is_role_reorder_request
from .models import AgentResponse, ToolResult
from .output_engine import V2PagedOutputView, format_ai_output, paginate_markdown, split_plain_markdown
from .security import redact_secrets


def _partial_emoji(raw: str) -> Optional[discord.PartialEmoji]:
    try:
        return discord.PartialEmoji.from_str(raw)
    except Exception:
        return None


def _humanize_tool_name(name: str) -> str:
    return " ".join(part.capitalize() for part in (name or "action").split("_") if part)


def _short_model_name(model: Optional[str]) -> str:
    if not model:
        return "auto"
    short = model.split("/")[-1]
    return short[:26]


def _format_duration(elapsed_ms: int) -> str:
    if elapsed_ms <= 0:
        return "<0.1s"
    if elapsed_ms < 1000:
        return f"{elapsed_ms}ms"
    secs = elapsed_ms / 1000.0
    if secs < 60:
        return f"{secs:.2f}s"
    mins = int(secs // 60)
    rem = secs % 60
    return f"{mins}m {rem:.0f}s"


def _progress_bar(completed: int, total: int, width: int = 10) -> str:
    if total <= 0:
        return f"`{'█' * width}` **100%**"
    ratio = max(0.0, min(1.0, completed / total))
    filled = int(round(ratio * width))
    bar = "█" * filled + "░" * (width - filled)
    return f"`{bar}` **{int(round(ratio * 100))}%**"


def _tool_domain_emoji(tool_name: str) -> str:
    low = (tool_name or "").lower()
    if "ban" in low:
        return ZBAN
    if "timeout" in low or "mute" in low:
        return MUTE
    if any(k in low for k in ("kick", "warn", "moderation")):
        return SWORD
    if any(k in low for k in ("permission", "visibility", "lock", "sync")):
        return LOCK
    if any(k in low for k in ("pin",)):
        return PIN
    if any(k in low for k in ("message", "embed", "purge", "webhook")):
        return MESSAGE
    if any(k in low for k in ("channel", "category")):
        return CHANNEL
    if "role" in low:
        return ZMODULE
    if any(k in low for k in ("undo", "rollback")):
        return REWIND_ALT1
    if any(k in low for k in ("search", "inspect", "list", "find", "info", "wiki", "news")):
        return XYPHER_SEARCH
    if any(k in low for k in ("weather", "time", "currency", "crypto")):
        return TIME
    if any(k in low for k in ("dataset", "chart", "format", "calculate")):
        return CODEBASE
    if any(k in low for k in ("invite", "emoji", "sticker", "server", "nickname", "voice")):
        return ZSETTINGS
    return ZAI


def _extract_mentions_from_result(result: ToolResult) -> List[str]:
    """Extract clickable Discord mentions (<#id>, <@&id>, <@id>) from a verified tool result."""
    mentions: List[str] = []
    seen: set[str] = set()

    def _add(m: str) -> None:
        if m not in seen:
            seen.add(m)
            mentions.append(m)

    # 1) Structured entities_referenced
    for ent in result.entities_referenced or []:
        etype = str(ent.get("type") or "").lower()
        eid = str(ent.get("id") or "").strip()
        if not eid.isdigit():
            continue
        if etype in ("channel", "category"):
            _add(f"<#{eid}>")
        elif etype == "role":
            _add(f"<@&{eid}>")
        elif etype in ("member", "user"):
            _add(f"<@{eid}>")

    # 2) Structured data payload
    data = result.data or {}
    for key in ("channel_id", "category_id", "id"):
        val = data.get(key)
        if val and str(val).isdigit():
            low = result.tool_name.lower()
            if key in ("channel_id", "category_id") or "channel" in low or "category" in low:
                _add(f"<#{val}>")
            elif "role" in low:
                _add(f"<@&{val}>")
            elif any(k in low for k in ("member", "warn", "kick", "ban", "timeout", "nick")):
                _add(f"<@{val}>")

    if data.get("role_id") and str(data["role_id"]).isdigit():
        _add(f"<@&{data['role_id']}>")
    if data.get("user_id") and str(data["user_id"]).isdigit():
        _add(f"<@{data['user_id']}>")
    if data.get("member_id") and str(data["member_id"]).isdigit():
        _add(f"<@{data['member_id']}>")

    for ch in data.get("created") or []:
        if isinstance(ch, dict) and str(ch.get("id", "")).isdigit():
            _add(f"<#{ch['id']}>")

    return mentions


def collect_affected_mentions(results: List[ToolResult], limit: int = 12) -> List[str]:
    all_mentions: List[str] = []
    seen: set[str] = set()
    for r in results:
        if not r.success:
            continue
        for m in _extract_mentions_from_result(r):
            if m not in seen:
                seen.add(m)
                all_mentions.append(m)
            if len(all_mentions) >= limit:
                return all_mentions
    return all_mentions


def collect_reversible_operation_ids(results: List[ToolResult]) -> List[str]:
    """Return reversible operation IDs in reverse chronological execution order (LIFO)."""
    op_ids: List[str] = []
    for r in reversed(results):
        if r.success and r.reversible and r.operation_id and r.operation_id not in op_ids:
            op_ids.append(r.operation_id)
    return op_ids


def _successful_mutations(results: List[ToolResult]) -> List[ToolResult]:
    """Read-only tools may set verified=True; an operation ID marks a mutation."""
    return [result for result in results if result.success and result.operation_id]


def should_show_execution_report(response: AgentResponse) -> bool:
    """Only recorded changes, failures/skips, or generated files need an execution report."""
    return bool(
        response.attachments
        or response.failed_steps
        or response.skipped_steps
        or any(result.operation_id for result in response.results)
    )


def _role_move_was_recorded(response: AgentResponse) -> bool:
    steps = response.results + response.failed_steps + response.skipped_steps
    return any(result.tool_name == "move_role_position" for result in steps)


def _role_move_was_not_attempted(response: AgentResponse) -> bool:
    return is_role_reorder_request(response.instruction) and not _role_move_was_recorded(response)


def build_result_embed(
    response: AgentResponse,
    guild: Any = None,
    bot: Any = None,
    title_override: Optional[str] = None,
    approved_by: Optional[Any] = None,
) -> Optional[discord.Embed]:
    """
    Build a rich, sleek Xypher AI Agent Execution Report embed.
    Returns None for pure conversational chat (no mutating actions / no errors) so casual chat stays natural.
    """
    if not response.results and not response.failed_steps and not response.skipped_steps and not response.attachments:
        return None

    mutation_steps = [result for result in response.results if result.operation_id]
    mutating_ops = _successful_mutations(response.results)
    verified_ops = [result for result in mutating_ops if result.verified]
    unverified_ops = [result for result in mutating_ops if not result.verified]
    read_ops = [result for result in response.results if not result.operation_id]
    no_role_move = _role_move_was_not_attempted(response)

    if not mutating_ops and not response.failed_steps and not response.skipped_steps and not response.attachments and not read_ops:
        return None

    fail_count = len(response.failed_steps) + sum(not result.success for result in mutation_steps)
    skip_count = len(response.skipped_steps)
    ok_count = len(verified_ops)
    total_tracked = len(mutating_ops) + fail_count + skip_count

    all_denied = fail_count > 0 and not mutating_ops and all(
        getattr(r.status, "value", str(r.status)) == "denied" for r in response.failed_steps
    )
    if no_role_move:
        color = 0xF59E0B
        status_icon = ZWARNING
        status_label = "No role move executed"
        default_title = f"{ZWARNING} Xypher AI Agent • No Role Change"
    elif all_denied:
        color = 0xF59E0B
        status_icon = LOCK
        status_label = "Insufficient Permissions / Blocked"
        default_title = f"{LOCK} Xypher AI Agent • Insufficient Permissions"
    elif fail_count or skip_count:
        if mutating_ops:
            color = 0xF59E0B
            status_icon = ZWARNING
            status_label = "Completed with Issues"
            default_title = f"{ZWARNING} Xypher AI Agent • Partial Execution Report"
        else:
            color = 0xEF4444
            status_icon = CROSS
            status_label = "Execution Failed"
            default_title = f"{CROSS} Xypher AI Agent • Execution Failed"
    elif unverified_ops:
        color = 0xF59E0B
        status_icon = ZWARNING
        status_label = "Change made; verification incomplete"
        default_title = f"{ZWARNING} Xypher AI Agent • Verification Incomplete"
    elif mutating_ops:
        color = 0x10B981
        status_icon = TICK
        status_label = "Completed"
        default_title = f"{THUNDER} Xypher AI Agent • Execution Report"
    elif response.attachments:
        color = 0x10B981
        status_icon = TICK
        status_label = "Deliverable generated"
        default_title = f"{THUNDER} Xypher AI Agent • Deliverable"
    else:
        color = 0x5865F2
        status_icon = INFO
        status_label = "Read-only inspection"
        default_title = f"{INFO} Xypher AI Agent • Inspection Report"

    # Count only server mutations as actions; inspections and utility results are separate.
    dur_text = _format_duration(response.elapsed_ms)
    if no_role_move:
        banner_lines = [
            f"> {status_icon} **{status_label}** • `0/1` requested role changes verified • `{dur_text}`",
            f"> No server change was recorded; `{len(read_ops)}` read-only tool(s) ran.",
        ]
    elif total_tracked:
        banner_lines = [
            f"> {status_icon} **{status_label}** • `{ok_count}/{total_tracked}` actions verified • `{dur_text}`",
            f"> {_progress_bar(ok_count, total_tracked)}",
        ]
    elif response.attachments:
        banner_lines = [
            f"> {status_icon} **{status_label}** • `{len(response.attachments)}` file(s) generated • `{dur_text}`",
        ]
    elif read_ops:
        banner_lines = [
            f"> {status_icon} **{status_label}** • `{len(read_ops)}` read-only tool(s) • `0` server changes • `{dur_text}`",
        ]
    else:
        banner_lines = [
            f"> {status_icon} **{status_label}** • `{len(response.attachments)}` file(s) generated • `{dur_text}`",
        ]
    if approved_by is not None:
        banner_lines.append(f"> {ZSAFE} Approved & executed by {getattr(approved_by, 'mention', str(approved_by))}")

    if no_role_move:
        summary_text = (
            "The role state was inspected, but no `move_role_position` action was executed. "
            "No change was made, and no permission or hierarchy blocker was returned."
        )
    else:
        summary_text = (response.text or "").strip()
    summary_body = format_ai_output(summary_text)
    summary_pages = paginate_markdown(summary_body, page_limit=3100) if summary_body else []
    first_summary = summary_pages[0] if summary_pages else ""

    description = "\n".join(banner_lines)
    if first_summary:
        description += f"\n\n{first_summary}"
    if len(summary_pages) > 1:
        description += (
            f"\n\n> {ZARROW} **Page 1 of {len(summary_pages)}** • "
            f"*Full output continues on next page — press **Next ▶** or **Read All** below*"
        )

    embed = discord.Embed(
        title=title_override or default_title,
        description=description[:4096],
        color=color,
        timestamp=discord.utils.utcnow(),
    )

    # Author & Server Thumbnail branding
    bot_avatar = None
    if bot is not None and getattr(bot, "user", None) is not None:
        try:
            bot_avatar = bot.user.display_avatar.url
        except Exception:
            bot_avatar = None
    embed.set_author(name="Xypher AI V5", icon_url=bot_avatar)

    if guild is not None and getattr(guild, "icon", None) is not None:
        try:
            embed.set_thumbnail(url=guild.icon.url)
        except Exception:
            pass

    # Show only verified mutations under Verified Actions; successful but unverified writes are explicit.
    if verified_ops:
        action_lines: List[str] = []
        for r in verified_ops[:8]:
            dom_icon = _tool_domain_emoji(r.tool_name)
            label = _humanize_tool_name(r.tool_name)
            undo_tag = f" {REWIND_ALT1}" if r.reversible and r.operation_id else ""
            op_tag = f" `{r.operation_id}`" if r.operation_id else ""
            summary_short = r.summary if len(r.summary) <= 105 else r.summary[:102].rstrip() + "..."
            action_lines.append(f"{dom_icon} **{label}**{undo_tag} — {summary_short}{op_tag}")
        if len(verified_ops) > 8:
            action_lines.append(f"{ZARROW} *...and **{len(verified_ops) - 8}** more verified change(s) (click **Inspect Steps**)*")
        embed.add_field(
            name=f"{TICK} Verified Actions ({len(verified_ops)})",
            value="\n".join(action_lines)[:1024],
            inline=False,
        )
    if unverified_ops:
        unverified_lines = [
            f"{ZWARNING} **{_humanize_tool_name(r.tool_name)}** — {redact_secrets(r.summary)[:150]}"
            for r in unverified_ops[:6]
        ]
        embed.add_field(
            name=f"{ZWARNING} Successful, not verified ({len(unverified_ops)})",
            value="\n".join(unverified_lines)[:1024],
            inline=False,
        )

    if read_ops:
        read_lines = [
            f"{XYPHER_SEARCH} **{_humanize_tool_name(result.tool_name)}** — {redact_secrets(result.summary)[:150]}"
            for result in read_ops[:6]
        ]
        embed.add_field(
            name=f"{XYPHER_SEARCH} Non-mutating tools ({len(read_ops)})",
            value="\n".join(read_lines)[:1024],
            inline=False,
        )

    # Quick-Jump Affected Resources (clickable mentions!)
    mentions = collect_affected_mentions(mutating_ops or response.results, limit=12)
    if mentions:
        embed.add_field(
            name=f"{XYPHERLINKS} Affected Resources",
            value=" • ".join(mentions)[:1024],
            inline=False,
        )

    # Failed steps
    if response.failed_steps:
        fail_lines = []
        for r in response.failed_steps[:5]:
            reason = redact_secrets(r.error or r.summary or "Unknown error")
            if len(reason) > 120:
                reason = reason[:117].rstrip() + "..."
            fail_lines.append(f"{CROSS} **{_humanize_tool_name(r.tool_name)}** — {reason}")
        if len(response.failed_steps) > 5:
            fail_lines.append(f"{ZARROW} *...+{len(response.failed_steps) - 5} more failure(s)*")
        embed.add_field(
            name=f"{CROSS} Failed ({len(response.failed_steps)})",
            value="\n".join(fail_lines)[:1024],
            inline=False,
        )

    # Skipped steps
    if response.skipped_steps:
        skip_lines = [
            f"{SKIP} **{_humanize_tool_name(r.tool_name)}** — {r.summary[:110]}"
            for r in response.skipped_steps[:4]
        ]
        if len(response.skipped_steps) > 4:
            skip_lines.append(f"{ZARROW} *...+{len(response.skipped_steps) - 4} more skipped*")
        embed.add_field(
            name=f"{SKIP} Skipped ({len(response.skipped_steps)})",
            value="\n".join(skip_lines)[:1024],
            inline=False,
        )

    # Compact 3-column Execution Telemetry Strip
    reversible_ops = collect_reversible_operation_ids(response.results)
    exec_stats = f"{TICK} **{len(verified_ops)}** Verified"
    if unverified_ops:
        exec_stats += f" • {ZWARNING} **{len(unverified_ops)}** Unverified"
    exec_stats += f" • {CROSS} **{fail_count}** Fail"
    if read_ops:
        exec_stats += f"\n{XYPHER_SEARCH} **{len(read_ops)}** Read-only"
    exec_stats += f"\n{TIME} **{dur_text}**"

    safety_stats = (
        f"{ZSAFE} Policy: `{response.policy_used}`\n"
        f"{REWIND_ALT1} Undoable: **{len(reversible_ops)}**"
    )

    model_short = _short_model_name(response.model_used)
    engine_stats = f"{SYSTEM} `{model_short}`\n{INFO} Turns: **{max(1, response.iterations)}**"
    if response.tokens_used > 0:
        engine_stats += f"\n{THUNDER} Tokens: `{response.tokens_used:,}`"

    embed.add_field(name=f"{THUNDER} Execution", value=exec_stats, inline=True)
    embed.add_field(name=f"{ZSAFE} Safety", value=safety_stats, inline=True)
    embed.add_field(name=f"{SYSTEM} Engine", value=engine_stats, inline=True)

    if response.attachments:
        has_zip = any(a.filename.lower().endswith(".zip") for a in response.attachments)
        img_att = next(
            (a for a in response.attachments if a.filename.lower().endswith((".png", ".gif", ".jpg", ".jpeg", ".webp"))),
            None,
        )
        if img_att is not None:
            embed.set_image(url=f"attachment://{img_att.filename}")
        dl_label = (
            "Download ZIP"
            if has_zip
            else ("Download GIF" if (img_att and img_att.filename.lower().endswith(".gif")) else ("Download Image" if img_att else "Download Files"))
        )
        att_lines = [
            f"{ZROCKET if a.filename.lower().endswith(('.zip', '.png', '.gif')) else CODEBASE} **`{a.filename}`** (`{a.size_bytes / 1024:.1f} KB`)"
            + (f" — {a.description}" if a.description else "")
            for a in response.attachments[:6]
        ]
        att_lines.append(
            f"{ZARROW} *Attached directly to this message — click the file or press **`{dl_label}`** below!*"
        )
        field_title = (
            "Downloadable ZIP Ready"
            if has_zip
            else ("Generated Media Ready" if img_att else "Generated Files")
        )
        embed.add_field(
            name=f"{ZROCKET if (has_zip or img_att) else CODEBASE} {field_title} ({len(response.attachments)})",
            value="\n".join(att_lines)[:1024],
            inline=False,
        )

    footer_parts = [f"Req: {response.request_id}"]
    if len(summary_pages) > 1:
        footer_parts.insert(0, f"Page 1/{len(summary_pages)}")
    if reversible_ops:
        footer_parts.append("Undo available below")
    if response.attachments:
        footer_parts.append("Download button below")
    footer_parts.append("Xypher AI V5")
    embed.set_footer(text=" • ".join(footer_parts))
    return embed


def build_result_embeds(
    response: AgentResponse,
    guild: Any = None,
    bot: Any = None,
    title_override: Optional[str] = None,
    approved_by: Optional[Any] = None,
) -> List[discord.Embed]:
    """
    Zero-truncation multi-page version of `build_result_embed`:
    - Page 1 is the rich Execution Report embed (banner, actions, telemetry, attachments, first summary page).
    - Pages 2..N carry 100% of any remaining long text cleanly with balanced code blocks.
    Returns [] for pure conversational chat so callers fall through to Output Engine V5.
    """
    first_embed = build_result_embed(
        response=response,
        guild=guild,
        bot=bot,
        title_override=title_override,
        approved_by=approved_by,
    )
    if first_embed is None:
        return []

    summary_body = format_ai_output((response.text or "").strip())
    if not summary_body:
        return [first_embed]

    # Page 1 already contains summary_pages[0] (page_limit=3100)
    summary_pages = paginate_markdown(summary_body, page_limit=3100)
    if len(summary_pages) <= 1:
        return [first_embed]

    # Repack remaining text at full Discord embed capacity (~3850 chars/page) so follow-up pages stay spacious!
    remainder_text = "\n\n".join(summary_pages[1:])
    extra_pages = paginate_markdown(remainder_text, page_limit=3850)
    total = 1 + len(extra_pages)
    # Sync Page 1's footer & continuation banner to the final full-size page count
    if first_embed.footer and first_embed.footer.text:
        first_embed.set_footer(
            text=first_embed.footer.text.replace(f"Page 1/{len(summary_pages)}", f"Page 1/{total}")
        )
    if first_embed.description:
        first_embed.description = first_embed.description.replace(
            f"**Page 1 of {len(summary_pages)}**",
            f"**Page 1 of {total}**",
        )
    embeds: List[discord.Embed] = [first_embed]
    base_title = first_embed.title or f"{THUNDER} Xypher AI Agent • Execution Report"

    for offset, page_text in enumerate(extra_pages, start=2):
        desc = page_text
        if offset < total:
            banner = f"\n\n> {ZARROW} **Page {offset} of {total}** • *Continued on next page — press **Next ▶** below*"
        else:
            banner = f"\n\n> {TICK} **Page {offset} of {total}** • *End of report*"
        if len(desc) + len(banner) <= 4096:
            desc += banner

        cont_embed = discord.Embed(
            title=f"{base_title} ({offset}/{total})"[:256],
            description=desc[:4096],
            color=first_embed.color,
            timestamp=discord.utils.utcnow(),
        )
        cont_embed.set_footer(text=f"Page {offset}/{total} • Req: {response.request_id} • Xypher AI V5")
        embeds.append(cont_embed)

    return embeds


def build_steps_detail_embed(response: AgentResponse) -> discord.Embed:
    """Build an ephemeral deep-dive audit embed listing every read, write, fail, and skip step."""
    embed = discord.Embed(
        title=f"{INDEX} Execution Audit Breakdown — `{response.request_id}`",
        color=0x5865F2,
        timestamp=discord.utils.utcnow(),
    )

    if response.instruction:
        prompt_preview = response.instruction if len(response.instruction) <= 300 else response.instruction[:297] + "..."
        embed.add_field(name=f"{ZAI} Instruction", value=f"> {prompt_preview}", inline=False)

    all_steps: List[Tuple[str, ToolResult]] = (
        [("OK", r) for r in response.results]
        + [("FAIL", r) for r in response.failed_steps]
        + [("SKIP", r) for r in response.skipped_steps]
    )

    lines: List[str] = []
    for idx, (tag, r) in enumerate(all_steps[:20], start=1):
        icon = TICK if tag == "OK" else (CROSS if tag == "FAIL" else SKIP)
        dom = _tool_domain_emoji(r.tool_name)
        meta: List[str] = []
        if r.operation_id:
            meta.append(f"op=`{r.operation_id}`")
        if r.verified:
            meta.append("verified")
        if r.reversible and r.operation_id:
            meta.append("reversible")
        if r.target_ids:
            meta.append(f"ids={','.join(str(x) for x in r.target_ids[:3])}")
        meta_str = f" ({', '.join(meta)})" if meta else ""
        detail = redact_secrets(r.error or r.summary or "")
        if len(detail) > 100:
            detail = detail[:97].rstrip() + "..."
        lines.append(f"**{idx}.** {icon} {dom} `{r.tool_name}`{meta_str}\n{ARROWRED} {detail}")

    if len(all_steps) > 20:
        lines.append(f"*...+{len(all_steps) - 20} additional step(s)*")

    embed.description = "\n".join(lines)[:4000] if lines else "No tool steps recorded."
    embed.set_footer(
        text=f"Model: {response.model_used or 'auto'} • Duration: {_format_duration(response.elapsed_ms)} • Tokens: {response.tokens_used:,}"
    )
    return embed


def build_export_json_bytes(response: AgentResponse) -> bytes:
    """Serialize a clean, secrets-redacted JSON audit report for downloadable export."""
    payload = {
        "request_id": response.request_id,
        "instruction": redact_secrets(response.instruction),
        "policy": response.policy_used,
        "model": response.model_used,
        "elapsed_ms": response.elapsed_ms,
        "iterations": response.iterations,
        "tokens_used": response.tokens_used,
        "summary": redact_secrets(response.text),
        "succeeded": [
            {
                "tool": r.tool_name,
                "operation_id": r.operation_id,
                "verified": r.verified,
                "reversible": r.reversible,
                "target_ids": [str(tid) for tid in r.target_ids],
                "summary": redact_secrets(r.summary),
            }
            for r in response.results
        ],
        "failed": [
            {
                "tool": r.tool_name,
                "error": redact_secrets(r.error or r.summary),
            }
            for r in response.failed_steps
        ],
        "skipped": [
            {
                "tool": r.tool_name,
                "summary": redact_secrets(r.summary),
            }
            for r in response.skipped_steps
        ],
    }
    return json.dumps(payload, indent=2).encode("utf-8")


class AgentReportView(discord.ui.View):
    """
    Interactive action bar attached to Xypher AI Agent Execution Reports:
    - Inspect Steps (ephemeral deep-dive breakdown)
    - Undo Changes (one-click LIFO rollback of reversible operations)
    - Export JSON (ephemeral downloadable staff audit log)
    - Re-run (one-click re-execution of the original instruction)
    - Dismiss (clean up the report message)
    """

    def __init__(
        self,
        response: AgentResponse,
        requester_id: int,
        on_undo: Optional[Callable[[discord.Interaction, List[str]], Awaitable[Tuple[int, int, List[str]]]]] = None,
        on_rerun: Optional[Callable[[discord.Interaction, str], Awaitable[None]]] = None,
        embeds: Optional[List[discord.Embed]] = None,
        timeout: float = 600.0,
    ):
        super().__init__(timeout=timeout)
        self.response = response
        self.requester_id = requester_id
        self.on_undo = on_undo
        self.on_rerun = on_rerun
        self.embeds: List[discord.Embed] = list(embeds or [])
        self.page_index: int = 0
        self.reversible_op_ids = collect_reversible_operation_ids(response.results)
        self.undone = False
        self.message: Optional[discord.Message] = None

        # Row 0: Multi-page report navigation ONLY when report spans 2+ pages
        if len(self.embeds) <= 1:
            self.remove_item(self.prev_page_button)
            self.remove_item(self.page_status_button)
            self.remove_item(self.next_page_button)
            self.remove_item(self.read_all_button)
        else:
            self._sync_page_buttons()

        # Configure Download ZIP / Media / Files button dynamically
        if not response.attachments:
            self.remove_item(self.download_button)
        else:
            has_zip = any(a.filename.lower().endswith(".zip") for a in response.attachments)
            has_gif = any(a.filename.lower().endswith(".gif") for a in response.attachments)
            has_img = any(a.filename.lower().endswith((".png", ".jpg", ".jpeg", ".webp")) for a in response.attachments)
            if has_zip:
                self.download_button.label = "Download ZIP"
            elif has_gif:
                self.download_button.label = "Download GIF"
            elif has_img:
                self.download_button.label = "Download PNG"
            else:
                self.download_button.label = f"Download ({len(response.attachments)})"

        # Configure Undo button visibility/label dynamically
        if not self.reversible_op_ids or self.on_undo is None:
            self.remove_item(self.undo_button)
        else:
            count = len(self.reversible_op_ids)
            self.undo_button.label = f"Undo ({count})" if count > 1 else "Undo Change"

        # Configure Re-run button visibility
        if not response.instruction or self.on_rerun is None:
            self.remove_item(self.rerun_button)

    def _sync_page_buttons(self) -> None:
        self.prev_page_button.disabled = self.page_index <= 0
        self.next_page_button.disabled = self.page_index >= len(self.embeds) - 1
        self.page_status_button.label = f"{self.page_index + 1} / {len(self.embeds)}"

    @discord.ui.button(label="◀ Prev", style=discord.ButtonStyle.secondary, row=0)
    async def prev_page_button(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        self.page_index = max(0, self.page_index - 1)
        self._sync_page_buttons()
        await interaction.response.edit_message(embed=self.embeds[self.page_index], view=self)

    @discord.ui.button(label="1 / 1", style=discord.ButtonStyle.secondary, disabled=True, row=0)
    async def page_status_button(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        await interaction.response.defer()

    @discord.ui.button(label="Next ▶", style=discord.ButtonStyle.secondary, row=0)
    async def next_page_button(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        self.page_index = min(len(self.embeds) - 1, self.page_index + 1)
        self._sync_page_buttons()
        await interaction.response.edit_message(embed=self.embeds[self.page_index], view=self)

    @discord.ui.button(label="Read All", style=discord.ButtonStyle.primary, emoji=_partial_emoji(ZAI), row=0)
    async def read_all_button(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        full_text = format_ai_output(self.response.text or "(no summary)")
        chunks = split_plain_markdown(full_text, limit=1900)
        if len(chunks) <= 5:
            await interaction.response.send_message(content=chunks[0], ephemeral=True)
            for chunk in chunks[1:]:
                await interaction.followup.send(content=chunk, ephemeral=True)
        else:
            payload = full_text.encode("utf-8")
            dfile = discord.File(io.BytesIO(payload), filename=f"xypher_full_{self.response.request_id}.md")
            await interaction.response.send_message(
                content=f"{TICK} Full uncut report (`{len(full_text):,}` chars) attached:",
                file=dfile,
                ephemeral=True,
            )

    def _is_authorized(self, interaction: discord.Interaction) -> bool:
        user = interaction.user
        if user.id == self.requester_id:
            return True
        guild = interaction.guild
        if guild and getattr(guild, "owner_id", None) == user.id:
            return True
        perms = getattr(user, "guild_permissions", None)
        return bool(perms and (perms.administrator or perms.manage_guild))

    @discord.ui.button(
        label="Download ZIP",
        style=discord.ButtonStyle.success,
        emoji=_partial_emoji(ZROCKET),
        row=1,
    )
    async def download_button(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        if not self.response.attachments:
            await interaction.response.send_message(
                f"{INFO} No downloadable files are attached to this response.",
                ephemeral=True,
            )
            return
        files = [
            discord.File(io.BytesIO(a.content), filename=a.filename)
            for a in self.response.attachments[:10]
        ]
        names = ", ".join(f"`{a.filename}`" for a in self.response.attachments[:5])
        await interaction.response.send_message(
            content=f"{TICK} Here is your download: {names}",
            files=files,
            ephemeral=True,
        )

    @discord.ui.button(
        label="Inspect Steps",
        style=discord.ButtonStyle.secondary,
        emoji=_partial_emoji(INDEX),
        row=1,
    )
    async def inspect_button(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        from utils.cv2 import CV2Embed

        embed = build_steps_detail_embed(self.response)
        await interaction.response.send_message(view=CV2Embed.from_embed(embed), ephemeral=True)

    @discord.ui.button(
        label="Undo Changes",
        style=discord.ButtonStyle.danger,
        emoji=_partial_emoji(REWIND_ALT1),
        row=1,
    )
    async def undo_button(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        from utils.cv2 import CV2Embed

        if not self._is_authorized(interaction):
            await interaction.response.send_message(
                f"{CROSS} Only the requester or a server administrator can undo these changes.",
                ephemeral=True,
            )
            return
        if self.undone or not self.on_undo:
            await interaction.response.send_message(
                f"{INFO} These changes have already been rolled back.",
                ephemeral=True,
            )
            return

        await interaction.response.defer()
        self.undone = True
        button.disabled = True
        button.label = "Rolled Back"
        try:
            ok_count, fail_count, details = await self.on_undo(interaction, list(self.reversible_op_ids))
        except Exception as exc:
            self.undone = False
            button.disabled = False
            button.label = f"Undo ({len(self.reversible_op_ids)})"
            await interaction.followup.send(
                f"{CROSS} Rollback encountered an error: `{redact_secrets(str(exc))}`",
                ephemeral=True,
            )
            return

        try:
            if interaction.message:
                await interaction.message.edit(view=self)
        except Exception:
            pass

        rb_embed = discord.Embed(
            title=f"{REWIND_ALT1} Rollback Complete" if fail_count == 0 else f"{ZWARNING} Partial Rollback",
            description="\n".join(details[:12])[:3800] or f"{TICK} Rolled back **{ok_count}** operation(s).",
            color=0x10B981 if fail_count == 0 else 0xF59E0B,
            timestamp=discord.utils.utcnow(),
        )
        rb_embed.set_footer(text=f"Rolled back by {interaction.user} • {ok_count} OK, {fail_count} failed")
        await interaction.followup.send(view=CV2Embed.from_embed(rb_embed))

    @discord.ui.button(
        label="Export JSON",
        style=discord.ButtonStyle.secondary,
        emoji=_partial_emoji(CODEBASE),
        row=2,
    )
    async def export_button(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        if not self._is_authorized(interaction):
            await interaction.response.send_message(
                f"{CROSS} Only the requester or a server administrator can export this audit log.",
                ephemeral=True,
            )
            return
        data = build_export_json_bytes(self.response)
        file = discord.File(io.BytesIO(data), filename=f"xypher_report_{self.response.request_id}.json")
        await interaction.response.send_message(
            content=f"{CODEBASE} Exported execution audit report for `{self.response.request_id}`:",
            file=file,
            ephemeral=True,
        )

    @discord.ui.button(
        label="Save .md",
        style=discord.ButtonStyle.secondary,
        emoji=_partial_emoji(SYSTEM),
        row=2,
    )
    async def save_md_button(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        lines = [
            f"# Xypher AI Execution Report (`{self.response.request_id}`)",
            "",
            f"- **Instruction:** {self.response.instruction or 'N/A'}",
            f"- **Model:** `{self.response.model_used or 'auto'}`",
            f"- **Elapsed:** `{self.response.elapsed_ms}ms`",
            f"- **Tokens:** `{self.response.tokens_used}`",
            "",
            "## Response",
            "",
            format_ai_output(self.response.text or "(no summary)"),
        ]
        if self.response.results:
            lines.extend(["", "## Completed Steps", ""])
            for idx, r in enumerate(self.response.results, 1):
                lines.append(f"{idx}. **{r.tool_name}** — {r.summary}")
        if self.response.failed_steps:
            lines.extend(["", "## Issues", ""])
            for idx, r in enumerate(self.response.failed_steps, 1):
                lines.append(f"{idx}. **{r.tool_name}** — {r.error or r.summary}")
        payload = "\n".join(lines).encode("utf-8")
        file = discord.File(io.BytesIO(payload), filename=f"xypher_report_{self.response.request_id}.md")
        await interaction.response.send_message(
            content=f"{TICK} Exported report as Markdown (`{len(payload) / 1024:.1f} KB`):",
            file=file,
            ephemeral=True,
        )

    @discord.ui.button(
        label="Re-run",
        style=discord.ButtonStyle.primary,
        emoji=_partial_emoji(ZROCKET),
        row=1,
    )
    async def rerun_button(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        if not self._is_authorized(interaction):
            await interaction.response.send_message(
                f"{CROSS} Only the requester or a server administrator can re-run this instruction.",
                ephemeral=True,
            )
            return
        if not self.on_rerun:
            return
        button.disabled = True
        try:
            await interaction.response.defer()
            if interaction.message:
                await interaction.message.edit(view=self)
            await self.on_rerun(interaction, self.response.instruction)
        except Exception as exc:
            await interaction.followup.send(
                f"{CROSS} Re-run failed: `{redact_secrets(str(exc))}`",
                ephemeral=True,
            )

    @discord.ui.button(
        label="Dismiss",
        style=discord.ButtonStyle.secondary,
        emoji=_partial_emoji(DELETE_ALT1),
        row=2,
    )
    async def dismiss_button(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        if not self._is_authorized(interaction):
            await interaction.response.send_message(
                f"{CROSS} Only the requester or a server administrator can dismiss this report.",
                ephemeral=True,
            )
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
            if isinstance(child, discord.ui.Button):
                child.disabled = True
        if self.message is not None:
            try:
                await self.message.edit(view=self)
            except Exception:
                pass


def _result_report_text(
    response: AgentResponse,
    *,
    approved_by: Optional[Any] = None,
) -> Tuple[str, int]:
    """Build the full Markdown body for a native Components V2 execution report."""
    mutation_steps = [result for result in response.results if result.operation_id]
    mutating = _successful_mutations(response.results)
    verified_mutations = [result for result in mutating if result.verified]
    unverified_mutations = [result for result in mutating if not result.verified]
    read_only = [result for result in response.results if not result.operation_id]
    fail_count = len(response.failed_steps) + sum(not result.success for result in mutation_steps)
    skip_count = len(response.skipped_steps)
    ok_count = len(verified_mutations)
    total = len(mutating) + fail_count + skip_count
    no_role_move = _role_move_was_not_attempted(response)

    if no_role_move:
        status = "⚠️ **No role move executed**"
    elif fail_count == 0 and skip_count == 0 and unverified_mutations:
        status = "⚠️ **Change made; verification incomplete**"
    elif fail_count == 0 and skip_count == 0 and mutating:
        status = "✅ **Completed**"
    elif fail_count == 0 and skip_count == 0 and response.attachments:
        status = "✅ **Deliverable generated**"
    elif fail_count == 0 and skip_count == 0:
        status = "ℹ️ **Read-only inspection**"
    elif mutating:
        status = "⚠️ **Completed with issues**"
    elif fail_count > 0 and response.failed_steps and all(
        getattr(result.status, "value", str(result.status)) == "denied" for result in response.failed_steps
    ):
        status = "🔒 **Insufficient permissions / blocked**"
    else:
        status = "❌ **Execution failed**"

    if no_role_move:
        lines = [
            f"> {status} · `0/1` requested role changes verified · `{_format_duration(response.elapsed_ms)}`",
            f"> No server change was recorded; `{len(read_only)}` read-only tool(s) ran.",
        ]
    elif total:
        lines = [
            f"> {status} · `{ok_count}/{total}` actions verified · `{_format_duration(response.elapsed_ms)}`",
            f"> {_progress_bar(ok_count, total)}",
        ]
    elif response.attachments:
        lines = [
            f"> {status} · `{len(response.attachments)}` file(s) generated · `{_format_duration(response.elapsed_ms)}`",
        ]
    elif read_only:
        lines = [
            f"> {status} · `{len(read_only)}` read-only tool(s) · `0` server changes · `{_format_duration(response.elapsed_ms)}`",
        ]
    else:
        lines = [
            f"> {status} · `{len(response.attachments)}` file(s) generated · `{_format_duration(response.elapsed_ms)}`",
        ]
    if approved_by is not None:
        lines.append(f"> {ZSAFE} Approved and executed by {getattr(approved_by, 'mention', str(approved_by))}")
    if response.instruction:
        lines.extend(("", f"**Instruction**\n{redact_secrets(response.instruction)}"))
    if no_role_move:
        summary_text = (
            "The role state was inspected, but no `move_role_position` action was executed. "
            "No change was made, and no permission or hierarchy blocker was returned."
        )
    else:
        summary_text = (response.text or "").strip()
    summary = format_ai_output(summary_text)
    if summary:
        lines.extend(("", "**Summary**", summary))

    if verified_mutations:
        lines.extend(("", f"**{TICK} Verified actions ({len(verified_mutations)})**"))
        for result in verified_mutations:
            action = _humanize_tool_name(result.tool_name)
            reversible = f" · {REWIND_ALT1} reversible" if result.reversible and result.operation_id else ""
            operation = f" · op `{result.operation_id}`" if result.operation_id else ""
            lines.append(f"• {_tool_domain_emoji(result.tool_name)} **{action}** — {redact_secrets(result.summary)}{reversible}{operation}")
    if unverified_mutations:
        lines.extend(("", f"**{ZWARNING} Successful changes not verified ({len(unverified_mutations)})**"))
        for result in unverified_mutations:
            lines.append(f"• **{_humanize_tool_name(result.tool_name)}** — {redact_secrets(result.summary)}")
    if read_only:
        lines.extend(("", f"**{XYPHER_SEARCH} Non-mutating tools ({len(read_only)})**"))
        for result in read_only:
            lines.append(f"• **{_humanize_tool_name(result.tool_name)}** — {redact_secrets(result.summary)}")
    mentions = collect_affected_mentions(mutating or response.results, limit=12)
    if mentions:
        lines.extend(("", f"**{XYPHERLINKS} Affected resources**", " · ".join(mentions)))
    if response.failed_steps:
        lines.extend(("", f"**{CROSS} Failed steps ({len(response.failed_steps)})**"))
        for result in response.failed_steps:
            lines.append(f"• **{_humanize_tool_name(result.tool_name)}** — {redact_secrets(result.error or result.summary or 'Unknown error')}")
    if response.skipped_steps:
        lines.extend(("", f"**{SKIP} Skipped steps ({len(response.skipped_steps)})**"))
        for result in response.skipped_steps:
            lines.append(f"• **{_humanize_tool_name(result.tool_name)}** — {redact_secrets(result.summary)}")
    reversible_count = len(collect_reversible_operation_ids(response.results))
    telemetry = [
        f"{TICK} `{ok_count}` verified",
        f"{ZWARNING} `{len(unverified_mutations)}` unverified",
        f"{CROSS} `{fail_count}` failed",
        f"{TIME} `{_format_duration(response.elapsed_ms)}`",
        f"Policy `{response.policy_used}`",
        f"Undoable `{reversible_count}`",
        f"Model `{_short_model_name(response.model_used)}`",
        f"Turns `{max(1, response.iterations)}`",
    ]
    if response.tokens_used:
        telemetry.append(f"Tokens `{response.tokens_used:,}`")
    lines.extend(("", "**Execution details**", " · ".join(telemetry)))
    if response.attachments:
        lines.extend(("", f"**{ZROCKET} Files ({len(response.attachments)})**"))
        for item in response.attachments[:10]:
            lines.append(f"• `{item.filename}` · {item.size_bytes / 1024:.1f} KB" + (f" — {item.description}" if item.description else ""))
        if len(response.attachments) > 10:
            lines.append(f"…and {len(response.attachments) - 10} more file(s)")
    if no_role_move or fail_count or skip_count or unverified_mutations:
        accent_color = 0xFEE75C
    elif mutating or response.attachments:
        accent_color = 0x57F287
    else:
        accent_color = 0x5865F2
    return "\n".join(lines), accent_color


class AgentReportLayoutView(V2PagedOutputView):
    """Components V2 agent report with retained audit, rollback, file, and rerun actions."""

    def __init__(
        self,
        *,
        response: AgentResponse,
        requester_id: int,
        on_undo: Optional[Callable[[discord.Interaction, List[str]], Awaitable[Tuple[int, int, List[str]]]]] = None,
        on_rerun: Optional[Callable[[discord.Interaction, str], Awaitable[None]]] = None,
        title_override: Optional[str] = None,
        approved_by: Optional[Any] = None,
        timeout: float = 600.0,
    ):
        self.response = response
        self.on_undo = on_undo
        self.on_rerun = on_rerun
        self.reversible_op_ids = collect_reversible_operation_ids(response.results)
        self.undone = False
        text, accent_color = _result_report_text(response, approved_by=approved_by)
        title = title_override or "🤖 Xypher AI Agent · Execution Report"
        extra_actions: List[Tuple[str, discord.ButtonStyle, Optional[str], Callable[[discord.Interaction], Awaitable[None]]]] = []

        async def _inspect(interaction: discord.Interaction) -> None:
            from utils.cv2 import create_info_box

            detail = build_steps_detail_text(response)
            await interaction.response.send_message(
                view=create_info_box("Execution audit", detail, timeout=180.0),
                ephemeral=True,
            )

        async def _undo(interaction: discord.Interaction) -> None:
            from utils.cv2 import create_error_box, create_success_box, create_warning_box

            if not self._is_authorized(interaction):
                await interaction.response.send_message(
                    view=create_warning_box("Not allowed", "Only the requester or a server administrator can undo these changes."),
                    ephemeral=True,
                )
                return
            if self.undone or self.on_undo is None:
                await interaction.response.send_message(
                    view=create_info_box("Already rolled back", "These changes have already been rolled back."),
                    ephemeral=True,
                )
                return
            button = self._buttons.get("extra_1")
            if button is not None:
                button.disabled = True
                button.label = "Rolling back…"
            await interaction.response.defer()
            try:
                ok_count, fail_count, details = await self.on_undo(interaction, list(self.reversible_op_ids))
            except Exception as exc:
                self.undone = False
                if button is not None:
                    button.disabled = False
                    button.label = f"Undo ({len(self.reversible_op_ids)})"
                await interaction.followup.send(
                    view=create_error_box("Rollback failed", redact_secrets(str(exc))[:1200]),
                    ephemeral=True,
                )
                return
            self.undone = True
            if button is not None:
                button.label = "Rolled Back" if fail_count == 0 else "Partially Rolled Back"
            if interaction.message:
                try:
                    await interaction.message.edit(view=self)
                except (discord.NotFound, discord.HTTPException):
                    pass
            result_text = "\n".join(details[:12]) or f"Rolled back {ok_count} operation(s)."
            result_view = (
                create_success_box("Rollback complete", result_text)
                if fail_count == 0
                else create_warning_box("Partial rollback", result_text)
            )
            await interaction.followup.send(view=result_view, ephemeral=True)

        async def _export_json(interaction: discord.Interaction) -> None:
            from utils.cv2 import create_success_box, create_warning_box

            if not self._is_authorized(interaction):
                await interaction.response.send_message(
                    view=create_warning_box("Not allowed", "Only the requester or a server administrator can export this audit."),
                    ephemeral=True,
                )
                return
            payload = build_export_json_bytes(response)
            file = discord.File(io.BytesIO(payload), filename=f"xypher_report_{response.request_id}.json")
            await interaction.response.send_message(
                view=create_success_box("Audit exported", f"Execution report `{response.request_id}` is attached."),
                file=file,
                ephemeral=True,
            )

        async def _rerun(interaction: discord.Interaction) -> None:
            from utils.cv2 import create_warning_box

            if not self._is_authorized(interaction):
                await interaction.response.send_message(
                    view=create_warning_box("Not allowed", "Only the requester or a server administrator can re-run this instruction."),
                    ephemeral=True,
                )
                return
            if self.on_rerun is None:
                await interaction.response.send_message(view=create_warning_box("Unavailable", "Re-run is not available."), ephemeral=True)
                return
            button = self._buttons.get(f"extra_{len(extra_actions) - 1}")
            if button is not None:
                button.disabled = True
                button.label = "Starting…"
            await interaction.response.defer()
            if interaction.message:
                try:
                    await interaction.message.edit(view=self)
                except (discord.NotFound, discord.HTTPException):
                    pass
            await self.on_rerun(interaction, response.instruction)

        extra_actions.append(("Inspect Steps", discord.ButtonStyle.secondary, INDEX, _inspect))
        if self.reversible_op_ids and on_undo is not None:
            undo_label = f"Undo ({len(self.reversible_op_ids)})" if len(self.reversible_op_ids) > 1 else "Undo Change"
            extra_actions.append((undo_label, discord.ButtonStyle.danger, REWIND_ALT1, _undo))
        extra_actions.append(("Export JSON", discord.ButtonStyle.secondary, CODEBASE, _export_json))
        if response.instruction and on_rerun is not None:
            extra_actions.append(("Re-run", discord.ButtonStyle.primary, ZROCKET, _rerun))

        footer = f"Req: {response.request_id} · Xypher AI V5 Agent report"
        step_count = len(response.results) + len(response.failed_steps) + len(response.skipped_steps)
        metadata_parts = [f"{step_count} step(s)", f"{response.policy_used.replace('_', ' ').title()} policy"]
        if response.elapsed_ms:
            metadata_parts.append(_format_duration(response.elapsed_ms))
        if response.model_used:
            metadata_parts.append(response.model_used.split("/")[-1])
        metadata = " · ".join(metadata_parts)
        super().__init__(
            title=title,
            full_text=text,
            requester_id=requester_id,
            attachments=response.attachments,
            accent_color=accent_color,
            metadata=metadata,
            footer=footer,
            extra_actions=extra_actions,
            timeout=timeout,
        )

    def _is_authorized(self, interaction: discord.Interaction) -> bool:
        user = interaction.user
        if user.id == self.requester_id:
            return True
        guild = interaction.guild
        if guild and getattr(guild, "owner_id", None) == user.id:
            return True
        perms = getattr(user, "guild_permissions", None)
        return bool(perms and (perms.administrator or perms.manage_guild))


def build_steps_detail_text(response: AgentResponse) -> str:
    """Build Markdown audit detail for an ephemeral Components V2 view."""
    if response.instruction:
        prompt_preview = response.instruction if len(response.instruction) <= 1000 else response.instruction[:997] + "..."
        lines = [f"**Instruction**\n> {redact_secrets(prompt_preview)}", ""]
    else:
        lines = []
    steps: List[Tuple[str, ToolResult]] = (
        [("OK", result) for result in response.results]
        + [("FAIL", result) for result in response.failed_steps]
        + [("SKIP", result) for result in response.skipped_steps]
    )
    for index, (state, result) in enumerate(steps, start=1):
        icon = TICK if state == "OK" else (CROSS if state == "FAIL" else SKIP)
        metadata = []
        if result.operation_id:
            metadata.append(f"op `{result.operation_id}`")
        if result.verified:
            metadata.append("verified")
        if result.reversible:
            metadata.append("reversible")
        if result.target_ids:
            metadata.append(f"ids `{','.join(str(value) for value in result.target_ids[:3])}`")
        suffix = f" · {', '.join(metadata)}" if metadata else ""
        detail = redact_secrets(result.error or result.summary or "")
        lines.append(f"**{index}.** {icon} `{result.tool_name}`{suffix}\n{detail}")
    if not steps:
        lines.append("No tool steps were recorded.")
    return "\n\n".join(lines)
