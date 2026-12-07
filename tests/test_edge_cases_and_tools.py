"""Additional edge-case tests: approval revalidation, message/server tools, limits, and inspection."""

from __future__ import annotations

import discord
import pytest

from ai_agent import ProviderMessage, StepStatus, ToolCallRequest


@pytest.mark.asyncio
async def test_approval_revalidates_revoked_permissions_and_missing_resource(agent_env):
    guild, bot, db, cfg, make_agent = agent_env
    # Moderator who initially has manage_channels
    temp_mod_role = await guild.create_role("TempMod", permissions=discord.Permissions(manage_channels=True))
    temp_mod = guild.add_member("TempModUser", roles=[guild.default_role, temp_mod_role])
    target_ch = await guild.create_text_channel("to-be-deleted")
    channel = guild.channels[1]

    agent, _ = make_agent(
        [
            ProviderMessage(
                tool_calls=[
                    ToolCallRequest(
                        call_id="d1",
                        tool_name="delete_channel",
                        arguments={"channel_id": str(target_ch.id)},
                    )
                ]
            )
        ]
    )
    resp = await agent.handle_instruction("Delete to-be-deleted", guild, channel, temp_mod)
    assert resp.pending_approval is not None
    apr = resp.pending_approval

    # Revoke temp_mod's manage_channels role BEFORE approval is clicked!
    await temp_mod.remove_roles(temp_mod_role)

    ok, msg, _ = await agent.execute_approved_plan(apr.approval_id, guild, channel, temp_mod)
    assert ok is False
    assert "manage_channels" in msg.lower()
    assert guild.get_channel(target_ch.id) is not None

    # Now test resource disappearing before owner approves
    target_ch2 = await guild.create_text_channel("vanishing-ch")
    agent2, _ = make_agent(
        [
            ProviderMessage(
                tool_calls=[
                    ToolCallRequest(
                        call_id="d2",
                        tool_name="delete_channel",
                        arguments={"channel_id": str(target_ch2.id)},
                    )
                ]
            )
        ]
    )
    resp2 = await agent2.handle_instruction("Delete vanishing-ch", guild, channel, guild.owner)
    apr2 = resp2.pending_approval
    await target_ch2.delete()  # Already gone before approval!

    ok2, msg2, _ = await agent2.execute_approved_plan(apr2.approval_id, guild, channel, guild.owner)
    assert ok2 is False
    assert ("no longer exist" in msg2.lower()) or ("not found" in msg2.lower())


def test_approved_report_never_passes_none_as_discord_files():
    import ast
    from pathlib import Path

    source = Path("bot/cogs/commands/ai.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    dispatch = next(
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.AsyncFunctionDef) and node.name == "_dispatch_agent_response"
    )
    approve_handler = next(
        node
        for node in ast.walk(dispatch)
        if isinstance(node, ast.AsyncFunctionDef) and node.name == "_handle_approve"
    )
    send_calls = [
        node
        for node in ast.walk(approve_handler)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "send"
    ]
    file_values = [
        keyword.value
        for call in send_calls
        for keyword in call.keywords
        if keyword.arg == "files"
    ]

    assert len(file_values) == 3
    assert all(
        not any(isinstance(child, ast.Constant) and child.value is None for child in ast.walk(value))
        for value in file_values
    )


@pytest.mark.asyncio
async def test_message_tools_send_edit_pin_and_purge_confirmation(agent_env):
    guild, bot, db, cfg, make_agent = agent_env
    channel = guild.channels[1]

    def step2_edit_and_pin(messages):
        import json

        send_msg = [m for m in messages if m.get("role") == "tool" and m.get("name") == "send_message"][-1]
        msg_id = json.loads(send_msg["content"])["data"]["message_id"]
        return ProviderMessage(
            tool_calls=[
                ToolCallRequest(
                    call_id="m2",
                    tool_name="edit_message",
                    arguments={"channel_id": str(channel.id), "message_id": msg_id, "content": "Updated welcome!"},
                ),
                ToolCallRequest(
                    call_id="m3",
                    tool_name="pin_message",
                    arguments={"channel_id": str(channel.id), "message_id": msg_id},
                ),
            ]
        )

    agent, _ = make_agent(
        [
            ProviderMessage(
                tool_calls=[
                    ToolCallRequest(
                        call_id="m1",
                        tool_name="send_message",
                        arguments={"channel_id": str(channel.id), "content": "Welcome!"},
                    )
                ]
            ),
            step2_edit_and_pin,
            ProviderMessage(content="Sent, updated, and pinned the welcome message."),
        ]
    )
    resp = await agent.handle_instruction("Send, edit, and pin a welcome message.", guild, channel, guild.owner)
    assert len(resp.results) == 3
    assert all(r.success and r.verified for r in resp.results)
    last_msg = list(channel._messages.values())[-1]
    assert last_msg.content == "Updated welcome!"
    assert last_msg.pinned is True

    # Bulk purge MUST require confirmation under smart policy
    agent_purge, _ = make_agent(
        [
            ProviderMessage(
                tool_calls=[
                    ToolCallRequest(
                        call_id="p1",
                        tool_name="purge_messages",
                        arguments={"channel_id": str(channel.id), "limit": 10},
                    )
                ]
            )
        ]
    )
    purge_resp = await agent_purge.handle_instruction("Purge 10 messages", guild, channel, guild.owner)
    assert purge_resp.pending_approval is not None


