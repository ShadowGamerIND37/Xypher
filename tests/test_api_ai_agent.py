"""Tests for FastAPI AI Agent V2 dashboard routes."""

from __future__ import annotations

import os
import pytest
from fastapi.testclient import TestClient

from api.server import create_app
from api.dependencies import set_bot
from api.routes import guilds as guilds_route
from ai_agent import AgentDatabase, AgentGlobalConfig, XypherAgent
from conftest import MockBot, MockGuild


def test_ai_agent_fastapi_endpoints(tmp_path, monkeypatch):
    monkeypatch.setenv("DASHBOARD_API_KEY", "test-secret-api-key")
    db_path = str(tmp_path / "api_agent.db")

    guild = MockGuild("Dashboard Test Server")
    bot = MockBot([guild])
    cfg = AgentGlobalConfig.load(db_path_override=db_path)
    agent_db = AgentDatabase(db_path, cfg)
    bot.ai_agent = XypherAgent(bot=bot, global_config=cfg, database=agent_db)
    set_bot(bot)

    app = create_app()
    client = TestClient(app)
    headers = {"Authorization": "Bearer test-secret-api-key"}

    # 1. GET config + tool catalog
    res = client.get(f"/api/v1/guilds/{guild.id}/ai-agent", headers=headers)
    assert res.status_code == 200
    body = res.json()
    assert body["guild_id"] == str(guild.id)
    assert body["execution_policy"] == "smart"
    assert len(body["available_tools"]) >= 30

    # 2. PATCH config
    patch_res = client.patch(
        f"/api/v1/guilds/{guild.id}/ai-agent",
        headers=headers,
        json={
            "execution_policy": "always_confirm",
            "model": "llama-3.3-70b-versatile",
            "max_tool_calls": 10,
            "disabled_tools": ["purge_messages"],
        },
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["execution_policy"] == "always_confirm"

    # Verify persisted
    res2 = client.get(f"/api/v1/guilds/{guild.id}/ai-agent", headers=headers)
    assert res2.status_code == 200
    b2 = res2.json()
    assert b2["execution_policy"] == "always_confirm"
    assert b2["model"] == "llama-3.3-70b-versatile"
    assert b2["max_tool_calls"] == 10
    assert "purge_messages" in b2["disabled_tools"]

    # Invalid policy returns 400
    bad_res = client.patch(
        f"/api/v1/guilds/{guild.id}/ai-agent",
        headers=headers,
        json={"execution_policy": "invalid_policy"},
    )
    assert bad_res.status_code == 400

    # 3. History, approvals, audit, and memory clear endpoints
    assert client.get(f"/api/v1/guilds/{guild.id}/ai-agent/history", headers=headers).status_code == 200
    assert client.get(f"/api/v1/guilds/{guild.id}/ai-agent/approvals", headers=headers).status_code == 200
    audit_res = client.get(f"/api/v1/guilds/{guild.id}/ai-agent/audit", headers=headers)
    assert audit_res.status_code == 200
    assert any(entry["action"] == "dashboard_config_update" for entry in audit_res.json())

    mem_res = client.delete(f"/api/v1/guilds/{guild.id}/ai-agent/memory", headers=headers)
    assert mem_res.status_code == 200
    assert mem_res.json()["status"] == "success"

    # Unauthorized request rejected
    unauth = client.get(f"/api/v1/guilds/{guild.id}/ai-agent")
    assert unauth.status_code in (401, 403)
