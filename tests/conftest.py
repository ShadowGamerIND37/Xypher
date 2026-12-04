"""Shared fixtures and realistic mocked discord.py objects for Xypher AI Agent V2 tests."""

from __future__ import annotations

import importlib.util
import itertools
import sys
import types
from pathlib import Path
from typing import Any, Dict, List, Optional
from unittest.mock import AsyncMock

import discord
import pytest

# Ensure bot/ is on sys.path for imports like `ai_agent` and `utils`
BOT_DIR = Path(__file__).resolve().parent.parent / "bot"
if str(BOT_DIR) not in sys.path:
    sys.path.insert(0, str(BOT_DIR))


def _install_safe_utils_package() -> None:
    """
    Prevent bot/utils/__init__.py import-time side effects (Tools.py circular import
    and asyncio.run on db/prefix.db) during unit tests while keeping utils.config,
    utils.config_loader, and utils.ai_utils directly testable.
    """
    if "utils" in sys.modules:
        return
    pkg = types.ModuleType("utils")
    pkg.__path__ = [str(BOT_DIR / "utils")]
    sys.modules["utils"] = pkg

    for sub in ("config_loader", "config", "ai_utils"):
        mod_path = BOT_DIR / "utils" / f"{sub}.py"
        if mod_path.is_file():
            spec = importlib.util.spec_from_file_location(f"utils.{sub}", str(mod_path))
            if spec and spec.loader:
                mod = importlib.util.module_from_spec(spec)
                sys.modules[f"utils.{sub}"] = mod
                spec.loader.exec_module(mod)


_install_safe_utils_package()

from ai_agent import (
    AgentDatabase,
    AgentGlobalConfig,
    LLMProvider,
    ProviderMessage,
    ToolCallRequest,
    XypherAgent,
)

_id_counter = itertools.count(100000000000000001)


def next_snowflake() -> int:
    return next(_id_counter)


class MockRole:
    def __init__(
        self,
        guild: "MockGuild",
        name: str,
        position: int = 1,
        role_id: Optional[int] = None,
        color: Optional[discord.Colour] = None,
        hoist: bool = False,
        mentionable: bool = False,
        managed: bool = False,
        permissions: Optional[discord.Permissions] = None,
    ):
        self.guild = guild
        self.id = role_id or next_snowflake()
        self.name = name
        self.position = position
        self.color = color or discord.Colour.default()
        self.colour = self.color
        self.hoist = hoist
        self.mentionable = mentionable
        self.managed = managed
        self.permissions = permissions or discord.Permissions.none()
        self.members: List["MockMember"] = []

    async def edit(self, **kwargs: Any) -> "MockRole":
        if "name" in kwargs and kwargs["name"] is not None:
            self.name = kwargs["name"]
        if "colour" in kwargs and kwargs["colour"] is not None:
            self.color = kwargs["colour"]
            self.colour = kwargs["colour"]
        if "hoist" in kwargs and kwargs["hoist"] is not None:
            self.hoist = bool(kwargs["hoist"])
        if "mentionable" in kwargs and kwargs["mentionable"] is not None:
            self.mentionable = bool(kwargs["mentionable"])
        if "permissions" in kwargs and kwargs["permissions"] is not None:
            self.permissions = kwargs["permissions"]
        if "position" in kwargs and kwargs["position"] is not None:
            self.position = int(kwargs["position"])
        return self

    async def delete(self, reason: Optional[str] = None) -> None:
        self.guild._roles = [r for r in self.guild._roles if r.id != self.id]

    def __str__(self) -> str:
        return self.name


