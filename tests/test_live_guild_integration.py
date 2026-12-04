"""
Opt-in live Discord test-guild integration suite.

NEVER runs against production servers. Skipped automatically unless BOTH:
  - XYPHER_TEST_BOT_TOKEN
  - XYPHER_TEST_GUILD_ID
are explicitly set in the environment. Performs only safe create + cleanup
verification on a dedicated test guild.
"""

from __future__ import annotations

import os
import pytest
import discord

from ai_agent import (
    AgentDatabase,
    AgentGlobalConfig,
    ProviderMessage,
    ToolCallRequest,
    XypherAgent,
)
from conftest import ScriptedProvider


TEST_TOKEN = os.getenv("XYPHER_TEST_BOT_TOKEN", "").strip()
TEST_GUILD_ID = os.getenv("XYPHER_TEST_GUILD_ID", "").strip()

pytestmark = pytest.mark.skipif(
    not (TEST_TOKEN and TEST_GUILD_ID.isdigit()),
    reason="Live guild integration test skipped: set XYPHER_TEST_BOT_TOKEN and XYPHER_TEST_GUILD_ID to run against a dedicated test guild.",
)


@pytest.mark.asyncio
async def test_live_guild_safe_create_and_rollback(tmp_path):
    intents = discord.Intents.default()
    intents.guilds = True
    intents.members = True
    client = discord.Client(intents=intents)

    @client.event
    async def on_ready():
        try:
            guild = client.get_guild(int(TEST_GUILD_ID))
            assert guild is not None, f"Bot is not in dedicated test guild {TEST_GUILD_ID}"
            actor = guild.owner or guild.me
            channel = guild.text_channels[0]

            db_path = str(tmp_path / "live_test.db")
            cfg = AgentGlobalConfig.load(db_path_override=db_path)
            db = AgentDatabase(db_path, cfg)
            await db.initialize()

            provider = ScriptedProvider(
                [
                    ProviderMessage(
                        tool_calls=[
                            ToolCallRequest(
                                call_id="live1",
                                tool_name="create_category",
                                arguments={"name": "xypher-ci-temp"},
                            )
                        ]
                    ),
                    ProviderMessage(content="Created temporary test category."),
                ]
            )
            agent = XypherAgent(bot=client, global_config=cfg, provider=provider, database=db)
            resp = await agent.handle_instruction("Create category xypher-ci-temp", guild, channel, actor)
            assert len(resp.results) == 1 and resp.results[0].success is True
            op_id = resp.results[0].operation_id

            # Clean up via real rollback engine
            ok, msg, _ = await agent.history.rollback_operation(guild, actor, operation_id=op_id)
            assert ok is True, msg
            await db.close()
        finally:
            await client.close()

    await client.start(TEST_TOKEN)
