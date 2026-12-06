"""Tests for owner-only name styles and the corresponding help cards."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import discord
import pytest

ROOT = Path(__file__).resolve().parents[1]
BOT_DIR = ROOT / "bot"
if str(BOT_DIR) not in sys.path:
    sys.path.insert(0, str(BOT_DIR))


def _load_module(module_name: str, relative_path: str):
    spec = importlib.util.spec_from_file_location(module_name, BOT_DIR / relative_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    return module


namestyle_mod = _load_module("xypher_namestyle_test", "cogs/commands/namestyle.py")
owner_help_mod = _load_module("xypher_owner_help_test", "cogs/commands/owner_help.py")
Namestyle = namestyle_mod.Namestyle
DisplayNameStyle = namestyle_mod.DisplayNameStyle


class FakeHTTP:
    def __init__(self) -> None:
        self.guild_calls: list[tuple[int, dict[str, Any]]] = []
        self.profile_calls: list[dict[str, Any]] = []
        self.guild_outcomes: list[Any] = []
        self.profile_outcomes: list[Any] = []

    async def edit_my_member(self, guild_id: int, **fields: Any) -> Any:
        self.guild_calls.append((guild_id, fields))
        if self.guild_outcomes:
            outcome = self.guild_outcomes.pop(0)
            if isinstance(outcome, Exception):
                raise outcome
            return outcome
        return {"ok": True}

    async def edit_profile(self, payload: dict[str, Any]) -> Any:
        self.profile_calls.append(payload)
        if self.profile_outcomes:
            outcome = self.profile_outcomes.pop(0)
            if isinstance(outcome, Exception):
                raise outcome
            return outcome
        return {"ok": True}


class FakeBot:
    def __init__(self, guilds: list[Any] | None = None, owner_ids: set[int] | None = None) -> None:
        self.guilds = guilds or []
        self.user = SimpleNamespace(id=999)
        self.http = FakeHTTP()
        self._owner_ids = owner_ids or set()

    async def is_owner(self, user: Any) -> bool:
        return getattr(user, "id", None) in self._owner_ids

    async def wait_until_ready(self) -> None:
        return None


class FakeContext:
    def __init__(self, guild: Any = None, author_id: int = 123) -> None:
        self.guild = guild
        self.author = SimpleNamespace(id=author_id)
        self.bot: Any = None
        self.replies: list[dict[str, Any]] = []

    async def reply(self, content: Any = None, **kwargs: Any) -> None:
        self.replies.append({"content": content, **kwargs})


class FakeGuild:
    def __init__(self, guild_id: int = 456, *, change_nickname: bool = True) -> None:
        self.id = guild_id
        self.name = f"Guild {guild_id}"
        self.me = SimpleNamespace(
            guild_permissions=discord.Permissions(change_nickname=change_nickname)
        )

    def get_member(self, user_id: int) -> Any:
        return self.me if user_id == 999 else None


def _http_error(status: int, code: int, text: str = "Request refused") -> discord.HTTPException:
    response = SimpleNamespace(status=status, reason="Discord refused")
    return discord.HTTPException(response, {"code": code, "message": text})


@pytest.mark.asyncio
async def test_default_style_and_font_color_parsing_are_documented():
    assert namestyle_mod.DEFAULT_STYLE == (3, 7, (0xFF79C6, 0x9B59B6))
    assert namestyle_mod.FONT_IDS["sakura"] == 3
    assert namestyle_mod.FONT_IDS["8bit"] == 8
    assert namestyle_mod.FONT_IDS["monkeybars"] == 13
    assert namestyle_mod.EFFECT_IDS["prism"] == 7
    assert namestyle_mod.EFFECT_IDS["gummy"] == 8
    assert namestyle_mod.parse_color("blue") == 0x5865F2
    assert namestyle_mod.parse_color("#FF79C6") == 0xFF79C6
    with pytest.raises(ValueError):
        namestyle_mod.parse_color("not-a-color")


@pytest.mark.asyncio
async def test_style_is_saved_only_after_discord_accepts(tmp_path):
    guild = FakeGuild()
    bot = FakeBot([guild])
    cog = Namestyle(bot, db_path=str(tmp_path / "namestyle.db"))
    ctx = FakeContext(guild)
    ctx.bot = bot

    await Namestyle.namestyle.callback(cog, ctx)

    assert bot.http.guild_calls == [
        (
            guild.id,
            {
                "display_name_font_id": 3,
                "display_name_effect_id": 7,
                "display_name_colors": [0xFF79C6, 0x9B59B6],
            },
        )
    ]
    record = await cog._get_guild_record(guild.id)
    assert record is not None and record.enabled
    assert record.style == DisplayNameStyle(3, 7, (0xFF79C6, 0x9B59B6))
    assert "Discord accepted" in ctx.replies[0]["content"]

    second_guild = FakeGuild(789)
    bot.http.guild_outcomes.append(_http_error(403, 50013, "Missing Permissions"))
    failed_ctx = FakeContext(second_guild)
    failed_ctx.bot = bot
    await Namestyle.namestyle.callback(cog, failed_ctx)

    assert await cog._get_guild_record(second_guild.id) is None
    failure_text = failed_ctx.replies[0]["content"]
    assert "Discord refused" in failure_text
    assert "was not saved" in failure_text
    assert "Missing Permissions" in failure_text


@pytest.mark.asyncio
async def test_font_and_colors_use_direct_discord_member_endpoint(tmp_path):
    guild = FakeGuild()
    bot = FakeBot([guild])
    cog = Namestyle(bot, db_path=str(tmp_path / "namestyle.db"))
    ctx = FakeContext(guild)
    ctx.bot = bot

    await Namestyle.font.callback(cog, ctx, name="modern")
    assert bot.http.guild_calls[-1][1] == {
        "display_name_font_id": 6,
        "display_name_effect_id": 7,
        "display_name_colors": [0xFF79C6, 0x9B59B6],
    }

    await Namestyle.color.callback(cog, ctx, first="blue", second="green")
    assert bot.http.guild_calls[-1][1] == {
        "display_name_font_id": 6,
        "display_name_effect_id": 7,
        "display_name_colors": [0x5865F2, 0x57F287],
    }
    saved = await cog._get_guild_record(guild.id)
    assert saved is not None and saved.style == DisplayNameStyle(6, 7, (0x5865F2, 0x57F287))


@pytest.mark.asyncio
async def test_global_profile_is_separate_and_only_persisted_on_success(tmp_path):
    bot = FakeBot()
    cog = Namestyle(bot, db_path=str(tmp_path / "namestyle.db"))
    ctx = FakeContext()
    ctx.bot = bot

    bot.http.profile_outcomes.append(_http_error(403, 50013, "Bots cannot edit this profile"))
    await Namestyle.global_profile.callback(cog, ctx)
    assert bot.http.profile_calls == [
        {
            "display_name_font_id": 3,
            "display_name_effect_id": 7,
            "display_name_colors": [0xFF79C6, 0x9B59B6],
        }
    ]
    assert await cog._get_global_style() is None
    assert "was not saved" in ctx.replies[-1]["content"]

    await Namestyle.global_profile.callback(cog, ctx)
    assert await cog._get_global_style() == DisplayNameStyle(3, 7, (0xFF79C6, 0x9B59B6))
    assert "Discord accepted" in ctx.replies[-1]["content"]


@pytest.mark.asyncio
async def test_show_makes_no_discord_request_and_reset_uses_accepted_fallback(tmp_path):
    guild = FakeGuild()
    bot = FakeBot([guild])
    cog = Namestyle(bot, db_path=str(tmp_path / "namestyle.db"))
    ctx = FakeContext(guild)
    ctx.bot = bot

    await Namestyle.show.callback(cog, ctx)
    assert bot.http.guild_calls == []
    assert "sends no request" in ctx.replies[-1]["content"].lower()

    bot.http.guild_outcomes.extend(
        [
            _http_error(400, 50035, "Null style fields are invalid"),
            {"ok": True},
        ]
    )
    await Namestyle.reset.callback(cog, ctx)
    assert bot.http.guild_calls[-2][1] == {
        "display_name_font_id": None,
        "display_name_effect_id": None,
        "display_name_colors": [],
    }
    assert bot.http.guild_calls[-1][1] == {
        "display_name_font_id": 11,
        "display_name_effect_id": 1,
        "display_name_colors": [0xFFFFFF],
    }
    record = await cog._get_guild_record(guild.id)
    assert record is not None and record.style == DisplayNameStyle(11, 1, (0xFFFFFF,))
    assert "refused the clear" in ctx.replies[-1]["content"].lower()
    assert "accepted the plain fallback" in ctx.replies[-1]["content"].lower()


@pytest.mark.asyncio
async def test_reset_clear_is_persisted_as_auto_reapply_opt_out(tmp_path):
    guild = FakeGuild()
    bot = FakeBot([guild])
    cog = Namestyle(bot, db_path=str(tmp_path / "namestyle.db"))
    ctx = FakeContext(guild)
    ctx.bot = bot

    await Namestyle.reset.callback(cog, ctx)
    record = await cog._get_guild_record(guild.id)
    assert record is not None and not record.enabled

    call_count = len(bot.http.guild_calls)
    await cog._reapply_all(reason="test")
    assert len(bot.http.guild_calls) == call_count  # reset server is not restyled


@pytest.mark.asyncio
async def test_guild_join_and_periodic_reapply_retry_unconfirmed_default(tmp_path):
    guild = FakeGuild()
    bot = FakeBot([guild])
    cog = Namestyle(bot, db_path=str(tmp_path / "namestyle.db"))

    bot.http.guild_outcomes.append(_http_error(403, 50013, "Missing Permissions"))
    await cog.on_guild_join(guild)
    assert await cog._get_guild_record(guild.id) is None

    await cog._reapply_all(reason="periodic retry")
    record = await cog._get_guild_record(guild.id)
    assert record is not None and record.style == DisplayNameStyle(3, 7, (0xFF79C6, 0x9B59B6))
    assert len(bot.http.guild_calls) == 2
    assert len(bot.http.profile_calls) == 1


@pytest.mark.asyncio
async def test_missing_change_nickname_permission_does_not_send_or_save(tmp_path):
    guild = FakeGuild(change_nickname=False)
    bot = FakeBot([guild])
    cog = Namestyle(bot, db_path=str(tmp_path / "namestyle.db"))
    ctx = FakeContext(guild)
    ctx.bot = bot

    await Namestyle.font.callback(cog, ctx, name="sakura")

    assert bot.http.guild_calls == []
    assert await cog._get_guild_record(guild.id) is None
    assert "Not sent" in ctx.replies[-1]["content"]
    assert "was not saved" in ctx.replies[-1]["content"]


@pytest.mark.asyncio
async def test_bot_owner_check_is_attached_to_root_group():
    assert namestyle_mod.bot_owner_only in Namestyle.namestyle.checks
    owner_bot = FakeBot(owner_ids={123})
    non_owner_bot = FakeBot(owner_ids={999})
    owner_ctx = FakeContext()
    owner_ctx.bot = owner_bot
    non_owner_ctx = FakeContext(author_id=456)
    non_owner_ctx.bot = non_owner_bot
    assert await namestyle_mod.bot_owner_only(owner_ctx) is True
    assert await namestyle_mod.bot_owner_only(non_owner_ctx) is False


def test_owner_help_routes_supported_commands_and_uses_discord_select_limits():
    assert set(Namestyle.namestyle.aliases) == {"nm", "nstyle", "displaystyle"}
    assert set(Namestyle.all_servers.aliases) == {"everyone", "everywhere"}
    assert owner_help_mod.OWNER_HELP_DOCS["namestyle"]["aliases"] == "`nm`, `nstyle`, `displaystyle`"
    assert owner_help_mod.OWNER_HELP_DOCS["namestyle_all"]["aliases"] == "`everyone`, `everywhere`"
    assert owner_help_mod.owner_help_key("namestyle font") == "namestyle_font"
    assert owner_help_mod.owner_help_key("np status") == "np_status"
    assert owner_help_mod.owner_help_key("dmallstop") == "dmallstop"
    assert "help owner-tools" in owner_help_mod.OWNER_HELP_DOCS["overview"]["usage"]
    assert "np add guild" in owner_help_mod.OWNER_HELP_DOCS["np_add"]["usage"]
    assert "only in the server" in owner_help_mod.OWNER_HELP_DOCS["np_add"]["description"]
    assert "Guild-scoped grants are unchanged" in owner_help_mod.OWNER_HELP_DOCS["np_reset"]["description"]
    assert len(owner_help_mod.OWNER_HELP_ORDER) >= 26

    view = owner_help_mod.OwnerHelpView(123, prefix="!", initial_command="namestyle")
    container = view.children[0]
    selects = [child for child in container.children if isinstance(child, discord.ui.ActionRow)]
    dropdowns = [row.children[0] for row in selects if row.children and isinstance(row.children[0], discord.ui.Select)]
    assert len(dropdowns) == 2
    assert [len(select.options) for select in dropdowns] == [25, len(owner_help_mod.OWNER_HELP_ORDER) - 25]
    assert "!namestyle" in container.children[4].content
    assert "announce" in owner_help_mod.OWNER_HELP_DOCS["announce"]["description"]