class MockMember:
    def __init__(
        self,
        guild: "MockGuild",
        name: str,
        member_id: Optional[int] = None,
        roles: Optional[List[MockRole]] = None,
        permissions: Optional[discord.Permissions] = None,
        nick: Optional[str] = None,
    ):
        self.guild = guild
        self.id = member_id or next_snowflake()
        self.name = name
        self.nick = nick
        self.roles: List[MockRole] = roles if roles is not None else [guild.default_role]
        self._explicit_permissions = permissions
        self.timed_out_until = None
        self.voice_channel = None
        self.kicked = False

    @property
    def display_name(self) -> str:
        return self.nick or self.name

    @property
    def mention(self) -> str:
        return f"<@{self.id}>"

    @property
    def top_role(self) -> MockRole:
        return max(self.roles, key=lambda r: r.position)

    @property
    def guild_permissions(self) -> discord.Permissions:
        if self._explicit_permissions is not None:
            return self._explicit_permissions
        val = 0
        for r in self.roles:
            val |= r.permissions.value
        return discord.Permissions(val)

    def is_timed_out(self) -> bool:
        return self.timed_out_until is not None

    async def add_roles(self, *roles: MockRole, reason: Optional[str] = None) -> None:
        for role in roles:
            if role not in self.roles:
                self.roles.append(role)
                if self not in role.members:
                    role.members.append(self)

    async def remove_roles(self, *roles: MockRole, reason: Optional[str] = None) -> None:
        for role in roles:
            self.roles = [r for r in self.roles if r.id != role.id]
            role.members = [m for m in role.members if m.id != self.id]

    async def kick(self, reason: Optional[str] = None) -> None:
        self.kicked = True
        self.guild._members = [m for m in self.guild._members if m.id != self.id]

    async def edit(self, **kwargs: Any) -> "MockMember":
        if "timed_out_until" in kwargs:
            self.timed_out_until = kwargs["timed_out_until"]
        if "nick" in kwargs:
            self.nick = kwargs["nick"]
        return self

    async def move_to(self, channel: Any, reason: Optional[str] = None) -> None:
        self.voice_channel = channel

    def __str__(self) -> str:
        return self.name


class MockMessage:
    def __init__(self, channel: "MockChannel", author: MockMember, content: str, msg_id: Optional[int] = None):
        self.id = msg_id or next_snowflake()
        self.channel = channel
        self.guild = channel.guild
        self.author = author
        self.content = content
        self.pinned = False
        self.deleted = False

    async def edit(self, content: Optional[str] = None, **kwargs: Any) -> "MockMessage":
        if content is not None:
            self.content = content
        return self

    async def delete(self) -> None:
        self.deleted = True
        self.channel._messages.pop(self.id, None)

    async def pin(self, reason: Optional[str] = None) -> None:
        self.pinned = True

    async def unpin(self, reason: Optional[str] = None) -> None:
        self.pinned = False