@pytest.mark.asyncio
async def test_disabled_tool_and_find_resources_ambiguity(agent_env):
    guild, bot, db, cfg, make_agent = agent_env
    await guild.create_text_channel("shop-info")
    await guild.create_text_channel("shop-help")
    channel = guild.channels[1]

    # Disable create_invite for this guild
    await db.upsert_guild_config(guild.id, {"disabled_tools": ["create_invite"]})

    agent, _ = make_agent(
        [
            ProviderMessage(
                tool_calls=[
                    ToolCallRequest(call_id="f1", tool_name="find_resource", arguments={"query": "shop"}),
                    ToolCallRequest(call_id="i1", tool_name="create_invite", arguments={"channel_id": str(channel.id)}),
                ]
            ),
            ProviderMessage(content="Found 2 shop channels; invite creation is disabled."),
        ]
    )
    resp = await agent.handle_instruction("Find shop channels and make an invite.", guild, channel, guild.owner)
    find_res = next(r for r in resp.results if r.tool_name == "find_resource")
    assert find_res.success is True
    assert len(find_res.data["channels"]) >= 2

    invite_fail = next(s for s in resp.failed_steps if s.tool_name == "create_invite")
    assert invite_fail.status == StepStatus.DENIED
    assert "disabled" in (invite_fail.error or "").lower()


@pytest.mark.asyncio
async def test_server_tools_invite_and_settings_confirmation(agent_env):
    guild, bot, db, cfg, make_agent = agent_env
    channel = guild.channels[1]

    # create_invite is low risk -> auto-executes
    agent, _ = make_agent(
        [
            ProviderMessage(
                tool_calls=[
                    ToolCallRequest(
                        call_id="inv1",
                        tool_name="create_invite",
                        arguments={"channel_id": str(channel.id), "max_uses": 5},
                    )
                ]
            ),
            ProviderMessage(content="Created an invite link."),
        ]
    )
    resp = await agent.handle_instruction("Create a 5-use invite for general", guild, channel, guild.owner)
    assert resp.pending_approval is None
    assert resp.results[0].success is True
    assert "discord.gg/" in resp.results[0].data["url"]

    # edit_server_settings is high risk -> requires confirmation
    agent2, _ = make_agent(
        [
            ProviderMessage(
                tool_calls=[
                    ToolCallRequest(
                        call_id="s1",
                        tool_name="edit_server_settings",
                        arguments={"name": "Renamed Community"},
                    )
                ]
            )
        ]
    )
    resp2 = await agent2.handle_instruction("Rename the server to Renamed Community", guild, channel, guild.owner)
    assert resp2.pending_approval is not None
    assert guild.name != "Renamed Community"

    ok, _, _ = await agent2.execute_approved_plan(resp2.pending_approval.approval_id, guild, channel, guild.owner)
    assert ok is True
    assert guild.name == "Renamed Community"


