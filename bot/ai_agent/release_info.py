# ╔══════════════════════════════════════════════════════════════════╗
# ║   Xypher Version & Changelogs Registry (Single Source of Truth)  ║
# ║   © 2026 ShadowGamerIND — MIT License                            ║
# ╚══════════════════════════════════════════════════════════════════╝

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Dict, List, Optional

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
    ZTADA,
)

BOT_VERSION: str = os.getenv("BOT_VERSION", "v3.0B")
BOT_FULL_VERSION: str = f"Xypher {BOT_VERSION}"
AI_ENGINE_VERSION: str = "V5"


def _partial_emoji(raw: str) -> Optional[discord.PartialEmoji]:
    if not raw:
        return None
    try:
        return discord.PartialEmoji.from_str(raw)
    except Exception:
        return None


@dataclass(frozen=True)
class ReleaseNote:
    version: str
    full_version: str
    codename: str
    release_date: str
    badge: str
    summary: str
    highlights: List[str]


RELEASES: List[ReleaseNote] = [
    ReleaseNote(
        version="v3.0B",
        full_version="Xypher v3.0B",
        codename="Components V2, AI Agent & Reliability Upgrade",
        release_date="2026-12",
        badge="LATEST",
        summary="Native Components V2 interfaces, safer interactive workflows, expanded AI Agent surfaces, and a broader regression-tested Discord experience.",
        highlights=[
            f"{SYSTEM} **Native Components V2 UI foundation** — reusable `LayoutView`, container, status, confirmation, media and timestamp builders, now used across AI, changelog, ticket, moderation, leveling, Minecraft, error and owner-broadcast panels.",
            f"{ZSAFE} **Safer interactive workflows** — ticket close/lock/unlock/claim dispatch and closed-ticket protection, requester-guarded release/report controls, and owner-only `/dmall` confirmation, preview, pause/resume and stop actions.",
            f"{ZAI} **Expanded AI Agent experience** — risk-aware approval flows, execution reports, rollback results, project delivery controls and guild-scoped dashboard configuration.",
            f"{THUNDER} **Clearer live status and moderation feedback** — refreshable Minecraft status cards, leveling setup/help, V2 permission and cooldown responses, and consistent moderation result panels.",
            f"{TICK} **Runtime and regression coverage** — pins `discord.py==2.7.1` and Wavelink 3.5.2 for Components V2 and Lavalink v4; web search uses `ddgs`, the `utils`/`core` import cycle is fixed, and the Python environment is hash-locked. Full automated suite: 195 passed, 1 skipped.",
        ],
    ),
    ReleaseNote(
        version="v2.3B",
        full_version="Xypher v2.3B",
        codename="Premium Suite, Media Studio & AI Output V5",
        release_date="2026-12",
        badge="STABLE",
        summary="Full Server & User Premium System with Per-Server Bot Profile, Groove Music & Feedback Suite, Media Studio, and Xypher AI Output Engine V5.",
        highlights=[
            f"{ZTADA} **Server & User Premium System (`/premium`)** — Two-tier Premium with 16-digit SHA-256 salted codes, strict 2-step `/premium redeem` → `/premium activate` (no code prompt on activate, multi-slot picker, one active Server Premium plan per guild), `/premium check`, `/premium perks`, `/premium noprefix`, Owner controls (`create`, `grant`, `add`, `guilds`, `users`, `remove`), and a 60s expiry & plan-promotion loop!",
            f"{STAR} **Per-Server Bot Profile (`/premium profile`)** — Customize Xypher's **Nickname**, **Avatar**, and **Banner** per server via interactive modals (`PATCH /guilds/{{id}}/members/@me`), plus a free `Reset to default...` menu and automatic reset on expiry.",
            f"{THUNDER} **Full Premium Perk Integrations** — Expanded limits across Tickets (4,000-char panels, 25 categories, 5 staff pings, claim & close DMs), Reminders (25/user, 365d horizon), AI Assistant (1,000 req/day), Reviews (1,050 chars), Welcome custom images, and Music (250-track queue, advanced filters, liked playlists & personal no-prefix).",
            f"{ZROCKET} **Feedback System & Groove Music Overhaul** — Components V2 `/feedback` star-rating & review suite, 24+ Groove Music commands (`/groove`, Liked Songs, 24/7 mode, audio filters, Artist Radio, Mood/Similar, Sleep Timer & Speed), 100% Xypher custom emojis (broken `:zArrow:` fixed bot-wide), and slash commands optimized under Discord's 100 cap (`97/100`).",
            f"{CODEBASE} **AI Media Studio & Output Engine V5** — Built-in PNG Banner/Logo/Animated GIF/Image generator (`/ai banner`, `/ai logo`, `/ai gif`, `/ai image`), clean Markdown tables & LaTeX humanization, interactive action bar, `/ai output`, `/ai rewrite`, `/ai compare`, and live `/ai changelog` browser.",
            f"{ZSAFE} **Production Reliability** — Delimiter-based multi-file ZIP project generator, Groq HTTP 413 compaction/failover, Birthday UTF-16 BOM auto-heal, atomic SQLite WAL transactions, and full pytest suite (`115+` tests passing).",
        ],
    ),
    ReleaseNote(
        version="v2.2",
        full_version="Xypher v2.2",
        codename="Live Intelligence, Honeypot & Global Broadcast",
        release_date="2026-11",
        badge="STABLE",
        summary="Real-time World Data Engine, CSV/JSON Data Analyzer with PNG Charts, Honeypot Anti-Raid Trap, and Owner Global DMAll.",
        highlights=[
            f"{ZROCKET} **Multi-Provider Live Weather & World Data** — WeatherAPI.com → OpenWeatherMap → Open-Meteo → wttr.in cascade with US AQI, 3-day forecast, world time, live forex (150+ currencies), crypto prices, breaking news & Wikipedia.",
            f"{STAR} **Data Analyzer & Dark-Mode PNG Charts** — Upload CSV/TSV/JSON to `/ai data` for exact stats, outlier detection, correlations & PNG plots, or run `/ai chart`.",
            f"{ZSAFE} **Honeypot Security Trap** — `/honeypot activate` creates a top-positioned anti-spam trap channel with auto-ban/kick/timeout, optional DM invite recovery, staff role exemptions & mod logs.",
            f"{THUNDER} **Owner Global DMAll & Custom Emojis** — Cross-server deduplicated `/dmall` with interactive control panel, pause/resume, test-DM, `/dmallstats`, and full custom Xypher emojis.",
        ],
    ),
    ReleaseNote(
        version="v2.1",
        full_version="Xypher v2.1",
        codename="Autonomous Coding & Research Studio",
        release_date="2026-10",
        badge="LEGACY",
        summary="Multi-file Project & ZIP Generator, Docker Sandbox Runner, Deep Web Research, and Read-Only GitHub Analyzer.",
        highlights=[
            f"{CODEBASE} **Full Project & ZIP Builder** — `/ai create` & `/ai zip` plan blueprints, generate multi-file projects, syntax-validate, auto-repair bugs, and package downloadable ZIP archives.",
            f"{ZSAFE} **Isolated Docker Code Sandbox** — `/ai run <python|node>` executes code safely with strict memory/CPU/network isolation.",
            f"{XYPHERLINKS} **Deep Web Research & GitHub Inspector** — `/ai research` with cited sources + SSRF protection, and `/ai github <owner/repo>` read-only architecture & bug analysis.",
        ],
    ),
    ReleaseNote(
        version="v2.0",
        full_version="Xypher v2.0",
        codename="Autonomous Server Agent",
        release_date="2026-09",
        badge="LEGACY",
        summary="80+ Discord Server Management Tools with Smart Confirmations, Rollback/Undo, Scoped Memory & Execution Reports.",
        highlights=[
            f"{ZAI} **Natural-Language Server Management** — Mention `@Xypher` anywhere to manage channels, categories, roles, permissions, moderation, embeds, and server audits.",
            f"{ZSAFE} **Smart Approvals & One-Click Undo** — Risk-tiered confirmations for destructive ops, persistent audit logs, and reversible rollback via `/ai undo`.",
            f"{SYSTEM} **Scoped AI Memory & Dashboard Integration** — Guild-isolated memory, custom personalities, and Next.js dashboard control.",
        ],
    ),
]


