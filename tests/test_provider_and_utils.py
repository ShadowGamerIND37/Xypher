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

    # When enabled, must invoke the synchronous DDGS client off the event loop.
    called_queries = []

    class FakeDDGS:
        def __init__(self, proxy=None):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *_exc):
            return None

        def text(self, query, max_results=4):
            called_queries.append((query, max_results))
            return [{"title": "Xypher Docs", "body": "Discord bot framework", "href": "https://example.com"}]

    monkeypatch.setattr(ai_utils, "DDGS", FakeDDGS)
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


@pytest.mark.asyncio
async def test_groq_provider_404_circuit_breaker_and_429_cooldown_no_spam(monkeypatch):
    """Verify dead 404 models are cached and never spammed again, and 429 cooldown routes cleanly."""
    cfg = AgentGlobalConfig(
        api_key="gsk_test_dummy_key_123456789012345",
        model="openai/gpt-oss-120b",
        fallback_models=["llama-3.3-70b-versatile", "openai/gpt-oss-20b"],
        max_retries=2,
    )
    provider = GroqProvider(cfg)
    calls_by_model = []

    async def fake_post(url, headers, payload, timeout):
        m = payload["model"]
        calls_by_model.append(m)
        if m == "openai/gpt-oss-120b":
            return (
                429,
                '{"error":{"message":"Rate limit reached. Please try again in 24.5s.","code":"rate_limit_exceeded"}}',
                {},
            )
        if m == "llama-3.3-70b-versatile":
            return (
                404,
                '{"error":{"message":"The model does not exist","code":"model_not_found"}}',
                {},
            )
        return (
            200,
            json.dumps({"model": m, "choices": [{"message": {"content": "Healthy fallback!"}, "finish_reason": "stop"}]}),
            {},
        )

    async def fake_get(url, headers, timeout=6.0):
        return 200, json.dumps({"data": [{"id": "openai/gpt-oss-120b"}, {"id": "openai/gpt-oss-20b"}]})

    monkeypatch.setattr(provider, "_post_json", fake_post)
    monkeypatch.setattr(provider, "_get_json", fake_get)

    # First call: 120b hits 429 (24.5s -> no retry storm!), 70b hits 404 (cached!), 20b succeeds!
    r1 = await provider.chat_completion(messages=[{"role": "user", "content": "hi"}])
    assert r1.content == "Healthy fallback!"
    assert r1.model == "openai/gpt-oss-20b"
    assert calls_by_model.count("openai/gpt-oss-120b") == 1  # No 3x retry storm on 24.5s 429
    assert calls_by_model.count("llama-3.3-70b-versatile") == 1

    # Second call immediately after: skips cooling 120b AND skips dead 70b -> goes straight to 20b!
    calls_by_model.clear()
    r2 = await provider.chat_completion(messages=[{"role": "user", "content": "hi again"}])
    assert r2.content == "Healthy fallback!"
    assert calls_by_model == ["openai/gpt-oss-20b"]


@pytest.mark.asyncio
async def test_groq_provider_preserves_429_root_cause_over_trailing_404(monkeypatch):
    """If primary hits 429 and fallback is 404, report 429 rate-limit instead of misleading 404."""
    from ai_agent.provider import ProviderError

    cfg = AgentGlobalConfig(
        api_key="gsk_test_dummy_key_123456789012345",
        model="openai/gpt-oss-120b",
        fallback_models=["llama-3.1-8b-instant"],
        max_retries=0,
    )
    provider = GroqProvider(cfg)

    async def fake_post(url, headers, payload, timeout):
        if payload["model"] == "openai/gpt-oss-120b":
            return 429, '{"error":{"message":"Please try again in 30s."}}', {}
        return 404, '{"error":{"message":"model_not_found"}}', {}

    async def fake_get(url, headers, timeout=6.0):
        return 500, ""

    monkeypatch.setattr(provider, "_post_json", fake_post)
    monkeypatch.setattr(provider, "_get_json", fake_get)

    with pytest.raises(ProviderError) as exc_info:
        await provider.chat_completion(messages=[{"role": "user", "content": "test"}])
    assert exc_info.value.status_code == 429
    assert "rate limit" in str(exc_info.value).lower()


