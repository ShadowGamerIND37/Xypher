"""Tests for multi-step planning, channel/category/role/moderation tools, context continuity & API error recovery."""

from __future__ import annotations

import json
import discord
import pytest

from ai_agent import ProviderMessage, ToolCallRequest, StepStatus
from conftest import MockCategory, MockChannel


@pytest.mark.asyncio
async def test_agent_routes_only_relevant_tools_for_each_instruction(agent_env):
    guild, _, db, _, make_agent = agent_env
    channel = guild.channels[1]
    agent, provider = make_agent([ProviderMessage(content="Hello!", model="mock-model")])

    await agent.handle_instruction("Hello there", guild, channel, guild.owner)

    sent_tools = provider.recorded_calls[0]["tools"]
    sent_names = {schema["function"]["name"] for schema in sent_tools}
    guild_config = await db.get_guild_config(guild.id)
    expected_tools = agent.registry.get_openai_schemas(
        guild_config,
        instruction="Hello there",
        compact=True,
    )
    expected_names = {schema["function"]["name"] for schema in expected_tools}

    assert sent_names == expected_names
    assert sent_names == {"get_server_info", "find_resource"}
    assert "create_channel" not in sent_names
    assert "delete_message" not in sent_names


@pytest.mark.asyncio
async def test_agent_routes_ambiguous_follow_up_from_recent_tool_category(agent_env):
    guild, _, _, _, make_agent = agent_env
    channel = guild.channels[1]
    agent, provider = make_agent(
        [
            ProviderMessage(
                tool_calls=[
                    ToolCallRequest(
                        call_id="role-create",
                        tool_name="create_role",
                        arguments={"name": "Visitor"},
                    )
                ],
                model="mock-model",
            ),
            ProviderMessage(content="Created the Visitor role.", model="mock-model"),
            ProviderMessage(content="Sure, I can help with that again.", model="mock-model"),
        ]
    )

    await agent.handle_instruction("Create a role named Visitor.", guild, channel, guild.owner)
    await agent.handle_instruction("Could you do that again?", guild, channel, guild.owner)

    assert len(provider.recorded_calls) == 3
    follow_up_tools = provider.recorded_calls[2]["tools"]
    follow_up_names = {schema["function"]["name"] for schema in follow_up_tools}
    assert "create_role" in follow_up_names
    assert "delete_message" not in follow_up_names
    assert agent._recent_categories_for(guild.id, guild.owner.id) == {"roles"}


@pytest.mark.asyncio
async def test_recent_tool_category_cache_is_scoped_bounded_and_expires(agent_env):
    import time

    guild, _, _, _, make_agent = agent_env
    agent, _ = make_agent([])
    user_id = guild.owner.id

    agent._remember_tool_category(guild.id, user_id, "create_role")
    agent._remember_tool_category(guild.id, user_id, "create_channel")
    agent._remember_tool_category(guild.id, user_id, "delete_message")
    agent._remember_tool_category(guild.id, user_id, "get_live_weather")

    assert agent._recent_categories_for(guild.id, user_id) == {"channels", "messages", "v4_live_data"}
    assert agent._recent_categories_for(guild.id, user_id + 1) == set()
    assert agent._recent_categories_for(guild.id + 1, user_id) == set()

    cache_key = (guild.id, user_id)
    agent._recent_tool_categories[cache_key] = (time.monotonic() - 1801, ("roles",))
    assert agent._recent_categories_for(guild.id, user_id) == set()
    assert cache_key not in agent._recent_tool_categories