class MockChannel:
    def __init__(
        self,
        guild: "MockGuild",
        name: str,
        channel_type: discord.ChannelType = discord.ChannelType.text,
        category: Optional["MockCategory"] = None,
        position: int = 0,
        topic: Optional[str] = None,
        slowmode_delay: int = 0,
        nsfw: bool = False,
        channel_id: Optional[int] = None,
    ):
        self.guild = guild
        self.id = channel_id or next_snowflake()
        self.name = name
        self.type = channel_type
        self.category = category
        self.position = position
        self.topic = topic
        self.slowmode_delay = slowmode_delay
        self.nsfw = nsfw
        self.user_limit = 0
        self.overwrites: Dict[Any, discord.PermissionOverwrite] = {}
        self.permissions_synced = True
        self._messages: Dict[int, MockMessage] = {}
        self._webhooks: List[Any] = []

    @property
    def category_id(self) -> Optional[int]:
        return self.category.id if self.category else None

    @property
    def mention(self) -> str:
        return f"<#{self.id}>"

    def overwrites_for(self, target: Any) -> discord.PermissionOverwrite:
        existing = self.overwrites.get(target)
        if existing is None:
            return discord.PermissionOverwrite()
        allow, deny = existing.pair()
        return discord.PermissionOverwrite.from_pair(allow, deny)

    async def set_permissions(self, target: Any, overwrite: Optional[discord.PermissionOverwrite] = None, reason: Optional[str] = None) -> None:
        if overwrite is None:
            self.overwrites.pop(target, None)
        else:
            self.overwrites[target] = overwrite
        self.permissions_synced = False

    async def edit(self, **kwargs: Any) -> "MockChannel":
        if "name" in kwargs and kwargs["name"] is not None:
            self.name = kwargs["name"]
        if "topic" in kwargs:
            self.topic = kwargs["topic"]
        if "slowmode_delay" in kwargs and kwargs["slowmode_delay"] is not None:
            self.slowmode_delay = int(kwargs["slowmode_delay"])
        if "nsfw" in kwargs and kwargs["nsfw"] is not None:
            self.nsfw = bool(kwargs["nsfw"])
        if "position" in kwargs and kwargs["position"] is not None:
            self.position = int(kwargs["position"])
        if "user_limit" in kwargs and kwargs["user_limit"] is not None:
            self.user_limit = int(kwargs["user_limit"])
        if "category" in kwargs:
            self.category = kwargs["category"]
        if kwargs.get("sync_permissions") and self.category is not None:
            self.overwrites = dict(self.category.overwrites)
            self.permissions_synced = True
        return self

    async def clone(self, name: Optional[str] = None, reason: Optional[str] = None) -> "MockChannel":
        cloned = MockChannel(
            guild=self.guild,
            name=name or self.name,
            channel_type=self.type,
            category=self.category,
            position=self.position + 1,
            topic=self.topic,
            slowmode_delay=self.slowmode_delay,
            nsfw=self.nsfw,
        )
        self.guild._channels.append(cloned)
        return cloned

    async def delete(self, reason: Optional[str] = None) -> None:
        self.guild._channels = [c for c in self.guild._channels if c.id != self.id]

    async def send(self, content: Optional[str] = None, embed: Optional[discord.Embed] = None, **kwargs: Any) -> MockMessage:
        msg = MockMessage(self, self.guild.me, content or (embed.title if embed else ""))
        self._messages[msg.id] = msg
        return msg

    async def fetch_message(self, message_id: int) -> MockMessage:
        if message_id not in self._messages:
            raise KeyError(f"Message {message_id} not found")
        return self._messages[message_id]

    async def purge(self, limit: int = 10, check: Any = None, reason: Optional[str] = None) -> List[MockMessage]:
        to_del = [m for m in list(self._messages.values())[:limit] if (check(m) if check else True)]
        for m in to_del:
            self._messages.pop(m.id, None)
        return to_del

    async def webhooks(self) -> List[Any]:
        return list(self._webhooks)

    async def create_webhook(self, name: str, reason: Optional[str] = None) -> Any:
        hook = type("MockWebhook", (), {"id": next_snowflake(), "name": name, "url": "https://discord.com/api/webhooks/1/secret"})()
        async def _del(reason=None):
            self._webhooks = [h for h in self._webhooks if h.id != hook.id]
        hook.delete = _del
        self._webhooks.append(hook)
        return hook

    async def create_invite(self, max_age: int = 0, max_uses: int = 0, unique: bool = True, reason: Optional[str] = None) -> Any:
        code = f"xyph{str(next_snowflake())[-4:]}"
        inv = type("MockInvite", (), {"code": code, "url": f"https://discord.gg/{code}", "channel": self, "uses": 0, "max_uses": max_uses})()
        async def _del(reason=None):
            self.guild._invites = [i for i in self.guild._invites if i.code != code]
        inv.delete = _del
        self.guild._invites.append(inv)
        return inv


class MockCategory(MockChannel):
    def __init__(self, guild: "MockGuild", name: str, position: int = 0, channel_id: Optional[int] = None):
        super().__init__(guild=guild, name=name, channel_type=discord.ChannelType.category, position=position, channel_id=channel_id)

    @property
    def channels(self) -> List[MockChannel]:
        return [c for c in self.guild._channels if c.category_id == self.id]


