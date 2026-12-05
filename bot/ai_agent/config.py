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


def _is_real_api_key(val: Optional[str]) -> bool:
    if not val:
        return False
    s = val.strip()
    if len(s) < 6:
        return False
    low = s.lower()
    if any(tok in low for tok in ("your_", "token_here", "xxx_", "changeme", "placeholder", "replace_me")):
        return False
    return True


@dataclass
class ProviderEndpointConfig:
    """Configuration for a single OpenAI-compatible AI provider endpoint."""
    name: str
    api_base_url: str
    api_key: str
    model: str
    fallback_models: List[str] = field(default_factory=list)
    extra_headers: Dict[str, str] = field(default_factory=dict)


@dataclass
class AgentGlobalConfig:
    """Global defaults loaded from bot/config.yml and environment variables (Xypher AI V5)."""
    enabled: bool = True
    provider: str = "groq"
    api_base_url: str = "https://api.groq.com/openai/v1/"
    api_key: str = ""
    model: str = "openai/gpt-oss-120b"
    vision_model: str = "meta-llama/llama-4-scout-17b-16e-instruct"
    fallback_models: List[str] = field(default_factory=lambda: [
        "openai/gpt-oss-20b",
        "qwen/qwen3.8-27b",
        "allam-2-7b",
    ])
    secondary_providers: List[ProviderEndpointConfig] = field(default_factory=list)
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
    # V3 GitHub, Sandbox, Concurrency & Attachment Limits
    github_token: str = ""
    sandbox_enabled: bool = True
    sandbox_timeout_seconds: int = 20
    sandbox_memory_mb: int = 256
    sandbox_cpus: float = 0.5
    sandbox_pids_limit: int = 64
    sandbox_tmpfs_mb: int = 64
    sandbox_network_disabled: bool = True
    sandbox_python_image: str = "python:3.11-alpine"
    sandbox_node_image: str = "node:20-alpine"
    max_concurrent_tasks: int = 6
    max_user_concurrent_tasks: int = 2
    max_attachment_bytes: int = 15 * 1024 * 1024
    max_upload_bytes: int = 8 * 1024 * 1024

    @classmethod
    def load(cls, db_path_override: Optional[str] = None) -> "AgentGlobalConfig":
        section: Dict[str, Any] = yaml_config.get("AI_AGENT") or {}
        v3_section: Dict[str, Any] = yaml_config.get("AI_V3") or {}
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

        provider_name = (
            os.getenv("AI_PROVIDER")
            or str(v3_section.get("PROVIDER") or section.get("PROVIDER") or "groq")
        ).strip().lower()

        provider_base_defaults = {
            "groq": "https://api.groq.com/openai/v1/",
            "gemini": "https://generativelanguage.googleapis.com/v1beta/openai/",
            "google": "https://generativelanguage.googleapis.com/v1beta/openai/",
            "openrouter": "https://openrouter.ai/api/v1/",
            "openai": "https://api.openai.com/v1/",
            "deepseek": "https://api.deepseek.com/v1/",
            "mistral": "https://api.mistral.ai/v1/",
            "ollama": (os.getenv("OLLAMA_BASE_URL") or "http://127.0.0.1:11434/v1/").strip(),
        }
        if provider_name == "google":
            provider_name = "gemini"

        groq_primary_model = (
            os.getenv("AI_MODEL")
            or os.getenv("GROQ_MODEL")
            or yaml_config.get("MODEL_ID")
            or "openai/gpt-oss-120b"
        ).strip()

        # Discover EVERY configured AI provider in .env so failover works automatically!
        candidate_specs: Dict[str, ProviderEndpointConfig] = {}

        groq_key = (os.getenv("GROQ_API_KEY") or "").strip()
        if _is_real_api_key(groq_key):
            candidate_specs["groq"] = ProviderEndpointConfig(
                name="groq",
                api_base_url=provider_base_defaults["groq"],
                api_key=groq_key,
                model=groq_primary_model,
                fallback_models=list(fallback_models),
            )

        gemini_key = (os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY") or "").strip()
        if _is_real_api_key(gemini_key):
            gemini_model = (os.getenv("GEMINI_MODEL") or "gemini-flash-latest").strip()
            candidate_specs["gemini"] = ProviderEndpointConfig(
                name="gemini",
                api_base_url=provider_base_defaults["gemini"],
                api_key=gemini_key,
                model=gemini_model,
                fallback_models=[
                    "gemini-2.5-flash",
                    "gemini-2.5-pro",
                    "gemini-flash-lite-latest",
                    "gemini-2.0-flash",
                ],
            )

        openrouter_key = (os.getenv("OPENROUTER_API_KEY") or "").strip()
        if _is_real_api_key(openrouter_key):
            or_model = (os.getenv("OPENROUTER_MODEL") or "openai/gpt-4o-mini").strip()
            candidate_specs["openrouter"] = ProviderEndpointConfig(
                name="openrouter",
                api_base_url=provider_base_defaults["openrouter"],
                api_key=openrouter_key,
                model=or_model,
                fallback_models=[
                    "google/gemini-2.5-flash",
                    "meta-llama/llama-3.3-70b-instruct:free",
                    "qwen/qwen-2.5-72b-instruct:free",
                ],
                extra_headers={
                    "HTTP-Referer": "https://github.com/ShadowGamerIND37/Xypher",
                    "X-Title": "Xypher AI",
                },
            )

        openai_key = (os.getenv("OPENAI_API_KEY") or "").strip()
        if _is_real_api_key(openai_key):
            oai_model = (os.getenv("OPENAI_MODEL") or "gpt-4o-mini").strip()
            candidate_specs["openai"] = ProviderEndpointConfig(
                name="openai",
                api_base_url=provider_base_defaults["openai"],
                api_key=openai_key,
                model=oai_model,
                fallback_models=["gpt-4.1-mini", "gpt-4o"],
            )

        deepseek_key = (os.getenv("DEEPSEEK_API_KEY") or "").strip()
        if _is_real_api_key(deepseek_key):
            ds_model = (os.getenv("DEEPSEEK_MODEL") or "deepseek-chat").strip()
            candidate_specs["deepseek"] = ProviderEndpointConfig(
                name="deepseek",
                api_base_url=provider_base_defaults["deepseek"],
                api_key=deepseek_key,
                model=ds_model,
                fallback_models=[],
            )

        mistral_key = (os.getenv("MISTRAL_API_KEY") or "").strip()
        if _is_real_api_key(mistral_key):
            ms_model = (os.getenv("MISTRAL_MODEL") or "mistral-small-latest").strip()
            candidate_specs["mistral"] = ProviderEndpointConfig(
                name="mistral",
                api_base_url=provider_base_defaults["mistral"],
                api_key=mistral_key,
                model=ms_model,
                fallback_models=["mistral-large-latest"],
            )

        if provider_name == "ollama" or os.getenv("OLLAMA_BASE_URL", "").strip():
            ol_model = (os.getenv("OLLAMA_MODEL") or os.getenv("AI_MODEL") or "llama3.1").strip()
            candidate_specs["ollama"] = ProviderEndpointConfig(
                name="ollama",
                api_base_url=provider_base_defaults["ollama"],
                api_key=(os.getenv("OLLAMA_API_KEY") or "ollama").strip(),
                model=ol_model,
                fallback_models=[],
            )

        # Build deterministic priority order: AI_PROVIDER first -> AI_PROVIDER_ORDER -> default order
        env_order = [
            ("gemini" if p.strip().lower() == "google" else p.strip().lower())
            for p in os.getenv("AI_PROVIDER_ORDER", "").split(",")
            if p.strip()
        ]
        default_order = ["groq", "gemini", "openrouter", "openai", "deepseek", "mistral", "ollama"]
        priority_order: List[str] = []
        for p in [provider_name] + env_order + default_order:
            if p and p not in priority_order:
                priority_order.append(p)

        ordered_endpoints: List[ProviderEndpointConfig] = [
            candidate_specs[p] for p in priority_order if p in candidate_specs
        ]

        # Support explicit AI_API_KEY + AI_API_BASE_URL custom provider override
        explicit_ai_key = (os.getenv("AI_API_KEY") or "").strip()
        explicit_base = (os.getenv("AI_API_BASE_URL") or "").strip()
        if _is_real_api_key(explicit_ai_key) and (provider_name == "custom" or explicit_base):
            custom_ep = ProviderEndpointConfig(
                name=provider_name or "custom",
                api_base_url=explicit_base or provider_base_defaults.get(provider_name, "https://api.groq.com/openai/v1/"),
                api_key=explicit_ai_key,
                model=(os.getenv("AI_MODEL") or groq_primary_model).strip(),
                fallback_models=list(fallback_models),
            )
            ordered_endpoints = [custom_ep] + [ep for ep in ordered_endpoints if ep.name != custom_ep.name]

        # Choose primary endpoint (auto-promoting first available configured key if default provider key is missing)
        if ordered_endpoints:
            primary_ep = ordered_endpoints[0]
            secondary_eps = ordered_endpoints[1:]
            provider_name = primary_ep.name
            default_base_url = explicit_base or (
                yaml_config.get("API_BASE_URL") if primary_ep.name == "groq" else primary_ep.api_base_url
            ) or primary_ep.api_base_url
            resolved_api_key = explicit_ai_key if (_is_real_api_key(explicit_ai_key) and primary_ep.name == provider_name) else primary_ep.api_key
            resolved_model = (os.getenv("AI_MODEL") or "").strip() or primary_ep.model
            resolved_fallbacks = list(primary_ep.fallback_models)
        else:
            secondary_eps = []
            default_base_url = (
                explicit_base
                or yaml_config.get("API_BASE_URL")
                or provider_base_defaults.get(provider_name, "https://api.groq.com/openai/v1/")
            ).strip()
            resolved_api_key = explicit_ai_key
            resolved_model = groq_primary_model
            resolved_fallbacks = list(fallback_models)

        default_db_path = db_path_override or os.getenv("AI_AGENT_DB_PATH") or "db/ai_agent.db"
        # Resolve relative to bot/ when running from outside bot/
        if not db_path_override and not os.path.isabs(default_db_path):
            bot_root = Path(__file__).resolve().parent.parent
            if not Path("db").is_dir() and (bot_root / "db").is_dir():
                default_db_path = str(bot_root / default_db_path)

        try:
            sandbox_cpus = float(os.getenv("AI_SANDBOX_CPUS") or v3_section.get("SANDBOX_CPUS", 0.5))
            sandbox_cpus = max(0.1, min(4.0, sandbox_cpus))
        except ValueError:
            sandbox_cpus = 0.5

        return cls(
            enabled=_env_bool("AI_AGENT_ENABLED", bool(section.get("ENABLED", True))),
            provider=provider_name,
            api_base_url=default_base_url,
            api_key=resolved_api_key,
            model=resolved_model,
            vision_model=(
                os.getenv("AI_VISION_MODEL")
                or str(v3_section.get("VISION_MODEL") or "meta-llama/llama-4-scout-17b-16e-instruct")
            ).strip(),
            fallback_models=resolved_fallbacks,
            secondary_providers=secondary_eps,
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
            github_token=(os.getenv("GITHUB_TOKEN") or "").strip(),
            sandbox_enabled=_env_bool("AI_SANDBOX_ENABLED", bool(v3_section.get("SANDBOX_ENABLED", True))),
            sandbox_timeout_seconds=_env_int(
                "AI_SANDBOX_TIMEOUT",
                int(v3_section.get("SANDBOX_TIMEOUT", 20)),
                2,
                120,
            ),
            sandbox_memory_mb=_env_int(
                "AI_SANDBOX_MEMORY_MB",
                int(v3_section.get("SANDBOX_MEMORY_MB", 256)),
                64,
                2048,
            ),
            sandbox_cpus=sandbox_cpus,
            sandbox_pids_limit=_env_int(
                "AI_SANDBOX_PIDS_LIMIT",
                int(v3_section.get("SANDBOX_PIDS_LIMIT", 64)),
                16,
                256,
            ),
            sandbox_tmpfs_mb=_env_int(
                "AI_SANDBOX_TMPFS_MB",
                int(v3_section.get("SANDBOX_TMPFS_MB", 64)),
                16,
                512,
            ),
            sandbox_network_disabled=_env_bool(
                "AI_SANDBOX_NETWORK_DISABLED",
                bool(v3_section.get("SANDBOX_NETWORK_DISABLED", True)),
            ),
            sandbox_python_image=(
                os.getenv("AI_SANDBOX_PYTHON_IMAGE")
                or str(v3_section.get("SANDBOX_PYTHON_IMAGE") or "python:3.11-alpine")
            ).strip(),
            sandbox_node_image=(
                os.getenv("AI_SANDBOX_NODE_IMAGE")
                or str(v3_section.get("SANDBOX_NODE_IMAGE") or "node:20-alpine")
            ).strip(),
            max_concurrent_tasks=_env_int(
                "AI_MAX_CONCURRENT_TASKS",
                int(v3_section.get("MAX_CONCURRENT_TASKS", 6)),
                1,
                32,
            ),
            max_user_concurrent_tasks=_env_int(
                "AI_MAX_USER_CONCURRENT_TASKS",
                int(v3_section.get("MAX_USER_CONCURRENT_TASKS", 2)),
                1,
                10,
            ),
            max_attachment_bytes=_env_int(
                "AI_MAX_ATTACHMENT_MB",
                int(v3_section.get("MAX_ATTACHMENT_MB", 15)),
                1,
                50,
            ) * 1024 * 1024,
            max_upload_bytes=_env_int(
                "AI_MAX_UPLOAD_MB",
                int(v3_section.get("MAX_UPLOAD_MB", 8)),
                1,
                25,
            ) * 1024 * 1024,
        )

    def default_guild_config(self, guild_id: int) -> GuildAgentConfig:
        return GuildAgentConfig(
            guild_id=guild_id,
            enabled=self.enabled,
            provider=self.provider,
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
