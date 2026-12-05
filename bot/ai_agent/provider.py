# ╔══════════════════════════════════════════════════════════════════╗
# ║   Xypher AI Agent V2 — LLM Provider Layer (Groq / OpenAI API)    ║
# ║   © 2026 ShadowGamerIND — MIT License                            ║
# ╚══════════════════════════════════════════════════════════════════╝

from __future__ import annotations

import asyncio
import json
import logging
import re
import time
import uuid
from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional, Tuple

import aiohttp

from .config import AgentGlobalConfig
from .models import ProviderMessage, ToolCallRequest

logger = logging.getLogger("xypher.ai_agent.provider")

_THINK_TAG_RE = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)
_TRY_AGAIN_RE = re.compile(r"try again in\s+(\d+(?:\.\d+)?)\s*(ms|s|m)\b", re.IGNORECASE)


def strip_reasoning_tags(text: Optional[str]) -> str:
    if not text:
        return ""
    return _THINK_TAG_RE.sub("", text).strip()


def parse_retry_after_seconds(
    resp_headers: Optional[Dict[str, str]] = None,
    body: str = "",
) -> Optional[float]:
    """Parse exact rate-limit wait duration from HTTP headers or Groq error text."""
    headers = resp_headers or {}
    for key in ("Retry-After", "retry-after"):
        raw = headers.get(key)
        if raw:
            try:
                val = float(str(raw).strip())
                if val >= 0:
                    return val
            except ValueError:
                pass

    if body:
        match = _TRY_AGAIN_RE.search(body)
        if match:
            amount = float(match.group(1))
            unit = match.group(2).lower()
            if unit == "ms":
                return max(0.2, amount / 1000.0)
            if unit == "m":
                return amount * 60.0
            return amount
    return None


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

    def __init__(
        self,
        message: str,
        status_code: Optional[int] = None,
        retryable: bool = False,
        retry_after: Optional[float] = None,
    ):
        super().__init__(message)
        self.status_code = status_code
        self.retryable = retryable
        self.retry_after = retry_after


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
    """
    Groq OpenAI-compatible chat completions provider with:
    - Native tool calling + structured JSON fallback
    - Per-model 404/decommissioned circuit breaker (zero repeated dead-model hits)
    - Per-model 429 cooldown tracking (instant failover without retry storms)
    - Lazy org model auto-discovery (/models)
    - Throttled, zero-spam logging
    """

    _NON_CHAT_KEYWORDS = (
        "whisper",
        "embed",
        "guard",
        "tts",
        "playai",
        "orpheus",
        "distil-whisper",
        "safeguard",
        "imagen",
        "veo",
        "aqa",
        "bison",
        "learnlm",
        "robotics",
        "computer-use",
        "deep-research",
        "audio",
        "image-generation",
    )
    _NO_NATIVE_TOOLS_KEYWORDS = ("gemma-7b", "mixtral-8x7b-instruct-legacy")

    _UNAVAILABLE_TTL_SECONDS = 3600.0
    _DISCOVERY_TTL_SECONDS = 3600.0
    _LOG_THROTTLE_SECONDS = 60.0
    _MAX_INLINE_WAIT_SECONDS = 4.0
    _MAX_ALL_COOLING_WAIT_SECONDS = 15.0

    def __init__(
        self,
        config: AgentGlobalConfig,
        session: Optional[aiohttp.ClientSession] = None,
        extra_headers: Optional[Dict[str, str]] = None,
    ):
        self.config = config
        self._external_session = session
        self._extra_headers: Dict[str, str] = dict(extra_headers or {})
        self._model_tool_support_cache: Dict[str, bool] = {}
        self._detected_model: Optional[str] = None

        # Circuit breakers & cooldown state (monotonic timestamps)
        self._unavailable_models: Dict[str, float] = {}
        self._model_cooldowns: Dict[str, float] = {}
        self._log_throttle: Dict[str, float] = {}

        # Optional live org model discovery cache
        self._discovered_models: Optional[List[str]] = None
        self._discovered_at: float = 0.0

    @property
    def active_provider_names(self) -> List[str]:
        return [self.config.provider or "groq"]

    def get_provider_status(self) -> List[Dict[str, Any]]:
        return [
            {
                "name": self.config.provider or "groq",
                "model": self.config.model,
                "primary": True,
                "cooldown_remaining": 0.0,
                "successes": 0,
                "failures": 0,
            }
        ]

    def _get_api_key(self) -> str:
        import os

        if self.config.api_key and self.config.api_key.strip():
            return self.config.api_key.strip()

        provider = (self.config.provider or "groq").lower()
        provider_key_envs = {
            "groq": ("GROQ_API_KEY",),
            "gemini": ("GEMINI_API_KEY", "GOOGLE_API_KEY"),
            "google": ("GEMINI_API_KEY", "GOOGLE_API_KEY"),
            "openai": ("OPENAI_API_KEY",),
            "openrouter": ("OPENROUTER_API_KEY",),
            "deepseek": ("DEEPSEEK_API_KEY",),
            "mistral": ("MISTRAL_API_KEY",),
            "ollama": ("OLLAMA_API_KEY",),
        }.get(provider, ("GROQ_API_KEY",))
        for env_name in provider_key_envs:
            val = (os.getenv(env_name) or "").strip()
            if val:
                return val
        return (
            os.getenv("AI_API_KEY")
            or ("ollama" if provider == "ollama" else "")
        ).strip()

    async def chat_completion_with_image(
        self,
        prompt: str,
        image_bytes: bytes,
        mime_type: str = "image/png",
        model: Optional[str] = None,
        timeout: float = 45.0,
    ) -> ProviderMessage:
        """Analyze an image/screenshot using an OpenAI-compatible vision model."""
        import base64

        b64 = base64.b64encode(image_bytes).decode("ascii")
        vision_model = (model or self.config.vision_model or "meta-llama/llama-4-scout-17b-16e-instruct").strip()
        messages = [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {"type": "image_url", "image_url": {"url": f"data:{mime_type};base64,{b64}"}},
                ],
            }
        ]
        return await self.chat_completion(
            messages=messages,
            tools=None,
            model=vision_model,
            temperature=0.2,
            max_tokens=1536,
            timeout=timeout,
        )

    def _log_throttled(self, level: int, key: str, message: str, *args: Any) -> None:
        now = time.monotonic()
        last = self._log_throttle.get(key, 0.0)
        if now - last >= self._LOG_THROTTLE_SECONDS:
            self._log_throttle[key] = now
            logger.log(level, message, *args)

    def _is_model_unavailable(self, model: str) -> bool:
        expires = self._unavailable_models.get(model)
        if expires is None:
            return False
        if time.monotonic() >= expires:
            self._unavailable_models.pop(model, None)
            return False
        return True

    def _mark_model_unavailable(self, model: str, reason: str = "not found") -> None:
        already = self._is_model_unavailable(model)
        self._unavailable_models[model] = time.monotonic() + self._UNAVAILABLE_TTL_SECONDS
        if not already:
            logger.info(
                "Model '%s' is unavailable (%s); caching skip for 60m to avoid repeated 404s.",
                model,
                reason,
            )

    def _get_model_cooldown_remaining(self, model: str) -> float:
        until = self._model_cooldowns.get(model, 0.0)
        remaining = until - time.monotonic()
        if remaining <= 0:
            self._model_cooldowns.pop(model, None)
            return 0.0
        return remaining

    def _set_model_cooldown(self, model: str, seconds: float) -> None:
        clamped = max(1.0, min(seconds, 120.0))
        self._model_cooldowns[model] = time.monotonic() + clamped

    @classmethod
    def _is_chat_model_id(cls, model_id: str) -> bool:
        low = (model_id or "").lower().strip()
        if not low:
            return False
        return not any(k in low for k in cls._NON_CHAT_KEYWORDS)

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

    async def _get_json(
        self,
        url: str,
        headers: Dict[str, str],
        timeout: float = 6.0,
    ) -> tuple[int, str]:
        client_timeout = aiohttp.ClientTimeout(total=timeout)
        if self._external_session is not None and not self._external_session.closed:
            async with self._external_session.get(url, headers=headers, timeout=client_timeout) as resp:
                return resp.status, await resp.text()
        async with aiohttp.ClientSession(timeout=client_timeout) as session:
            async with session.get(url, headers=headers) as resp:
                return resp.status, await resp.text()

    async def _discover_org_models(self, base: str, headers: Dict[str, str]) -> List[str]:
        """Lazily fetch live chat models enabled on this AI provider (cached 1h)."""
        now = time.monotonic()
        if self._discovered_models is not None and (now - self._discovered_at) < self._DISCOVERY_TTL_SECONDS:
            return self._discovered_models

        self._discovered_at = now
        provider_name = (self.config.provider or "groq").lower()
        try:
            status, body = await self._get_json(f"{base}/models", headers=headers, timeout=5.0)
            if status != 200:
                self._discovered_models = []
                return []
            payload = json.loads(body)
            raw_items = payload.get("data") or []
            live_ids: List[str] = []
            for item in raw_items:
                if not isinstance(item, dict):
                    continue
                mid = str(item.get("id") or "").strip()
                if provider_name == "gemini" and mid.startswith("models/"):
                    mid = mid[len("models/"):]
                if self._is_chat_model_id(mid) and mid not in live_ids:
                    live_ids.append(mid)

            # Provider-aware ranking so each provider picks its strongest chat/tool model first
            preferred_by_provider: Dict[str, Tuple[str, ...]] = {
                "groq": (
                    "openai/gpt-oss-120b",
                    "openai/gpt-oss-20b",
                    "qwen/qwen3.8-27b",
                    "qwen/qwen3-32b",
                    "meta-llama/llama-4-maverick-17b-128e-instruct",
                    "meta-llama/llama-4-scout-17b-16e-instruct",
                    "llama-3.3-70b-versatile",
                    "llama-3.1-8b-instant",
                    "allam-2-7b",
                ),
                "gemini": (
                    "gemini-flash-latest",
                    "gemini-2.5-flash",
                    "gemini-2.5-pro",
                    "gemini-pro-latest",
                    "gemini-2.0-flash",
                    "gemini-flash-lite-latest",
                ),
                "openai": (
                    "gpt-4o-mini",
                    "gpt-4.1-mini",
                    "gpt-4o",
                    "gpt-4.1",
                ),
                "openrouter": (
                    "openai/gpt-4o-mini",
                    "google/gemini-2.5-flash",
                    "meta-llama/llama-3.3-70b-instruct:free",
                    "qwen/qwen-2.5-72b-instruct:free",
                ),
            }
            preferred_order = preferred_by_provider.get(provider_name, ())
            ranked: List[str] = [m for m in preferred_order if m in live_ids]
            for m in live_ids:
                if m not in ranked:
                    ranked.append(m)
            self._discovered_models = ranked
            if ranked:
                logger.info(
                    "Discovered %d live %s chat model(s): %s",
                    len(ranked),
                    provider_name,
                    ", ".join(ranked[:6]),
                )
            return ranked
        except Exception:
            self._discovered_models = []
            return []

    def _build_candidate_models(self, primary_model: str) -> List[str]:
        ordered: List[str] = []
        for m in [primary_model, *self.config.fallback_models, *(self._discovered_models or [])]:
            if m and m not in ordered and not self._is_model_unavailable(m):
                ordered.append(m)
        # If we already discovered live org models, exclude configured models absent from live org list
        if self._discovered_models:
            live_set = set(self._discovered_models)
            filtered = [m for m in ordered if m in live_set]
            if filtered:
                ordered = filtered
        return ordered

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
            raise ProviderError(
                f"API key for provider '{self.config.provider}' is not configured.",
                status_code=401,
                retryable=False,
            )

        primary_model = await self.resolve_model(model)
        base = self.config.api_base_url.rstrip("/")
        url = f"{base}/chat/completions"
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }
        if self._extra_headers:
            headers.update(self._extra_headers)

        candidates = self._build_candidate_models(primary_model)
        if not candidates:
            await self._discover_org_models(base, headers)
            candidates = self._build_candidate_models(primary_model)
        if not candidates:
            # Last resort: reset unavailable cache if every single model got marked unavailable
            self._unavailable_models.clear()
            candidates = [primary_model]

        # Partition into immediately ready models vs currently cooling-down models
        ready_models: List[str] = []
        cooling_models: List[Tuple[float, str]] = []
        for m in candidates:
            rem = self._get_model_cooldown_remaining(m)
            if rem <= 0:
                ready_models.append(m)
            else:
                cooling_models.append((rem, m))

        # If every candidate is cooling down, wait once if shortest cooldown is brief
        if not ready_models and cooling_models:
            cooling_models.sort(key=lambda pair: pair[0])
            shortest_wait, soonest_model = cooling_models[0]
            if shortest_wait <= min(self._MAX_ALL_COOLING_WAIT_SECONDS, max(2.0, timeout - 5.0)):
                self._log_throttled(
                    logging.INFO,
                    f"wait:{soonest_model}",
                    "All Groq models briefly cooling down; waiting %.1fs for '%s'.",
                    shortest_wait,
                    soonest_model,
                )
                await asyncio.sleep(shortest_wait + 0.15)
                ready_models = [soonest_model]
            else:
                raise ProviderError(
                    f"Groq token rate limit reached across available models. Please try again in ~{int(shortest_wait) + 1}s.",
                    status_code=429,
                    retryable=True,
                    retry_after=shortest_wait,
                )

        last_error: Optional[ProviderError] = None
        last_rate_limit_error: Optional[ProviderError] = None
        attempted_models: set[str] = set()
        queue = list(ready_models)
        did_discover = False

        while queue:
            current_model = queue.pop(0)
            if current_model in attempted_models or self._is_model_unavailable(current_model):
                continue
            attempted_models.add(current_model)

            use_native_tools = bool(tools) and await self.supports_tool_calling(current_model)
            used_fallback = current_model != primary_model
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
                    used_fallback=used_fallback,
                )
            except ProviderError as exc:
                last_error = exc
                low_msg = str(exc).lower()

                # 1) Native tool-calling 400 error:
                #    - Transient `tool_use_failed` / `failed_generation`: retry THIS request in JSON tool mode
                #      WITHOUT permanently disabling native tools for a capable model.
                #    - Genuine unsupported-tools error: permanently cache JSON tool mode for that model.
                if tools and use_native_tools and exc.status_code == 400 and (
                    "tool" in low_msg or "function" in low_msg
                ):
                    is_permanent_unsupported = (
                        "does not support" in low_msg
                        or "not supported" in low_msg
                        or "unsupported" in low_msg
                    )
                    is_transient_tool_gen = (not is_permanent_unsupported) and (
                        "tool_use_failed" in low_msg
                        or "failed_generation" in low_msg
                        or "failed to call a function" in low_msg
                    )
                    if is_transient_tool_gen:
                        self._log_throttled(
                            logging.INFO,
                            f"toolgen:{current_model}",
                            "Model '%s' emitted malformed native tool call (tool_use_failed); retrying once in JSON tool mode.",
                            current_model,
                        )
                    else:
                        self._log_throttled(
                            logging.INFO,
                            f"notools:{current_model}",
                            "Model '%s' rejected native tools; switching it to structured JSON tool mode.",
                            current_model,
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
                        if fb_exc.status_code == 429:
                            wait_s = fb_exc.retry_after or 15.0
                            self._set_model_cooldown(current_model, wait_s)
                            last_rate_limit_error = ProviderError(
                                f"Groq rate limit reached on `{current_model}`. Please try again in ~{int(wait_s) + 1}s.",
                                status_code=429,
                                retryable=True,
                                retry_after=wait_s,
                            )
                        continue

                # 1b) Payload / TPM too large (HTTP 413) -> retry ONCE with compacted messages/tools, then failover!
                if exc.status_code == 413 or "request too large" in low_msg or "payload too large" in low_msg:
                    self._log_throttled(
                        logging.INFO,
                        f"413:{current_model}",
                        "Model '%s' hit Groq HTTP 413 (input too large for model TPM); compacting prompt and retrying / routing to fallback.",
                        current_model,
                    )
                    compact_msgs = self._compact_messages_for_token_limit(messages)
                    compact_tools = self._compact_tools_for_token_limit(tools, messages, max_tools=12)
                    try:
                        return await self._call_single_model(
                            url=url,
                            headers=headers,
                            model=current_model,
                            messages=compact_msgs,
                            tools=compact_tools if use_native_tools else None,
                            fallback_tools=compact_tools if (compact_tools and not use_native_tools) else None,
                            temperature=temperature,
                            max_tokens=min(max_tokens, 1024),
                            timeout=timeout,
                            used_fallback=True,
                        )
                    except ProviderError as compact_exc:
                        last_error = compact_exc
                        if compact_exc.status_code == 429:
                            wait_s = compact_exc.retry_after or 15.0
                            self._set_model_cooldown(current_model, wait_s)
                            last_rate_limit_error = ProviderError(
                                f"Groq rate limit reached on `{current_model}`. Please try again in ~{int(wait_s) + 1}s.",
                                status_code=429,
                                retryable=True,
                                retry_after=wait_s,
                            )
                        elif not did_discover:
                            did_discover = True
                            discovered = await self._discover_org_models(base, headers)
                            for dm in discovered:
                                if dm not in attempted_models and dm not in queue and not self._is_model_unavailable(dm):
                                    if self._get_model_cooldown_remaining(dm) <= 0:
                                        queue.append(dm)
                        continue

                # 2) Model does not exist / decommissioned -> circuit-break it & prune dead models from queue
                if exc.status_code == 404 or "model_not_found" in low_msg or "decommissioned" in low_msg or "does not exist" in low_msg:
                    self._mark_model_unavailable(current_model, reason="404 / model_not_found")
                    if not did_discover:
                        did_discover = True
                        discovered = await self._discover_org_models(base, headers)
                        if discovered:
                            live_set = set(discovered)
                            # Immediately prune remaining non-live models already in queue so we don't fire wasted 404s
                            pruned_queue: List[str] = []
                            for qm in queue:
                                if qm in live_set:
                                    pruned_queue.append(qm)
                                else:
                                    self._unavailable_models[qm] = time.monotonic() + self._UNAVAILABLE_TTL_SECONDS
                            queue = pruned_queue
                            for dm in discovered:
                                if dm not in attempted_models and dm not in queue and not self._is_model_unavailable(dm):
                                    if self._get_model_cooldown_remaining(dm) <= 0:
                                        queue.append(dm)
                    continue

                # 3) Rate limited (429) -> record exact per-model cooldown & silently try next model
                if exc.status_code == 429:
                    wait_s = exc.retry_after or 15.0
                    self._set_model_cooldown(current_model, wait_s)
                    last_rate_limit_error = ProviderError(
                        f"Groq rate limit reached on `{current_model}`. Please try again in ~{int(wait_s) + 1}s.",
                        status_code=429,
                        retryable=True,
                        retry_after=wait_s,
                    )
                    self._log_throttled(
                        logging.INFO,
                        f"429:{current_model}",
                        "Model '%s' hit Groq 429 TPM limit (cooldown %.1fs); routing to fallback.",
                        current_model,
                        wait_s,
                    )
                    continue

                # 4) Transient 5xx -> concise throttled log & try next fallback model
                if exc.status_code in (500, 502, 503, 504):
                    self._log_throttled(
                        logging.WARNING,
                        f"5xx:{current_model}",
                        "Model '%s' returned HTTP %s; routing to fallback.",
                        current_model,
                        exc.status_code,
                    )
                    continue

                raise

        # Never mask a real 429 rate-limit error with a dead fallback model's 404!
        if last_rate_limit_error is not None:
            raise last_rate_limit_error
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
                    await asyncio.sleep(min(1.2 * (2 ** attempt), 6.0))
                    continue
                raise ProviderError(f"Network error contacting Groq API: {exc}", retryable=True) from exc

            if status == 200:
                try:
                    data = json.loads(body)
                except json.JSONDecodeError as exc:
                    raise ProviderError(f"Invalid JSON response from provider: {exc}") from exc
                return self._parse_response(
                    data,
                    model=model,
                    used_fallback=used_fallback,
                    parse_json_tools=bool(fallback_tools),
                )

            if status == 429:
                retry_after = parse_retry_after_seconds(resp_headers, body)
                # Only retry inline if the cooldown is very short (<= 4s); otherwise immediately fail over to next model!
                if attempt < max_retries and retry_after is not None and retry_after <= self._MAX_INLINE_WAIT_SECONDS:
                    await asyncio.sleep(max(0.1, retry_after))
                    continue
                if attempt == 0 and max_retries > 0 and retry_after is None:
                    await asyncio.sleep(1.0)
                    continue
                raise ProviderError(
                    f"Groq API rate limited on {model} (HTTP 429).",
                    status_code=429,
                    retryable=True,
                    retry_after=retry_after or 15.0,
                )

            if status in (500, 502, 503, 504) and attempt < max_retries:
                await asyncio.sleep(min(1.0 * (2 ** attempt), 6.0))
                continue

            raise ProviderError(
                f"Groq API returned HTTP {status}: {body[:240]}",
                status_code=status,
                retryable=status in (413, 429, 500, 502, 503, 504),
            )

        raise ProviderError("Groq API retries exhausted.", retryable=True)

    @staticmethod
    def _compact_messages_for_token_limit(
        messages: List[Dict[str, Any]],
        max_system_chars: int = 2400,
        max_msg_chars: int = 1200,
        keep_recent: int = 4,
    ) -> List[Dict[str, Any]]:
        """Shrink oversized system prompts, old history, and tool payloads to fit tight per-model TPM limits (HTTP 413)."""
        if not messages:
            return []

        system_msgs = [dict(m) for m in messages if m.get("role") == "system"]
        non_system = [dict(m) for m in messages if m.get("role") != "system"]

        # Keep primary system prompt + compact live server snapshot so channel/guild IDs survive compaction
        compacted: List[Dict[str, Any]] = []
        if system_msgs:
            sys_m = system_msgs[0]
            sc = str(sys_m.get("content") or "")
            if len(sc) > max_system_chars:
                sys_m["content"] = sc[:max_system_chars] + "\n...[trimmed for token limit]"
            compacted.append(sys_m)
        if len(system_msgs) > 1:
            snap_m = system_msgs[1]
            snap_c = str(snap_m.get("content") or "")
            if len(snap_c) > 900:
                snap_m["content"] = snap_c[:900] + "\n...[snapshot trimmed]"
            compacted.append(snap_m)

        tail = non_system[-keep_recent:] if len(non_system) > keep_recent else non_system
        # Ensure we don't start with an orphaned tool message
        while tail and tail[0].get("role") == "tool":
            tail = tail[1:]
        if not tail and non_system:
            tail = [non_system[-1]]

        for m in tail:
            content = m.get("content")
            if isinstance(content, str) and len(content) > max_msg_chars:
                m["content"] = content[:max_msg_chars] + "\n...[trimmed]"
            compacted.append(m)
        return compacted

    @staticmethod
    def _compact_tools_for_token_limit(
        tools: Optional[List[Dict[str, Any]]],
        messages: List[Dict[str, Any]],
        max_tools: int = 12,
        max_desc_chars: int = 100,
    ) -> Optional[List[Dict[str, Any]]]:
        """
        Keep the most relevant tools for the user's latest request under HTTP 413 token limits.
        Avoids blind prefix slicing (`tools[:8]`) that could drop mutating action tools like
        `clone_channel` or `create_channel` behind read-only inspection tools.
        """
        if not tools:
            return tools

        # Extract keywords from the latest user prompt
        latest_user = ""
        for msg in reversed(messages):
            if msg.get("role") == "user":
                latest_user = str(msg.get("content") or "").lower()
                break

        stopwords = {
            "the", "and", "for", "with", "this", "that", "from", "into", "your",
            "you", "can", "please", "want", "need", "call", "called", "make",
            "are", "was", "were", "have", "has", "not", "but", "all", "its",
            "one", "two", "out", "now", "just", "here", "there", "then",
        }
        user_tokens = {
            tok for tok in re.findall(r"[a-z0-9]+", latest_user)
            if len(tok) >= 3 and tok not in stopwords
        }
        # Treat Discord channel mentions (<#id> or #name) as strong channel signal
        if "#" in latest_user:
            user_tokens.add("channel")
        read_only_prefixes = ("get_", "list_", "inspect_", "find_", "check_")

        def _score(item: Tuple[int, Dict[str, Any]]) -> Tuple[int, int, int]:
            idx, schema = item
            fn = schema.get("function") or {}
            name = str(fn.get("name") or "").lower()
            desc = str(fn.get("description") or "").lower()
            name_tokens = {t for t in re.findall(r"[a-z0-9]+", name) if t not in stopwords}
            desc_tokens = {t for t in re.findall(r"[a-z0-9]+", desc) if t not in stopwords}
            overlap = len(user_tokens & name_tokens) * 3 + len(user_tokens & desc_tokens)
            is_read_only = 1 if name.startswith(read_only_prefixes) else 0
            # Higher overlap first, action tools ahead of read-only helpers, then original priority order
            return (-overlap, is_read_only, idx)

        ranked = [schema for _, schema in sorted(enumerate(tools), key=_score)][:max_tools]
        compacted: List[Dict[str, Any]] = []
        for schema in ranked:
            fn = dict(schema.get("function") or {})
            desc = str(fn.get("description") or "")
            if len(desc) > max_desc_chars:
                fn["description"] = desc[: max_desc_chars - 3].rstrip() + "..."
            compacted.append({"type": schema.get("type", "function"), "function": fn})
        return compacted

    @staticmethod
    def _flatten_messages_for_json_tools(messages: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        Convert any OpenAI native `tool_calls` / `role: "tool"` messages into plain
        `assistant` / `user` messages so providers accept requests when `tools` is omitted.
        """
        flattened: List[Dict[str, Any]] = []
        for msg in messages:
            role = msg.get("role")
            if role == "tool":
                tname = msg.get("name") or "tool"
                tcontent = msg.get("content") or ""
                flattened.append({
                    "role": "user",
                    "content": f"[Tool Result: {tname}]\n{tcontent}",
                })
            elif role == "assistant" and msg.get("tool_calls"):
                calls = msg.get("tool_calls") or []
                parts = []
                if msg.get("content"):
                    parts.append(str(msg["content"]))
                for tc in calls:
                    fn = tc.get("function") or {}
                    parts.append(f"[Called tool {fn.get('name', 'unknown')} with {fn.get('arguments', '{}')}]")
                flattened.append({
                    "role": "assistant",
                    "content": "\n".join(parts) or "Calling tool.",
                })
            else:
                flattened.append({"role": role or "user", "content": msg.get("content") or ""})
        return flattened

    @classmethod
    def _inject_json_tool_instructions(
        cls,
        messages: List[Dict[str, Any]],
        tools: List[Dict[str, Any]],
    ) -> List[Dict[str, Any]]:
        """Fallback prompt injection of tool specs when native `tools` is unavailable or failed."""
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
                "Native tool calling is unavailable for this turn. To invoke tools, respond ONLY with a JSON block:\n"
                '```json\n{"tool_calls": [{"name": "tool_name", "arguments": {...}}]}\n```\n'
                "If no tools are needed, reply normally in plain text.\n"
                f"Available tools: {json.dumps(compact_tools)}"
            ),
        }
        return [fallback_sys, *cls._flatten_messages_for_json_tools(messages)]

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


# Multi-provider alias & automatic failover router for Xypher AI V5
OpenAICompatibleProvider = GroqProvider


class MultiProviderRouter(LLMProvider):
    """
    Automatic Multi-Provider Failover Router for Xypher AI V5.
    Uses ALL configured AI API keys in `.env` in priority order (e.g., Groq -> Gemini -> OpenRouter -> OpenAI -> DeepSeek -> Mistral):
    - Primary provider handles requests normally using its configured model.
    - On 429 rate limit, 413 TPM limit, 401/402/403 auth/billing error, 5xx, or network outage,
      seamlessly fails over to the next configured provider using THAT provider's native model!
    - Tracks per-provider cooldowns and live failover telemetry for `/ai status`.
    """

    def __init__(self, providers: List[Tuple[str, OpenAICompatibleProvider]]):
        if not providers:
            raise ValueError("MultiProviderRouter requires at least one provider.")
        self._providers: List[Tuple[str, OpenAICompatibleProvider]] = list(providers)
        self._cooldowns: Dict[str, float] = {}
        self._stats: Dict[str, Dict[str, Any]] = {
            name: {"successes": 0, "failures": 0, "last_error": None}
            for name, _ in self._providers
        }
        self._failover_count: int = 0

    @property
    def config(self) -> AgentGlobalConfig:
        return self._providers[0][1].config

    @property
    def active_provider_names(self) -> List[str]:
        return [name for name, _ in self._providers]

    @property
    def failover_count(self) -> int:
        return self._failover_count

    def _cooldown_remaining(self, name: str) -> float:
        until = self._cooldowns.get(name, 0.0)
        return max(0.0, until - time.monotonic())

    def _set_cooldown(self, name: str, seconds: float) -> None:
        self._cooldowns[name] = time.monotonic() + max(5.0, min(seconds, 600.0))

    def get_provider_status(self) -> List[Dict[str, Any]]:
        out: List[Dict[str, Any]] = []
        for idx, (name, prov) in enumerate(self._providers):
            st = self._stats.get(name) or {}
            out.append(
                {
                    "name": name,
                    "model": prov.config.model,
                    "primary": idx == 0,
                    "cooldown_remaining": round(self._cooldown_remaining(name), 1),
                    "successes": int(st.get("successes", 0)),
                    "failures": int(st.get("failures", 0)),
                    "last_error": st.get("last_error"),
                }
            )
        return out

    async def resolve_model(self, requested_model: Optional[str] = None) -> str:
        return await self._providers[0][1].resolve_model(requested_model)

    async def supports_tool_calling(self, model: str) -> bool:
        return await self._providers[0][1].supports_tool_calling(model)

    async def chat_completion_with_image(
        self,
        prompt: str,
        image_bytes: bytes,
        mime_type: str = "image/png",
        model: Optional[str] = None,
        timeout: float = 45.0,
    ) -> ProviderMessage:
        last_err: Optional[Exception] = None
        for idx, (name, prov) in enumerate(self._providers):
            try:
                return await prov.chat_completion_with_image(
                    prompt=prompt,
                    image_bytes=image_bytes,
                    mime_type=mime_type,
                    model=model if idx == 0 else None,
                    timeout=timeout,
                )
            except ProviderError as exc:
                last_err = exc
                logger.warning("Vision call failed on provider '%s' (%s); trying next provider.", name, exc.status_code or exc)
                continue
        raise last_err or ProviderError("All configured AI vision providers failed.")

    async def chat_completion(
        self,
        messages: List[Dict[str, Any]],
        tools: Optional[List[Dict[str, Any]]] = None,
        model: Optional[str] = None,
        temperature: float = 0.3,
        max_tokens: int = 2048,
        timeout: float = 45.0,
    ) -> ProviderMessage:
        # Try ready providers first; if all are cooling down, still try them ordered by shortest remaining cooldown
        ready: List[Tuple[int, str, OpenAICompatibleProvider]] = []
        cooling: List[Tuple[float, int, str, OpenAICompatibleProvider]] = []
        for idx, (name, prov) in enumerate(self._providers):
            rem = self._cooldown_remaining(name)
            if rem <= 0.0:
                ready.append((idx, name, prov))
            else:
                cooling.append((rem, idx, name, prov))

        cooling.sort(key=lambda item: item[0])
        ordered = ready + [(idx, name, prov) for _, idx, name, prov in cooling]

        last_error: Optional[ProviderError] = None
        for attempt_idx, (orig_idx, name, prov) in enumerate(ordered):
            # Only pass caller's explicit model override to the primary provider so Groq model IDs
            # are never forwarded blindly to Gemini/OpenAI/OpenRouter!
            effective_model = model if orig_idx == 0 else None
            try:
                res = await prov.chat_completion(
                    messages=messages,
                    tools=tools,
                    model=effective_model,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    timeout=timeout,
                )
                self._stats[name]["successes"] += 1
                self._stats[name]["last_error"] = None
                if orig_idx > 0:
                    res.used_fallback = True
                if attempt_idx > 0:
                    self._failover_count += 1
                return res
            except ProviderError as exc:
                last_error = exc
                self._stats[name]["failures"] += 1
                self._stats[name]["last_error"] = f"HTTP {exc.status_code}" if exc.status_code else str(exc)[:60]

                # Assign smart cooldown before failing over to next configured provider
                if exc.status_code == 429:
                    self._set_cooldown(name, min(exc.retry_after or 30.0, 180.0))
                elif exc.status_code in (401, 402, 403):
                    self._set_cooldown(name, 180.0)
                elif exc.status_code in (413, 500, 502, 503, 504):
                    self._set_cooldown(name, 20.0)

                if attempt_idx < len(ordered) - 1:
                    next_name = ordered[attempt_idx + 1][1]
                    logger.info(
                        "AI provider '%s' unavailable (%s); failing over to '%s'.",
                        name,
                        f"HTTP {exc.status_code}" if exc.status_code else "error",
                        next_name,
                    )
                    continue

        raise last_error or ProviderError("All configured AI providers failed.")


def create_provider(
    config: AgentGlobalConfig,
    session: Optional[aiohttp.ClientSession] = None,
) -> LLMProvider:
    """
    Create the configured AI provider:
    - When multiple AI API keys are configured in `.env`, returns `MultiProviderRouter`
      for automatic zero-downtime failover across all configured providers.
    - When a single provider is configured, returns `OpenAICompatibleProvider` directly.
    """
    primary_headers: Dict[str, str] = {}
    if (config.provider or "").lower() == "openrouter":
        primary_headers = {
            "HTTP-Referer": "https://github.com/ShadowGamerIND37/Xypher",
            "X-Title": "Xypher AI",
        }
    primary = OpenAICompatibleProvider(config=config, session=session, extra_headers=primary_headers)

    secondaries = list(getattr(config, "secondary_providers", None) or [])
    if not secondaries:
        return primary

    chain: List[Tuple[str, OpenAICompatibleProvider]] = [(config.provider or "groq", primary)]
    for ep in secondaries:
        sub_cfg = AgentGlobalConfig(
            enabled=config.enabled,
            provider=ep.name,
            api_base_url=ep.api_base_url,
            api_key=ep.api_key,
            model=ep.model,
            vision_model=ep.model,
            fallback_models=list(ep.fallback_models),
            max_retries=min(1, config.max_retries),
        )
        chain.append((ep.name, OpenAICompatibleProvider(config=sub_cfg, session=session, extra_headers=ep.extra_headers)))

    logger.info(
        "Initialized Xypher Multi-Provider AI Failover chain (%d providers): %s",
        len(chain),
        " -> ".join(name for name, _ in chain),
    )
    return MultiProviderRouter(chain)