class MockGuild:
    def __init__(self, name: str = "Test Guild", guild_id: Optional[int] = None):
        self.id = guild_id or next_snowflake()
        self.name = name
        self.description = "Mock test Discord server"
        self.afk_timeout = 300
        self.verification_level = discord.VerificationLevel.low
        self.premium_tier = 1
        self.features: List[str] = ["COMMUNITY"]

        self.default_role = MockRole(self, "@everyone", position=0, permissions=discord.Permissions(view_channel=True, send_messages=True))
        self.admin_role = MockRole(self, "Admin", position=10, permissions=discord.Permissions.all())
        self.mod_role = MockRole(
            self,
            "Moderator",
            position=5,
            permissions=discord.Permissions(
                manage_channels=True,
                manage_messages=True,
                kick_members=True,
                moderate_members=True,
                view_channel=True,
                send_messages=True,
            ),
        )
        self.member_role = MockRole(self, "Member", position=1, permissions=discord.Permissions(view_channel=True, send_messages=True))
        self._roles: List[MockRole] = [self.default_role, self.member_role, self.mod_role, self.admin_role]

        self.owner = MockMember(self, "ServerOwner", roles=[self.default_role, self.admin_role])
        self.owner_id = self.owner.id
        self.me = MockMember(self, "XypherBot", roles=[self.default_role, self.admin_role])
        self._members: List[MockMember] = [self.owner, self.me]

        self._channels: List[MockChannel] = []
        self._banned_ids: set[int] = set()
        self._invites: List[Any] = []
        self.emojis: List[Any] = []
        self.stickers: List[Any] = []

    @property
    def member_count(self) -> int:
        return len(self._members)

    @property
    def members(self) -> List[MockMember]:
        return list(self._members)

    @property
    def roles(self) -> List[MockRole]:
        return list(self._roles)

    @property
    def channels(self) -> List[MockChannel]:
        return list(self._channels)

    @property
    def categories(self) -> List[MockCategory]:
        return [c for c in self._channels if isinstance(c, MockCategory)]

    def get_channel(self, channel_id: int) -> Optional[MockChannel]:
        for ch in self._channels:
            if ch.id == channel_id:
                return ch
        return None

    def get_role(self, role_id: int) -> Optional[MockRole]:
        for r in self._roles:
            if r.id == role_id:
                return r
        return None

    def get_member(self, member_id: int) -> Optional[MockMember]:
        for m in self._members:
            if m.id == member_id:
                return m
        return None

    def add_member(self, name: str, roles: Optional[List[MockRole]] = None, permissions: Optional[discord.Permissions] = None) -> MockMember:
        m = MockMember(self, name, roles=roles, permissions=permissions)
        self._members.append(m)
        return m

    async def create_category(self, name: str, position: int = 0, reason: Optional[str] = None) -> MockCategory:
        cat = MockCategory(self, name=name, position=position)
        self._channels.append(cat)
        return cat

    async def create_text_channel(self, name: str, category: Optional[MockCategory] = None, topic: Optional[str] = None, slowmode_delay: int = 0, nsfw: bool = False, news: bool = False, reason: Optional[str] = None) -> MockChannel:
        ch_type = discord.ChannelType.news if news else discord.ChannelType.text
        ch = MockChannel(self, name=name, channel_type=ch_type, category=category, topic=topic, slowmode_delay=slowmode_delay, nsfw=nsfw, position=len(self._channels))
        self._channels.append(ch)
        return ch

    async def create_voice_channel(self, name: str, category: Optional[MockCategory] = None, user_limit: int = 0, bitrate: int = 64000, reason: Optional[str] = None) -> MockChannel:
        ch = MockChannel(self, name=name, channel_type=discord.ChannelType.voice, category=category, position=len(self._channels))
        ch.user_limit = user_limit
        self._channels.append(ch)
        return ch

    async def create_forum(self, name: str, category: Optional[MockCategory] = None, topic: Optional[str] = None, slowmode_delay: int = 0, nsfw: bool = False, reason: Optional[str] = None) -> MockChannel:
        ch = MockChannel(self, name=name, channel_type=discord.ChannelType.forum, category=category, topic=topic, slowmode_delay=slowmode_delay, nsfw=nsfw, position=len(self._channels))
        self._channels.append(ch)
        return ch

    async def create_stage_channel(self, name: str, category: Optional[MockCategory] = None, reason: Optional[str] = None) -> MockChannel:
        ch = MockChannel(self, name=name, channel_type=discord.ChannelType.stage_voice, category=category, position=len(self._channels))
        self._channels.append(ch)
        return ch

    async def create_role(self, name: str, colour: Optional[discord.Colour] = None, hoist: bool = False, mentionable: bool = False, permissions: Optional[discord.Permissions] = None, reason: Optional[str] = None) -> MockRole:
        role = MockRole(self, name=name, position=len(self._roles), color=colour, hoist=hoist, mentionable=mentionable, permissions=permissions)
        self._roles.append(role)
        return role

    async def ban(self, user: Any, reason: Optional[str] = None, delete_message_seconds: int = 0) -> None:
        self._banned_ids.add(user.id)
        self._members = [m for m in self._members if m.id != user.id]

    async def unban(self, user: Any, reason: Optional[str] = None) -> None:
        self._banned_ids.discard(user.id)

    async def invites(self) -> List[Any]:
        return list(self._invites)

    async def edit(self, **kwargs: Any) -> "MockGuild":
        for attr in ("name", "description", "afk_timeout", "verification_level"):
            if attr in kwargs and kwargs[attr] is not None:
                setattr(self, attr, kwargs[attr])
        return self