@pytest.mark.asyncio
async def test_multi_step_shop_setup_workflow(agent_env):
    """
    End-to-end multi-step workflow:
    "Create a Shop category, add 4 channels, create a Shop Staff role, and grant access."
    Verifies real IDs flow between turns and final Discord state is verified.
    """
    guild, bot, db, cfg, make_agent = agent_env
    channel = guild.channels[1]

    def step2_after_category(messages):
        # Extract the real category ID returned by step 1 from the tool message!
        tool_msgs = [m for m in messages if m.get("role") == "tool" and m.get("name") == "create_category"]
        cat_data = json.loads(tool_msgs[-1]["content"])
        cat_id = cat_data["data"]["id"]
        return ProviderMessage(
            tool_calls=[
                ToolCallRequest(
                    call_id="c2",
                    tool_name="bulk_create_channels",
                    arguments={
                        "category_id": cat_id,
                        "channels": [
                            {"name": "plans", "channel_type": "text"},
                            {"name": "support", "channel_type": "text"},
                            {"name": "billing", "channel_type": "text"},
                            {"name": "claims", "channel_type": "text"},
                        ],
                    },
                ),
                ToolCallRequest(
                    call_id="c3",
                    tool_name="create_role",
                    arguments={"name": "Shop Staff", "color": "#5865F2", "hoist": True},
                ),
            ],
            model="openai/gpt-oss-120b",
        )

    def step3_grant_access(messages):
        cat_msg = [m for m in messages if m.get("role") == "tool" and m.get("name") == "create_category"][-1]
        role_msg = [m for m in messages if m.get("role") == "tool" and m.get("name") == "create_role"][-1]
        cat_id = json.loads(cat_msg["content"])["data"]["id"]
        role_id = json.loads(role_msg["content"])["data"]["id"]
        return ProviderMessage(
            tool_calls=[
                ToolCallRequest(
                    call_id="c4",
                    tool_name="set_channel_permissions",
                    arguments={
                        "channel_id": cat_id,
                        "target_type": "role",
                        "target_id": role_id,
                        "permissions": {"view_channel": True, "send_messages": True},
                    },
                )
            ],
            model="openai/gpt-oss-120b",
        )

    script = [
        ProviderMessage(
            tool_calls=[ToolCallRequest(call_id="c1", tool_name="create_category", arguments={"name": "Shop"})],
            model="openai/gpt-oss-120b",
        ),
        step2_after_category,
        step3_grant_access,
        ProviderMessage(content="Created the Shop category with 4 channels and Shop Staff role!", model="openai/gpt-oss-120b"),
    ]

    agent, _ = make_agent(script)
    resp = await agent.handle_instruction(
        instruction="Create a Shop category, add plans, support, billing, and claims channels, create Shop Staff role and give it access.",
        guild=guild,
        channel=channel,
        author=guild.owner,
    )

    assert resp.pending_approval is None
    assert not resp.failed_steps
    assert len(resp.results) == 4
    assert all(r.verified for r in resp.results)

    shop_cat = next((c for c in guild.categories if c.name == "Shop"), None)
    assert shop_cat is not None
    child_names = {c.name for c in shop_cat.channels}
    assert child_names == {"plans", "support", "billing", "claims"}

    staff_role = next((r for r in guild.roles if r.name == "Shop Staff"), None)
    assert staff_role is not None
    assert shop_cat.overwrites_for(staff_role).view_channel is True


@pytest.mark.asyncio
async def test_follow_up_context_and_correction(agent_env):
    """
    Tests 3-turn follow-up continuity:
    1) Create category Shop
    2) Add support channel inside it
    3) "Actually, rename support to customer-support." -> receives tracked entity context!
    """
    guild, bot, db, cfg, make_agent = agent_env
    channel = guild.channels[1]

    # Turn 1: Create Shop category
    agent1, _ = make_agent(
        [
            ProviderMessage(
                tool_calls=[ToolCallRequest(call_id="t1", tool_name="create_category", arguments={"name": "Shop"})]
            ),
            ProviderMessage(content="Created category Shop."),
        ]
    )
    await agent1.handle_instruction("Create a category named Shop.", guild, channel, guild.owner)
    shop_cat = next(c for c in guild.categories if c.name == "Shop")

    # Turn 2: Create support channel in Shop
    agent2, prov2 = make_agent(
        [
            ProviderMessage(
                tool_calls=[
                    ToolCallRequest(
                        call_id="t2",
                        tool_name="create_channel",
                        arguments={"name": "support", "category_id": str(shop_cat.id)},
                    )
                ]
            ),
            ProviderMessage(content="Added #support to Shop."),
        ]
    )
    await agent2.handle_instruction("Add support channel to that category.", guild, channel, guild.owner)
    # Verify turn 2 system prompt actually contained remembered Shop category ID
    sys_blobs = "\n".join(m["content"] for m in prov2.recorded_calls[0]["messages"] if m["role"] == "system")
    assert str(shop_cat.id) in sys_blobs

    support_ch = next(c for c in guild.channels if c.name == "support")

    # Turn 3: Rename support to customer-support
    agent3, prov3 = make_agent(
        [
            ProviderMessage(
                tool_calls=[
                    ToolCallRequest(
                        call_id="t3",
                        tool_name="rename_channel",
                        arguments={"channel_id": str(support_ch.id), "new_name": "customer-support"},
                    )
                ]
            ),
            ProviderMessage(content="Renamed #support to #customer-support."),
        ]
    )
    resp3 = await agent3.handle_instruction("Actually, rename support to customer-support.", guild, channel, guild.owner)
    sys_blobs_3 = "\n".join(m["content"] for m in prov3.recorded_calls[0]["messages"] if m["role"] == "system")
    assert str(support_ch.id) in sys_blobs_3
    assert support_ch.name == "customer-support"
    assert resp3.results[0].verified is True