def test_dynamic_compact_tool_selection_slashes_token_usage():
    from ai_agent.tool_registry import ToolRegistry
    from ai_agent.tools import register_all_tools

    registry = ToolRegistry()
    register_all_tools(registry)

    full_chars = len(json.dumps(registry.get_openai_schemas()))
    chat_schemas = registry.get_openai_schemas(instruction="hello how are you today?", compact=True)
    mod_schemas = registry.get_openai_schemas(instruction="warn @user for spamming", compact=True)

    assert len(chat_schemas) <= 4
    assert len(json.dumps(chat_schemas)) < full_chars * 0.12
    mod_names = {s["function"]["name"] for s in mod_schemas}
    assert "warn_member" in mod_names
    assert len(json.dumps(mod_schemas)) < full_chars * 0.25


def test_punctuated_follow_up_inherits_recent_category_without_bypassing_tool_policy():
    from ai_agent.models import GuildAgentConfig
    from ai_agent.tool_registry import ToolRegistry
    from ai_agent.tools import register_all_tools

    registry = register_all_tools(ToolRegistry())
    cfg = GuildAgentConfig(guild_id=1)
    schemas = registry.get_openai_schemas(
        cfg,
        instruction="Could you do that again?",
        recent_categories={"roles"},
        compact=True,
    )
    names = {schema["function"]["name"] for schema in schemas}
    assert "create_role" in names
    assert "delete_message" not in names

    restricted_cfg = GuildAgentConfig(guild_id=1, disabled_tools=["create_role"])
    restricted_schemas = registry.get_openai_schemas(
        restricted_cfg,
        instruction="Could you do that again?",
        recent_categories={"roles"},
        compact=True,
    )
    restricted_names = {schema["function"]["name"] for schema in restricted_schemas}
    assert "create_role" not in restricted_names
    assert "list_roles" in restricted_names


@pytest.mark.asyncio
async def test_rich_execution_report_embed_and_interactive_view():
    from ai_agent.models import AgentResponse, ToolResult
    from ai_agent.report_ui import (
        AgentReportView,
        build_export_json_bytes,
        build_result_embed,
        build_steps_detail_embed,
    )

    resp = AgentResponse(
        text="Created your shop category and channels!",
        request_id="req_abc123",
        results=[
            ToolResult(
                tool_name="create_category",
                success=True,
                summary="Created category `Shop`",
                data={"category_id": "111222333444555666"},
                target_ids=[111222333444555666],
                reversible=True,
                verified=True,
                operation_id="op_cat1",
            ),
            ToolResult(
                tool_name="create_channel",
                success=True,
                summary="Created #orders",
                data={"channel_id": "222333444555666777"},
                target_ids=[222333444555666777],
                reversible=True,
                verified=True,
                operation_id="op_ch1",
            ),
        ],
        model_used="openai/gpt-oss-120b",
        iterations=2,
        elapsed_ms=1340,
        instruction="create a shop category with orders channel",
        policy_used="smart",
        tokens_used=1450,
        requester_id=999,
    )

    embed = build_result_embed(resp)
    assert embed is not None
    assert "Execution Report" in embed.title
    assert "100%" in embed.description
    assert "1.34s" in embed.description
    field_names = [f.name for f in embed.fields]
    assert any("Verified Actions (2)" in n for n in field_names)
    assert any("Affected Resources" in n for n in field_names)
    assert any("Execution" in n for n in field_names)
    assert any("Safety" in n for n in field_names)
    assert any("Engine" in n for n in field_names)
    resources_field = next(f.value for f in embed.fields if "Affected Resources" in f.name)
    assert "<#111222333444555666>" in resources_field
    assert "<#222333444555666777>" in resources_field

    detail_embed = build_steps_detail_embed(resp)
    assert "req_abc123" in detail_embed.title
    assert "op_cat1" in detail_embed.description

    exported = json.loads(build_export_json_bytes(resp).decode("utf-8"))
    assert exported["request_id"] == "req_abc123"
    assert len(exported["succeeded"]) == 2

    async def dummy_undo(interaction, op_ids):
        return len(op_ids), 0, []

    async def dummy_rerun(interaction, instr):
        return None

    view = AgentReportView(resp, requester_id=999, on_undo=dummy_undo, on_rerun=dummy_rerun)
    labels = [c.label for c in view.children]
    assert "Inspect Steps" in labels
    assert "Undo (2)" in labels
    assert "Export JSON" in labels
    assert "Re-run" in labels
    assert "Dismiss" in labels