class ScriptedProvider(LLMProvider):
    """Deterministic scripted LLM provider for unit-testing multi-step tool-calling loops."""

    def __init__(self, script: List[Any]):
        self.script = list(script)
        self.recorded_calls: List[Dict[str, Any]] = []

    async def supports_tool_calling(self, model: str) -> bool:
        return True

    async def chat_completion(
        self,
        messages: List[Dict[str, Any]],
        tools: Optional[List[Dict[str, Any]]] = None,
        model: Optional[str] = None,
        temperature: float = 0.3,
        max_tokens: int = 2048,
        timeout: float = 45.0,
    ) -> ProviderMessage:
        self.recorded_calls.append({"messages": list(messages), "tools": tools, "model": model})
        if not self.script:
            return ProviderMessage(content="Completed.", model=model or "mock-model")
        nxt = self.script.pop(0)
        if callable(nxt):
            return nxt(messages)
        return nxt


class MockBot:
    def __init__(self, guilds: Optional[List[MockGuild]] = None):
        self._guilds = guilds or []
        self._cogs: Dict[str, Any] = {}

    @property
    def guilds(self) -> List[MockGuild]:
        return self._guilds

    def get_guild(self, guild_id: int) -> Optional[MockGuild]:
        for g in self._guilds:
            if g.id == guild_id:
                return g
        return None

    def get_cog(self, name: str) -> Any:
        return self._cogs.get(name)


@pytest.fixture
def mock_guild() -> MockGuild:
    guild = MockGuild("Xypher Test Guild")
    cat = MockCategory(guild, "General")
    general = MockChannel(guild, "general", category=cat, position=0)
    guild._channels.extend([cat, general])
    return guild


@pytest.fixture
async def agent_env(tmp_path, mock_guild):
    db_path = str(tmp_path / "test_ai_agent.db")
    cfg = AgentGlobalConfig.load(db_path_override=db_path)
    db = AgentDatabase(db_path, cfg)
    await db.initialize()
    bot = MockBot([mock_guild])

    def _make_agent(script: List[Any]) -> tuple[XypherAgent, ScriptedProvider]:
        provider = ScriptedProvider(script)
        agent = XypherAgent(bot=bot, global_config=cfg, provider=provider, database=db)
        return agent, provider

    yield mock_guild, bot, db, cfg, _make_agent
    await db.close()
