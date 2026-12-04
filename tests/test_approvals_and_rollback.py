"""Tests for Smart Confirmation approvals, replay/expiry/tamper protection, and Undo/Rollback."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import discord
import pytest

from ai_agent import ApprovalStatus, ExecutionPolicy, ProviderMessage, ToolCallRequest


@pytest.mark.asyncio
async def test_channel_deletion_requires_smart_confirmation_and_executes_on_approve(agent_env):
    guild, bot, db, cfg, make_agent = agent_env
    old_shop = await guild.create_category("Old Shop")
    ch1 = await guild.create_text_channel("old-plans", category=old_shop)
    ch2 = await guild.create_text_channel("old-orders", category=old_shop)
    channel = guild.channels[1]

    agent, _ = make_agent(
        [
            ProviderMessage(
                content="I found 2 channels inside Old Shop. Please approve this deletion plan.",
                tool_calls=[
                    ToolCallRequest(
                        call_id="d1",
                        tool_name="bulk_delete_channels",
                        arguments={"channel_ids": [str(ch1.id), str(ch2.id)]},
                    )
                ],
            )
        ]
    )
    resp = await agent.handle_instruction("Delete the old shop channels.", guild, channel, guild.owner)

    # Must NOT have deleted yet!
    assert resp.pending_approval is not None
    assert guild.get_channel(ch1.id) is not None
    assert guild.get_channel(ch2.id) is not None
    approval = resp.pending_approval
    assert approval.status == ApprovalStatus.PENDING
    assert len(approval.affected_resources) == 2

    # Unauthorized non-admin user cannot approve
    random_user = guild.add_member("RandomUser", roles=[guild.default_role, guild.member_role])
    ok_unauth, msg_unauth, _ = await agent.execute_approved_plan(approval.approval_id, guild, channel, random_user)
    assert ok_unauth is False
    assert "only the requesting user or a server administrator" in msg_unauth.lower()
    assert guild.get_channel(ch1.id) is not None

    # Authorized requester approves -> executes and verifies deletion!
    ok, report, results = await agent.execute_approved_plan(approval.approval_id, guild, channel, guild.owner)
    assert ok is True
    assert guild.get_channel(ch1.id) is None
    assert guild.get_channel(ch2.id) is None
    assert len(results) == 1 and results[0].success is True

    # Replay attempt must be blocked!
    ok_replay, msg_replay, _ = await agent.execute_approved_plan(approval.approval_id, guild, channel, guild.owner)
    assert ok_replay is False
    assert "already" in msg_replay.lower()


@pytest.mark.asyncio
async def test_approval_cancel_expiry_and_hash_tampering(agent_env):
    guild, bot, db, cfg, make_agent = agent_env
    target_ch = await guild.create_text_channel("temp-channel")
    channel = guild.channels[1]

    # 1. Cancel workflow
    agent, _ = make_agent(
        [
            ProviderMessage(
                tool_calls=[ToolCallRequest(call_id="d1", tool_name="delete_channel", arguments={"channel_id": str(target_ch.id)})]
            )
        ]
    )
    resp = await agent.handle_instruction("Delete temp-channel", guild, channel, guild.owner)
    apr = resp.pending_approval
    assert apr is not None
    ok_cancel, cancel_msg = await agent.approvals.cancel_approval(apr.approval_id, guild, guild.owner)
    assert ok_cancel is True
    assert guild.get_channel(target_ch.id) is not None

    # Cannot approve after cancel
    ok_after_cancel, _, _ = await agent.execute_approved_plan(apr.approval_id, guild, channel, guild.owner)
    assert ok_after_cancel is False

    # 2. Expired approval rejected
    agent2, _ = make_agent(
        [
            ProviderMessage(
                tool_calls=[ToolCallRequest(call_id="d2", tool_name="delete_channel", arguments={"channel_id": str(target_ch.id)})]
            )
        ]
    )
    resp2 = await agent2.handle_instruction("Delete temp-channel again", guild, channel, guild.owner)
    apr2 = resp2.pending_approval
    apr2.expires_at = datetime.now(timezone.utc) - timedelta(seconds=5)
    ok_exp, exp_msg, _ = await agent2.execute_approved_plan(apr2.approval_id, guild, channel, guild.owner)
    assert ok_exp is False
    assert "expired" in exp_msg.lower()

    # 3. Tampered plan hash rejected (never execute modified plan with old approval)
    agent3, _ = make_agent(
        [
            ProviderMessage(
                tool_calls=[ToolCallRequest(call_id="d3", tool_name="delete_channel", arguments={"channel_id": str(target_ch.id)})]
            )
        ]
    )
    resp3 = await agent3.handle_instruction("Delete temp-channel third time", guild, channel, guild.owner)
    apr3 = resp3.pending_approval
    # Tamper with plan step arguments after approval creation
    apr3.plan.steps[0].arguments["channel_id"] = str(channel.id)
    ok_tamper, tamper_msg, _ = await agent3.execute_approved_plan(apr3.approval_id, guild, channel, guild.owner)
    assert ok_tamper is False
    assert "hash mismatch" in tamper_msg.lower()
    assert guild.get_channel(channel.id) is not None


@pytest.mark.asyncio
async def test_elevated_role_creation_requires_approval_while_safe_role_auto_executes(agent_env):
    guild, bot, db, cfg, make_agent = agent_env
    channel = guild.channels[1]

    # Safe cosmetic role -> auto-executes under SMART policy
    agent_safe, _ = make_agent(
        [
            ProviderMessage(
                tool_calls=[ToolCallRequest(call_id="r1", tool_name="create_role", arguments={"name": "VIP", "color": "#FFD700"})]
            ),
            ProviderMessage(content="Created VIP role."),
        ]
    )
    resp_safe = await agent_safe.handle_instruction("Create a gold VIP role", guild, channel, guild.owner)
    assert resp_safe.pending_approval is None
    assert any(r.name == "VIP" for r in guild.roles)

    # Role with administrator/ban permissions -> requires confirmation under SMART policy
    agent_priv, _ = make_agent(
        [
            ProviderMessage(
                tool_calls=[
                    ToolCallRequest(
                        call_id="r2",
                        tool_name="create_role",
                        arguments={"name": "SuperAdmin", "permissions": {"administrator": True}},
                    )
                ]
            )
        ]
    )
    resp_priv = await agent_priv.handle_instruction("Create a SuperAdmin role with administrator", guild, channel, guild.owner)
    assert resp_priv.pending_approval is not None
    assert not any(r.name == "SuperAdmin" for r in guild.roles)


@pytest.mark.asyncio
async def test_read_only_policy_blocks_mutations(agent_env):
    guild, bot, db, cfg, make_agent = agent_env
    channel = guild.channels[1]
    await db.upsert_guild_config(guild.id, {"execution_policy": ExecutionPolicy.READ_ONLY.value})

    agent, _ = make_agent(
        [
            ProviderMessage(
                tool_calls=[ToolCallRequest(call_id="c1", tool_name="create_channel", arguments={"name": "blocked-ch"})]
            ),
            ProviderMessage(content="Cannot create channel while in read-only mode."),
        ]
    )
    resp = await agent.handle_instruction("Create blocked-ch", guild, channel, guild.owner)
    assert len(resp.failed_steps) == 1
    assert "read_only" in (resp.failed_steps[0].error or "")
    assert not any(c.name == "blocked-ch" for c in guild.channels)


@pytest.mark.asyncio
async def test_rollback_reversible_and_refuse_irreversible_operations(agent_env):
    guild, bot, db, cfg, make_agent = agent_env
    general = guild.channels[1]
    assert general.name == "general"

    # 1. Rename channel -> Undo restores original name!
    agent, _ = make_agent(
        [
            ProviderMessage(
                tool_calls=[
                    ToolCallRequest(
                        call_id="rn1",
                        tool_name="rename_channel",
                        arguments={"channel_id": str(general.id), "new_name": "main-lobby"},
                    )
                ]
            ),
            ProviderMessage(content="Renamed general to main-lobby."),
        ]
    )
    resp = await agent.handle_instruction("Rename general to main-lobby", guild, general, guild.owner)
    assert general.name == "main-lobby"
    op_id = resp.results[0].operation_id
    assert op_id is not None

    ok, msg, record = await agent.history.rollback_operation(guild, guild.owner, operation_id=op_id)
    assert ok is True
    assert general.name == "general"
    assert record.rolled_back is True

    # Double rollback refused
    ok_again, msg_again, _ = await agent.history.rollback_operation(guild, guild.owner, operation_id=op_id)
    assert ok_again is False
    assert "already rolled back" in msg_again.lower()

    # 2. Irreversible operation (kick_member) -> rollback honestly refuses!
    trouble = guild.add_member("BadActor", roles=[guild.default_role, guild.member_role])
    agent_kick, _ = make_agent(
        [
            ProviderMessage(
                tool_calls=[
                    ToolCallRequest(
                        call_id="k1",
                        tool_name="kick_member",
                        arguments={"member_id": str(trouble.id), "reason": "Spam"},
                    )
                ]
            )
        ]
    )
    kick_resp = await agent_kick.handle_instruction("Kick BadActor", guild, general, guild.owner)
    assert kick_resp.pending_approval is not None
    ok_kick, _, kick_results = await agent_kick.execute_approved_plan(
        kick_resp.pending_approval.approval_id, guild, general, guild.owner
    )
    assert ok_kick is True
    kick_op_id = kick_results[0].operation_id

    ok_rb, rb_msg, _ = await agent_kick.history.rollback_operation(guild, guild.owner, operation_id=kick_op_id)
    assert ok_rb is False
    assert "irreversible" in rb_msg.lower()
