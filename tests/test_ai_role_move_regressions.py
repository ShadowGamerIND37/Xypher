from __future__ import annotations

import ast
from pathlib import Path

import discord
import pytest

from ai_agent.intent import is_role_reorder_request
from ai_agent.models import ProviderMessage, StepStatus, ToolCallRequest, ToolContext
from ai_agent import emojis as agent_emojis
from utils import emoji as central_emojis
from ai_agent.report_ui import _result_report_text, build_result_embed
from ai_agent.tools.roles import move_role_position
from conftest import MockRole


def _add_reorder_roles(guild):
    # Keep the actor and bot above the roles being rearranged.
    guild.admin_role.position = 100
    players = MockRole(guild, "Players", position=59)
    bots = MockRole(guild, "Bots", position=26)
    guild._roles.extend([players, bots])
    return players, bots


def _install_role_position_endpoint(monkeypatch, guild):
    calls = []

    async def edit_role_positions(positions, reason=None):
        calls.append((dict(positions), reason))
        role, position = next(iter(positions.items()))
        ordered = sorted(guild.roles, key=lambda item: item.position)
        ordered = [item for item in ordered if item.id != role.id]
        ordered.insert(position, role)
        for index, item in enumerate(ordered):
            item.position = index
        return ordered

    monkeypatch.setattr(guild, "edit_role_positions", edit_role_positions, raising=False)
    return calls


def test_role_reorder_intent_and_tool_routing_include_relative_move():
    instruction = "Move <@&123456789012345678> under <@&234567890123456789>."
    assert is_role_reorder_request(instruction)
    assert not is_role_reorder_request("How do I move one role under another?")


def test_ai_custom_emoji_aliases_use_canonical_markup_ids():
    assert central_emojis.ZCROSS == central_emojis.CROSS
    assert agent_emojis.CROSS == central_emojis.CROSS
    assert agent_emojis.LOADING == central_emojis.LOADING
    assert central_emojis.XYPHER_COMMAND == central_emojis.XYPHER_CODE
    assert central_emojis.XYPHER_OWNER == central_emojis.XYPHER_CODE
    assert central_emojis.XYPHER_SEARCH == central_emojis.XYPHER_CODE

    parsed_cross = discord.PartialEmoji.from_str(central_emojis.ZCROSS)
    parsed_loading = discord.PartialEmoji.from_str(agent_emojis.LOADING)
    assert parsed_cross.is_custom_emoji()
    assert parsed_cross.name == "zcross"
    assert parsed_cross.id == 1448951756372443296
    assert parsed_loading.is_custom_emoji()
    assert parsed_loading.id == 1448949404185657354


def test_ai_emoji_bridge_literal_fallbacks_match_central_catalog():
    bridge_path = Path(__file__).resolve().parents[1] / "bot" / "ai_agent" / "emojis.py"
    tree = ast.parse(bridge_path.read_text(encoding="utf-8"))
    mismatches = []
    for node in tree.body:
        if not isinstance(node, ast.Assign) or len(node.targets) != 1 or not isinstance(node.value, ast.Call):
            continue
        call = node.value
        if not isinstance(call.func, ast.Name) or call.func.id != "_get" or len(call.args) != 2:
            continue
        try:
            name = ast.literal_eval(call.args[0])
            fallback = ast.literal_eval(call.args[1])
        except (ValueError, TypeError):
            continue
        if isinstance(fallback, str) and fallback != getattr(central_emojis, name, None):
            mismatches.append((name, fallback, getattr(central_emojis, name, None)))
    assert not mismatches


@pytest.mark.asyncio
async def test_move_role_position_reports_bot_hierarchy_blocker(agent_env):
    guild, _, _, _, _ = agent_env
    players, bots = _add_reorder_roles(guild)
    # The bot's top role remains at position 10, below Players.
    guild.admin_role.position = 10
    ctx = ToolContext(bot=None, guild=guild, channel=guild.channels[1], author=guild.owner)

    result = await move_role_position(
        ctx,
        {
            "role_id": str(players.id),
            "relative_to_role_id": str(bots.id),
            "placement": "below",
        },
    )
    assert result.success is False
    assert result.status == StepStatus.DENIED
    assert "at or above my highest role" in (result.error or "")


