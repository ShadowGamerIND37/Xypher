# ╔══════════════════════════════════════════════════════════════════╗
# ║                                                                  ║
# ║   ░█▀▀░█▀█░█▀▄░█▀▀░█░█   ░█▀▄░█▀▀░█░█░█▀▀                     ║
# ║   ░█░░░█░█░█░█░█▀▀░▄▀▄   ░█░█░█▀▀░▀▄▀░▀▀█                     ║
# ║   ░▀▀▀░▀▀▀░▀▀░░▀▀▀░▀░▀   ░▀▀░░▀▀▀░░▀░░▀▀▀                     ║
# ║                                                                  ║
# ║            © 2026 ShadowGamerIND — All Rights Reserved              ║
# ║                                                                  ║
# ║   discord  ──  https://discord.gg/shadowgamerind                      ║
# ║   youtube  ──  https://youtube.com/@ShadowGamerIND                   ║
# ║   github   ──  https://github.com/ShadowGamerIND                        ║
# ║                                                                  ║
# ╚══════════════════════════════════════════════════════════════════╝

import asyncio
import aiohttp
import io
import time
import os
import random
import json
import logging
import re
from typing import Any, Dict, List, Optional
from langdetect import detect
from gtts import gTTS
from urllib.parse import quote
from utils.config_loader import load_current_language, config
from openai import AsyncOpenAI
try:
    from ddgs import DDGS
except ImportError:
    try:
        # Compatibility for older deployments during the ddgs package rename.
        from duckduckgo_search import DDGS
    except ImportError:
        DDGS = None
from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger("xypher.ai_utils")

current_language = load_current_language()
internet_access = bool(config.get("INTERNET_ACCESS", False))


def get_groq_api_key() -> str:
    """Retrieve the configured Groq API key from environment variables."""
    return (os.getenv("GROQ_API_KEY") or "").strip()


def get_api_base_url() -> str:
    """Retrieve the configured OpenAI-compatible API base URL."""
    return (
        os.getenv("AI_API_BASE_URL")
        or config.get("API_BASE_URL")
        or "https://api.groq.com/openai/v1/"
    ).strip()


def get_default_model() -> str:
    """Retrieve the configured default model ID."""
    return (
        os.getenv("GROQ_MODEL")
        or config.get("MODEL_ID")
        or "openai/gpt-oss-120b"
    ).strip()


def is_internet_access_enabled(override: Optional[bool] = None) -> bool:
    """Return True when internet search is enabled via override, env, or config.yml."""
    if override is not None:
        return bool(override)
    env_val = os.getenv("INTERNET_ACCESS")
    if env_val is not None and env_val.strip() != "":
        return env_val.strip().lower() in ("1", "true", "yes", "on")
    return bool(config.get("INTERNET_ACCESS", False))


def create_async_openai_client(api_key: Optional[str] = None, base_url: Optional[str] = None) -> AsyncOpenAI:
    """Create an AsyncOpenAI client targeting the configured Groq/OpenAI-compatible endpoint."""
    resolved_key = (api_key if api_key is not None else get_groq_api_key()) or "missing-groq-api-key"
    resolved_url = base_url or get_api_base_url()
    return AsyncOpenAI(base_url=resolved_url, api_key=resolved_key)


# Preserved module-level client for backward compatibility
client = create_async_openai_client()


def strip_reasoning_tags(text: str) -> str:
    """Strip internal <think>...</think> reasoning blocks emitted by reasoning models."""
    if not text:
        return ""
    return re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL).strip()


def safe_parse_tool_arguments(raw_args: Any) -> tuple[Optional[Dict[str, Any]], Optional[str]]:
    """Safely parse tool call JSON arguments without crashing on malformed output."""
    if isinstance(raw_args, dict):
        return raw_args, None
    if raw_args is None or raw_args == "":
        return {}, None
    if not isinstance(raw_args, str):
        return None, f"Unsupported argument payload type: {type(raw_args).__name__}"
    try:
        parsed = json.loads(raw_args)
        if not isinstance(parsed, dict):
            return None, "Tool arguments JSON must be an object."
        return parsed, None
    except json.JSONDecodeError as exc:
        # Attempt recovery if model wrapped JSON in markdown fences
        cleaned = raw_args.strip()
        if cleaned.startswith("```"):
            cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
            cleaned = re.sub(r"\s*```$", "", cleaned)
            try:
                parsed = json.loads(cleaned)
                if isinstance(parsed, dict):
                    return parsed, None
            except json.JSONDecodeError:
                pass
        return None, f"Malformed JSON tool arguments: {exc}"