def get_release(version: Optional[str] = None) -> ReleaseNote:
    """Return the latest release (default) or a matching release by version tag."""
    if not version:
        return RELEASES[0]
    cleaned = version.strip().lower().replace("xypher", "").strip()
    if cleaned in ("latest", "current", "new", "newest"):
        return RELEASES[0]
    if not cleaned.startswith("v"):
        cleaned = f"v{cleaned}"
    for rel in RELEASES:
        if rel.version.lower() == cleaned or rel.full_version.lower() == cleaned:
            return rel
    for rel in RELEASES:
        if cleaned in rel.version.lower() or cleaned in rel.codename.lower():
            return rel
    return RELEASES[0]


def format_changelog_markdown(version: Optional[str] = None) -> str:
    """Build a crisp, custom-emoji Markdown changelog string for AI chat & embeds."""
    rel = get_release(version)
    lines = [
        f"{ZTADA} **{rel.full_version} — {rel.codename}** (`{rel.badge}` • `{rel.release_date}`)",
        f"> {ZAI} {rel.summary}",
        "",
        f"**{THUNDER} What's New & Upgraded:**",
    ]
    for item in rel.highlights:
        lines.append(f"{ARROWRED} {item}")
    lines.append("")
    other_versions = ", ".join(f"`{r.version}`" for r in RELEASES)
    lines.append(f"{ZARROW} **All Releases:** {other_versions} • Current Bot Version: **`{BOT_FULL_VERSION}`**")
    return "\n".join(lines)


