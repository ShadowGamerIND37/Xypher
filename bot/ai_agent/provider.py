# ╔══════════════════════════════════════════════════════════════════╗
# ║   Xypher AI Agent V2 — LLM Provider Layer (Groq / OpenAI API)    ║
# ║   © 2026 ShadowGamerIND — MIT License                            ║
# ╚══════════════════════════════════════════════════════════════════╝

from __future__ import annotations

import asyncio
import json
import logging
import re
import uuid
from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional

import aiohttp

from .config import AgentGlobalConfig
from .models import ProviderMessage, ToolCallRequest

logger = logging.getLogger("xypher.ai_agent.provider")

_THINK_TAG_RE = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)


def strip_reasoning_tags(text: Optional[str]) -> str:
    if not text:
        return ""
    return _THINK_TAG_RE.sub("", text).strip()


def safe_parse_tool_arguments(raw_arguments: Any) -> tuple[Optional[Dict[str, Any]], Optional[str]]:
    if raw_arguments is None or raw_arguments == "":
        return {}, None
    if isinstance(raw_arguments, dict):
        return raw_arguments, None
    if not isinstance(raw_arguments, str):
        return None, f"Unsupported arguments type: {type(raw_arguments).__name__}"

    cleaned = raw_arguments.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```[a-zA-Z0-9_-]*\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned).strip()
    if not cleaned:
        return {}, None

    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start != -1 and end != -1 and end > start:
            try:
                parsed = json.loads(cleaned[start : end + 1])
            except json.JSONDecodeError:
                return None, f"Malformed JSON tool arguments: {exc}"
        else:
            return None, f"Malformed JSON tool arguments: {exc}"

    if not isinstance(parsed, dict):
        return None, f"Tool arguments JSON must be an object, got {type(parsed).__name__}"
    return parsed, None


class ProviderError(Exception):
    """Raised when the LLM provider fails after bounded retries."""

    def __init__(self, message: str, status_code: Optional[int] = None, retryable: bool = False):
        super().__init__(message)
        self.status_code = status_code
        self.retryable = retryable


class LLMProvider(ABC):
    """Abstract LLM provider interface keeping provider logic decoupled from agent orchestration."""

    @abstractmethod
    async def chat_completion(
        self,
        messages: List[Dict[str, Any]],
        tools: Optional[List[Dict[str, Any]]] = None,
        model: Optional[str] = None,
        temperature: float = 0.3,
        max_tokens: int = 2048,
        timeout: float = 45.0,
    ) -> ProviderMessage:
        """Send messages + optional tool schemas and return a normalized ProviderMessage."""

    @abstractmethod
    async def supports_tool_calling(self, model: str) -> bool:
        """Check whether the given model supports native OpenAI/Groq tool calling."""


class GroqProvider(LLMProvider):
    """Groq OpenAI-compatible chat completions provider with native tool calling, retries, and fallbacks."""

    # Models known to reject native tool calling or be non-chat models
    _NON_CHAT_KEYWORDS = ("whisper", "embed", "guard", "tts", "playai")
    _NO_NATIVE_TOOLS_KEYWORDS = ("gemma-7b", "mixtral-8x7b-instruct-legacy")

    def __init__(
        self,
        config: AgentGlobalConfig,
        session: Optional[aiohttp.ClientSession] = None,
    ):
        self.config = config
        self._external_session = session
        self._model_tool_support_cache: Dict[str, bool] = {}
        self._detected_model: Optional[str] = None

    def _get_api_key(self) -> str:
        import os
        return (os.getenv("GROQ_API_KEY") or self.config.api_key or "").strip()

    async def supports_tool_calling(self, model: str) -> bool:
        if model in self._model_tool_support_cache:
            return self._model_tool_support_cache[model]
        low = (model or "").lower()
        if any(k in low for k in self._NON_CHAT_KEYWORDS):
            self._model_tool_support_cache[model] = False
            return False
        if any(k in low for k in self._NO_NATIVE_TOOLS_KEYWORDS):
            self._model_tool_support_cache[model] = False
            return False
        self._model_tool_support_cache[model] = True
        return True

    async def resolve_model(self, requested_model: Optional[str] = None) -> str:
        if requested_model and requested_model.strip():
            return requested_model.strip()
        if self.config.model:
            return self.config.model
        if self._detected_model:
            return self._detected_model
        return "openai/gpt-oss-120b"

    async def _post_json(
        self,
        url: str,
        headers: Dict[str, str],
        payload: Dict[str, Any],
        timeout: float,
    ) -> tuple[int, str, Dict[str, str]]:
        client_timeout = aiohttp.ClientTimeout(total=timeout)
        if self._external_session is not None and not self._external_session.closed:
            async with self._external_session.post(url, headers=headers, json=payload, timeout=client_timeout) as resp:
                return resp.status, await resp.text(), dict(resp.headers)
        async with aiohttp.ClientSession(timeout=client_timeout) as session:
            async with session.post(url, headers=headers, json=payload) as resp:
                return resp.status, await resp.text(), dict(resp.headers)

    async def chat_completion(
        self,
        messages: List[Dict[str, Any]],
        tools: Optional[List[Dict[str, Any]]] = None,
        model: Optional[str] = None,
        temperature: float = 0.3,
        max_tokens: int = 2048,
        timeout: float = 45.0,
    ) -> ProviderMessage:
        api_key = self._get_api_key()
        if not api_key:
            raise ProviderError("GROQ_API_KEY is not configured.", status_code=401, retryable=False)

        primary_model = await self.resolve_model(model)
        candidate_models = [primary_model] + [
            m for m in self.config.fallback_models if m and m != primary_model
        ]

        base = self.config.api_base_url.rstrip("/")
        url = f"{base}/chat/completions"
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }

        last_error: Optional[Exception] = None
        for model_idx, current_model in enumerate(candidate_models):
            use_native_tools = bool(tools) and await self.supports_tool_calling(current_model)
            try:
                return await self._call_single_model(
                    url=url,
                    headers=headers,
                    model=current_model,
                    messages=messages,
                    tools=tools if use_native_tools else None,
                    fallback_tools=tools if (tools and not use_native_tools) else None,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    timeout=timeout,
                    used_fallback=(model_idx > 0),
                )
            except ProviderError as exc:
                last_error = exc
                low_msg = str(exc).lower()
                # If model rejected native tools / tool_use_failed, mark unsupported and try fallback mode or next model
                if tools and use_native_tools and exc.status_code == 400 and (
                    "tool" in low_msg or "function" in low_msg
                ):
                    logger.warning(
                        "Model %s rejected native tool calling (%s); retrying with structured JSON fallback.",
                        current_model,
                        exc,
                    )
                    self._model_tool_support_cache[current_model] = False
                    try:
                        return await self._call_single_model(
                            url=url,
                            headers=headers,
                            model=current_model,
                            messages=messages,
                            tools=None,
                            fallback_tools=tools,
                            temperature=temperature,
                            max_tokens=max_tokens,
                            timeout=timeout,
                            used_fallback=True,
                        )
                    except ProviderError as fb_exc:
                        last_error = fb_exc
                        continue
                # If model not found / decommissioned / rate limited after retries, try next fallback model
                if exc.status_code in (404, 429, 500, 502, 503, 504) or "decommissioned" in low_msg or "model_not_found" in low_msg:
                    logger.warning("Falling back from model %s due to: %s", current_model, exc)
                    continue
                raise

        raise last_error or ProviderError("All configured LLM models failed.")

    async def _call_single_model(
        self,
        url: str,
        headers: Dict[str, str],
        model: str,
        messages: List[Dict[str, Any]],
        tools: Optional[List[Dict[str, Any]]],
        fallback_tools: Optional[List[Dict[str, Any]]],
        temperature: float,
        max_tokens: int,
        timeout: float,
        used_fallback: bool,
    ) -> ProviderMessage:
        effective_messages = list(messages)
        if fallback_tools:
            effective_messages = self._inject_json_tool_instructions(effective_messages, fallback_tools)

        payload: Dict[str, Any] = {
            "model": model,
            "messages": effective_messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"

        max_retries = max(0, self.config.max_retries)
        for attempt in range(max_retries + 1):
            try:
                status, body, resp_headers = await self._post_json(url, headers, payload, timeout)
            except (aiohttp.ClientError, asyncio.TimeoutError) as exc:
                if attempt < max_retries:
                    await asyncio.sleep(min(1.5 * (2 ** attempt), 10.0))
                    continue
                raise ProviderError(f"Network error contacting Groq API: {exc}", retryable=True) from exc

            if status == 200:
                try:
                    data = json.loads(body)
                except json.JSONDecodeError as exc:
                    raise ProviderError(f"Invalid JSON response from provider: {exc}") from exc
                return self._parse_response(data, model=model, used_fallback=used_fallback, parse_json_tools=bool(fallback_tools))

            # Retryable HTTP status codes
            if status in (429, 500, 502, 503, 504) and attempt < max_retries:
                retry_after = resp_headers.get("Retry-After") or resp_headers.get("retry-after")
                try:
                    delay = float(retry_after) if retry_after else min(1.5 * (2 ** attempt), 12.0)
                except ValueError:
                    delay = min(1.5 * (2 ** attempt), 12.0)
                await asyncio.sleep(min(delay, 15.0))
                continue

            raise ProviderError(
                f"Groq API returned HTTP {status}: {body[:400]}",
                status_code=status,
                retryable=status in (429, 500, 502, 503, 504),
            )

        raise ProviderError("Groq API retries exhausted.", retryable=True)

    @staticmethod
    def _inject_json_tool_instructions(
        messages: List[Dict[str, Any]],
        tools: List[Dict[str, Any]],
    ) -> List[Dict[str, Any]]:
        """Fallback prompt injection of tool specs when a model does not support native `tools`."""
        compact_tools = [
            {
                "name": t["function"]["name"],
                "description": t["function"]["description"],
                "parameters": t["function"]["parameters"],
            }
            for t in tools
        ]
        fallback_sys = {
            "role": "system",
            "content": (
                "Native tool calling is unavailable on this model. To invoke tools, respond ONLY with a JSON block:\n"
                '```json\n{"tool_calls": [{"name": "tool_name", "arguments": {...}}]}\n```\n'
                "If no tools are needed, reply normally in plain text.\n"
                f"Available tools: {json.dumps(compact_tools)}"
            ),
        }
        return [fallback_sys, *messages]

    @classmethod
    def _parse_response(
        cls,
        data: Dict[str, Any],
        model: str,
        used_fallback: bool,
        parse_json_tools: bool = False,
    ) -> ProviderMessage:
        choices = data.get("choices") or []
        if not choices:
            raise ProviderError("Provider returned empty choices list.")

        choice = choices[0]
        message = choice.get("message") or {}
        raw_content = message.get("content") or ""
        cleaned_content = strip_reasoning_tags(raw_content)
        finish_reason = choice.get("finish_reason")
        usage = data.get("usage") or {}

        parsed_calls: List[ToolCallRequest] = []
        raw_tool_calls = message.get("tool_calls") or []
        for idx, tc in enumerate(raw_tool_calls):
            fn = tc.get("function") or {}
            tool_name = str(fn.get("name") or "").strip()
            call_id = str(tc.get("id") or f"call_{uuid.uuid4().hex[:10]}_{idx}")
            raw_args = fn.get("arguments")
            args, err = safe_parse_tool_arguments(raw_args)
            parsed_calls.append(
                ToolCallRequest(
                    call_id=call_id,
                    tool_name=tool_name,
                    arguments=args if args is not None else {},
                    raw_arguments=raw_args if isinstance(raw_args, str) else json.dumps(raw_args or {}),
                    parse_error=err,
                )
            )

        # Fallback JSON tool-call extraction if no native tool calls were emitted
        if not parsed_calls and (parse_json_tools or '"tool_calls"' in cleaned_content):
            extracted = cls._extract_json_tool_calls(cleaned_content)
            if extracted:
                parsed_calls.extend(extracted)
                cleaned_content = ""

        return ProviderMessage(
            content=cleaned_content,
            tool_calls=parsed_calls,
            model=data.get("model") or model,
            finish_reason=finish_reason,
            usage=usage if isinstance(usage, dict) else {},
            used_fallback=used_fallback,
        )

    @staticmethod
    def _extract_json_tool_calls(content: str) -> List[ToolCallRequest]:
        """Extract structured JSON tool calls emitted in text fallback mode."""
        if not content:
            return []
        candidates = re.findall(r"```(?:json)?\s*(\{.*?\})\s*```", content, flags=re.DOTALL)
        if not candidates and content.strip().startswith("{"):
            candidates = [content.strip()]

        for block in candidates:
            try:
                obj = json.loads(block)
            except json.JSONDecodeError:
                continue
            if isinstance(obj, dict) and isinstance(obj.get("tool_calls"), list):
                calls: List[ToolCallRequest] = []
                for idx, item in enumerate(obj["tool_calls"]):
                    if not isinstance(item, dict) or not item.get("name"):
                        continue
                    args = item.get("arguments")
                    if isinstance(args, str):
                        parsed_args, err = safe_parse_tool_arguments(args)
                    elif isinstance(args, dict):
                        parsed_args, err = args, None
                    else:
                        parsed_args, err = {}, None
                    calls.append(
                        ToolCallRequest(
                            call_id=f"fb_call_{uuid.uuid4().hex[:8]}_{idx}",
                            tool_name=str(item["name"]).strip(),
                            arguments=parsed_args or {},
                            raw_arguments=json.dumps(parsed_args or {}),
                            parse_error=err,
                        )
                    )
                if calls:
                    return calls
        return []
