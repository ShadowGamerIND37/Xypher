"""
Comprehensive unit tests for the ported Feedback System (bot/cogs/commands/feedback.py),
Groove Music Suite (bot/cogs/commands/groove_music.py), and upgraded Audio Filter Studio
(bot/cogs/commands/filters.py).
"""

from __future__ import annotations

import ast
import glob
import importlib.util
import os
import sys
import types
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import discord
import pytest

# Ensure `bot/` is on sys.path (matching runtime layout where `utils.*` imports from `bot/utils`)
BOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "bot"))
if BOT_DIR not in sys.path:
    sys.path.insert(0, BOT_DIR)


def _load_module_direct(mod_name: str, rel_path: str):
    """Load a cog module directly without triggering bot/cogs/__init__.py's full-bot imports."""
    full_path = os.path.join(BOT_DIR, rel_path)
    spec = importlib.util.spec_from_file_location(mod_name, full_path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[mod_name] = mod
    spec.loader.exec_module(mod)
    return mod


def _install_test_stubs() -> None:
    """Install lightweight stubs for bot-only dependencies absent from the minimal test venv."""
    if "utils.Tools" not in sys.modules:
        tools_mod = types.ModuleType("utils.Tools")

        def _noop_check():
            def _dec(fn):
                return fn
            return _dec

        tools_mod.blacklist_check = _noop_check  # type: ignore[attr-defined]
        tools_mod.ignore_check = _noop_check  # type: ignore[attr-defined]
        sys.modules["utils.Tools"] = tools_mod

    if "wavelink" in sys.modules:
        return

    wl = types.ModuleType("wavelink")

    class _Setter:
        def __init__(self) -> None:
            self.payload = None

        def set(self, **kwargs):
            self.payload = kwargs
            return self

    class _Filters:
        def __init__(self) -> None:
            self.timescale = _Setter()
            self.equalizer = _Setter()
            self.karaoke = _Setter()
            self.tremolo = _Setter()
            self.vibrato = _Setter()
            self.rotation = _Setter()
            self.distortion = _Setter()
            self.channel_mix = _Setter()
            self.low_pass = _Setter()

    class _Player:
        pass

    class _Playable:
        @staticmethod
        async def search(query):
            return []

    class _Playlist:
        tracks = []

    class _TrackStartEventPayload:
        pass

    wl.Filters = _Filters  # type: ignore[attr-defined]
    wl.Player = _Player  # type: ignore[attr-defined]
    wl.Playable = _Playable  # type: ignore[attr-defined]
    wl.Playlist = _Playlist  # type: ignore[attr-defined]
    wl.TrackStartEventPayload = _TrackStartEventPayload  # type: ignore[attr-defined]
    sys.modules["wavelink"] = wl


_install_test_stubs()

_feedback_mod = _load_module_direct("xypher_test_feedback", os.path.join("cogs", "commands", "feedback.py"))
_filters_mod = _load_module_direct("xypher_test_filters", os.path.join("cogs", "commands", "filters.py"))
_groove_mod = _load_module_direct("xypher_test_groove", os.path.join("cogs", "commands", "groove_music.py"))

COLOR_AVERAGE = _feedback_mod.COLOR_AVERAGE
COLOR_EXCELLENT = _feedback_mod.COLOR_EXCELLENT
COLOR_POOR = _feedback_mod.COLOR_POOR
FeedbackCog = _feedback_mod.FeedbackCog
FeedbackDatabase = _feedback_mod.FeedbackDatabase
PendingImageSubmission = _feedback_mod.PendingImageSubmission
build_feedback_card_view = _feedback_mod.build_feedback_card_view
build_feedback_panel_view = _feedback_mod.build_feedback_panel_view
format_stars = _feedback_mod.format_stars
is_image_attachment = _feedback_mod.is_image_attachment
is_valid_image_url = _feedback_mod.is_valid_image_url
rating_color = _feedback_mod.rating_color
rating_label = _feedback_mod.rating_label

FILTER_PRESETS = _filters_mod.FILTER_PRESETS
build_wavelink_filters = _filters_mod.build_wavelink_filters

GrooveMusicDB = _groove_mod.GrooveMusicDB
MOOD_REGIONS = _groove_mod.MOOD_REGIONS
MOOD_SEARCH_MAP = _groove_mod.MOOD_SEARCH_MAP
MOOD_VIBES = _groove_mod.MOOD_VIBES
SOURCE_OPTIONS = _groove_mod.SOURCE_OPTIONS
build_progress_bar = _groove_mod.build_progress_bar
clean_author_name = _groove_mod.clean_author_name
format_duration = _groove_mod.format_duration
format_search_query = _groove_mod.format_search_query
get_current_lyric_index = _groove_mod.get_current_lyric_index
paginate_lyrics = _groove_mod.paginate_lyrics
parse_duration_minutes = _groove_mod.parse_duration_minutes
parse_synced_lyrics = _groove_mod.parse_synced_lyrics


# ---------------------------------------------------------------------------
# Feedback System Tests
# ---------------------------------------------------------------------------


def test_feedback_formatting_and_validation():
    assert rating_color(5) == COLOR_EXCELLENT
    assert rating_color(4) == COLOR_EXCELLENT
    assert rating_color(3) == COLOR_AVERAGE
    assert rating_color(2) == COLOR_POOR
    assert rating_color(1) == COLOR_POOR

    star = _feedback_mod.STAR
    empty = _feedback_mod.ZCIRCLE
    assert format_stars(5) == star * 5
    assert format_stars(3) == (star * 3) + (empty * 2)
    assert format_stars(1) == star + (empty * 4)
    assert format_stars(99) == star * 5
    assert format_stars(0) == star + (empty * 4)

    assert rating_label(5) == "Outstanding"
    assert rating_label(1) == "Needs Work"

    assert is_valid_image_url("https://cdn.discordapp.com/attachments/1/2/test.png")
    assert is_valid_image_url("http://example.com/img.jpg")
    assert not is_valid_image_url("ftp://example.com/img.jpg")
    assert not is_valid_image_url("not-a-url")
    assert not is_valid_image_url("")

    att_png = SimpleNamespace(content_type="image/png", filename="shot.png")
    att_ext = SimpleNamespace(content_type=None, filename="pic.WEBP")
    att_txt = SimpleNamespace(content_type="text/plain", filename="notes.txt")
    assert is_image_attachment(att_png)
    assert is_image_attachment(att_ext)
    assert not is_image_attachment(att_txt)


@pytest.mark.asyncio
async def test_feedback_database_crud_and_stats(tmp_path):
    db = FeedbackDatabase(db_path=str(tmp_path / "feedback.db"))
    await db.initialize()

    assert await db.get_channel(1001) is None
    await db.set_channel(1001, 2002)
    assert await db.get_channel(1001) == 2002

    # Update channel
    await db.set_channel(1001, 3003)
    assert await db.get_channel(1001) == 3003

    # Add reviews and check analytics
    await db.add_review(1001, 10, "Alice", 5, "Super fast bot!", "https://example.com/a.png")
    await db.add_review(1001, 11, "Bob", 3, "Good overall.", None)
    await db.add_review(1001, 12, "Cara", 4, "Really clean UI.", None)

    stats = await db.get_stats(1001)
    assert stats["total"] == 3
    assert stats["average"] == 4.0
    assert stats["distribution"] == {1: 0, 2: 0, 3: 1, 4: 1, 5: 1}
    assert len(stats["recent"]) == 3
    assert stats["recent"][0][0] == "Cara"

    assert await db.delete_channel(1001) is True
    assert await db.delete_channel(1001) is False
    assert await db.get_channel(1001) is None


@pytest.mark.asyncio
async def test_feedback_cv2_views_structure():
    fake_bot = MagicMock()
    cog = FeedbackCog(fake_bot)

    panel_view = build_feedback_panel_view(cog)
    assert isinstance(panel_view, discord.ui.LayoutView)
    assert panel_view.timeout is None
    # Verify persistent button custom_id is present inside container tree
    raw_tree = panel_view.to_components()
    assert "xypher:open_feedback_modal" in str(raw_tree)

    fake_user = SimpleNamespace(
        id=424242,
        name="tester",
        mention="<@424242>",
        display_avatar=SimpleNamespace(url="https://cdn.discordapp.com/embed/avatars/0.png"),
    )
    card_view = build_feedback_card_view(
        cog,
        fake_user,
        rating=5,
        review="Best bot ever!",
        image_url="https://example.com/proof.png",
    )
    assert isinstance(card_view, discord.ui.LayoutView)
    card_raw = str(card_view.to_components())
    assert "Best bot ever!" in card_raw
    assert "https://example.com/proof.png" in card_raw
    assert "xypher:open_feedback_modal" in card_raw


@pytest.mark.asyncio
async def test_feedback_cog_screenshot_upload_flow(tmp_path):
    fake_bot = MagicMock()
    fake_channel = MagicMock(spec=discord.TextChannel)
    fake_channel.mention = "#reviews"
    fake_channel.send = AsyncMock()

    fake_guild = MagicMock()
    fake_guild.get_channel.return_value = fake_channel
    fake_bot.get_guild.return_value = fake_guild

    fake_user = SimpleNamespace(
        id=777,
        name="reviewer",
        mention="<@777>",
        display_avatar=SimpleNamespace(url="https://cdn.discordapp.com/embed/avatars/1.png"),
    )
    fake_bot.get_user.return_value = fake_user

    cog = FeedbackCog(fake_bot)
    cog.db = FeedbackDatabase(db_path=str(tmp_path / "fb_flow.db"))
    await cog.db.set_channel(999, 555)

    # Simulate pending screenshot submission
    cog.pending_images[777] = PendingImageSubmission(
        guild_id=999,
        channel_id=888,
        user_id=777,
        rating=5,
        review="Awesome experience!",
    )

    msg = MagicMock()
    msg.author.bot = False
    msg.author.id = 777
    msg.channel.id = 888
    msg.channel.send = AsyncMock()
    msg.guild = fake_guild
    msg.delete = AsyncMock()
    msg.attachments = [
        SimpleNamespace(
            content_type="image/png",
            filename="screenshot.png",
            url="https://cdn.discordapp.com/attachments/1/2/screenshot.png",
        )
    ]

    await cog.on_message(msg)
    assert 777 not in cog.pending_images
    fake_channel.send.assert_awaited_once()
    stats = await cog.db.get_stats(999)
    assert stats["total"] == 1
    assert stats["average"] == 5.0


# ---------------------------------------------------------------------------
# Groove Music & Filter Tests
# ---------------------------------------------------------------------------


def test_groove_music_pure_helpers():
    assert format_duration(0) == "LIVE"
    assert format_duration(None) == "LIVE"
    assert format_duration(65_000) == "1:05"
    assert format_duration(3_661_000) == "1:01:01"

    slider = _groove_mod.ZCIRCLE
    bar_start = build_progress_bar(0, 100_000, size=10)
    bar_mid = build_progress_bar(50_000, 100_000, size=10)
    bar_end = build_progress_bar(100_000, 100_000, size=10)
    assert bar_start.startswith(slider) and bar_start.count("▬") == 9
    assert slider in bar_mid and bar_mid.count("▬") == 9
    assert bar_end.endswith(slider) and bar_end.count("▬") == 9

    assert parse_duration_minutes("30m") == 30
    assert parse_duration_minutes("1h") == 60
    assert parse_duration_minutes("1h30m") == 90
    assert parse_duration_minutes("45") == 45
    assert parse_duration_minutes("0m") is None
    assert parse_duration_minutes("500m") is None
    assert parse_duration_minutes("invalid") is None

    lrc = "[00:10.50] First line\n[00:25.00] Second line\n[01:02.250] Third line"
    parsed = parse_synced_lyrics(lrc)
    assert parsed == [(10_500, "First line"), (25_000, "Second line"), (62_250, "Third line")]
    assert get_current_lyric_index(parsed, 5_000) == 0
    assert get_current_lyric_index(parsed, 26_000) == 1
    assert get_current_lyric_index(parsed, 90_000) == 2

    pages = paginate_lyrics("\n".join(f"Line {i}" for i in range(32)), lines_per_page=15)
    assert len(pages) == 3

    assert clean_author_name("Arijit Singh - Topic") == "Arijit Singh"
    assert clean_author_name("") == "Unknown Artist"

    assert format_search_query("believer", "spsearch") == "spsearch:believer"
    assert format_search_query("https://youtu.be/abc", "spsearch") == "https://youtu.be/abc"
    assert format_search_query("ytsearch:believer", "spsearch") == "ytsearch:believer"

    # Mood matrix completeness
    for r_key, _, _ in MOOD_REGIONS:
        assert r_key in MOOD_SEARCH_MAP
        for m_key, _, _ in MOOD_VIBES:
            assert m_key in MOOD_SEARCH_MAP[r_key]


@pytest.mark.asyncio
async def test_groove_music_database_all_tables(tmp_path):
    db = GrooveMusicDB(db_path=str(tmp_path / "groove.db"))
    await db.initialize()

    # 24/7 mode
    assert await db.is_247_enabled(500) is False
    await db.set_247(500, voice_channel_id=600, text_channel_id=700)
    assert await db.is_247_enabled(500) is True
    cfg = await db.get_247(500)
    assert cfg == {"guild_id": 500, "voice_channel_id": 600, "text_channel_id": 700}
    assert await db.disable_247(500) is True
    assert await db.is_247_enabled(500) is False

    # User source preferences
    assert await db.get_source(1234) == "ytmsearch"
    for src in SOURCE_OPTIONS:
        await db.set_source(1234, src)
        assert await db.get_source(1234) == src
    with pytest.raises(ValueError):
        await db.set_source(1234, "invalid_engine")

    # Liked songs CRUD + deduplication
    assert await db.add_like(42, "Song A", "Artist A", "https://youtu.be/1", 180_000) is True
    assert await db.add_like(42, "Song A", "Artist A", "https://youtu.be/1", 180_000) is False  # duplicate
    assert await db.add_like(42, "Song B", "Artist B", "https://youtu.be/2", 210_000) is True

    liked = await db.get_liked(42)
    assert len(liked) == 2
    assert {t["title"] for t in liked} == {"Song A", "Song B"}

    removed = await db.remove_liked_by_ids(42, [liked[0]["id"]])
    assert removed == 1
    assert len(await db.get_liked(42)) == 1

    cleared = await db.clear_liked(42)
    assert cleared == 1
    assert await db.get_liked(42) == []


def test_groove_all_18_filter_presets():
    assert len(FILTER_PRESETS) == 18
    for key in FILTER_PRESETS:
        f = build_wavelink_filters(key)
        assert f is not None

    # Verify specific Groove presets populate expected Lavalink fields
    assert build_wavelink_filters("8d").rotation.payload == {"rotation_hz": 0.2}
    assert build_wavelink_filters("nightcore").timescale.payload == {"pitch": 1.2, "speed": 1.2, "rate": 1.0}
    assert build_wavelink_filters("daycore").timescale.payload == {"pitch": 0.85, "speed": 0.85, "rate": 1.0}
    assert build_wavelink_filters("chipmunk").timescale.payload == {"speed": 1.05, "pitch": 1.35, "rate": 1.25}
    assert build_wavelink_filters("soft").low_pass.payload == {"smoothing": 20.0}
    assert len(build_wavelink_filters("deepbass").equalizer.payload["bands"]) == 14
    assert len(build_wavelink_filters("trebleboost").equalizer.payload["bands"]) == 15

    with pytest.raises(ValueError):
        build_wavelink_filters("nonexistent_filter")


def test_no_top_level_command_collisions_for_new_cogs():
    """AST-verify that no newly added Feedback/Groove/Filter top-level commands collide with existing cogs."""
    repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    top_level: dict[str, list[str]] = {}
    for path in sorted(glob.glob(os.path.join(repo_root, "bot", "cogs", "commands", "*.py"))):
        tree = ast.parse(open(path, encoding="utf-8").read(), filename=path)
        fname = os.path.basename(path)
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                for dec in node.decorator_list:
                    if isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute):
                        if (
                            isinstance(dec.func.value, ast.Name)
                            and dec.func.value.id == "commands"
                            and dec.func.attr in ("command", "group", "hybrid_command", "hybrid_group")
                        ):
                            cname = node.name
                            aliases: list[str] = []
                            for kw in dec.keywords:
                                if kw.arg == "name" and isinstance(kw.value, ast.Constant):
                                    cname = str(kw.value.value)
                                if kw.arg == "aliases" and isinstance(kw.value, (ast.List, ast.Tuple)):
                                    for elt in kw.value.elts:
                                        if isinstance(elt, ast.Constant):
                                            aliases.append(str(elt.value))
                            for n in [cname] + aliases:
                                top_level.setdefault(n, []).append(fname)

    new_files = {"feedback.py", "groove_music.py", "filters.py"}
    collisions = {
        cmd: files
        for cmd, files in top_level.items()
        if len(files) > 1 and any(f in new_files for f in files)
    }
    assert collisions == {}, f"Top-level command collisions detected: {collisions}"


