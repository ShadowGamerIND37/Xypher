# ╔══════════════════════════════════════════════════════════════════╗
# ║   Xypher AI Agent V2 — SQLite Persistence & Migrations           ║
# ║   © 2026 ShadowGamerIND — MIT License                            ║
# ╚══════════════════════════════════════════════════════════════════╝

from __future__ import annotations

import asyncio
import json
import logging
import os
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import aiosqlite

from .config import AgentGlobalConfig
from .models import ExecutionPolicy, GuildAgentConfig

logger = logging.getLogger("xypher.ai_agent.database")

SCHEMA_VERSION = 2

MIGRATIONS: List[tuple[int, str]] = [
    (
        1,
        """
        CREATE TABLE IF NOT EXISTS agent_schema_migrations (
            version INTEGER PRIMARY KEY,
            applied_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS agent_guild_config (
            guild_id INTEGER PRIMARY KEY,
            enabled INTEGER NOT NULL DEFAULT 1,
            provider TEXT NOT NULL DEFAULT 'groq',
            model TEXT NOT NULL DEFAULT 'openai/gpt-oss-120b',
            execution_policy TEXT NOT NULL DEFAULT 'smart',
            max_tool_calls INTEGER NOT NULL DEFAULT 15,
            max_plan_steps INTEGER NOT NULL DEFAULT 20,
            max_execution_seconds INTEGER NOT NULL DEFAULT 90,
            max_retries INTEGER NOT NULL DEFAULT 3,
            approval_ttl_seconds INTEGER NOT NULL DEFAULT 300,
            rate_limit_per_minute INTEGER NOT NULL DEFAULT 15,
            memory_enabled INTEGER NOT NULL DEFAULT 1,
            internet_access INTEGER NOT NULL DEFAULT 1,
            allowed_tools TEXT NOT NULL DEFAULT '[]',
            disabled_tools TEXT NOT NULL DEFAULT '[]',
            allowed_roles TEXT NOT NULL DEFAULT '[]',
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS agent_conversation_memory (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            guild_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            role TEXT NOT NULL,
            content TEXT NOT NULL,
            metadata TEXT NOT NULL DEFAULT '{}',
            created_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_agent_conv_guild_user
            ON agent_conversation_memory (guild_id, user_id, id);

        CREATE TABLE IF NOT EXISTS agent_entity_context (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            guild_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            entity_type TEXT NOT NULL,
            entity_id TEXT NOT NULL,
            entity_name TEXT NOT NULL,
            relation TEXT NOT NULL DEFAULT 'referenced',
            metadata TEXT NOT NULL DEFAULT '{}',
            created_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_agent_entity_guild_user
            ON agent_entity_context (guild_id, user_id, id);

        CREATE TABLE IF NOT EXISTS agent_user_preferences (
            guild_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            pref_key TEXT NOT NULL,
            pref_value TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            PRIMARY KEY (guild_id, user_id, pref_key)
        );

        CREATE TABLE IF NOT EXISTS agent_operation_history (
            operation_id TEXT PRIMARY KEY,
            plan_id TEXT NOT NULL,
            guild_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            tool_name TEXT NOT NULL,
            target_ids TEXT NOT NULL DEFAULT '[]',
            previous_state TEXT,
            new_state TEXT,
            reversible INTEGER NOT NULL DEFAULT 0,
            rolled_back INTEGER NOT NULL DEFAULT 0,
            approval_id TEXT,
            status TEXT NOT NULL,
            result_summary TEXT NOT NULL,
            error TEXT,
            created_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_agent_ops_guild
            ON agent_operation_history (guild_id, created_at);

        CREATE TABLE IF NOT EXISTS agent_approvals (
            approval_id TEXT PRIMARY KEY,
            guild_id INTEGER NOT NULL,
            channel_id INTEGER NOT NULL,
            requester_id INTEGER NOT NULL,
            plan_hash TEXT NOT NULL,
            plan_json TEXT NOT NULL,
            summary TEXT NOT NULL,
            affected_resources TEXT NOT NULL DEFAULT '[]',
            status TEXT NOT NULL DEFAULT 'pending',
            approved_by INTEGER,
            created_at TEXT NOT NULL,
            expires_at TEXT NOT NULL,
            resolved_at TEXT
        );
        CREATE INDEX IF NOT EXISTS idx_agent_approvals_guild
            ON agent_approvals (guild_id, created_at);

        CREATE TABLE IF NOT EXISTS agent_audit_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            guild_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            action TEXT NOT NULL,
            risk_level TEXT NOT NULL,
            status TEXT NOT NULL,
            details TEXT NOT NULL DEFAULT '{}',
            created_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_agent_audit_guild
            ON agent_audit_log (guild_id, id);
        """,
    ),
    (
        2,
        """
        CREATE TABLE IF NOT EXISTS agent_server_memory (
            guild_id INTEGER NOT NULL,
            mem_key TEXT NOT NULL,
            mem_value TEXT NOT NULL,
            updated_by INTEGER NOT NULL DEFAULT 0,
            updated_at TEXT NOT NULL,
            PRIMARY KEY (guild_id, mem_key)
        );
        CREATE INDEX IF NOT EXISTS idx_agent_server_mem_guild
            ON agent_server_memory (guild_id);

        CREATE TABLE IF NOT EXISTS agent_project_memory (
            guild_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            project_name TEXT NOT NULL,
            language TEXT NOT NULL DEFAULT 'unknown',
            summary TEXT NOT NULL DEFAULT '',
            files_json TEXT NOT NULL DEFAULT '[]',
            metadata_json TEXT NOT NULL DEFAULT '{}',
            updated_at TEXT NOT NULL,
            PRIMARY KEY (guild_id, user_id, project_name)
        );
        CREATE INDEX IF NOT EXISTS idx_agent_project_mem_guild_user
            ON agent_project_memory (guild_id, user_id, updated_at);
        """,
    ),
]