def build_changelog_embed(version: Optional[str] = None, bot: Optional[object] = None) -> discord.Embed:
    """Build a gorgeous custom-emoji Discord embed for a specific or latest Xypher release."""
    rel = get_release(version)
    color = 0x5865F2 if rel.version == BOT_VERSION else 0x0EA5E9
    embed = discord.Embed(
        title=f"{ZTADA} {rel.full_version} Changelog — {rel.codename}",
        description=f"> {ZAI} **{rel.summary}**\n> {TICK} Release: **`{rel.full_version}`** • Status: **`{rel.badge}`** • Date: **`{rel.release_date}`**",
        color=color,
        timestamp=discord.utils.utcnow(),
    )
    bullet_text = "\n\n".join(f"{ARROWRED} {h}" for h in rel.highlights)
    # Split cleanly if over 1024 chars per field
    if len(bullet_text) <= 1024:
        embed.add_field(name=f"{THUNDER} Key Upgrades & Features", value=bullet_text, inline=False)
    else:
        mid = len(rel.highlights) // 2
        part1 = "\n\n".join(f"{ARROWRED} {h}" for h in rel.highlights[:mid])
        part2 = "\n\n".join(f"{ARROWRED} {h}" for h in rel.highlights[mid:])
        embed.add_field(name=f"{THUNDER} Highlights (Part 1)", value=part1[:1024], inline=False)
        embed.add_field(name=f"{STAR} Highlights (Part 2)", value=part2[:1024], inline=False)

    if bot is not None and getattr(bot, "user", None) is not None:
        try:
            embed.set_thumbnail(url=bot.user.display_avatar.url)
        except Exception:
            pass
    embed.set_footer(text=f"{BOT_FULL_VERSION} • Xypher AI {AI_ENGINE_VERSION} • Select another version below")
    return embed


def build_version_embed(
    *,
    bot: Optional[object] = None,
    tool_count: int = 89,
) -> discord.Embed:
    """Build a crisp bot version & capabilities card."""
    latest = RELEASES[0]
    guilds = len(getattr(bot, "guilds", []) or []) if bot is not None else 0
    latency_ms = round(getattr(bot, "latency", 0.0) * 1000) if bot is not None else 0
    embed = discord.Embed(
        title=f"{ZROCKET} {BOT_FULL_VERSION}",
        description=(
            f"> {ZAI} **{latest.codename}** — Next-Gen Discord AI, Media Studio & Server Automation\n\n"
            f"{ARROWRED} **Bot Version:** `{BOT_FULL_VERSION}` (`{latest.badge}`)\n"
            f"{ARROWRED} **AI Engine:** `Xypher AI {AI_ENGINE_VERSION}` (`{tool_count}` integrated tools)\n"
            f"{ARROWRED} **Media Studio:** Built-in PNG Banner, Logo, Animated GIF & Image Generator\n"
            f"{ARROWRED} **Release Date:** `{latest.release_date}`"
            + (f"\n{ARROWRED} **Live Telemetry:** `{guilds:,}` servers • `{latency_ms}ms` ping" if bot is not None else "")
        ),
        color=0x5865F2,
        timestamp=discord.utils.utcnow(),
    )
    embed.add_field(
        name=f"{STAR} Latest Upgrade Summary (`{latest.version}`)",
        value=f"{TICK} {latest.summary}\n{ZARROW} Run `changelog` or ask `@Xypher what's new?` for full notes!",
        inline=False,
    )
    if bot is not None and getattr(bot, "user", None) is not None:
        try:
            embed.set_thumbnail(url=bot.user.display_avatar.url)
        except Exception:
            pass
    embed.set_footer(text=f"{BOT_FULL_VERSION} • Powered by ShadowGamerIND")
    return embed