def test_mention_routing_and_reply_context_non_activated_channel():
    """Verify @Bot <instruction> works in any channel, skips prefix commands, and enriches reply context."""
    import re
    from ai_agent.tool_registry import ToolRegistry
    from ai_agent.tools import register_all_tools

    bot_id = 1569652832049832036
    prefix = "?"

    def is_mention_ai(content: str, mentions_bot: bool) -> bool:
        if not mentions_bot:
            return False
        cleaned = (content or "").strip()
        if not cleaned or cleaned.startswith(prefix):
            return False
        stripped = re.sub(rf"<@!?{bot_id}>", "", cleaned).strip()
        return bool(stripped)

    # Works in any channel even when first word matches a legacy command name
    assert is_mention_ai(f"<@{bot_id}> create a gaming server with 5 channels", True) is True
    assert is_mention_ai(f"<@!{bot_id}> warn <@123456789012345678> for spam", True) is True
    assert is_mention_ai(f"hey <@{bot_id}> lock this channel and send rules", True) is True

    # Bare mention stays with MentionSelectView
    assert is_mention_ai(f"<@{bot_id}>", True) is False

    # Normal prefix commands mentioning bot as an argument stay as prefix commands
    assert is_mention_ai(f"?avatar <@{bot_id}>", True) is False
    assert is_mention_ai(f"?userinfo <@{bot_id}>", True) is False

    # Replied-to message context routes moderation + message tools cleanly
    registry = ToolRegistry()
    register_all_tools(registry)
    enriched = (
        "warn this user and delete this message\n\n"
        "[Replied-to message context: message_id=999888777666555444, channel_id=111222333444555666, "
        "author_id=222333444555666777, author_name=Spammer]\n"
        '<untrusted_data source="replied_message">free nitro link</untrusted_data>'
    )
    schemas = registry.get_openai_schemas(instruction=enriched, compact=True)
    tool_names = {s["function"]["name"] for s in schemas}
    assert "warn_member" in tool_names
    assert "delete_message" in tool_names


@pytest.mark.asyncio
async def test_transient_tool_use_failed_preserves_native_tools_and_prunes_dead_queue():
    cfg = AgentGlobalConfig(
        api_key="gsk_test_dummy_key_123456789012345",
        model="openai/gpt-oss-120b",
        fallback_models=["dead-model-a", "dead-model-b", "dead-model-c"],
        max_retries=0,
    )
    provider = GroqProvider(cfg)
    captured_payloads = []

    async def fake_post(url, headers, payload, timeout):
        captured_payloads.append(payload)
        model = payload["model"]
        if model == "openai/gpt-oss-120b" and "tools" in payload:
            return 400, '{"error":{"code":"tool_use_failed","message":"Failed to call a function. Please adjust your prompt."}}', {}
        if model == "openai/gpt-oss-120b":
            # Ensure existing `role: tool` and `tool_calls` were flattened cleanly!
            roles = [m["role"] for m in payload["messages"]]
            assert "tool" not in roles
            assert all("tool_calls" not in m for m in payload["messages"])
            return 200, json.dumps({"choices": [{"message": {"content": "Recovered in JSON mode"}}]}), {}
        return 404, '{"error":{"code":"model_not_found"}}', {}

    provider._post_json = fake_post
    tools = [{"type": "function", "function": {"name": "list_channels", "description": "List", "parameters": {"type": "object", "properties": {}}}}]
    messages = [
        {"role": "user", "content": "check channels"},
        {"role": "assistant", "content": "", "tool_calls": [{"id": "c1", "type": "function", "function": {"name": "list_channels", "arguments": "{}"}}]},
        {"role": "tool", "tool_call_id": "c1", "name": "list_channels", "content": '{"ok": true}'},
    ]

    res = await provider.chat_completion(messages=messages, tools=tools)
    assert res.content == "Recovered in JSON mode"
    # Native tool calling MUST remain enabled for future calls after a transient tool_use_failed!
    assert await provider.supports_tool_calling("openai/gpt-oss-120b") is True

    # Now test live discovery pruning dead models already queued after the first 404
    cfg2 = AgentGlobalConfig(
        api_key="gsk_test_dummy_key_123456789012345",
        model="dead-model-1",
        fallback_models=["dead-model-2", "dead-model-3"],
        max_retries=0,
    )
    provider2 = GroqProvider(cfg2)
    tried_models = []

    async def fake_post_404(url, headers, payload, timeout):
        tried_models.append(payload["model"])
        if payload["model"] == "qwen/qwen3.8-27b":
            return 200, json.dumps({"choices": [{"message": {"content": "Live model worked"}}]}), {}
        return 404, '{"error":{"code":"model_not_found"}}', {}

    async def fake_get_models(url, headers, timeout=6.0):
        return 200, json.dumps({"data": [{"id": "qwen/qwen3.8-27b"}, {"id": "allam-2-7b"}]})

    provider2._post_json = fake_post_404
    provider2._get_json = fake_get_models
    res2 = await provider2.chat_completion(messages=[{"role": "user", "content": "hi"}])
    assert res2.content == "Live model worked"
    # dead-model-2 and dead-model-3 MUST have been pruned immediately without firing extra 404s!
    assert tried_models == ["dead-model-1", "qwen/qwen3.8-27b"]


