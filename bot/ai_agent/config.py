# ╔══════════════════════════════════════════════════════════════════╗
# ║   Xypher AI Agent V2 — Configuration Loader                      ║
# ║   © 2026 ShadowGamerIND — MIT License                            ║
# ╚══════════════════════════════════════════════════════════════════╝

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional
import yaml

from .models import ExecutionPolicy, GuildAgentConfig


def _load_yaml_config() -> Dict[str, Any]:
    bot_root = Path(__file__).resolve().parent.parent
    for candidate in (Path.cwd() / "config.yml", bot_root / "config.yml"):
        if candidate.is_file():
            try:
                with candidate.open("r", encoding="utf-8") as fh:
                    return yaml.safe_load(fh) or {}
            except Exception:
                return {}
    return {}


yaml_config: Dict[str, Any] = _load_yaml_config()


def _env_bool(key: str, default: bool) -> bool:
    raw = os.getenv(key)
    if raw is None or raw.strip() == "":
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


def _env_int(key: str, default: int, minimum: int = 1, maximum: int = 3600) -> int:
    raw = os.getenv(key)
    if raw is None or raw.strip() == "":
        return default
    try:
        value = int(raw.strip())
        return max(minimum, min(maximum, value))
    except ValueError:
        return default


def _parse_policy(raw: Optional[str], default: ExecutionPolicy = ExecutionPolicy.SMART) -> ExecutionPolicy:
    if not raw:
        return default
    normalized = raw.strip().lower()
    for policy in ExecutionPolicy:
        if policy.value == normalized:
            return policy
    return default


@dataclass
class AgentGlobalConfig:
    """Global defaults loaded from bot/config.yml and environment variables."""
    enabled: bool = True
    api_base_url: str = "https://api.groq.com/openai/v1/"
    api_key: str = ""
    model: str = "openai/gpt-oss-120b"
    fallback_models: List[str] = field(default_factory=lambda: [
        "openai/gpt-oss-20b",
        "qwen/qwen3-32b",
        "meta-llama/llama-4-scout-17b-16e-instruct",
        "llama-3.3-70b-versatile",
    ])
    execution_policy: ExecutionPolicy = ExecutionPolicy.SMART
    max_tool_calls: int = 15
    max_plan_steps: int = 20
    max_execution_seconds: int = 90
    max_retries: int = 2
    approval_ttl_seconds: int = 300
    rate_limit_per_minute: int = 15
    memory_enabled: bool = True
    memory_max_messages: int = 30
    memory_retention_hours: int = 24
    internet_access: bool = True
    db_path: str = "db/ai_agent.db"

    @classmethod
    def load(cls, db_path_override: Optional[str] = None) -> "AgentGlobalConfig":
        section: Dict[str, Any] = yaml_config.get("AI_AGENT") or {}
        default_policy = _parse_policy(section.get("EXECUTION_POLICY"), ExecutionPolicy.SMART)
        fallback_models = list(
            section.get(
                "FALLBACK_MODELS",
                [
                    "openai/gpt-oss-20b",
                    "qwen/qwen3-32b",
                    "meta-llama/llama-4-scout-17b-16e-instruct",
                    "llama-3.3-70b-versatile",
                ],
            )
        )
        env_fallbacks = os.getenv("AI_AGENT_FALLBACK_MODELS", "").strip()
        if env_fallbacks:
            fallback_models = [m.strip() for m in env_fallbacks.split(",") if m.strip()]

        default_db_path = db_path_override or os.getenv("AI_AGENT_DB_PATH") or "db/ai_agent.db"
        # Resolve relative to bot/ when running from outside bot/
        if not db_path_override and not os.path.isabs(default_db_path):
            bot_root = Path(__file__).resolve().parent.parent
            if not Path("db").is_dir() and (bot_root / "db").is_dir():
                default_db_path = str(bot_root / default_db_path)

        return cls(
            enabled=_env_bool("AI_AGENT_ENABLED", bool(section.get("ENABLED", True))),
            api_base_url=(
                os.getenv("AI_API_BASE_URL")
                or yaml_config.get("API_BASE_URL")
                or "https://api.groq.com/openai/v1/"
            ).strip(),
            api_key=(os.getenv("GROQ_API_KEY") or "").strip(),
            model=(
                os.getenv("GROQ_MODEL")
                or yaml_config.get("MODEL_ID")
                or "openai/gpt-oss-120b"
            ).strip(),
            fallback_models=fallback_models,
            execution_policy=_parse_policy(os.getenv("AI_AGENT_POLICY"), default_policy),
            max_tool_calls=_env_int("AI_AGENT_MAX_TOOL_CALLS", int(section.get("MAX_TOOL_CALLS", 15)), 1, 50),
            max_plan_steps=_env_int("AI_AGENT_MAX_PLAN_STEPS", int(section.get("MAX_PLAN_STEPS", 20)), 1, 50),
            max_execution_seconds=_env_int(
                "AI_AGENT_MAX_EXECUTION_SECONDS",
                int(section.get("MAX_EXECUTION_SECONDS", 90)),
                5,
                300,
            ),
            max_retries=_env_int("AI_AGENT_MAX_RETRIES", int(section.get("MAX_RETRIES", 2)), 0, 8),
            approval_ttl_seconds=_env_int(
                "AI_AGENT_APPROVAL_TTL_SECONDS",
                int(section.get("APPROVAL_TTL_SECONDS", 300)),
                30,
                3600,
            ),
            rate_limit_per_minute=_env_int(
                "AI_AGENT_RATE_LIMIT_PER_MINUTE",
                int(section.get("RATE_LIMIT_PER_MINUTE", 15)),
                1,
                120,
            ),
            memory_enabled=_env_bool("AI_AGENT_MEMORY_ENABLED", bool(section.get("MEMORY_ENABLED", True))),
            memory_max_messages=_env_int(
                "AI_AGENT_MEMORY_MAX_MESSAGES",
                int(section.get("MEMORY_MAX_MESSAGES", 30)),
                5,
                100,
            ),
            memory_retention_hours=_env_int(
                "AI_AGENT_MEMORY_RETENTION_HOURS",
                int(section.get("MEMORY_RETENTION_HOURS", 24)),
                1,
                720,
            ),
            internet_access=_env_bool("INTERNET_ACCESS", bool(yaml_config.get("INTERNET_ACCESS", True))),
            db_path=default_db_path,
        )

    def default_guild_config(self, guild_id: int) -> GuildAgentConfig:
        return GuildAgentConfig(
            guild_id=guild_id,
            enabled=self.enabled,
            provider="groq",
            model=self.model,
            execution_policy=self.execution_policy,
            max_tool_calls=self.max_tool_calls,
            max_plan_steps=self.max_plan_steps,
            max_execution_seconds=self.max_execution_seconds,
            max_retries=self.max_retries,
            approval_ttl_seconds=self.approval_ttl_seconds,
            rate_limit_per_minute=self.rate_limit_per_minute,
            memory_enabled=self.memory_enabled,
            internet_access=self.internet_access,
        )