class _ReleaseSelect(discord.ui.Select):
    def __init__(self, current_version: str, bot: Optional[object] = None):
        self._bot = bot
        options = [
            discord.SelectOption(
                label=f"{release.full_version} — {release.codename}"[:100],
                value=release.version,
                description=f"{release.badge} • {release.release_date} • {release.summary}"[:100],
                emoji=_partial_emoji(ZROCKET if release.version == BOT_VERSION else STAR),
                default=(release.version == current_version),
            )
            for release in RELEASES[:25]
        ]
        super().__init__(
            placeholder="Browse Xypher release changelogs...",
            min_values=1,
            max_values=1,
            options=options,
            custom_id="xypher:changelog:release",
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        view = self.view
        if not isinstance(view, ChangelogBrowserView):
            return
        view.show_release(self.values[0])
        await interaction.response.edit_message(
            content=None,
            embeds=[],
            attachments=[],
            view=view,
        )


class ChangelogBrowserView(discord.ui.LayoutView):
    """Components V2 changelog card with release selection, version info & dismiss."""

    def __init__(
        self,
        current_version: str = BOT_VERSION,
        requester_id: int = 0,
        bot: Optional[object] = None,
        timeout: float = 300.0,
    ):
        super().__init__(timeout=timeout)
        self.requester_id = requester_id
        self.bot = bot
        self.current_version = get_release(current_version).version
        self.message: Optional[discord.Message] = None
        self.container: Optional[discord.ui.Container] = None
        self.release_select: Optional[_ReleaseSelect] = None
        self.version_info_button: Optional[discord.ui.Button] = None
        self.dismiss_button: Optional[discord.ui.Button] = None
        self.show_release(self.current_version)

    def show_release(self, version: str) -> None:
        """Rebuild the release card and keep the selected version in the dropdown."""
        from utils.cv2 import add_action_rows, create_container

        release = get_release(version)
        self.current_version = release.version
        self.clear_items()

        embed = build_changelog_embed(release.version, bot=self.bot)
        parts: list[discord.ui.Item[object] | str] = [
            discord.ui.TextDisplay(f"## {embed.title or release.full_version}"),
        ]
        if embed.description:
            parts.extend((discord.ui.Separator(visible=True), discord.ui.TextDisplay(embed.description)))
        if thumbnail_url := getattr(embed.thumbnail, "url", None):
            parts.append(
                discord.ui.Section(
                    discord.ui.TextDisplay("Release artwork"),
                    accessory=discord.ui.Thumbnail(thumbnail_url),
                )
            )
        for field in embed.fields:
            parts.append(discord.ui.TextDisplay(f"**{field.name}**\n{field.value}"))
        if footer_text := getattr(embed.footer, "text", None):
            parts.append(discord.ui.TextDisplay(f"-# {footer_text}"))

        container = create_container(*parts, accent_color=getattr(embed.color, "value", 0x5865F2))
        self.release_select = _ReleaseSelect(self.current_version, bot=self.bot)
        self.version_info_button = discord.ui.Button(
            label="Bot Version Info",
            style=discord.ButtonStyle.primary,
            emoji=_partial_emoji(INFO),
            custom_id="xypher:changelog:version",
        )
        self.dismiss_button = discord.ui.Button(
            label="Dismiss",
            style=discord.ButtonStyle.secondary,
            emoji=_partial_emoji(DELETE_ALT1),
            custom_id="xypher:changelog:dismiss",
        )
        self.version_info_button.callback = self._show_version_info
        self.dismiss_button.callback = self._dismiss
        add_action_rows(container, [self.release_select, self.version_info_button, self.dismiss_button])
        self.add_item(container)
        self.container = container

    async def _show_version_info(self, interaction: discord.Interaction) -> None:
        from utils.cv2 import CV2Embed

        tool_count = 89
        if self.bot is not None and getattr(self.bot, "ai_agent", None) is not None:
            try:
                tool_count = len(self.bot.ai_agent.registry.all_tools())
            except Exception:
                pass
        await interaction.response.send_message(
            view=CV2Embed.from_embed(build_version_embed(bot=self.bot, tool_count=tool_count)),
            ephemeral=True,
        )

    async def _dismiss(self, interaction: discord.Interaction) -> None:
        from utils.cv2 import create_warning_box

        if self.requester_id and interaction.user.id != self.requester_id:
            perms = getattr(interaction.user, "guild_permissions", None)
            if not (perms and (perms.administrator or perms.manage_messages)):
                await interaction.response.send_message(
                    view=create_warning_box("Not allowed", "Only the requester can dismiss this changelog."),
                    ephemeral=True,
                )
                return
        try:
            await interaction.response.defer()
            if interaction.message:
                await interaction.message.delete()
        except discord.HTTPException:
            pass
        self.stop()
