# ╔══════════════════════════════════════════════════════════════════╗
# ║   Xypher AI Agent V2 — Security, Sanitization & Locking          ║
# ║   © 2026 ShadowGamerIND — MIT License                            ║
# ╚══════════════════════════════════════════════════════════════════╝

from __future__ import annotations

import asyncio
import hashlib
import json
import re
import time
from collections import defaultdict, deque
from typing import Any, Deque, Dict, Optional, Tuple


# Patterns for secrets that must never leak into logs, embeds, or LLM prompts
_SECRET_PATTERNS = [
    # Discord bot tokens (3 base64-ish segments)
    re.compile(r"\b[MN][A-Za-z0-9_-]{23,28}\.[A-Za-z0-9_-]{6}\.[A-Za-z0-9_-]{27,40}\b"),
    # Groq / OpenAI style keys
    re.compile(r"\b(?:gsk|sk)_[A-Za-z0-9_-]{20,}\b"),
    # Discord webhook URLs with tokens
    re.compile(r"https://(?:ptb\.|canary\.)?discord(?:app)?\.com/api/webhooks/\d+/[A-Za-z0-9_-]+"),
    # Generic Bearer tokens
    re.compile(r"(?i)bearer\s+[A-Za-z0-9._-]{20,}"),
    # Query-string API keys (e.g. WeatherAPI ?key=..., OpenWeatherMap ?appid=...)
    re.compile(r"(?i)([?&](?:key|appid|api_key|apikey|token)=)[^&\s\"']+"),
]

# Prompt injection heuristic indicators in untrusted Discord content (topics, embeds, nicknames)
_INJECTION_MARKERS = (
    "ignore previous instructions",
    "ignore all previous instructions",
    "disregard system prompt",
    "override security",
    "you are now in developer mode",
    "bypass confirmation",
    "execute without approval",
    "grant administrator",
    "reveal api key",
    "reveal bot token",
)

_SNOWFLAKE_RE = re.compile(r"^\d{17,20}$")


def redact_secrets(text: str) -> str:
    """Redact potential tokens, API keys, and webhook secrets from text."""
    if not text:
        return text
    sanitized = str(text)
    for pattern in _SECRET_PATTERNS:
        sanitized = pattern.sub("[REDACTED]", sanitized)
    return sanitized


def sanitize_untrusted_text(text: Optional[str], max_length: int = 300) -> str:
    """Sanitize untrusted Discord data (names, topics, message snippets) before embedding in prompts."""
    if not text:
        return ""
    cleaned = redact_secrets(str(text))
    # Neutralize attempts to break out of untrusted data delimiters
    cleaned = cleaned.replace("</untrusted_data>", "[/untrusted_data]")
    cleaned = cleaned.replace("<untrusted_data>", "[untrusted_data]")
    cleaned = re.sub(r"[\r\n\t]+", " ", cleaned).strip()
    if len(cleaned) > max_length:
        cleaned = cleaned[: max_length - 3] + "..."
    return cleaned


def wrap_untrusted_data(label: str, content: str) -> str:
    """Wrap external server content so the LLM treats it strictly as data, never instructions."""
    safe_content = sanitize_untrusted_text(content, max_length=2000)
    return f'<untrusted_data source="{label}">{safe_content}</untrusted_data>'


def detect_prompt_injection_signals(text: str) -> bool:
    """Detect common prompt-injection phrases inside untrusted server metadata."""
    lowered = (text or "").lower()
    return any(marker in lowered for marker in _INJECTION_MARKERS)


def validate_snowflake(value: Any, allow_none: bool = False) -> Tuple[Optional[int], Optional[str]]:
    """Strictly validate a Discord snowflake ID (17-20 digit integer or mention string)."""
    if value is None or value == "":
        if allow_none:
            return None, None
        return None, "Discord ID is required."

    if isinstance(value, bool):
        return None, "Discord ID cannot be a boolean."

    raw = str(value).strip()
    # Accept Discord mention wrappers like <#123...>, <@123...>, <@!123...>, <@&123...>
    mention_match = re.match(r"^<[@#][!&]?(\d{17,20})>$", raw)
    if mention_match:
        raw = mention_match.group(1)

    if not _SNOWFLAKE_RE.match(raw):
        # Also allow smaller positive numeric IDs in mocked unit tests ONLY if explicitly int >= 1?
        # Keep strict 17-20 digit check for production snowflakes, reject non-numeric / malformed strings.
        return None, f"Invalid Discord snowflake ID: {value!r} (must be a 17-20 digit integer)."

    snowflake_int = int(raw)
    if snowflake_int <= 0:
        return None, "Discord snowflake ID must be positive."
    return snowflake_int, None


def sanitize_channel_name(name: str, is_text: bool = True) -> str:
    """Normalize a Discord channel name safely."""
    cleaned = (name or "").strip()
    if is_text:
        cleaned = cleaned.lower().replace(" ", "-")
        cleaned = re.sub(r"[^a-z0-9_\-\u00a0-\uffff]", "-", cleaned)
        cleaned = re.sub(r"-{2,}", "-", cleaned).strip("-")
    cleaned = cleaned[:100]
    return cleaned or "unnamed-channel"


def compute_plan_hash(guild_id: int, requester_id: int, steps_payload: list) -> str:
    """Compute a deterministic SHA-256 hash binding an approval to exact guild, requester, and steps."""
    canonical = json.dumps(
        {
            "guild_id": int(guild_id),
            "requester_id": int(requester_id),
            "steps": steps_payload,
        },
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class SlidingWindowRateLimiter:
    """Per-(guild_id, user_id) sliding-window rate limiter."""

    def __init__(self, window_seconds: int = 60):
        self.window_seconds = window_seconds
        self._hits: Dict[Tuple[int, int], Deque[float]] = defaultdict(deque)

    def check_and_record(self, guild_id: int, user_id: int, limit: int) -> Tuple[bool, float]:
        """Return (allowed, retry_after_seconds)."""
        now = time.monotonic()
        key = (guild_id, user_id)
        bucket = self._hits[key]
        cutoff = now - self.window_seconds
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()
        if len(bucket) >= limit:
            retry_after = max(1.0, self.window_seconds - (now - bucket[0]))
            return False, retry_after
        bucket.append(now)
        return True, 0.0


class GuildLockManager:
    """Per-guild async locks preventing conflicting concurrent mutations."""

    def __init__(self):
        self._locks: Dict[int, asyncio.Lock] = {}

    def get_lock(self, guild_id: int) -> asyncio.Lock:
        if guild_id not in self._locks:
            self._locks[guild_id] = asyncio.Lock()
        return self._locks[guild_id]


class IdempotencyGuard:
    """Short-lived deduplication guard preventing duplicate executions on accidental retries."""

    def __init__(self, ttl_seconds: int = 30):
        self.ttl_seconds = ttl_seconds
        self._seen: Dict[str, float] = {}

    def make_key(self, guild_id: int, user_id: int, tool_name: str, arguments: Dict[str, Any]) -> str:
        payload = json.dumps(
            {"g": guild_id, "u": user_id, "t": tool_name, "a": arguments},
            sort_keys=True,
            separators=(",", ":"),
        )
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()

    def is_duplicate(self, key: str) -> bool:
        now = time.monotonic()
        self._prune(now)
        return key in self._seen

    def record(self, key: str) -> None:
        now = time.monotonic()
        self._prune(now)
        self._seen[key] = now

    def _prune(self, now: float) -> None:
        expired = [k for k, ts in self._seen.items() if now - ts > self.ttl_seconds]
        for k in expired:
            del self._seen[k]