@pytest.mark.asyncio
async def test_inspection_only_cannot_be_reported_as_a_completed_role_move(agent_env):
    guild, _, _, _, make_agent = agent_env
    players, bots = _add_reorder_roles(guild)
    instruction = f"Move <@&{players.id}> under <@&{bots.id}>."
    agent, provider = make_agent(
        [
            ProviderMessage(
                tool_calls=[
                    ToolCallRequest("inspect-players", "inspect_role", {"role_id": str(players.id)}),
                    ToolCallRequest("inspect-bots", "inspect_role", {"role_id": str(bots.id)}),
                ]
            ),
            ProviderMessage(content="Done — Players is now under Bots."),
            # The agent nudges the model once to make the missing mutation explicit.
            ProviderMessage(content="Everything is complete."),
        ]
    )

    schemas = agent.registry.get_openai_schemas(instruction=instruction, compact=True)
    tool_names = {schema["function"]["name"] for schema in schemas}
    assert {"move_role_position", "inspect_role", "list_roles"}.issubset(tool_names)

    response = await agent.handle_instruction(instruction, guild, guild.channels[1], guild.owner)

    assert len(provider.recorded_calls) == 3
    retry_messages = provider.recorded_calls[2]["messages"]
    assert any(
        message.get("role") == "system" and "no `move_role_position` call has been made" in message.get("content", "")
        for message in retry_messages
    )
    assert all(result.tool_name == "inspect_role" and result.verified for result in response.results)
    assert response.verified_summary is None
    assert "No role move was executed" in response.text
    assert "Everything is complete" not in response.text
    assert players.position == 59 and bots.position == 26

    report_text, _ = _result_report_text(response)
    assert "No role move executed" in report_text
    assert "0/1" in report_text
    assert "Non-mutating tools (2)" in report_text
    assert "Done — Players is now under Bots" not in report_text
    assert "2/2 actions verified" not in report_text

    legacy_report = build_result_embed(response)
    assert legacy_report is not None
    assert "No role move executed" in legacy_report.description
    assert "2/2 actions verified" not in legacy_report.description


@pytest.mark.asyncio
async def test_role_move_after_inspection_is_queued_then_position_is_verified(agent_env, monkeypatch):
    guild, _, _, _, make_agent = agent_env
    players, bots = _add_reorder_roles(guild)
    position_calls = _install_role_position_endpoint(monkeypatch, guild)
    instruction = f"Move <@&{players.id}> under <@&{bots.id}>."
    agent, _ = make_agent(
        [
            ProviderMessage(
                tool_calls=[
                    ToolCallRequest("inspect-players", "inspect_role", {"role_id": str(players.id)}),
                    ToolCallRequest("inspect-bots", "inspect_role", {"role_id": str(bots.id)}),
                ]
            ),
            ProviderMessage(content="I inspected both roles."),
            ProviderMessage(
                tool_calls=[
                    ToolCallRequest(
                        "move-players",
                        "move_role_position",
                        {
                            "role_id": str(players.id),
                            "relative_to_role_id": str(bots.id),
                            "placement": "below",
                        },
                    )
                ]
            ),
        ]
    )

    response = await agent.handle_instruction(instruction, guild, guild.channels[1], guild.owner)
    approval = response.pending_approval
    assert approval is not None
    assert len(approval.plan.steps) == 1
    assert approval.plan.steps[0].tool_name == "move_role_position"
    assert "immediately below Bots" in approval.plan.steps[0].description
    assert players.position == 59 and bots.position == 26
    assert not position_calls

    approved, report, results = await agent.execute_approved_plan(
        approval.approval_id,
        guild,
        guild.channels[1],
        guild.owner,
    )
    assert approved is True
    assert len(results) == 1
    moved = results[0]
    assert moved.success and moved.verified and moved.operation_id
    assert moved.data["placement"] == "below"
    assert moved.data["position"] == players.position
    ordered = sorted(guild.roles, key=lambda item: item.position)
    assert ordered.index(players) + 1 == ordered.index(bots)
    assert players.position < bots.position
    assert "immediately below `Bots`" in moved.summary
    assert "verified" in report
    assert len(position_calls) == 1


@pytest.mark.asyncio
async def test_role_move_reports_verified_noop_when_order_is_already_satisfied(agent_env, monkeypatch):
    from ai_agent.models import AgentResponse

    guild, _, _, _, make_agent = agent_env
    players, bots = _add_reorder_roles(guild)
    # Lower position means lower in the hierarchy: Players is already directly below Bots.
    players.position = 26
    bots.position = 59
    position_calls = _install_role_position_endpoint(monkeypatch, guild)
    instruction = f"Move <@&{players.id}> under <@&{bots.id}>."
    agent, _ = make_agent(
        [
            ProviderMessage(
                tool_calls=[
                    ToolCallRequest(
                        "noop-move-players",
                        "move_role_position",
                        {
                            "role_id": str(players.id),
                            "relative_to_role_id": str(bots.id),
                            "placement": "below",
                        },
                    )
                ]
            )
        ]
    )

    response = await agent.handle_instruction(instruction, guild, guild.channels[1], guild.owner)
    approval = response.pending_approval
    assert approval is not None
    assert len(approval.plan.steps) == 1
    assert not position_calls

    approved, report, results = await agent.execute_approved_plan(
        approval.approval_id,
        guild,
        guild.channels[1],
        guild.owner,
    )

    assert approved is True
    assert len(results) == 1
    result = results[0]
    assert result.success and result.verified and result.operation_id
    assert result.data["changed"] is False
    assert "already immediately below `Bots`" in result.summary
    assert "no change was needed" in result.summary
    assert not position_calls
    assert players.position == 26 and bots.position == 59

    report_response = AgentResponse(
        text=report,
        request_id=approval.plan.plan_id,
        results=results,
        instruction=instruction,
    )
    report_text, _ = _result_report_text(report_response)
    assert "already immediately below `Bots`" in report_text
    assert "no change was needed" in report_text
    assert "No role move executed" not in report_text