async def generate_response(
    instructions: str,
    history: List[Dict[str, Any]],
    model: Optional[str] = None,
    internet_override: Optional[bool] = None,
) -> str:
    """Generate an AI response using Groq/OpenAI-compatible chat completions with optional web search."""
    api_key = get_groq_api_key()
    if not api_key:
        return "Groq API key is not configured. Please set GROQ_API_KEY in your environment."

    active_client = create_async_openai_client(api_key=api_key)
    selected_model = model or get_default_model()

    messages: List[Dict[str, Any]] = [
        {"role": "system", "content": instructions},
        *history,
    ]

    allow_internet = is_internet_access_enabled(internet_override)
    tools = []
    if allow_internet:
        tools.append(
            {
                "type": "function",
                "function": {
                    "name": "searchtool",
                    "description": "Searches the internet for current information.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "query": {
                                "type": "string",
                                "description": "The search query.",
                            }
                        },
                        "required": ["query"],
                    },
                },
            }
        )

    kwargs: Dict[str, Any] = {
        "model": selected_model,
        "messages": messages,
    }
    if tools:
        kwargs["tools"] = tools
        kwargs["tool_choice"] = "auto"

    response = await active_client.chat.completions.create(**kwargs)
    response_message = response.choices[0].message
    tool_calls = getattr(response_message, "tool_calls", None)

    if tool_calls:
        available_functions = {
            "searchtool": duckduckgotool,
        }
        messages.append(
            {
                "role": "assistant",
                "content": response_message.content or "",
                "tool_calls": [
                    {
                        "id": tc.id,
                        "type": "function",
                        "function": {
                            "name": tc.function.name,
                            "arguments": tc.function.arguments,
                        },
                    }
                    for tc in tool_calls
                ],
            }
        )

        for tool_call in tool_calls:
            function_name = tool_call.function.name
            function_to_call = available_functions.get(function_name)
            if not function_to_call:
                function_response = f"Unknown tool: {function_name}"
            else:
                function_args, parse_err = safe_parse_tool_arguments(tool_call.function.arguments)
                if parse_err or not function_args:
                    function_response = f"Invalid arguments: {parse_err or 'missing query'}"
                else:
                    function_response = await function_to_call(
                        query=str(function_args.get("query", "")),
                        internet_override=internet_override,
                    )
            messages.append(
                {
                    "tool_call_id": tool_call.id,
                    "role": "tool",
                    "name": function_name,
                    "content": function_response,
                }
            )
        second_response = await active_client.chat.completions.create(
            model=selected_model,
            messages=messages,
        )
        return strip_reasoning_tags(second_response.choices[0].message.content or "")

    return strip_reasoning_tags(response_message.content or "")


async def duckduckgotool(query: str, max_results: Optional[int] = None, internet_override: Optional[bool] = None) -> str:
    """Search the web via DuckDuckGo when INTERNET_ACCESS is enabled."""
    if not is_internet_access_enabled(internet_override):
        return "Internet access has been disabled by configuration."

    query = (query or "").strip()
    if not query:
        return "Search query cannot be empty."

    limit = max_results or int(config.get("MAX_SEARCH_RESULTS", 4) or 4)
    limit = max(1, min(limit, 8))

    if DDGS is None:
        return "Search is unavailable because the ddgs package is not installed."

    def _search() -> list[dict[str, Any]]:
        with DDGS(proxy=None) as search_client:
            return search_client.text(query, max_results=limit)

    try:
        results = await asyncio.to_thread(_search)
    except Exception as exc:
        logger.warning("DuckDuckGo search failed for query %r: %s", query, exc)
        return f"Search error: {exc}"

    if not results:
        return "No search results found."

    lines = []
    for index, result in enumerate(results[:limit]):
        title = str(result.get("title", "")).strip()
        snippet = str(result.get("body", "")).strip()
        href = str(result.get("href", "")).strip()
        lines.append(f"[{index}] Title: {title}\nURL: {href}\nSnippet: {snippet}")
    return "\n\n".join(lines)


async def poly_image_gen(session, prompt):
    seed = random.randint(1, 100000)
    image_url = f"https://image.pollinations.ai/prompt/{quote(prompt)}?seed={seed}"
    async with session.get(image_url) as response:
        image_data = await response.read()
        return io.BytesIO(image_data)


async def generate_image_prodia(prompt, model, sampler, seed, neg):
    print("\033[1;32m(Prodia) Creating image for :\033[0m", prompt)
    start_time = time.time()

    async def create_job(prompt, model, sampler, seed, neg):
        url = "https://api.prodia.com/generate"
        params = {
            "new": "true",
            "prompt": f"{quote(prompt)}",
            "model": model,
            "steps": "100",
            "cfg": "9.5",
            "seed": f"{seed}",
            "sampler": sampler,
            "upscale": "True",
            "aspect_ratio": "square",
        }
        async with aiohttp.ClientSession() as session:
            async with session.get(url, params=params) as response:
                data = await response.json()
                return data["job"]

    job_id = await create_job(prompt, model, sampler, seed, neg)
    url = f"https://api.prodia.com/job/{job_id}"
    headers = {
        "authority": "api.prodia.com",
        "accept": "*/*",
    }

    async with aiohttp.ClientSession() as session:
        while True:
            async with session.get(url, headers=headers) as response:
                data = await response.json()
                if data["status"] == "succeeded":
                    async with session.get(f"https://images.prodia.xyz/{job_id}.png?download=1", headers=headers) as img_resp:
                        content = await img_resp.content.read()
                        img_file_obj = io.BytesIO(content)
                        duration = time.time() - start_time
                        print(f"\033[1;34m(Prodia) Finished image creation\n\033[0mJob id : {job_id}  Prompt : ", prompt, "in", duration, "seconds.")
                        return img_file_obj


async def text_to_speech(text):
    bytes_obj = io.BytesIO()
    detected_language = detect(text)
    tts = gTTS(text=text, lang=detected_language)
    tts.write_to_fp(bytes_obj)
    bytes_obj.seek(0)
    return bytes_obj