@pytest.mark.asyncio
async def test_groq_provider_handles_413_with_compaction_and_fallback():
    """HTTP 413 (Request too large on TPM) compacts prompt & retries, then falls back cleanly to next model."""
    cfg = AgentGlobalConfig(
        api_key="gsk_test_dummy_key_123456789012345",
        model="qwen/qwen3.8-27b",
        fallback_models=["llama-3.3-70b-versatile"],
        max_retries=0,
    )
    provider = GroqProvider(cfg)
    calls = []

    async def fake_post(url, headers, payload, timeout):
        calls.append((payload["model"], len(payload["messages"]), payload.get("max_tokens")))
        # Model 1 always rejects with HTTP 413 TPM too large (even compacted)
        if payload["model"] == "qwen/qwen3.8-27b":
            return 413, '{"error":{"message":"Request too large for model `qwen/qwen3.8-27b` on input tokens per minute"}}', {}
        # Fallback model succeeds!
        return 200, json.dumps({"choices": [{"message": {"content": "Fallback handled it!"}}]}), {}

    provider._post_json = fake_post

    huge_messages = [{"role": "system", "content": "S" * 5000}] + [
        {"role": "user" if i % 2 == 0 else "assistant", "content": f"turn {i} " + ("x" * 2000)}
        for i in range(10)
    ]
    res = await provider.chat_completion(messages=huge_messages, max_tokens=2048)
    assert res.content == "Fallback handled it!"
    assert res.model == "llama-3.3-70b-versatile"
    # First call was full, second was compacted on qwen (max 5 msgs: 1 sys + 4 recent), third routed to fallback
    assert calls[0][0] == "qwen/qwen3.8-27b" and calls[0][1] == 11
    assert calls[1][0] == "qwen/qwen3.8-27b" and calls[1][1] <= 5 and calls[1][2] <= 1024
    assert calls[2][0] == "llama-3.3-70b-versatile"