@pytest.mark.asyncio
async def test_category_clone_layout_and_channel_ops(agent_env):
    guild, bot, db, cfg, make_agent = agent_env
    gaming = await guild.create_category("Gaming")
    await guild.create_text_channel("gaming-chat", category=gaming, topic="Talk about games")
    await guild.create_voice_channel("Gaming VC", category=gaming)
    channel = guild.channels[1]

    agent, _ = make_agent(
        [
            ProviderMessage(
                tool_calls=[
                    ToolCallRequest(
                        call_id="cl1",
                        tool_name="clone_category_layout",
                        arguments={"source_category_id": str(gaming.id), "new_category_name": "Esports"},
                    )
                ]
            ),
            ProviderMessage(content="Cloned Gaming structure into Esports!"),
        ]
    )
    resp = await agent.handle_instruction("Create the same structure as the Gaming category called Esports.", guild, channel, guild.owner)
    assert not resp.failed_steps
    esports = next((c for c in guild.categories if c.name == "Esports"), None)
    assert esports is not None
    assert len(esports.channels) == 2
    assert {c.type for c in esports.channels} == {discord.ChannelType.text, discord.ChannelType.voice}


@pytest.mark.asyncio
async def test_moderation_warn_integration_and_role_assignment(agent_env):
    guild, bot, db, cfg, make_agent = agent_env
    target = guild.add_member("Troublemaker", roles=[guild.default_role, guild.member_role])
    vip_role = await guild.create_role("VIP")
    channel = guild.channels[1]

    # Register mock existing Warn cog to verify direct integration
    class MockWarnCog:
        def __init__(self):
            self.counts = {}

        async def add_warn(self, guild_id, user_id):
            self.counts[(guild_id, user_id)] = self.counts.get((guild_id, user_id), 0) + 1

        async def get_total_warns(self, guild_id, user_id):
            return self.counts.get((guild_id, user_id), 0)

        async def reset_warns(self, guild_id, user_id):
            self.counts[(guild_id, user_id)] = 0

    warn_cog = MockWarnCog()
    bot._cogs["Warn"] = warn_cog

    agent, _ = make_agent(
        [
            ProviderMessage(
                tool_calls=[
                    ToolCallRequest(
                        call_id="w1",
                        tool_name="warn_member",
                        arguments={"member_id": str(target.id), "reason": "Spamming"},
                    ),
                    ToolCallRequest(
                        call_id="r1",
                        tool_name="assign_role",
                        arguments={"member_id": str(target.id), "role_id": str(vip_role.id)},
                    ),
                ]
            ),
            ProviderMessage(content="Warned member and assigned VIP role."),
        ]
    )
    resp = await agent.handle_instruction("Warn Troublemaker for spamming and give them VIP.", guild, channel, guild.owner)
    assert len(resp.results) == 2
    assert warn_cog.counts[(guild.id, target.id)] == 1
    assert vip_role in target.roles


@pytest.mark.asyncio
async def test_failed_discord_api_and_rate_limit_retry(agent_env, monkeypatch):
    guild, bot, db, cfg, make_agent = agent_env
    channel = guild.channels[1]

    class FakeResp:
        def __init__(self, status):
            self.status = status
            self.reason = "Rate Limited"

    # Simulate transient 429 on first create_category, succeeding on retry!
    real_create = guild.create_category
    calls = {"n": 0}

    async def flaky_create_category(name, position=0, reason=None):
        calls["n"] += 1
        if calls["n"] == 1:
            exc = discord.HTTPException(FakeResp(429), "You are being rate limited")
            exc.retry_after = 0.01
            raise exc
        return await real_create(name=name, position=position, reason=reason)

    monkeypatch.setattr(guild, "create_category", flaky_create_category)

    agent, _ = make_agent(
        [
            ProviderMessage(
                tool_calls=[ToolCallRequest(call_id="r1", tool_name="create_category", arguments={"name": "RetryCat"})]
            ),
            ProviderMessage(content="Created RetryCat after rate-limit retry."),
        ]
    )
    resp = await agent.handle_instruction("Create RetryCat category", guild, channel, guild.owner)
    assert calls["n"] == 2
    assert len(resp.results) == 1
    assert resp.results[0].success is True
    assert any(c.name == "RetryCat" for c in guild.categories)

    # Simulate permanent 403 Forbidden failure
    async def forbidden_create_category(name, position=0, reason=None):
        raise discord.Forbidden(FakeResp(403), "Missing Permissions")

    monkeypatch.setattr(guild, "create_category", forbidden_create_category)
    agent2, _ = make_agent(
        [
            ProviderMessage(
                tool_calls=[ToolCallRequest(call_id="r2", tool_name="create_category", arguments={"name": "BlockedCat"})]
            ),
            ProviderMessage(content="Could not create BlockedCat due to Discord permissions."),
        ]
    )
    resp2 = await agent2.handle_instruction("Create BlockedCat category", guild, channel, guild.owner)
    assert len(resp2.failed_steps) == 1
    assert resp2.failed_steps[0].status == StepStatus.DENIED
    assert "Manage Channels" in (resp2.failed_steps[0].error or "")
    assert "Missing Permissions" in (resp2.failed_steps[0].error or "")