@pytest.mark.asyncio
async def test_global_slash_command_count_under_discord_100_limit(tmp_path):
    """
    Regression test for Discord's hard 100 global top-level slash command limit
    (`CommandLimitReached: maximum number of slash commands exceeded 100 globally`).
    """
    import re
    from discord.ext import commands as dpy_commands

    repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    init_path = os.path.join(repo_root, "bot", "cogs", "__init__.py")
    init_src = open(init_path, encoding="utf-8").read()

    loaded_rel: set[str] = set()
    for line in init_src.splitlines():
        s = line.strip()
        if s.startswith("#"):
            continue
        m = re.match(r"from\s+\.([a-zA-Z0-9_.]+)\s+import", s)
        if m:
            loaded_rel.add(m.group(1).replace(".", "/") + ".py")

    global_slash = []
    for rel in sorted(loaded_rel):
        full = os.path.join(repo_root, "bot", "cogs", rel)
        if not os.path.exists(full):
            continue
        tree = ast.parse(open(full, encoding="utf-8").read(), filename=full)
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                for dec in node.decorator_list:
                    if isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute):
                        obj = dec.func.value
                        attr = dec.func.attr
                        if isinstance(obj, ast.Name) and (
                            (obj.id == "commands" and attr in ("hybrid_command", "hybrid_group"))
                            or (obj.id == "app_commands" and attr == "command")
                        ):
                            global_slash.append((rel, node.name))
            elif isinstance(node, ast.ClassDef):
                for base in node.bases:
                    if isinstance(base, ast.Attribute) and base.attr == "Group":
                        global_slash.append((rel, node.name))

    assert len(global_slash) <= 100, (
        f"Global top-level slash commands ({len(global_slash)}) exceed Discord's hard limit of 100!"
    )

    # Also validate real discord.py CommandTree registration & <= 25 subcommands/group
    bot = dpy_commands.Bot(command_prefix="!", intents=discord.Intents.default())
    fb_cog = FeedbackCog(bot)
    fb_cog.db = FeedbackDatabase(db_path=str(tmp_path / "feedback_tree.db"))
    gm_cog = _groove_mod.GrooveMusic(bot)
    gm_cog.db = GrooveMusicDB(db_path=str(tmp_path / "groove_tree.db"))
    await bot.add_cog(fb_cog)
    await bot.add_cog(gm_cog)
    await bot.add_cog(_filters_mod.FilterCog(bot))

    top_cmds = {c.name: c for c in bot.tree.get_commands()}
    assert set(top_cmds.keys()) == {"feedback", "groove", "filter"}
    for name, cmd in top_cmds.items():
        payload = cmd.to_dict(bot.tree)
        assert len(payload.get("options", [])) <= 25, f"/{name} exceeds 25 subcommand options"
    assert len(top_cmds["groove"].to_dict(bot.tree)["options"]) == 24
    assert len(top_cmds["feedback"].to_dict(bot.tree)["options"]) == 5  # submit + setup + panel + stats + disable