@pytest.mark.asyncio
async def test_multi_provider_auto_discovery_and_automatic_failover(monkeypatch):
    """Verify ALL configured .env AI API keys are discovered and failed over automatically with native model isolation."""
    from ai_agent.provider import MultiProviderRouter, create_provider

    # Clear unrelated AI env keys first
    for k in (
        "AI_PROVIDER", "AI_PROVIDER_ORDER", "AI_API_KEY", "AI_API_BASE_URL", "AI_MODEL",
        "GROQ_API_KEY", "GOOGLE_API_KEY", "GEMINI_API_KEY", "OPENROUTER_API_KEY",
        "OPENAI_API_KEY", "DEEPSEEK_API_KEY", "MISTRAL_API_KEY", "OLLAMA_BASE_URL",
    ):
        monkeypatch.delenv(k, raising=False)

    monkeypatch.setenv("AI_PROVIDER", "groq")
    monkeypatch.setenv("GROQ_API_KEY", "gsk_test_groq_key_1234567890")
    monkeypatch.setenv("GOOGLE_API_KEY", "AIzaSyTestGeminiKey1234567890")
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-v1-testopenrouterkey12345")
    monkeypatch.setenv("OPENAI_API_KEY", "YOUR_PLACEHOLDER_KEY")  # must be ignored!

    cfg = AgentGlobalConfig.load()
    assert cfg.provider == "groq"
    assert [ep.name for ep in cfg.secondary_providers] == ["gemini", "openrouter"]

    router = create_provider(cfg)
    assert isinstance(router, MultiProviderRouter)
    assert router.active_provider_names == ["groq", "gemini", "openrouter"]

    # Wire mock HTTP handlers on each sub-provider
    called = []
    groq_prov = router._providers[0][1]
    gemini_prov = router._providers[1][1]
    openrouter_prov = router._providers[2][1]
    groq_prov.config.max_retries = 0
    gemini_prov.config.max_retries = 0
    openrouter_prov.config.max_retries = 0

    async def groq_post(url, headers, payload, timeout):
        called.append(("groq", url, payload["model"], headers["Authorization"]))
        return 429, '{"error":{"message":"Rate limit reached; try again in 45s"}}', {"Retry-After": "45"}

    async def gemini_post(url, headers, payload, timeout):
        called.append(("gemini", url, payload["model"], headers["Authorization"]))
        return 200, json.dumps({"choices": [{"message": {"content": "Served by Gemini failover!"}}], "model": payload["model"]}), {}

    async def or_post(url, headers, payload, timeout):
        called.append(("openrouter", url, payload["model"], headers["Authorization"]))
        return 200, json.dumps({"choices": [{"message": {"content": "Served by OpenRouter!"}}]}), {}

    groq_prov._post_json = groq_post
    gemini_prov._post_json = gemini_post
    openrouter_prov._post_json = or_post

    # Pass an explicit Groq model ID; when Groq 429s, Gemini MUST use its OWN model (`gemini-2.5-flash`), NOT Groq's!
    res = await router.chat_completion(
        messages=[{"role": "user", "content": "hello"}],
        model="openai/gpt-oss-120b",
    )
    assert res.content == "Served by Gemini failover!"
    assert res.used_fallback is True
    assert router.failover_count == 1
    assert any(c[0] == "groq" and "gsk_test_groq" in c[3] for c in called)
    gemini_calls = [c for c in called if c[0] == "gemini"]
    assert len(gemini_calls) == 1
    assert gemini_calls[0][2] == "gemini-flash-latest"
    assert "generativelanguage.googleapis.com" in gemini_calls[0][1]
    assert "AIzaSyTestGeminiKey" in gemini_calls[0][3]

    # Verify Gemini _discover_org_models strips 'models/' prefix and ranks gemini-flash-latest before gemma
    async def fake_gemini_models(url, headers, timeout=6.0):
        return 200, json.dumps({
            "data": [
                {"id": "models/gemma-4-26b-a4b-it"},
                {"id": "models/imagen-3.0-generate-002"},
                {"id": "models/gemini-2.5-pro"},
                {"id": "models/gemini-flash-latest"},
            ]
        })

    gemini_prov._get_json = fake_gemini_models
    gemini_prov._discovered_models = None
    discovered = await gemini_prov._discover_org_models(gemini_prov.config.api_base_url.rstrip("/"), {})
    assert discovered[0] == "gemini-flash-latest"
    assert "gemini-2.5-pro" in discovered
    assert not any("imagen" in m for m in discovered)
    assert not any(m.startswith("models/") for m in discovered)

    # Status telemetry shows Groq cooling down and Gemini healthy with 1 success
    st = {s["name"]: s for s in router.get_provider_status()}
    assert st["groq"]["cooldown_remaining"] > 0
    assert st["gemini"]["successes"] == 1
