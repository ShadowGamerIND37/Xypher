"""Tests for Groq provider tool-call parsing, fallbacks, retries, and ai_utils fixes."""

from __future__ import annotations

import json
import pytest

from ai_agent.config import AgentGlobalConfig
from ai_agent.provider import GroqProvider, ProviderError
from utils import ai_utils


def test_safe_parse_tool_arguments_valid_and_malformed():
    parsed, err = ai_utils.safe_parse_tool_arguments('{"name": "gaming", "nsfw": false}')
    assert err is None
    assert parsed == {"name": "gaming", "nsfw": False}

    # Markdown-fenced JSON recovery
    fenced = '```json\n{"channel_id": "123456789012345678"}\n```'
    parsed2, err2 = ai_utils.safe_parse_tool_arguments(fenced)
    assert err2 is None
    assert parsed2 == {"channel_id": "123456789012345678"}

    # Malformed JSON returns error without crashing
    parsed3, err3 = ai_utils.safe_parse_tool_arguments('{"broken": ')
    assert parsed3 is None
    assert err3 is not None and "Malformed JSON" in err3

    # Non-object JSON rejected
    parsed4, err4 = ai_utils.safe_parse_tool_arguments("[1, 2, 3]")
    assert parsed4 is None
    assert "must be an object" in (err4 or "")


def test_strip_reasoning_tags():
    raw = "<think>internal chain of thought</think>\nCreated the category!"
    assert ai_utils.strip_reasoning_tags(raw) == "Created the category!"


@pytest.mark.asyncio
async def test_internet_access_logic_fixed(monkeypatch):
    """Verify the inverted INTERNET_ACCESS bug in bot/utils/ai_utils.py is fixed."""
    monkeypatch.delenv("INTERNET_ACCESS", raising=False)

    # When disabled, must refuse search
    disabled_msg = await ai_utils.duckduckgotool("discord.py docs", internet_override=False)
    assert "disabled" in disabled_msg.lower()

    # When enabled, must actually invoke AsyncDDGS instead of saying disabled!
    called_queries = []

    class FakeDDGS:
        def __init__(self, proxy=None):
            pass

        async def text(self, query, max_results=4):
            called_queries.append((query, max_results))
            return [{"title": "Xypher Docs", "body": "Discord bot framework", "href": "https://example.com"}]

    monkeypatch.setattr(ai_utils, "AsyncDDGS", FakeDDGS)
    enabled_result = await ai_utils.duckduckgotool("xypher bot", max_results=2, internet_override=True)
    assert "Xypher Docs" in enabled_result
    assert called_queries == [("xypher bot", 2)]


def test_groq_provider_parses_multi_tool_calls_and_malformed_args():
    raw_response = {
        "model": "openai/gpt-oss-120b",
        "choices": [
            {
                "finish_reason": "tool_calls",
                "message": {
                    "content": "<think>planning</think>",
                    "tool_calls": [
                        {
                            "id": "call_1",
                            "type": "function",
                            "function": {
                                "name": "create_category",
                                "arguments": '{"name": "Shop"}',
                            },
                        },
                        {
                            "id": "call_2",
                            "type": "function",
                            "function": {
                                "name": "create_channel",
                                "arguments": "{invalid json",
                            },
                        },
                    ],
                },
            }
        ],
    }
    msg = GroqProvider._parse_response(raw_response, model="openai/gpt-oss-120b", used_fallback=False)
    assert msg.content == ""
    assert len(msg.tool_calls) == 2
    assert msg.tool_calls[0].tool_name == "create_category"
    assert msg.tool_calls[0].arguments == {"name": "Shop"}
    assert msg.tool_calls[0].parse_error is None
    assert msg.tool_calls[1].tool_name == "create_channel"
    assert msg.tool_calls[1].parse_error is not None


def test_groq_provider_extracts_json_fallback_tool_calls():
    raw_response = {
        "model": "fallback-model",
        "choices": [
            {
                "finish_reason": "stop",
                "message": {
                    "content": '```json\n{"tool_calls": [{"name": "list_categories", "arguments": {}}]}\n```',
                },
            }
        ],
    }
    msg = GroqProvider._parse_response(raw_response, model="fallback-model", used_fallback=True, parse_json_tools=True)
    assert len(msg.tool_calls) == 1
    assert msg.tool_calls[0].tool_name == "list_categories"
    assert msg.used_fallback is True


@pytest.mark.asyncio
async def test_groq_provider_retries_on_429_and_recovers(monkeypatch):
    cfg = AgentGlobalConfig(api_key="gsk_test_dummy_key_123456789012345", max_retries=2, fallback_models=[])
    provider = GroqProvider(cfg)

    attempts = {"count": 0}

    async def fake_post(url, headers, payload, timeout):
        attempts["count"] += 1
        if attempts["count"] == 1:
            return 429, '{"error": "rate_limit"}', {"Retry-After": "0.01"}
        return 200, json.dumps({"model": "test", "choices": [{"message": {"content": "Recovered!"}, "finish_reason": "stop"}]}), {}

    monkeypatch.setattr(provider, "_post_json", fake_post)
    resp = await provider.chat_completion(messages=[{"role": "user", "content": "hi"}], model="openai/gpt-oss-120b")
    assert attempts["count"] == 2
    assert resp.content == "Recovered!"


@pytest.mark.asyncio
async def test_groq_provider_capability_fallback_when_tools_rejected(monkeypatch):
    cfg = AgentGlobalConfig(api_key="gsk_test_dummy_key_123456789012345", max_retries=0, fallback_models=[])
    provider = GroqProvider(cfg)

    seen_payloads = []

    async def fake_post(url, headers, payload, timeout):
        seen_payloads.append(payload)
        if "tools" in payload:
            return 400, '{"error": "tool_use_failed: model does not support tools"}', {}
        return (
            200,
            json.dumps(
                {
                    "model": "test-model",
                    "choices": [
                        {
                            "message": {
                                "content": '```json\n{"tool_calls": [{"name": "list_roles", "arguments": {}}]}\n```'
                            },
                            "finish_reason": "stop",
                        }
                    ],
                }
            ),
            {},
        )

    monkeypatch.setattr(provider, "_post_json", fake_post)
    sample_tools = [{"type": "function", "function": {"name": "list_roles", "description": "List roles", "parameters": {"type": "object", "properties": {}}}}]
    resp = await provider.chat_completion(
        messages=[{"role": "user", "content": "list roles"}],
        tools=sample_tools,
        model="test-model",
    )
    assert len(seen_payloads) == 2
    assert "tools" in seen_payloads[0]
    assert "tools" not in seen_payloads[1]
    assert resp.used_fallback is True
    assert resp.tool_calls[0].tool_name == "list_roles"
    assert await provider.supports_tool_calling("test-model") is False