@pytest.mark.asyncio
async def test_voice_and_level_prefix_groups_register_as_slash_groups(monkeypatch):
    """Large existing prefix groups gain slash children without consuming one slot per child."""
    import utils
    from discord.ext import commands as dpy_commands

    # The minimal test package intentionally omits utility paginators that Voice
    # imports for its runtime replies; command registration doesn't use them.
    for name in ("Paginator", "DescriptionEmbedPaginator", "FieldPagePaginator", "TextPaginator"):
        monkeypatch.setattr(utils, name, type(name, (), {}), raising=False)

    voice_mod = _load_module_direct("xypher_test_voice_hybrid", os.path.join("cogs", "commands", "voice.py"))
    leveling_mod = _load_module_direct("xypher_test_leveling_hybrid", os.path.join("cogs", "commands", "leveling.py"))

    bot = dpy_commands.Bot(command_prefix="!", intents=discord.Intents.default())
    voice_cog = voice_mod.Voice(bot)
    leveling_cog = leveling_mod.Leveling(bot)
    # Avoid filesystem/database work; this test only checks command registration.
    leveling_cog.init_database = AsyncMock()
    await bot.add_cog(voice_cog)
    await bot.add_cog(leveling_cog)

    try:
        slash_groups = {command.name: command for command in bot.tree.get_commands()}
        voice = slash_groups["voice"]
        level = slash_groups["level"]
        assert len(voice.to_dict(bot.tree)["options"]) == 18
        assert len(level.to_dict(bot.tree)["options"]) == 16

        def assert_option_limits(options):
            assert len(options) <= 25
            for option in options:
                assert_option_limits(option.get("options", []))

        for name in ("voice", "level"):
            assert_option_limits(slash_groups[name].to_dict(bot.tree).get("options", []))

        # Keep the original prefix entry points and nested invocations registered.
        assert bot.get_command("vc") is bot.get_command("voice")
        assert bot.get_command("voice kick") is not None
        assert bot.get_command("level rewards add") is not None
    finally:
        await bot.close()