class AgentDatabase:
    """Async SQLite manager with versioned migrations and transaction safety."""

    def __init__(self, db_path: str, global_config: Optional[AgentGlobalConfig] = None):
        self.db_path = db_path
        self.global_config = global_config or AgentGlobalConfig.load(db_path_override=db_path)
        self._conn: Optional[aiosqlite.Connection] = None
        self._lock = asyncio.Lock()
        self._initialized = False

    async def initialize(self) -> None:
        async with self._lock:
            if self._initialized and self._conn is not None:
                return
            parent = os.path.dirname(self.db_path)
            if parent:
                os.makedirs(parent, exist_ok=True)
            self._conn = await aiosqlite.connect(self.db_path, check_same_thread=False)
            self._conn.row_factory = aiosqlite.Row
            await self._conn.execute("PRAGMA journal_mode=WAL;")
            await self._conn.execute("PRAGMA foreign_keys=ON;")
            await self._run_migrations()
            self._initialized = True
            logger.info("AI Agent database initialized at %s (schema v%d)", self.db_path, SCHEMA_VERSION)

    async def _run_migrations(self) -> None:
        assert self._conn is not None
        await self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS agent_schema_migrations (
                version INTEGER PRIMARY KEY,
                applied_at TEXT NOT NULL
            )
            """
        )
        await self._conn.commit()
        async with self._conn.execute("SELECT version FROM agent_schema_migrations") as cur:
            applied = {row[0] for row in await cur.fetchall()}

        now_iso = datetime.now(timezone.utc).isoformat()
        for version, sql in MIGRATIONS:
            if version in applied:
                continue
            await self._conn.executescript(sql)
            await self._conn.execute(
                "INSERT OR IGNORE INTO agent_schema_migrations (version, applied_at) VALUES (?, ?)",
                (version, now_iso),
            )
            await self._conn.commit()

    async def conn(self) -> aiosqlite.Connection:
        if not self._initialized or self._conn is None:
            await self.initialize()
        assert self._conn is not None
        return self._conn

    async def close(self) -> None:
        async with self._lock:
            if self._conn is not None:
                await self._conn.close()
                self._conn = None
                self._initialized = False

    # ── Guild Config CRUD ─────────────────────────────────────────

    async def get_guild_config(self, guild_id: int) -> GuildAgentConfig:
        db = await self.conn()
        async with db.execute(
            "SELECT * FROM agent_guild_config WHERE guild_id = ?",
            (guild_id,),
        ) as cur:
            row = await cur.fetchone()

        if not row:
            return self.global_config.default_guild_config(guild_id)

        try:
            policy = ExecutionPolicy(row["execution_policy"])
        except ValueError:
            policy = self.global_config.execution_policy

        return GuildAgentConfig(
            guild_id=guild_id,
            enabled=bool(row["enabled"]),
            provider=row["provider"] or "groq",
            model=row["model"] or self.global_config.model,
            execution_policy=policy,
            max_tool_calls=int(row["max_tool_calls"]),
            max_plan_steps=int(row["max_plan_steps"]),
            max_execution_seconds=int(row["max_execution_seconds"]),
            max_retries=int(row["max_retries"]),
            approval_ttl_seconds=int(row["approval_ttl_seconds"]),
            rate_limit_per_minute=int(row["rate_limit_per_minute"]),
            memory_enabled=bool(row["memory_enabled"]),
            internet_access=bool(row["internet_access"]),
            allowed_tools=json.loads(row["allowed_tools"] or "[]"),
            disabled_tools=json.loads(row["disabled_tools"] or "[]"),
            allowed_roles=[int(r) for r in json.loads(row["allowed_roles"] or "[]")],
        )

    async def upsert_guild_config(self, guild_id: int, updates: Dict[str, Any]) -> GuildAgentConfig:
        current = await self.get_guild_config(guild_id)
        enabled = bool(updates["enabled"]) if updates.get("enabled") is not None else current.enabled
        provider = str(updates.get("provider") or current.provider)
        model = str(updates.get("model") or current.model)

        raw_policy = updates.get("execution_policy")
        if isinstance(raw_policy, ExecutionPolicy):
            policy = raw_policy
        elif isinstance(raw_policy, str):
            policy = ExecutionPolicy(raw_policy.strip().lower())
        else:
            policy = current.execution_policy

        max_tool_calls = max(1, min(50, int(updates.get("max_tool_calls", current.max_tool_calls))))
        max_plan_steps = max(1, min(50, int(updates.get("max_plan_steps", current.max_plan_steps))))
        max_exec = max(5, min(300, int(updates.get("max_execution_seconds", current.max_execution_seconds))))
        max_retries = max(0, min(8, int(updates.get("max_retries", current.max_retries))))
        approval_ttl = max(30, min(3600, int(updates.get("approval_ttl_seconds", current.approval_ttl_seconds))))
        rate_limit = max(1, min(120, int(updates.get("rate_limit_per_minute", current.rate_limit_per_minute))))
        memory_enabled = (
            bool(updates["memory_enabled"])
            if updates.get("memory_enabled") is not None
            else current.memory_enabled
        )
        internet_access = (
            bool(updates["internet_access"])
            if updates.get("internet_access") is not None
            else current.internet_access
        )
        allowed_tools = list(updates.get("allowed_tools", current.allowed_tools))
        disabled_tools = list(updates.get("disabled_tools", current.disabled_tools))
        allowed_roles = [int(r) for r in updates.get("allowed_roles", current.allowed_roles)]

        now_iso = datetime.now(timezone.utc).isoformat()
        db = await self.conn()
        await db.execute(
            """
            INSERT INTO agent_guild_config (
                guild_id, enabled, provider, model, execution_policy,
                max_tool_calls, max_plan_steps, max_execution_seconds, max_retries,
                approval_ttl_seconds, rate_limit_per_minute, memory_enabled, internet_access,
                allowed_tools, disabled_tools, allowed_roles, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(guild_id) DO UPDATE SET
                enabled = excluded.enabled,
                provider = excluded.provider,
                model = excluded.model,
                execution_policy = excluded.execution_policy,
                max_tool_calls = excluded.max_tool_calls,
                max_plan_steps = excluded.max_plan_steps,
                max_execution_seconds = excluded.max_execution_seconds,
                max_retries = excluded.max_retries,
                approval_ttl_seconds = excluded.approval_ttl_seconds,
                rate_limit_per_minute = excluded.rate_limit_per_minute,
                memory_enabled = excluded.memory_enabled,
                internet_access = excluded.internet_access,
                allowed_tools = excluded.allowed_tools,
                disabled_tools = excluded.disabled_tools,
                allowed_roles = excluded.allowed_roles,
                updated_at = excluded.updated_at
            """,
            (
                guild_id,
                1 if enabled else 0,
                provider,
                model,
                policy.value,
                max_tool_calls,
                max_plan_steps,
                max_exec,
                max_retries,
                approval_ttl,
                rate_limit,
                1 if memory_enabled else 0,
                1 if internet_access else 0,
                json.dumps(allowed_tools),
                json.dumps(disabled_tools),
                json.dumps(allowed_roles),
                now_iso,
            ),
        )
        await db.commit()
        return await self.get_guild_config(guild_id)