@pytest.mark.asyncio
async def test_fetch_recent_messages_and_handle_instruction_kwargs():
    """Regression test for fetch_recent_messages(max_length=...) and valid handle_instruction kwargs in ai.py."""
    import ast
    import inspect
    from pathlib import Path
    from types import SimpleNamespace
    from ai_agent.agent import XypherAgent
    from ai_agent.models import ToolContext
    from ai_agent.tools.messages import fetch_recent_messages

    # 1. fetch_recent_messages must sanitize message content cleanly without TypeError
    fake_msgs = [
        SimpleNamespace(id=101, author=SimpleNamespace(display_name="Alice", name="alice", bot=False), content="Hello world!", embeds=[]),
        SimpleNamespace(id=102, author=SimpleNamespace(display_name="Bob", name="bob", bot=False), content="A" * 500, embeds=[]),
    ]

    async def fake_history(limit=10):
        for m in fake_msgs[:limit]:
            yield m

    ch = SimpleNamespace(id=555, name="general", history=fake_history, send=lambda *a, **k: None)
    guild = SimpleNamespace(id=999, get_channel=lambda cid: ch if cid == 555 else None, text_channels=[ch])
    ctx = ToolContext(
        bot=SimpleNamespace(),
        guild=guild,
        channel=ch,
        author=SimpleNamespace(id=1),
    )
    res = await fetch_recent_messages(ctx, {"limit": 5})
    assert res.success is True
    assert len(res.data["messages"]) == 2
    assert res.data["messages"][-1]["content"] == "Hello world!"
    assert len(res.data["messages"][0]["content"]) <= 363

    # 2. Every call to .handle_instruction(...) in bot/cogs/commands/ai.py must use only valid parameter names
    valid_params = set(inspect.signature(XypherAgent.handle_instruction).parameters.keys()) - {"self"}
    ai_src = Path("bot/cogs/commands/ai.py").read_text(encoding="utf-8")
    tree = ast.parse(ai_src)
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "handle_instruction":
            for kw in node.keywords:
                assert kw.arg in valid_params, f"Invalid handle_instruction kwarg '{kw.arg}' at line {node.lineno}"


@pytest.mark.asyncio
async def test_channel_duplicate_and_create_tools_prioritized_and_preserved_on_413():
    """
    Regression test: duplicating/cloning/creating channels must ALWAYS expose `clone_channel`
    and `create_channel` at high priority, preserve them during HTTP 413 tool compaction,
    preserve the live guild snapshot during message compaction, and default `channel_id` to
    the current channel when omitted.
    """
    from types import SimpleNamespace
    from ai_agent.models import GuildAgentConfig, ToolContext
    from ai_agent.provider import GroqProvider
    from ai_agent.tool_registry import ToolRegistry
    from ai_agent.tools import register_all_tools
    from ai_agent.tools.channels import clone_channel

    registry = register_all_tools(ToolRegistry())
    cfg = GuildAgentConfig(guild_id=1)

    for prompt in (
        "duplicate this channel and rename it to vip-chat",
        "copy #general and call it general-2",
        "clone this channel",
        "create a new channel called announcements",
    ):
        schemas = registry.get_openai_schemas(cfg, instruction=prompt, compact=True)
        names = [s["function"]["name"] for s in schemas]
        assert "clone_channel" in names, f"clone_channel missing for prompt: {prompt}"
        assert "create_channel" in names, f"create_channel missing for prompt: {prompt}"
        # Primary action tools must be ordered BEFORE generic core inspection tools
        assert names.index("clone_channel") < names.index("get_server_info")
        assert names.index("create_channel") < names.index("get_server_info")

        # HTTP 413 compaction must preserve clone_channel & create_channel even on full tool lists
        all_schemas = registry.get_openai_schemas(cfg, instruction=None, compact=True)
        compacted = GroqProvider._compact_tools_for_token_limit(
            all_schemas,
            [{"role": "user", "content": prompt}],
            max_tools=12,
        )
        compacted_names = [s["function"]["name"] for s in (compacted or [])]
        assert "clone_channel" in compacted_names, f"413 compaction dropped clone_channel for: {prompt}"
        assert "create_channel" in compacted_names, f"413 compaction dropped create_channel for: {prompt}"

    # Message compaction must preserve both primary system prompt and live server snapshot
    compacted_msgs = GroqProvider._compact_messages_for_token_limit(
        [
            {"role": "system", "content": "System rules"},
            {"role": "system", "content": "Live Snapshot: Current channel #general (555)"},
            {"role": "user", "content": "duplicate this channel"},
        ]
    )
    sys_contents = [m["content"] for m in compacted_msgs if m["role"] == "system"]
    assert len(sys_contents) == 2
    assert "555" in sys_contents[1]

    # clone_channel defaults channel_id to ctx.channel when omitted
    cloned_ch = SimpleNamespace(
        id=777,
        name="vip-chat",
        type=SimpleNamespace(name="text"),
        category_id=None,
        position=1,
        topic=None,
        nsfw=False,
        slowmode_delay=0,
    )

    async def _fake_clone(name=None, reason=None):
        cloned_ch.name = name or "general-clone"
        return cloned_ch

    guild = SimpleNamespace(id=999)
    cur_ch = SimpleNamespace(id=555, name="general", guild=guild, clone=_fake_clone)
    guild.get_channel = lambda cid: cur_ch if cid == 555 else None
    ctx = ToolContext(bot=SimpleNamespace(), guild=guild, channel=cur_ch, author=SimpleNamespace(id=1))
    res = await clone_channel(ctx, {"new_name": "vip-chat"})
    assert res.success is True
    assert res.data["name"] == "vip-chat"
    assert res.target_ids == [777]


