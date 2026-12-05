# ╔══════════════════════════════════════════════════════════════════╗
# ║                                                                  ║
# ║   ░█▀▀░█▀█░█▀▄░█▀▀░█░█   ░█▀▄░█▀▀░█░█░█▀▀                     ║
# ║   ░█░░░█░█░█░█░█▀▀░▄▀▄   ░█░█░█▀▀░▀▄▀░▀▀█                     ║
# ║   ░▀▀▀░▀▀▀░▀▀░░▀▀▀░▀░▀   ░▀▀░░▀▀▀░░▀░░▀▀▀                     ║
# ║                                                                  ║
# ║            © 2026 ShadowGamerIND — All Rights Reserved              ║
# ║                                                                  ║
# ║   discord  ──  https://discord.gg/shadowgamerind                      ║
# ║   youtube  ──  https://youtube.com/@ShadowGamerIND                   ║
# ║   github   ──  https://github.com/ShadowGamerIND                        ║
# ║                                                                  ║
# ╚══════════════════════════════════════════════════════════════════╝

"""
Xypher Groove Music Suite
Ported from Groove-Music (JS -> Python) onto Wavelink + aiosqlite + Discord Components V2.
Adds: Liked Songs (like/likeall/showliked/playliked/unlike), 24/7 mode, preferred search source,
LRClib static + live-synced lyrics, Artist Radio, Mood/Region vibe stations, Similar tracks,
Sleep Timer, Playback Speed, History, Previous, Forward/Rewind, ForceSkip, SkipTo, Move,
Remove, LeaveCleanup, Grab (DM track card), and ForceFix player recovery.
"""

from __future__ import annotations

import asyncio
import datetime
import logging
import os
import random
import re
from collections import deque
from typing import Any, Deque, Dict, List, Optional, Tuple
from urllib.parse import quote_plus

import aiohttp
import aiosqlite
import discord
from discord import app_commands, ui
from discord.ext import commands
import wavelink

from utils.Tools import blacklist_check, ignore_check
from utils.config import BRAND_NAME
from utils.cv2 import CV2, build_container
from utils.emoji import (
    CHANNEL,
    CHECKMARK as CHECK_MARK,
    CROSS,
    DELETE_ALT1,
    FORWARD,
    HEART3,
    HEART_EM,
    INFO,
    MUSIC,
    MUSIC_ALT1,
    NEXT_ALT1,
    REWIND,
    SHUFFLE,
    SKIP,
    TADAA as SPARKLES,
    THUNDER,
    TIMER,
    WARNING,
    ZARROW,
    ZBACK,
    ZCIRCLE,
    ZPLAY,
    ZPLUS,
    ZSAFE,
    ZSETTINGS,
    ZWRENCH,
)

logger = logging.getLogger("xypher.groove_music")

GROOVE_DB_PATH = os.path.join("bot", "db", "groove_music.db")

SOURCE_OPTIONS: Dict[str, str] = {
    "ytmsearch": "YouTube Music",
    "ytsearch": "YouTube",
    "spsearch": "Spotify",
    "amsearch": "Apple Music",
    "dzsearch": "Deezer",
    "jssearch": "JioSaavn",
    "gnsearch": "Gaana",
    "scsearch": "SoundCloud",
}

MOOD_REGIONS: List[Tuple[str, str, str]] = [
    ("global", "Global", "International chart-toppers"),
    ("english", "English", "Popular English vibes"),
    ("hindi", "Hindi", "Pure Hindi music"),
    ("bollywood", "Bollywood", "Iconic Indian cinema tracks"),
    ("punjabi", "Punjabi", "Bhangra and Punjabi beats"),
    ("haryanvi", "Haryanvi", "Top Haryanvi music"),
    ("k-pop", "K-Pop", "Best of Korean pop"),
    ("spanish", "Spanish", "Top Spanish language hits"),
    ("latin", "Latin", "Rhythms from Latin America"),
]

MOOD_VIBES: List[Tuple[str, str, str]] = [
    ("chill", "Chill / Lofi", "Relaxing & study vibes"),
    ("party", "Party / Dance", "High-energy club & dance beats"),
    ("sad", "Sad / Emotional", "Deep feels & acoustic ballads"),
    ("romance", "Romance", "Love songs & warm melodies"),
]

MOOD_SEARCH_MAP: Dict[str, Dict[str, str]] = {
    "global": {
        "chill": "chill lofi beats mix",
        "party": "global party dance hits",
        "sad": "sad emotional pop songs",
        "romance": "romantic love songs hits",
    },
    "english": {
        "chill": "english chill acoustic lofi",
        "party": "english party pop dance hits",
        "sad": "english sad emotional songs",
        "romance": "english romantic love songs",
    },
    "hindi": {
        "chill": "hindi lofi chill slow reverb",
        "party": "hindi party dance hits",
        "sad": "hindi sad heartbreak songs",
        "romance": "hindi romantic love songs",
    },
    "bollywood": {
        "chill": "bollywood chill lofi songs",
        "party": "bollywood party dance hits",
        "sad": "bollywood sad emotional songs",
        "romance": "bollywood romantic love hits",
    },
    "punjabi": {
        "chill": "punjabi chill vibe songs",
        "party": "punjabi bhangra party hits",
        "sad": "punjabi sad emotional songs",
        "romance": "punjabi romantic love songs",
    },
    "haryanvi": {
        "chill": "haryanvi chill songs",
        "party": "haryanvi dj party hits",
        "sad": "haryanvi sad songs",
        "romance": "haryanvi romantic songs",
    },
    "k-pop": {
        "chill": "kpop chill lofi playlist",
        "party": "kpop dance party hits",
        "sad": "kpop sad emotional ballads",
        "romance": "kpop romantic love songs",
    },
    "spanish": {
        "chill": "spanish chill acoustic songs",
        "party": "spanish reggaeton party hits",
        "sad": "spanish sad emotional songs",
        "romance": "spanish romantic ballads",
    },
    "latin": {
        "chill": "latin chill bossa nova lofi",
        "party": "latin party dance hits",
        "sad": "latin sad songs",
        "romance": "latin romantic songs",
    },
}

_LRC_LINE_RE = re.compile(r"\[(\d{1,2}):(\d{2})(?:\.(\d{1,3}))?\](.*)")
_DURATION_RE = re.compile(r"^(?:(\d+)h)?(?:(\d+)m?)?$", re.IGNORECASE)


# ---------------------------------------------------------------------------
# Pure Utility Functions
# ---------------------------------------------------------------------------


def format_duration(ms: Optional[int]) -> str:
    if not ms or ms <= 0:
        return "LIVE"
    total_sec = int(ms // 1000)
    hours, rem = divmod(total_sec, 3600)
    minutes, seconds = divmod(rem, 60)
    if hours > 0:
        return f"{hours}:{minutes:02d}:{seconds:02d}"
    return f"{minutes}:{seconds:02d}"


def build_progress_bar(position_ms: int, duration_ms: int, size: int = 15) -> str:
    line = "▬"
    slider = ZCIRCLE
    if not duration_ms or duration_ms <= 0:
        return f"{slider}{line * (size - 1)}"
    ratio = max(0.0, min(1.0, position_ms / duration_ms))
    idx = min(size - 1, max(0, round(ratio * (size - 1))))
    return (line * idx) + slider + (line * (size - 1 - idx))


def parse_duration_minutes(raw: str) -> Optional[int]:
    """Parse durations like '30m', '1h', '1h30m', '45' -> minutes (1..180)."""
    text = (raw or "").strip().lower().replace(" ", "")
    if not text:
        return None
    if text.isdigit():
        mins = int(text)
        return mins if 1 <= mins <= 180 else None
    m = _DURATION_RE.match(text)
    if not m or (m.group(1) is None and m.group(2) is None):
        return None
    hours = int(m.group(1) or 0)
    mins = int(m.group(2) or 0)
    total = hours * 60 + mins
    return total if 1 <= total <= 180 else None


def parse_synced_lyrics(synced_text: Optional[str]) -> List[Tuple[int, str]]:
    """Parse LRC synced lyrics into sorted [(time_ms, line_text), ...]."""
    if not synced_text:
        return []
    parsed: List[Tuple[int, str]] = []
    for raw_line in synced_text.splitlines():
        m = _LRC_LINE_RE.match(raw_line.strip())
        if not m:
            continue
        minutes = int(m.group(1))
        seconds = int(m.group(2))
        frac = (m.group(3) or "0").ljust(3, "0")[:3]
        text = m.group(4).strip()
        if text:
            time_ms = minutes * 60_000 + seconds * 1_000 + int(frac)
            parsed.append((time_ms, text))
    parsed.sort(key=lambda pair: pair[0])
    return parsed


def get_current_lyric_index(synced_lines: List[Tuple[int, str]], position_ms: int) -> int:
    for idx in range(len(synced_lines) - 1, -1, -1):
        if position_ms >= synced_lines[idx][0]:
            return idx
    return 0


def paginate_lyrics(lyrics: str, lines_per_page: int = 15) -> List[str]:
    lines = [ln for ln in lyrics.splitlines() if ln.strip()]
    if not lines:
        return [lyrics]
    return [
        "\n".join(lines[i : i + lines_per_page])
        for i in range(0, len(lines), lines_per_page)
    ]


def clean_author_name(author: Optional[str]) -> str:
    if not author:
        return "Unknown Artist"
    return re.sub(r"\s*-\s*Topic\s*$", "", author, flags=re.IGNORECASE).strip() or "Unknown Artist"


def format_search_query(query: str, source_key: str) -> str:
    """Attach Lavalink search prefix unless the query is already a URL or prefixed."""
    q = query.strip()
    if q.startswith(("http://", "https://")):
        return q
    if any(q.lower().startswith(f"{prefix}:") for prefix in SOURCE_OPTIONS):
        return q
    prefix = source_key if source_key in SOURCE_OPTIONS else "ytmsearch"
    return f"{prefix}:{q}"


# ---------------------------------------------------------------------------
# Async SQLite Database (24/7 + User Source + Liked Songs)
# ---------------------------------------------------------------------------


class GrooveMusicDB:
    """Async SQLite persistence for 24/7 mode, search source preferences, and liked songs."""

    def __init__(self, db_path: str = GROOVE_DB_PATH) -> None:
        self.db_path = db_path
        self._initialized = False

    async def initialize(self) -> None:
        if self._initialized:
            return
        os.makedirs(os.path.dirname(self.db_path) or ".", exist_ok=True)
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("PRAGMA journal_mode=WAL")
            await db.execute(
                """
                CREATE TABLE IF NOT EXISTS music_247 (
                    guild_id INTEGER PRIMARY KEY,
                    voice_channel_id INTEGER NOT NULL,
                    text_channel_id INTEGER NOT NULL,
                    enabled INTEGER NOT NULL DEFAULT 1,
                    updated_at TEXT NOT NULL
                )
                """
            )
            await db.execute(
                """
                CREATE TABLE IF NOT EXISTS user_music_prefs (
                    user_id INTEGER PRIMARY KEY,
                    music_source TEXT NOT NULL DEFAULT 'ytmsearch',
                    updated_at TEXT NOT NULL
                )
                """
            )
            await db.execute(
                """
                CREATE TABLE IF NOT EXISTS liked_tracks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    title TEXT NOT NULL,
                    author TEXT NOT NULL,
                    uri TEXT NOT NULL,
                    duration_ms INTEGER NOT NULL DEFAULT 0,
                    artwork_url TEXT,
                    added_at TEXT NOT NULL,
                    UNIQUE(user_id, uri)
                )
                """
            )
            await db.execute(
                "CREATE INDEX IF NOT EXISTS idx_liked_tracks_user ON liked_tracks(user_id)"
            )
            await db.commit()
        self._initialized = True

    # ---- 24/7 Mode ----

    async def set_247(self, guild_id: int, voice_channel_id: int, text_channel_id: int) -> None:
        await self.initialize()
        now = datetime.datetime.now(datetime.timezone.utc).isoformat()
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                """
                INSERT INTO music_247 (guild_id, voice_channel_id, text_channel_id, enabled, updated_at)
                VALUES (?, ?, ?, 1, ?)
                ON CONFLICT(guild_id) DO UPDATE SET
                    voice_channel_id = excluded.voice_channel_id,
                    text_channel_id = excluded.text_channel_id,
                    enabled = 1,
                    updated_at = excluded.updated_at
                """,
                (guild_id, voice_channel_id, text_channel_id, now),
            )
            await db.commit()

    async def disable_247(self, guild_id: int) -> bool:
        await self.initialize()
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute("DELETE FROM music_247 WHERE guild_id = ?", (guild_id,))
            await db.commit()
            return cursor.rowcount > 0

    async def get_247(self, guild_id: int) -> Optional[Dict[str, int]]:
        await self.initialize()
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute(
                "SELECT voice_channel_id, text_channel_id, enabled FROM music_247 WHERE guild_id = ?",
                (guild_id,),
            ) as cursor:
                row = await cursor.fetchone()
                if not row or not row[2]:
                    return None
                return {
                    "guild_id": guild_id,
                    "voice_channel_id": int(row[0]),
                    "text_channel_id": int(row[1]),
                }

    async def is_247_enabled(self, guild_id: int) -> bool:
        return (await self.get_247(guild_id)) is not None

    # ---- User Music Source Preference ----

    async def set_source(self, user_id: int, source_key: str) -> None:
        await self.initialize()
        if source_key not in SOURCE_OPTIONS:
            raise ValueError(f"Unsupported source: {source_key}")
        now = datetime.datetime.now(datetime.timezone.utc).isoformat()
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                """
                INSERT INTO user_music_prefs (user_id, music_source, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(user_id) DO UPDATE SET
                    music_source = excluded.music_source,
                    updated_at = excluded.updated_at
                """,
                (user_id, source_key, now),
            )
            await db.commit()

    async def get_source(self, user_id: int) -> str:
        await self.initialize()
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute(
                "SELECT music_source FROM user_music_prefs WHERE user_id = ?",
                (user_id,),
            ) as cursor:
                row = await cursor.fetchone()
                return str(row[0]) if row and row[0] in SOURCE_OPTIONS else "ytmsearch"

    # ---- Liked Songs ----

    async def add_like(
        self,
        user_id: int,
        title: str,
        author: str,
        uri: str,
        duration_ms: int = 0,
        artwork_url: Optional[str] = None,
    ) -> bool:
        """Add a liked track. Returns True if newly added, False if already liked."""
        await self.initialize()
        now = datetime.datetime.now(datetime.timezone.utc).isoformat()
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute(
                """
                INSERT OR IGNORE INTO liked_tracks
                    (user_id, title, author, uri, duration_ms, artwork_url, added_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (user_id, title, author, uri, int(duration_ms or 0), artwork_url, now),
            )
            await db.commit()
            return cursor.rowcount > 0

    async def get_liked(self, user_id: int) -> List[Dict[str, Any]]:
        await self.initialize()
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                """
                SELECT id, title, author, uri, duration_ms, artwork_url, added_at
                FROM liked_tracks
                WHERE user_id = ?
                ORDER BY id DESC
                """,
                (user_id,),
            ) as cursor:
                rows = await cursor.fetchall()
                return [dict(r) for r in rows]

    async def remove_liked_by_ids(self, user_id: int, track_ids: List[int]) -> int:
        if not track_ids:
            return 0
        await self.initialize()
        placeholders = ",".join("?" for _ in track_ids)
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute(
                f"DELETE FROM liked_tracks WHERE user_id = ? AND id IN ({placeholders})",
                [user_id, *track_ids],
            )
            await db.commit()
            return int(cursor.rowcount)

    async def clear_liked(self, user_id: int) -> int:
        await self.initialize()
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute("DELETE FROM liked_tracks WHERE user_id = ?", (user_id,))
            await db.commit()
            return int(cursor.rowcount)


# ---------------------------------------------------------------------------
# External Helpers (Lyrics & Optional Last.fm)
# ---------------------------------------------------------------------------


async def fetch_lyrics_multi(title: str, artist: str = "") -> Optional[Dict[str, Any]]:
    """Fetch plain + synced lyrics via LRClib with Some Random API fallback."""
    clean_title = re.sub(r"\s*[\(\[].*?[\)\]]", "", title or "").strip() or title
    clean_artist = clean_author_name(artist) if artist else ""

    timeout = aiohttp.ClientTimeout(total=8)
    async with aiohttp.ClientSession(timeout=timeout) as session:
        # 1) LRClib (supports synced LRC timestamps!)
        try:
            url = f"https://lrclib.net/api/search?track_name={quote_plus(clean_title)}"
            if clean_artist and clean_artist != "Unknown Artist":
                url += f"&artist_name={quote_plus(clean_artist)}"
            async with session.get(url) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    if isinstance(data, list) and data:
                        first = data[0]
                        plain = first.get("plainLyrics") or first.get("syncedLyrics")
                        if plain:
                            return {
                                "lyrics": plain,
                                "synced": first.get("syncedLyrics"),
                                "source": "LRClib",
                                "title": first.get("trackName") or title,
                                "artist": first.get("artistName") or clean_artist,
                            }
        except Exception:
            pass

        # 2) Some Random API fallback
        try:
            q = f"{clean_artist} {clean_title}".strip()
            url = f"https://some-random-api.com/lyrics?title={quote_plus(q)}"
            async with session.get(url) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    if isinstance(data, dict) and data.get("lyrics"):
                        return {
                            "lyrics": data["lyrics"],
                            "synced": None,
                            "source": "Lyrics API",
                            "title": data.get("title") or title,
                            "artist": data.get("author") or clean_artist,
                        }
        except Exception:
            pass

    return None


async def fetch_lastfm_similar_artists(artist: str, limit: int = 8) -> List[str]:
    api_key = os.getenv("LASTFM_API_KEY", "").strip()
    if not api_key:
        return []
    timeout = aiohttp.ClientTimeout(total=6)
    try:
        async with aiohttp.ClientSession(timeout=timeout) as session:
            params = {
                "method": "artist.getsimilar",
                "artist": artist,
                "api_key": api_key,
                "format": "json",
                "limit": str(limit),
                "autocorrect": "1",
            }
            async with session.get("https://ws.audioscrobbler.com/2.0/", params=params) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    raw = data.get("similarartists", {}).get("artist", [])
                    if isinstance(raw, dict):
                        raw = [raw]
                    return [a["name"] for a in raw if isinstance(a, dict) and a.get("name")]
    except Exception:
        pass
    return []


# ---------------------------------------------------------------------------
# Interactive Components V2 Views
# ---------------------------------------------------------------------------


class SourceSelectView(ui.LayoutView):
    """Interactive 8-platform music source picker."""

    def __init__(self, cog: "GrooveMusic", user_id: int, current: str) -> None:
        super().__init__(timeout=60)
        self.cog = cog
        self.user_id = user_id

        options = [
            discord.SelectOption(
                label=label,
                value=key,
                description=f"Search via {label} ({key})",
                default=(key == current),
            )
            for key, label in SOURCE_OPTIONS.items()
        ]
        self.menu = ui.Select(placeholder="Choose your default music source...", options=options)
        self.menu.callback = self._on_select

        container = build_container(
            ui.TextDisplay(f"### {ZSETTINGS} Default Music Source"),
            ui.TextDisplay(
                f"{ZARROW} **Current Source:** `{SOURCE_OPTIONS.get(current, 'YouTube Music')}`\n"
                f"{ZARROW} Pick your preferred search engine for music commands:"
            ),
            ui.Separator(visible=True),
            ui.ActionRow(self.menu),
            accent_color=0x5865F2,
        )
        self.add_item(container)

    async def _on_select(self, interaction: discord.Interaction) -> None:
        if interaction.user.id != self.user_id:
            await interaction.response.send_message(
                view=CV2(f"{CROSS} Only the command author can use this menu."),
                ephemeral=True,
            )
            return
        chosen = self.menu.values[0]
        await self.cog.db.set_source(self.user_id, chosen)
        await interaction.response.edit_message(
            view=CV2(
                f"{CHECK_MARK} Music Source Updated",
                f"Your preferred music source is now **{SOURCE_OPTIONS[chosen]}** (`{chosen}`).",
            )
        )
        self.stop()


class LikedSongsView(ui.LayoutView):
    """Paginated Liked Songs browser with Play All & Shuffle Play actions."""

    def __init__(
        self,
        cog: "GrooveMusic",
        ctx: commands.Context,
        tracks: List[Dict[str, Any]],
        page: int = 0,
    ) -> None:
        super().__init__(timeout=120)
        self.cog = cog
        self.ctx = ctx
        self.tracks = tracks
        self.per_page = 10
        self.total_pages = max(1, (len(tracks) + self.per_page - 1) // self.per_page)
        self.page = max(0, min(page, self.total_pages - 1))
        self._build()

    def _build(self) -> None:
        self.clear_items()
        start = self.page * self.per_page
        chunk = self.tracks[start : start + self.per_page]
        lines = []
        for idx, t in enumerate(chunk, start=start + 1):
            dur = format_duration(t.get("duration_ms"))
            title = str(t["title"])[:45]
            author = clean_author_name(t.get("author"))[:25]
            lines.append(f"`{idx}.` [{title}]({t['uri']}) — *{author}* (`{dur}`)")

        prev_btn = ui.Button(label="Prev", style=discord.ButtonStyle.secondary, emoji=ZBACK, disabled=(self.page == 0))
        next_btn = ui.Button(
            label="Next",
            style=discord.ButtonStyle.secondary,
            emoji=NEXT_ALT1,
            disabled=(self.page >= self.total_pages - 1),
        )
        play_btn = ui.Button(label="Play All", style=discord.ButtonStyle.success, emoji=ZPLAY)
        shuffle_btn = ui.Button(label="Shuffle Play", style=discord.ButtonStyle.primary, emoji=SHUFFLE)

        prev_btn.callback = self._on_prev
        next_btn.callback = self._on_next
        play_btn.callback = self._on_play
        shuffle_btn.callback = self._on_shuffle

        container = build_container(
            ui.TextDisplay(f"### {HEART_EM} {self.ctx.author.display_name}'s Liked Songs"),
            ui.TextDisplay(
                f"{ZARROW} **Total Saved:** `{len(self.tracks)}` • **Page:** `{self.page + 1}/{self.total_pages}`"
            ),
            ui.Separator(visible=True),
            ui.TextDisplay("\n".join(lines) if lines else "No liked tracks yet."),
            ui.Separator(visible=True),
            ui.ActionRow(prev_btn, next_btn, play_btn, shuffle_btn),
            accent_color=0xE91E63,
        )
        self.add_item(container)

    async def _guard(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.ctx.author.id:
            await interaction.response.send_message(
                view=CV2(f"{CROSS} Only {self.ctx.author.mention} can interact with this list."),
                ephemeral=True,
            )
            return False
        return True

    async def _on_prev(self, interaction: discord.Interaction) -> None:
        if not await self._guard(interaction):
            return
        self.page = max(0, self.page - 1)
        self._build()
        await interaction.response.edit_message(view=self)

    async def _on_next(self, interaction: discord.Interaction) -> None:
        if not await self._guard(interaction):
            return
        self.page = min(self.total_pages - 1, self.page + 1)
        self._build()
        await interaction.response.edit_message(view=self)

    async def _on_play(self, interaction: discord.Interaction) -> None:
        if not await self._guard(interaction):
            return
        await interaction.response.defer()
        await self.cog._queue_liked_songs(self.ctx, shuffle=False, followup_interaction=interaction)

    async def _on_shuffle(self, interaction: discord.Interaction) -> None:
        if not await self._guard(interaction):
            return
        await interaction.response.defer()
        await self.cog._queue_liked_songs(self.ctx, shuffle=True, followup_interaction=interaction)


class UnlikeManagerView(ui.LayoutView):
    """Groove-style multi-select Liked Songs removal manager with pagination & Clear All."""

    def __init__(self, cog: "GrooveMusic", user_id: int, tracks: List[Dict[str, Any]], page: int = 0) -> None:
        super().__init__(timeout=120)
        self.cog = cog
        self.user_id = user_id
        self.tracks = tracks
        self.per_page = 10
        self.page = page
        self._build()

    def _build(self) -> None:
        self.clear_items()
        total_pages = max(1, (len(self.tracks) + self.per_page - 1) // self.per_page)
        self.page = max(0, min(self.page, total_pages - 1))
        start = self.page * self.per_page
        chunk = self.tracks[start : start + self.per_page]

        if not chunk:
            self.add_item(
                build_container(
                    ui.TextDisplay(f"### {CHECK_MARK} Liked Songs Empty"),
                    ui.TextDisplay("You have no liked songs left."),
                    accent_color=0x57F287,
                )
            )
            return

        options = [
            discord.SelectOption(
                label=str(t["title"])[:95],
                value=str(t["id"]),
                description=f"{clean_author_name(t.get('author'))[:60]} • {format_duration(t.get('duration_ms'))}",
            )
            for t in chunk
        ]
        self.select = ui.Select(
            placeholder="Select one or more songs to remove...",
            min_values=1,
            max_values=len(options),
            options=options,
        )
        self.select.callback = self._on_remove_selected

        prev_btn = ui.Button(label="Prev", style=discord.ButtonStyle.secondary, emoji=ZBACK, disabled=(self.page == 0))
        next_btn = ui.Button(
            label="Next",
            style=discord.ButtonStyle.secondary,
            emoji=NEXT_ALT1,
            disabled=(self.page >= total_pages - 1),
        )
        clear_btn = ui.Button(label="Clear All", style=discord.ButtonStyle.danger, emoji=DELETE_ALT1)

        prev_btn.callback = self._on_prev
        next_btn.callback = self._on_next
        clear_btn.callback = self._on_clear_all

        container = build_container(
            ui.TextDisplay(f"### {HEART_EM} Remove Liked Songs"),
            ui.TextDisplay(
                f"{ZARROW} **Total Saved:** `{len(self.tracks)}` • **Page:** `{self.page + 1}/{total_pages}`\n"
                f"{ZARROW} Choose tracks from the dropdown below to remove them."
            ),
            ui.Separator(visible=True),
            ui.ActionRow(self.select),
            ui.ActionRow(prev_btn, next_btn, clear_btn),
            accent_color=0xED4245,
        )
        self.add_item(container)

    async def _guard(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.user_id:
            await interaction.response.send_message(
                view=CV2(f"{CROSS} Only the command author can manage this list."),
                ephemeral=True,
            )
            return False
        return True

    async def _on_remove_selected(self, interaction: discord.Interaction) -> None:
        if not await self._guard(interaction):
            return
        ids = [int(v) for v in self.select.values]
        removed = await self.cog.db.remove_liked_by_ids(self.user_id, ids)
        self.tracks = await self.cog.db.get_liked(self.user_id)
        self._build()
        await interaction.response.edit_message(view=self)
        await interaction.followup.send(
            view=CV2(f"{CHECK_MARK} Removed {removed} liked song(s)."),
            ephemeral=True,
        )

    async def _on_prev(self, interaction: discord.Interaction) -> None:
        if not await self._guard(interaction):
            return
        self.page = max(0, self.page - 1)
        self._build()
        await interaction.response.edit_message(view=self)

    async def _on_next(self, interaction: discord.Interaction) -> None:
        if not await self._guard(interaction):
            return
        self.page += 1
        self._build()
        await interaction.response.edit_message(view=self)

    async def _on_clear_all(self, interaction: discord.Interaction) -> None:
        if not await self._guard(interaction):
            return
        removed = await self.cog.db.clear_liked(self.user_id)
        self.tracks = []
        self._build()
        await interaction.response.edit_message(view=self)
        await interaction.followup.send(
            view=CV2(f"{CHECK_MARK} Cleared all **{removed}** liked songs."),
            ephemeral=True,
        )
        self.stop()


class MoodStationView(ui.LayoutView):
    """Groove's 2-step Region -> Mood vibe station selector."""

    def __init__(self, cog: "GrooveMusic", ctx: commands.Context) -> None:
        super().__init__(timeout=90)
        self.cog = cog
        self.ctx = ctx
        self.selected_region: Optional[Tuple[str, str, str]] = None
        self._build_region_step()

    def _build_region_step(self) -> None:
        self.clear_items()
        options = [
            discord.SelectOption(label=label, value=key, description=desc)
            for key, label, desc in MOOD_REGIONS
        ]
        self.region_menu = ui.Select(placeholder="Step 1: Select region / language...", options=options)
        self.region_menu.callback = self._on_region

        container = build_container(
            ui.TextDisplay(f"### {SPARKLES} Mood & Vibe Stations"),
            ui.TextDisplay("Select your preferred region/language to launch a curated music mix!"),
            ui.Separator(visible=True),
            ui.ActionRow(self.region_menu),
            accent_color=0x9B59B6,
        )
        self.add_item(container)

    def _build_mood_step(self) -> None:
        self.clear_items()
        assert self.selected_region is not None
        options = [
            discord.SelectOption(label=label, value=key, description=desc)
            for key, label, desc in MOOD_VIBES
        ]
        self.mood_menu = ui.Select(
            placeholder=f"Step 2: Choose a {self.selected_region[1]} mood...",
            options=options,
        )
        self.mood_menu.callback = self._on_mood

        container = build_container(
            ui.TextDisplay(f"### {MUSIC} {self.selected_region[1]} Vibe Center"),
            ui.TextDisplay("What mood are you feeling right now?"),
            ui.Separator(visible=True),
            ui.ActionRow(self.mood_menu),
            accent_color=0x9B59B6,
        )
        self.add_item(container)

    async def _on_region(self, interaction: discord.Interaction) -> None:
        if interaction.user.id != self.ctx.author.id:
            await interaction.response.send_message(
                view=CV2(f"{CROSS} Only {self.ctx.author.mention} can pick the vibe."),
                ephemeral=True,
            )
            return
        val = self.region_menu.values[0]
        self.selected_region = next((r for r in MOOD_REGIONS if r[0] == val), MOOD_REGIONS[0])
        self._build_mood_step()
        await interaction.response.edit_message(view=self)

    async def _on_mood(self, interaction: discord.Interaction) -> None:
        if interaction.user.id != self.ctx.author.id:
            await interaction.response.send_message(
                view=CV2(f"{CROSS} Only {self.ctx.author.mention} can pick the vibe."),
                ephemeral=True,
            )
            return
        assert self.selected_region is not None
        mood_key = self.mood_menu.values[0]
        mood_label = next((m[1] for m in MOOD_VIBES if m[0] == mood_key), mood_key.title())
        region_key, region_label, _ = self.selected_region

        await interaction.response.edit_message(
            view=CV2(
                f"{MUSIC} Loading {region_label} • {mood_label} Station...",
                "Searching tracks and building your vibe queue...",
            )
        )
        query = MOOD_SEARCH_MAP.get(region_key, {}).get(mood_key, f"{region_label} {mood_label} hits")
        added = await self.cog._queue_station_from_query(self.ctx, query, max_tracks=10)
        if added > 0:
            await interaction.edit_original_response(
                view=CV2(
                    f"{SPARKLES} {region_label} • {mood_label} Station Started!",
                    f"{ZPLUS} Queued **{added}** curated tracks for your vibe!",
                )
            )
        else:
            await interaction.edit_original_response(
                view=CV2(
                    f"{CROSS} No Tracks Found",
                    f"Could not find tracks for **{region_label} • {mood_label}** right now.",
                )
            )
        self.stop()


class LyricsInteractiveView(ui.LayoutView):
    """Groove's Static (Paginated) + Live Sync Lyrics Viewer."""

    def __init__(
        self,
        ctx: commands.Context,
        title: str,
        artist: str,
        source: str,
        plain_lyrics: str,
        synced_lines: List[Tuple[int, str]],
        player: Optional[wavelink.Player] = None,
    ) -> None:
        super().__init__(timeout=300)
        self.ctx = ctx
        self.title = title
        self.artist = artist
        self.source = source
        self.pages = paginate_lyrics(plain_lyrics, lines_per_page=15)
        self.synced_lines = synced_lines
        self.player = player
        self.page = 0
        self.mode = "static"
        self.sync_task: Optional[asyncio.Task] = None
        self.message: Optional[discord.Message] = None
        self._build_static()

    def _build_static(self) -> None:
        self.clear_items()
        prev_btn = ui.Button(label="Prev", style=discord.ButtonStyle.secondary, emoji=ZBACK, disabled=(self.page == 0))
        next_btn = ui.Button(
            label="Next",
            style=discord.ButtonStyle.secondary,
            emoji=NEXT_ALT1,
            disabled=(self.page >= len(self.pages) - 1),
        )
        sync_btn = ui.Button(
            label="Live Sync",
            style=discord.ButtonStyle.primary,
            emoji=MUSIC_ALT1,
            disabled=(not self.synced_lines or self.player is None),
        )
        close_btn = ui.Button(label="Close", style=discord.ButtonStyle.danger, emoji=DELETE_ALT1)

        prev_btn.callback = self._on_prev
        next_btn.callback = self._on_next
        sync_btn.callback = self._on_live_sync
        close_btn.callback = self._on_close

        body = self.pages[self.page][:3500]
        container = build_container(
            ui.TextDisplay(f"### {MUSIC} {self.title}"),
            ui.TextDisplay(
                f"{ZARROW} **Artist:** `{self.artist}` • **Source:** `{self.source}` • **Page:** `{self.page + 1}/{len(self.pages)}`"
            ),
            ui.Separator(visible=True),
            ui.TextDisplay(body),
            ui.Separator(visible=True),
            ui.ActionRow(prev_btn, next_btn, sync_btn, close_btn),
            accent_color=0x5865F2,
        )
        self.add_item(container)

    def _build_live_sync_frame(self, position_ms: int, duration_ms: int) -> None:
        self.clear_items()
        idx = get_current_lyric_index(self.synced_lines, position_ms)
        start = max(0, idx - 4)
        end = min(len(self.synced_lines), idx + 5)

        lines = []
        for i in range(start, end):
            text = self.synced_lines[i][1]
            lines.append(f"**► {text}**" if i == idx else f"*{text}*")

        bar = build_progress_bar(position_ms, duration_ms, size=18)
        static_btn = ui.Button(label="Static View", style=discord.ButtonStyle.secondary, emoji=ZBACK)
        close_btn = ui.Button(label="Close", style=discord.ButtonStyle.danger, emoji=DELETE_ALT1)
        static_btn.callback = self._on_back_static
        close_btn.callback = self._on_close

        container = build_container(
            ui.TextDisplay(f"### {SPARKLES} Live Lyrics — {self.title}"),
            ui.TextDisplay(f"`{format_duration(position_ms)}` {bar} `{format_duration(duration_ms)}`"),
            ui.Separator(visible=True),
            ui.TextDisplay("\n".join(lines) or "*Instrumental...*"),
            ui.Separator(visible=True),
            ui.ActionRow(static_btn, close_btn),
            accent_color=0x57F287,
        )
        self.add_item(container)

    def _stop_sync(self) -> None:
        if self.sync_task and not self.sync_task.done():
            self.sync_task.cancel()
        self.sync_task = None

    async def on_timeout(self) -> None:
        self._stop_sync()

    async def _guard(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.ctx.author.id:
            await interaction.response.send_message(
                view=CV2(f"{CROSS} Only {self.ctx.author.mention} can control these lyrics."),
                ephemeral=True,
            )
            return False
        return True

    async def _on_prev(self, interaction: discord.Interaction) -> None:
        if not await self._guard(interaction):
            return
        self.page = max(0, self.page - 1)
        self._build_static()
        await interaction.response.edit_message(view=self)

    async def _on_next(self, interaction: discord.Interaction) -> None:
        if not await self._guard(interaction):
            return
        self.page = min(len(self.pages) - 1, self.page + 1)
        self._build_static()
        await interaction.response.edit_message(view=self)

    async def _on_back_static(self, interaction: discord.Interaction) -> None:
        if not await self._guard(interaction):
            return
        self._stop_sync()
        self.mode = "static"
        self._build_static()
        await interaction.response.edit_message(view=self)

    async def _on_close(self, interaction: discord.Interaction) -> None:
        if not await self._guard(interaction):
            return
        self._stop_sync()
        self.stop()
        try:
            await interaction.message.delete()  # type: ignore[union-attr]
        except Exception:
            await interaction.response.edit_message(view=CV2(f"{INFO} Lyrics Closed"))

    async def _on_live_sync(self, interaction: discord.Interaction) -> None:
        if not await self._guard(interaction):
            return
        if not self.player or not self.player.current:
            await interaction.response.send_message(
                view=CV2(f"{WARNING} Player is no longer playing."),
                ephemeral=True,
            )
            return
        self.mode = "live"
        self.message = interaction.message
        pos = getattr(self.player, "position", 0) or 0
        dur = getattr(self.player.current, "length", 0) or 0
        self._build_live_sync_frame(pos, dur)
        await interaction.response.edit_message(view=self)

        self._stop_sync()
        self.sync_task = asyncio.create_task(self._live_sync_loop())

    async def _live_sync_loop(self) -> None:
        last_idx = -1
        try:
            for _ in range(150):  # up to ~5 minutes
                await asyncio.sleep(2.0)
                if self.mode != "live" or not self.player or not self.player.playing or not self.player.current:
                    break
                pos = getattr(self.player, "position", 0) or 0
                dur = getattr(self.player.current, "length", 0) or 0
                idx = get_current_lyric_index(self.synced_lines, pos)
                if idx != last_idx and self.message:
                    last_idx = idx
                    self._build_live_sync_frame(pos, dur)
                    await self.message.edit(view=self)
        except asyncio.CancelledError:
            return
        except Exception:
            return


class SimilarTracksView(ui.LayoutView):
    """Interactive similar tracks picker to add recommended songs directly to queue."""

    def __init__(self, cog: "GrooveMusic", ctx: commands.Context, tracks: List[wavelink.Playable]) -> None:
        super().__init__(timeout=90)
        self.cog = cog
        self.ctx = ctx
        self.tracks = tracks[:5]

        lines = [
            f"`{i}.` [{t.title[:45]}]({t.uri}) — *{clean_author_name(t.author)[:25]}* (`{format_duration(t.length)}`)"
            for i, t in enumerate(self.tracks, start=1)
        ]
        options = [
            discord.SelectOption(
                label=f"{i}. {t.title[:90]}",
                value=str(i - 1),
                description=f"{clean_author_name(t.author)[:60]} • {format_duration(t.length)}",
            )
            for i, t in enumerate(self.tracks, start=1)
        ]
        self.select = ui.Select(
            placeholder="Pick tracks to add to the queue...",
            min_values=1,
            max_values=len(options),
            options=options,
        )
        self.select.callback = self._on_pick

        add_all_btn = ui.Button(label="Queue All 5", style=discord.ButtonStyle.success, emoji=ZPLUS)
        add_all_btn.callback = self._on_add_all

        container = build_container(
            ui.TextDisplay(f"### {SPARKLES} Similar Tracks"),
            ui.TextDisplay("\n".join(lines)),
            ui.Separator(visible=True),
            ui.ActionRow(self.select),
            ui.ActionRow(add_all_btn),
            accent_color=0x5865F2,
        )
        self.add_item(container)

    async def _add_selected(self, interaction: discord.Interaction, indices: List[int]) -> None:
        if interaction.user.id != self.ctx.author.id:
            await interaction.response.send_message(
                view=CV2(f"{CROSS} Only {self.ctx.author.mention} can queue from this panel."),
                ephemeral=True,
            )
            return
        player: Optional[wavelink.Player] = self.ctx.guild.voice_client if self.ctx.guild else None  # type: ignore[assignment]
        if not player:
            await interaction.response.send_message(
                view=CV2(f"{WARNING} Not connected to a voice channel."),
                ephemeral=True,
            )
            return
        added = 0
        for idx in indices:
            if 0 <= idx < len(self.tracks):
                track = self.tracks[idx]
                track.extras = {"requester_id": interaction.user.id}
                await player.queue.put_wait(track)
                added += 1
        if not player.playing and not player.queue.is_empty:
            await player.play(await player.queue.get_wait())
        await interaction.response.edit_message(
            view=CV2(f"{ZPLUS} Queued {added} Similar Track(s)", "Added your selected recommendations to the queue!")
        )
        self.stop()

    async def _on_pick(self, interaction: discord.Interaction) -> None:
        await self._add_selected(interaction, [int(v) for v in self.select.values])

    async def _on_add_all(self, interaction: discord.Interaction) -> None:
        await self._add_selected(interaction, list(range(len(self.tracks))))


# ---------------------------------------------------------------------------
# Main Groove Music Cog
# ---------------------------------------------------------------------------


class GrooveMusic(commands.Cog, name="GrooveMusic"):
    """Full Groove Music suite integrated into Xypher's Wavelink player."""

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self.db = GrooveMusicDB()
        self.history: Dict[int, Deque[wavelink.Playable]] = {}
        self.sleep_tasks: Dict[int, Tuple[asyncio.Task, int, int]] = {}  # guild_id -> (task, end_ts, user_id)
        self.playback_speeds: Dict[int, float] = {}

    async def cog_load(self) -> None:
        await self.db.initialize()

    async def cog_unload(self) -> None:
        for task, _, _ in list(self.sleep_tasks.values()):
            if not task.done():
                task.cancel()
        self.sleep_tasks.clear()

    # ---- Shared helpers for Music cog interoperability ----

    async def is_247(self, guild_id: int) -> bool:
        return await self.db.is_247_enabled(guild_id)

    async def get_user_source(self, user_id: int) -> str:
        return await self.db.get_source(user_id)

    def record_track(self, guild_id: int, track: wavelink.Playable) -> None:
        dq = self.history.setdefault(guild_id, deque(maxlen=50))
        if not dq or getattr(dq[0], "uri", None) != getattr(track, "uri", None):
            dq.appendleft(track)

    @commands.Cog.listener()
    async def on_wavelink_track_start(self, payload: wavelink.TrackStartEventPayload) -> None:
        player = payload.player
        if player and player.guild and payload.track:
            self.record_track(player.guild.id, payload.track)

    def _require_player(self, ctx: commands.Context, same_vc: bool = True) -> Tuple[Optional[wavelink.Player], Optional[str]]:
        if not ctx.guild:
            return None, "This command can only be used in a server."
        player: Optional[wavelink.Player] = ctx.voice_client  # type: ignore[assignment]
        if not player:
            return None, "I am not connected to a voice channel right now."
        if same_vc:
            if not ctx.author.voice or not ctx.author.voice.channel:
                return None, "You need to be in a voice channel to use this command."
            if ctx.author.voice.channel != player.channel:
                return None, f"You must be in {player.channel.mention} to control playback."
        return player, None

    async def _ensure_player(self, ctx: commands.Context) -> Optional[wavelink.Player]:
        if not ctx.guild or not ctx.author.voice or not ctx.author.voice.channel:
            await ctx.send(view=CV2(f"{WARNING} Join a voice channel first!"))
            return None
        player: Optional[wavelink.Player] = ctx.voice_client  # type: ignore[assignment]
        if player:
            if player.channel != ctx.author.voice.channel:
                await ctx.send(view=CV2(f"{CROSS} You must be connected to {player.channel.mention}."))
                return None
            player.ctx = ctx
            return player
        try:
            player = await ctx.author.voice.channel.connect(cls=wavelink.Player)
            player.ctx = ctx
            return player
        except Exception as exc:
            await ctx.send(view=CV2(f"{CROSS} Failed to join voice channel: `{exc}`"))
            return None

    async def _search_with_user_source(self, user_id: int, query: str) -> Any:
        source_key = await self.db.get_source(user_id)
        formatted = format_search_query(query, source_key)
        try:
            res = await wavelink.Playable.search(formatted)
            if res:
                return res
        except Exception:
            pass
        # Fallback to bare search if custom prefix failed on node
        return await wavelink.Playable.search(query)

    async def _queue_station_from_query(self, ctx: commands.Context, query: str, max_tracks: int = 10) -> int:
        player = await self._ensure_player(ctx)
        if not player:
            return 0
        results = await self._search_with_user_source(ctx.author.id, query)
        if not results:
            return 0
        tracks = list(results.tracks) if isinstance(results, wavelink.Playlist) else list(results)
        selected = tracks[:max_tracks]
        for t in selected:
            t.extras = {"requester_id": ctx.author.id}
            await player.queue.put_wait(t)
        if not player.playing and not player.queue.is_empty:
            first = await player.queue.get_wait()
            await player.play(first)
            music_cog = self.bot.get_cog("Music")
            if music_cog and hasattr(music_cog, "display_player_embed"):
                try:
                    await music_cog.display_player_embed(player, first, ctx)
                except Exception:
                    pass
        return len(selected)

    async def _queue_liked_songs(
        self,
        ctx: commands.Context,
        shuffle: bool = False,
        followup_interaction: Optional[discord.Interaction] = None,
    ) -> None:
        liked = await self.db.get_liked(ctx.author.id)
        if not liked:
            msg_view = CV2(f"{INFO} No Liked Songs", "Use `/like` while a track is playing to save your favourites!")
            if followup_interaction:
                await followup_interaction.followup.send(view=msg_view, ephemeral=True)
            else:
                await ctx.send(view=msg_view)
            return

        player = await self._ensure_player(ctx)
        if not player:
            return

        items = list(liked)
        if shuffle:
            random.shuffle(items)

        added = 0
        for row in items[:50]:
            try:
                res = await wavelink.Playable.search(row["uri"])
                track = res.tracks[0] if isinstance(res, wavelink.Playlist) and res.tracks else (res[0] if res else None)
                if track:
                    track.extras = {"requester_id": ctx.author.id}
                    await player.queue.put_wait(track)
                    added += 1
            except Exception:
                continue

        if added > 0 and not player.playing and not player.queue.is_empty:
            first = await player.queue.get_wait()
            await player.play(first)

        label = "Shuffled & Queued" if shuffle else "Queued"
        done_view = CV2(
            f"{HEART_EM} {label} Liked Songs",
            f"{ZPLUS} Added **{added}/{len(items)}** liked track(s) to the queue!",
        )
        if followup_interaction:
            await followup_interaction.followup.send(view=done_view)
        else:
            await ctx.send(view=done_view)

    # =======================================================================
    # FAVOURITES COMMANDS (like, likeall, showliked, playliked, unlike)
    # =======================================================================

    @commands.command(name="like", help="Save the currently playing song to your Liked Songs.")
    @blacklist_check()
    @ignore_check()
    async def like(self, ctx: commands.Context) -> None:
        player, err = self._require_player(ctx, same_vc=False)
        if err or not player or not player.current:
            await ctx.send(view=CV2(f"{WARNING} Nothing is currently playing to like."))
            return

        track = player.current
        created = await self.db.add_like(
            user_id=ctx.author.id,
            title=track.title,
            author=clean_author_name(track.author),
            uri=track.uri or track.title,
            duration_ms=getattr(track, "length", 0) or 0,
            artwork_url=getattr(track, "artwork", None),
        )
        if created:
            await ctx.send(
                view=CV2(
                    f"{HEART_EM} Added to Liked Songs",
                    f"Saved **[{track.title}]({track.uri})** by *{clean_author_name(track.author)}*.",
                )
            )
        else:
            await ctx.send(
                view=CV2(f"{INFO} Already Liked", f"**{track.title}** is already in your Liked Songs!")
            )

    @commands.command(name="likeall", help="Save the current song and entire queue to your Liked Songs.")
    @blacklist_check()
    @ignore_check()
    async def likeall(self, ctx: commands.Context) -> None:
        player, err = self._require_player(ctx, same_vc=False)
        if err or not player or (not player.current and player.queue.is_empty):
            await ctx.send(view=CV2(f"{WARNING} There are no tracks playing or queued."))
            return

        to_save: List[wavelink.Playable] = []
        if player.current:
            to_save.append(player.current)
        to_save.extend(list(player.queue))

        added = 0
        for track in to_save:
            ok = await self.db.add_like(
                user_id=ctx.author.id,
                title=track.title,
                author=clean_author_name(track.author),
                uri=track.uri or track.title,
                duration_ms=getattr(track, "length", 0) or 0,
                artwork_url=getattr(track, "artwork", None),
            )
            if ok:
                added += 1

        await ctx.send(
            view=CV2(
                f"{HEART_EM} Liked Queue Saved",
                f"{CHECK_MARK} Added **{added}** new track(s) (skipped `{len(to_save) - added}` already liked).",
            )
        )

    @commands.command(
        name="showliked",
        aliases=["liked", "favorites", "favs"],
        help="Browse your saved Liked Songs with interactive Play & Shuffle buttons.",
    )
    @blacklist_check()
    @ignore_check()
    async def showliked(self, ctx: commands.Context) -> None:
        tracks = await self.db.get_liked(ctx.author.id)
        if not tracks:
            await ctx.send(
                view=CV2(
                    f"{INFO} No Liked Songs Yet",
                    "Use `/like` while listening to save songs to your personal playlist!",
                )
            )
            return
        await ctx.send(view=LikedSongsView(self, ctx, tracks))

    @commands.command(
        name="playliked",
        aliases=["pl"],
        help="Queue all of your Liked Songs (optionally shuffled).",
    )
    @blacklist_check()
    @ignore_check()
    async def playliked(self, ctx: commands.Context, shuffle: bool = False) -> None:
        if ctx.interaction:
            await ctx.defer()
        # Premium perk: personal music playlists (Server or User Premium)
        try:
            from utils.premium_db import get_limit
            from utils.premium_tasks import build_perk_limit_embed
            gid = ctx.guild.id if ctx.guild else None
            if not await get_limit(gid, "music_playlists", user_id=ctx.author.id):
                await ctx.send(embed=build_perk_limit_embed("Personal Music Playlists", "Disabled", "Enabled (Server or User Premium)"))
                return
        except Exception:
            pass
        await self._queue_liked_songs(ctx, shuffle=shuffle)

    @commands.command(name="unlike", help="Interactively remove songs from your Liked Songs.")
    @blacklist_check()
    @ignore_check()
    async def unlike(self, ctx: commands.Context) -> None:
        tracks = await self.db.get_liked(ctx.author.id)
        if not tracks:
            await ctx.send(view=CV2(f"{INFO} No Liked Songs", "You don't have any liked songs to remove."))
            return
        await ctx.send(view=UnlikeManagerView(self, ctx.author.id, tracks))

    # =======================================================================
    # CONFIG COMMANDS (247, source)
    # =======================================================================

    @commands.command(
        name="247",
        aliases=["24/7", "alwayson"],
        help="Toggle 24/7 mode so the bot stays connected to your voice channel.",
    )
    @commands.has_permissions(manage_guild=True)
    @blacklist_check()
    @ignore_check()
    async def mode_247(self, ctx: commands.Context, mode: Optional[str] = None) -> None:
        if not ctx.guild:
            return
        currently_enabled = await self.db.is_247_enabled(ctx.guild.id)
        action = (mode or "").strip().lower()

        if action in ("disable", "off", "false", "0") or (not action and currently_enabled):
            await self.db.disable_247(ctx.guild.id)
            await ctx.send(
                view=CV2(
                    f"{CHECK_MARK} 24/7 Mode Disabled",
                    "The bot will now automatically disconnect when the queue finishes or everyone leaves.",
                )
            )
            return

        if not ctx.author.voice or not ctx.author.voice.channel:
            await ctx.send(view=CV2(f"{WARNING} Join the voice channel you want 24/7 mode enabled in!"))
            return

        vc = ctx.author.voice.channel
        player: Optional[wavelink.Player] = ctx.voice_client  # type: ignore[assignment]
        if not player:
            try:
                player = await vc.connect(cls=wavelink.Player)
                player.ctx = ctx
            except Exception as exc:
                await ctx.send(view=CV2(f"{CROSS} Could not join {vc.mention}: `{exc}`"))
                return

        await self.db.set_247(ctx.guild.id, vc.id, ctx.channel.id)
        await ctx.send(
            view=CV2(
                f"{ZSAFE} 24/7 Mode Enabled",
                f"{CHANNEL} **Voice Channel:** {vc.mention}\n"
                f"{CHANNEL} **Text Channel:** {ctx.channel.mention}\n"
                f"{ZARROW} {BRAND_NAME} will stay connected 24/7 until disabled!",
            )
        )

    @commands.command(
        name="source",
        aliases=["musicsource"],
        help="Set your preferred music search engine (YouTube Music, Spotify, SoundCloud, JioSaavn, etc.).",
    )
    @blacklist_check()
    @ignore_check()
    async def source(self, ctx: commands.Context, source: Optional[str] = None) -> None:
        if source:
            key = source.strip().lower()
            if key not in SOURCE_OPTIONS:
                valid = ", ".join(f"`{k}`" for k in SOURCE_OPTIONS)
                await ctx.send(view=CV2(f"{CROSS} Invalid Source", f"Valid sources: {valid}"))
                return
            await self.db.set_source(ctx.author.id, key)
            await ctx.send(
                view=CV2(
                    f"{CHECK_MARK} Music Source Updated",
                    f"Your preferred music source has been set to **{SOURCE_OPTIONS[key]}** (`{key}`).",
                )
            )
            return

        current = await self.db.get_source(ctx.author.id)
        await ctx.send(view=SourceSelectView(self, ctx.author.id, current))

    # =======================================================================
    # PRO PLAYBACK & QUEUE MANAGEMENT
    # =======================================================================

    @commands.command(
        name="previous",
        aliases=["prev", "back"],
        help="Play the previously played track.",
    )
    @blacklist_check()
    @ignore_check()
    async def previous(self, ctx: commands.Context) -> None:
        player, err = self._require_player(ctx, same_vc=True)
        if err or not player:
            await ctx.send(view=CV2(f"{CROSS} {err}"))
            return

        dq = self.history.get(ctx.guild.id)
        if not dq or len(dq) < 2:
            await ctx.send(view=CV2(f"{WARNING} No previous track in history yet."))
            return

        # dq[0] is current; dq[1] is previous
        prev_track = dq[1]
        if player.current:
            player.queue.put_at(0, player.current)
        await player.play(prev_track)
        await ctx.send(
            view=CV2(f"{ZBACK} Playing Previous Track", f"Now playing **[{prev_track.title}]({prev_track.uri})**.")
        )

    @commands.command(
        name="history",
        aliases=["mhistory"],
        help="Show the recently played tracks in this server.",
    )
    @blacklist_check()
    @ignore_check()
    async def music_history(self, ctx: commands.Context) -> None:
        if not ctx.guild:
            return
        dq = list(self.history.get(ctx.guild.id, []))
        if not dq:
            await ctx.send(view=CV2(f"{INFO} Playback History", "No tracks have been played in this session yet."))
            return

        lines = [
            f"`{i}.` [{t.title[:45]}]({t.uri}) — *{clean_author_name(t.author)[:25]}* (`{format_duration(t.length)}`)"
            for i, t in enumerate(dq[:15], start=1)
        ]
        await ctx.send(
            view=CV2(
                f"{MUSIC} Recently Played ({len(dq)} tracks)",
                "\n".join(lines),
            )
        )

    @commands.command(
        name="forward",
        aliases=["fwd"],
        help="Fast-forward the current track by a number of seconds (default 10s).",
    )
    @blacklist_check()
    @ignore_check()
    async def forward(self, ctx: commands.Context, seconds: int = 10) -> None:
        player, err = self._require_player(ctx, same_vc=True)
        if err or not player or not player.current:
            await ctx.send(view=CV2(f"{CROSS} {err or 'No track is playing.'}"))
            return
        if seconds <= 0:
            await ctx.send(view=CV2(f"{CROSS} Seconds must be greater than 0."))
            return
        duration = getattr(player.current, "length", 0) or 0
        target = min(duration - 1000, (player.position or 0) + seconds * 1000) if duration else (player.position or 0) + seconds * 1000
        await player.seek(max(0, target))
        await ctx.send(
            view=CV2(
                f"{FORWARD} Fast-Forwarded +{seconds}s",
                f"Position: `{format_duration(target)}` / `{format_duration(duration)}`\n{build_progress_bar(target, duration)}",
            )
        )

    @commands.command(
        name="rewind",
        aliases=["rwd"],
        help="Rewind the current track by a number of seconds (default 10s).",
    )
    @blacklist_check()
    @ignore_check()
    async def rewind(self, ctx: commands.Context, seconds: int = 10) -> None:
        player, err = self._require_player(ctx, same_vc=True)
        if err or not player or not player.current:
            await ctx.send(view=CV2(f"{CROSS} {err or 'No track is playing.'}"))
            return
        if seconds <= 0:
            await ctx.send(view=CV2(f"{CROSS} Seconds must be greater than 0."))
            return
        duration = getattr(player.current, "length", 0) or 0
        target = max(0, (player.position or 0) - seconds * 1000)
        await player.seek(target)
        await ctx.send(
            view=CV2(
                f"{REWIND} Rewound -{seconds}s",
                f"Position: `{format_duration(target)}` / `{format_duration(duration)}`\n{build_progress_bar(target, duration)}",
            )
        )

    @commands.command(
        name="forceskip",
        aliases=["fskip", "fs"],
        help="Force-skip the current track immediately.",
    )
    @blacklist_check()
    @ignore_check()
    async def forceskip(self, ctx: commands.Context) -> None:
        player, err = self._require_player(ctx, same_vc=True)
        if err or not player or not player.current:
            await ctx.send(view=CV2(f"{CROSS} {err or 'Nothing is currently playing.'}"))
            return
        skipped = player.current
        await player.skip(force=True)
        await ctx.send(view=CV2(f"{SKIP} Force Skipped", f"Skipped **{skipped.title}**."))

    @commands.command(
        name="skipto",
        aliases=["jump"],
        help="Jump directly to a specific track position in the queue.",
    )
    @blacklist_check()
    @ignore_check()
    async def skipto(self, ctx: commands.Context, position: int) -> None:
        player, err = self._require_player(ctx, same_vc=True)
        if err or not player:
            await ctx.send(view=CV2(f"{CROSS} {err}"))
            return
        q_len = len(player.queue)
        if position < 1 or position > q_len:
            await ctx.send(view=CV2(f"{CROSS} Invalid Position", f"Choose a queue number between **1** and **{q_len}**."))
            return
        for _ in range(position - 1):
            player.queue.get()
        next_track = player.queue.get()
        await player.play(next_track)
        await ctx.send(
            view=CV2(f"{CHECK_MARK} Jumped to #{position}", f"Now playing **[{next_track.title}]({next_track.uri})**.")
        )

    @commands.command(
        name="move",
        aliases=["qmove", "mv"],
        help="Move a queued track from one position to another.",
    )
    @blacklist_check()
    @ignore_check()
    async def move_track(self, ctx: commands.Context, from_pos: int, to_pos: int) -> None:
        player, err = self._require_player(ctx, same_vc=True)
        if err or not player:
            await ctx.send(view=CV2(f"{CROSS} {err}"))
            return
        items = list(player.queue)
        if not (1 <= from_pos <= len(items)) or not (1 <= to_pos <= len(items)):
            await ctx.send(view=CV2(f"{CROSS} Invalid Positions", f"Positions must be between **1** and **{len(items)}**."))
            return
        track = items.pop(from_pos - 1)
        items.insert(to_pos - 1, track)
        player.queue.clear()
        for t in items:
            player.queue.put(t)
        await ctx.send(
            view=CV2(f"{CHECK_MARK} Track Moved", f"Moved **{track.title}** from `#{from_pos}` → `#{to_pos}`.")
        )

    @commands.command(
        name="remove",
        aliases=["qremove"],
        help="Remove a track at a specific position from the queue.",
    )
    @blacklist_check()
    @ignore_check()
    async def remove_track(self, ctx: commands.Context, position: int) -> None:
        player, err = self._require_player(ctx, same_vc=True)
        if err or not player:
            await ctx.send(view=CV2(f"{CROSS} {err}"))
            return
        items = list(player.queue)
        if not (1 <= position <= len(items)):
            await ctx.send(view=CV2(f"{CROSS} Invalid Position", f"Choose a number between **1** and **{len(items)}**."))
            return
        removed = items.pop(position - 1)
        player.queue.clear()
        for t in items:
            player.queue.put(t)
        await ctx.send(
            view=CV2(f"{CHECK_MARK} Track Removed", f"Removed `#{position}` **{removed.title}** from the queue.")
        )

    @commands.command(
        name="leavecleanup",
        aliases=["lc"],
        help="Remove queued tracks requested by users who have left the voice channel.",
    )
    @blacklist_check()
    @ignore_check()
    async def leavecleanup(self, ctx: commands.Context) -> None:
        player, err = self._require_player(ctx, same_vc=True)
        if err or not player:
            await ctx.send(view=CV2(f"{CROSS} {err}"))
            return
        vc_member_ids = {m.id for m in player.channel.members}
        items = list(player.queue)
        kept: List[wavelink.Playable] = []
        removed = 0
        for t in items:
            extras = dict(getattr(t, "extras", {}) or {})
            req_id = extras.get("requester_id")
            if req_id and req_id not in vc_member_ids:
                removed += 1
            else:
                kept.append(t)
        player.queue.clear()
        for t in kept:
            player.queue.put(t)
        await ctx.send(
            view=CV2(
                f"{CHECK_MARK} Queue Cleaned Up",
                f"Removed **{removed}** track(s) requested by members who left the voice channel.",
            )
        )

    @commands.command(
        name="grab",
        aliases=["save"],
        help="Send the currently playing track details & link straight to your DMs.",
    )
    @blacklist_check()
    @ignore_check()
    async def grab(self, ctx: commands.Context) -> None:
        player, err = self._require_player(ctx, same_vc=False)
        if err or not player or not player.current:
            await ctx.send(view=CV2(f"{WARNING} Nothing is currently playing."))
            return

        track = player.current
        pos = player.position or 0
        dur = getattr(track, "length", 0) or 0
        bar = build_progress_bar(pos, dur, size=15)

        dm_view = ui.LayoutView(timeout=None)
        header = ui.TextDisplay(
            f"### {MUSIC} Saved Track\n"
            f"**[{track.title}]({track.uri})**\n"
            f"{ZARROW} **Artist:** `{clean_author_name(track.author)}`\n"
            f"{ZARROW} **Duration:** `{format_duration(pos)} / {format_duration(dur)}`\n"
            f"{bar}\n"
            f"{ZARROW} **Server:** `{ctx.guild.name if ctx.guild else 'Unknown'}`"
        )
        artwork = getattr(track, "artwork", None)
        if artwork:
            body_item: ui.Item = ui.Section(header, accessory=ui.Thumbnail(artwork))
        else:
            body_item = header

        dm_view.add_item(
            build_container(
                body_item,
                ui.Separator(visible=True),
                ui.TextDisplay(f"-# Grabbed via {BRAND_NAME}"),
                accent_color=0x57F287,
            )
        )
        try:
            await ctx.author.send(view=dm_view)
            await ctx.send(
                view=CV2(f"{CHECK_MARK} Track Grabbed!", f"Sent **{track.title}** to your DMs!"),
                ephemeral=bool(ctx.interaction),
            )
        except discord.Forbidden:
            await ctx.send(
                view=CV2(f"{CROSS} DMs Closed", "Please enable Direct Messages from server members so I can send you the track!"),
                ephemeral=bool(ctx.interaction),
            )

    @commands.command(
        name="sleep",
        aliases=["sleeptimer"],
        help="Set a sleep timer (e.g. 30m, 1h, 45m) or 'cancel' to disconnect automatically.",
    )
    @blacklist_check()
    @ignore_check()
    async def sleep_timer(self, ctx: commands.Context, duration: str) -> None:
        player, err = self._require_player(ctx, same_vc=True)
        if err or not player:
            await ctx.send(view=CV2(f"{CROSS} {err}"))
            return

        guild_id = ctx.guild.id
        if duration.strip().lower() in ("cancel", "stop", "off", "clear"):
            existing = self.sleep_tasks.pop(guild_id, None)
            if not existing:
                await ctx.send(view=CV2(f"{INFO} No active sleep timer for this server."))
                return
            existing[0].cancel()
            await ctx.send(view=CV2(f"{CHECK_MARK} Sleep Timer Cancelled"))
            return

        mins = parse_duration_minutes(duration)
        if not mins:
            await ctx.send(
                view=CV2(
                    f"{CROSS} Invalid Duration",
                    "Use formats like `15m`, `30m`, `1h`, or `1h30m` (between **1** and **180** minutes).",
                )
            )
            return

        old = self.sleep_tasks.pop(guild_id, None)
        if old:
            old[0].cancel()

        end_ts = int((datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(minutes=mins)).timestamp())

        async def _timer() -> None:
            try:
                await asyncio.sleep(mins * 60)
                self.sleep_tasks.pop(guild_id, None)
                current_player: Optional[wavelink.Player] = ctx.guild.voice_client if ctx.guild else None  # type: ignore[assignment]
                if current_player:
                    await current_player.disconnect()
                    try:
                        await ctx.channel.send(
                            view=CV2(
                                f"{INFO} Sleep Timer Ended",
                                f"Stopped playback and disconnected after `{mins}m`. Sweet dreams!",
                            )
                        )
                    except Exception:
                        pass
            except asyncio.CancelledError:
                return

        task = asyncio.create_task(_timer())
        self.sleep_tasks[guild_id] = (task, end_ts, ctx.author.id)
        await ctx.send(
            view=CV2(
                f"{TIMER} Sleep Timer Set",
                f"{ZARROW} **Duration:** `{mins}m`\n"
                f"{ZARROW} **Ends:** <t:{end_ts}:R> (<t:{end_ts}:t>)\n"
                f"{ZARROW} Use `/groove sleep cancel` anytime to abort.",
            )
        )

    @commands.command(
        name="speed",
        aliases=["tempo"],
        help="Adjust playback speed between 0.25x and 3.0x (leave empty to inspect).",
    )
    @blacklist_check()
    @ignore_check()
    async def speed(self, ctx: commands.Context, speed: Optional[float] = None) -> None:
        player, err = self._require_player(ctx, same_vc=True)
        if err or not player or not player.current:
            await ctx.send(view=CV2(f"{WARNING} Play a song first to adjust playback speed."))
            return

        if speed is None:
            cur = self.playback_speeds.get(ctx.guild.id, 1.0)
            await ctx.send(
                view=CV2(
                    f"{INFO} Playback Speed",
                    f"{ZARROW} **Current Speed:** `{cur:.2f}x`\n{ZARROW} **Valid Range:** `0.25x – 3.0x`",
                )
            )
            return

        if not (0.25 <= speed <= 3.0):
            await ctx.send(view=CV2(f"{CROSS} Invalid Speed", "Speed must be between **0.25** and **3.0**."))
            return

        filters = player.filters
        filters.timescale.set(speed=speed, pitch=1.0, rate=1.0)
        await player.set_filters(filters)
        self.playback_speeds[ctx.guild.id] = speed
        await ctx.send(view=CV2(f"{THUNDER} Playback Speed Updated", f"Set playback speed to **`{speed:.2f}x`**."))

    @commands.command(
        name="forcefix",
        aliases=["mfix"],
        help="Force-reset a stuck music player and reconnect cleanly to your voice channel.",
    )
    @commands.cooldown(1, 15, commands.BucketType.guild)
    @blacklist_check()
    @ignore_check()
    async def forcefix(self, ctx: commands.Context) -> None:
        if not ctx.guild or not ctx.author.voice or not ctx.author.voice.channel:
            await ctx.send(view=CV2(f"{CROSS} Voice Channel Required", "Join a voice channel before running `/forcefix`."))
            return

        vc = ctx.author.voice.channel
        old_player: Optional[wavelink.Player] = ctx.voice_client  # type: ignore[assignment]
        saved_queue: List[wavelink.Playable] = []
        current_track: Optional[wavelink.Playable] = None

        if old_player:
            current_track = old_player.current
            saved_queue = list(old_player.queue)
            try:
                await old_player.disconnect(force=True)
            except Exception:
                pass
            await asyncio.sleep(1.0)

        try:
            new_player = await vc.connect(cls=wavelink.Player)
            new_player.ctx = ctx
            if current_track:
                await new_player.play(current_track)
            for t in saved_queue:
                await new_player.queue.put_wait(t)
            await ctx.send(
                view=CV2(
                    f"{ZWRENCH} Player Force-Fixed!",
                    f"Reconnected to {vc.mention} and restored `{len(saved_queue) + (1 if current_track else 0)}` track(s).",
                )
            )
        except Exception as exc:
            await ctx.send(view=CV2(f"{CROSS} Force-Fix Failed", f"Error reconnecting: `{exc}`"))

    # =======================================================================
    # DISCOVERY & LYRICS (lyrics, artistradio, mood, similar)
    # =======================================================================

    @commands.command(
        name="lyrics",
        aliases=["ly"],
        help="Fetch paginated & live-synced lyrics for the current song or any search query.",
    )
    @blacklist_check()
    @ignore_check()
    async def lyrics(self, ctx: commands.Context, *, query: Optional[str] = None) -> None:
        if ctx.interaction:
            await ctx.defer()

        player: Optional[wavelink.Player] = ctx.voice_client  # type: ignore[assignment]
        if query:
            search_title = query
            search_artist = ""
            live_player = None
        elif player and player.current:
            search_title = player.current.title
            search_artist = clean_author_name(player.current.author)
            live_player = player
        else:
            await ctx.send(view=CV2(f"{WARNING} Provide a song name or play a track first!"))
            return

        result = await fetch_lyrics_multi(search_title, search_artist)
        if not result or not result.get("lyrics"):
            await ctx.send(
                view=CV2(
                    f"{CROSS} Lyrics Not Found",
                    f"No lyrics were found for **`{search_title}`**.",
                )
            )
            return

        synced = parse_synced_lyrics(result.get("synced"))
        view = LyricsInteractiveView(
            ctx=ctx,
            title=result["title"],
            artist=result["artist"] or "Unknown Artist",
            source=result["source"],
            plain_lyrics=result["lyrics"],
            synced_lines=synced,
            player=live_player,
        )
        msg = await ctx.send(view=view)
        view.message = msg

    @commands.command(
        name="artistradio",
        aliases=["radio"],
        help="Start a radio station based on an artist and similar artists.",
    )
    @blacklist_check()
    @ignore_check()
    async def artistradio(self, ctx: commands.Context, *, artist: str) -> None:
        if ctx.interaction:
            await ctx.defer()
        player = await self._ensure_player(ctx)
        if not player:
            return

        similar_artists = await fetch_lastfm_similar_artists(artist, limit=6)
        search_targets = [f"{artist} top songs"] + [f"{a} hit song" for a in similar_artists[:5]]

        queued = 0
        seen_uris = set()
        for q in search_targets:
            if queued >= 10:
                break
            try:
                res = await self._search_with_user_source(ctx.author.id, q)
                tracks = list(res.tracks) if isinstance(res, wavelink.Playlist) else list(res or [])
                take = 4 if len(search_targets) == 1 else 2
                for t in tracks[:take]:
                    if t.uri in seen_uris:
                        continue
                    seen_uris.add(t.uri)
                    t.extras = {"requester_id": ctx.author.id}
                    await player.queue.put_wait(t)
                    queued += 1
                    if queued >= 10:
                        break
            except Exception:
                continue

        if queued == 0:
            await ctx.send(view=CV2(f"{CROSS} Radio Failed", f"Could not find tracks for artist **{artist}**."))
            return

        if not player.playing and not player.queue.is_empty:
            await player.play(await player.queue.get_wait())

        extra = f"\n{ZARROW} **Similar Artists:** {', '.join(similar_artists[:5])}" if similar_artists else ""
        await ctx.send(
            view=CV2(
                f"{SPARKLES} Artist Radio Started — {artist}",
                f"{ZPLUS} Queued **{queued}** tracks inspired by **{artist}**!{extra}",
            )
        )

    @commands.command(
        name="mood",
        aliases=["vibe", "genre"],
        help="Launch an interactive Region & Mood music station.",
    )
    @blacklist_check()
    @ignore_check()
    async def mood(self, ctx: commands.Context) -> None:
        if not ctx.author.voice or not ctx.author.voice.channel:
            await ctx.send(view=CV2(f"{WARNING} Join a voice channel first to start a mood station!"))
            return
        await ctx.send(view=MoodStationView(self, ctx))

    @commands.command(
        name="similar",
        aliases=["sim", "related"],
        help="Discover tracks similar to the currently playing song and add them to the queue.",
    )
    @blacklist_check()
    @ignore_check()
    async def similar(self, ctx: commands.Context) -> None:
        if ctx.interaction:
            await ctx.defer()
        player, err = self._require_player(ctx, same_vc=True)
        if err or not player or not player.current:
            await ctx.send(view=CV2(f"{WARNING} Play a song first to find similar tracks."))
            return

        current = player.current
        query = f"{current.title} {clean_author_name(current.author)}"
        results = await self._search_with_user_source(ctx.author.id, query)
        raw = list(results.tracks) if isinstance(results, wavelink.Playlist) else list(results or [])
        filtered = [t for t in raw if t.uri != current.uri][:5]
        if not filtered:
            await ctx.send(view=CV2(f"{CROSS} No similar tracks found right now."))
            return
        await ctx.send(view=SimilarTracksView(self, ctx, filtered))



    # =======================================================================
    # UNIFIED /groove SLASH COMMAND HUB (1 global slash slot, 24 subcommands)
    # =======================================================================

    @commands.hybrid_group(
        name="groove",
        invoke_without_command=True,
        help="Groove Music Suite hub: liked songs, 24/7, source, lyrics, mood, radio & pro controls.",
    )
    @blacklist_check()
    @ignore_check()
    async def groove_hub(self, ctx: commands.Context) -> None:
        await ctx.send(
            view=CV2(
                f"{MUSIC} {BRAND_NAME} Groove Music Suite",
                f"{ZARROW} **Favourites:** `/groove like`, `/groove likeall`, `/groove liked`, `/groove playliked`, `/groove unlike`\n"
                f"{ZARROW} **Config:** `/groove 247`, `/groove source`\n"
                f"{ZARROW} **Discovery & Lyrics:** `/groove lyrics`, `/groove artistradio`, `/groove mood`, `/groove similar`\n"
                f"{ZARROW} **Pro Controls:** `/groove previous`, `/groove history`, `/groove forward`, `/groove rewind`, `/groove forceskip`, `/groove skipto`, `/groove move`, `/groove remove`, `/groove leavecleanup`, `/groove grab`, `/groove sleep`, `/groove speed`, `/groove forcefix`\n"
                f"-# All 24 commands also work directly with your server prefix (e.g. `lyrics`, `mood`, `247`, `like`).",
            )
        )

    @groove_hub.command(name="like", help="Save the currently playing song to your Liked Songs.")
    @blacklist_check()
    @ignore_check()
    async def groove_like(self, ctx: commands.Context) -> None:
        await self.like.callback(self, ctx)

    @groove_hub.command(name="likeall", help="Save the current song and entire queue to your Liked Songs.")
    @blacklist_check()
    @ignore_check()
    async def groove_likeall(self, ctx: commands.Context) -> None:
        await self.likeall.callback(self, ctx)

    @groove_hub.command(name="liked", help="Browse your saved Liked Songs with Play & Shuffle buttons.")
    @blacklist_check()
    @ignore_check()
    async def groove_liked(self, ctx: commands.Context) -> None:
        await self.showliked.callback(self, ctx)

    @groove_hub.command(name="playliked", help="Queue all of your Liked Songs (optionally shuffled).")
    @app_commands.describe(shuffle="Shuffle your liked songs before queuing")
    @blacklist_check()
    @ignore_check()
    async def groove_playliked(self, ctx: commands.Context, shuffle: bool = False) -> None:
        await self.playliked.callback(self, ctx, shuffle=shuffle)

    @groove_hub.command(name="unlike", help="Interactively remove songs from your Liked Songs.")
    @blacklist_check()
    @ignore_check()
    async def groove_unlike(self, ctx: commands.Context) -> None:
        await self.unlike.callback(self, ctx)

    @groove_hub.command(name="247", help="Toggle 24/7 mode so the bot stays connected to your voice channel.")
    @app_commands.describe(mode="enable, disable, or leave blank to toggle")
    @commands.has_permissions(manage_guild=True)
    @blacklist_check()
    @ignore_check()
    async def groove_247(self, ctx: commands.Context, mode: Optional[str] = None) -> None:
        await self.mode_247.callback(self, ctx, mode=mode)

    @groove_hub.command(name="source", help="Set your preferred music search engine.")
    @app_commands.describe(source="Preferred search engine")
    @app_commands.choices(
        source=[app_commands.Choice(name=label, value=key) for key, label in SOURCE_OPTIONS.items()]
    )
    @blacklist_check()
    @ignore_check()
    async def groove_source(self, ctx: commands.Context, source: Optional[str] = None) -> None:
        await self.source.callback(self, ctx, source=source)

    @groove_hub.command(name="previous", help="Play the previously played track.")
    @blacklist_check()
    @ignore_check()
    async def groove_previous(self, ctx: commands.Context) -> None:
        await self.previous.callback(self, ctx)

    @groove_hub.command(name="history", help="Show the recently played tracks in this server.")
    @blacklist_check()
    @ignore_check()
    async def groove_history(self, ctx: commands.Context) -> None:
        await self.music_history.callback(self, ctx)

    @groove_hub.command(name="forward", help="Fast-forward the current track by N seconds (default 10s).")
    @app_commands.describe(seconds="Seconds to fast-forward (default 10)")
    @blacklist_check()
    @ignore_check()
    async def groove_forward(self, ctx: commands.Context, seconds: int = 10) -> None:
        await self.forward.callback(self, ctx, seconds=seconds)

    @groove_hub.command(name="rewind", help="Rewind the current track by N seconds (default 10s).")
    @app_commands.describe(seconds="Seconds to rewind (default 10)")
    @blacklist_check()
    @ignore_check()
    async def groove_rewind(self, ctx: commands.Context, seconds: int = 10) -> None:
        await self.rewind.callback(self, ctx, seconds=seconds)

    @groove_hub.command(name="forceskip", help="Force-skip the current track immediately.")
    @blacklist_check()
    @ignore_check()
    async def groove_forceskip(self, ctx: commands.Context) -> None:
        await self.forceskip.callback(self, ctx)

    @groove_hub.command(name="skipto", help="Jump directly to a specific track position in the queue.")
    @app_commands.describe(position="1-based position in the queue")
    @blacklist_check()
    @ignore_check()
    async def groove_skipto(self, ctx: commands.Context, position: int) -> None:
        await self.skipto.callback(self, ctx, position=position)

    @groove_hub.command(name="move", help="Move a queued track from one position to another.")
    @app_commands.describe(from_pos="Current 1-based queue position", to_pos="Target 1-based queue position")
    @blacklist_check()
    @ignore_check()
    async def groove_move(self, ctx: commands.Context, from_pos: int, to_pos: int) -> None:
        await self.move_track.callback(self, ctx, from_pos=from_pos, to_pos=to_pos)

    @groove_hub.command(name="remove", help="Remove a track at a specific position from the queue.")
    @app_commands.describe(position="1-based position of the track to remove")
    @blacklist_check()
    @ignore_check()
    async def groove_remove(self, ctx: commands.Context, position: int) -> None:
        await self.remove_track.callback(self, ctx, position=position)

    @groove_hub.command(name="leavecleanup", help="Remove queued tracks requested by users who left the VC.")
    @blacklist_check()
    @ignore_check()
    async def groove_leavecleanup(self, ctx: commands.Context) -> None:
        await self.leavecleanup.callback(self, ctx)

    @groove_hub.command(name="grab", help="Send the currently playing track details & link to your DMs.")
    @blacklist_check()
    @ignore_check()
    async def groove_grab(self, ctx: commands.Context) -> None:
        await self.grab.callback(self, ctx)

    @groove_hub.command(name="sleep", help="Set a sleep timer (e.g. 30m, 1h) or cancel to disconnect automatically.")
    @app_commands.describe(duration="Duration like 30m, 1h, 45m (1-180 min) or cancel")
    @blacklist_check()
    @ignore_check()
    async def groove_sleep(self, ctx: commands.Context, duration: str) -> None:
        await self.sleep_timer.callback(self, ctx, duration=duration)

    @groove_hub.command(name="speed", help="Adjust playback speed between 0.25x and 3.0x.")
    @app_commands.describe(speed="Playback speed multiplier (0.25 - 3.0)")
    @blacklist_check()
    @ignore_check()
    async def groove_speed(self, ctx: commands.Context, speed: Optional[float] = None) -> None:
        await self.speed.callback(self, ctx, speed=speed)

    @groove_hub.command(name="forcefix", help="Force-reset a stuck music player and reconnect cleanly.")
    @blacklist_check()
    @ignore_check()
    async def groove_forcefix(self, ctx: commands.Context) -> None:
        await self.forcefix.callback(self, ctx)

    @groove_hub.command(name="lyrics", help="Fetch paginated & live-synced lyrics for the current song or query.")
    @app_commands.describe(query="Optional song name (defaults to currently playing track)")
    @blacklist_check()
    @ignore_check()
    async def groove_lyrics(self, ctx: commands.Context, *, query: Optional[str] = None) -> None:
        await self.lyrics.callback(self, ctx, query=query)

    @groove_hub.command(name="artistradio", help="Start a radio station based on an artist and similar artists.")
    @app_commands.describe(artist="Artist name to build a radio station around")
    @blacklist_check()
    @ignore_check()
    async def groove_artistradio(self, ctx: commands.Context, *, artist: str) -> None:
        await self.artistradio.callback(self, ctx, artist=artist)

    @groove_hub.command(name="mood", help="Launch an interactive Region & Mood music station.")
    @blacklist_check()
    @ignore_check()
    async def groove_mood(self, ctx: commands.Context) -> None:
        await self.mood.callback(self, ctx)

    @groove_hub.command(name="similar", help="Discover tracks similar to the currently playing song.")
    @blacklist_check()
    @ignore_check()
    async def groove_similar(self, ctx: commands.Context) -> None:
        await self.similar.callback(self, ctx)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(GrooveMusic(bot))
