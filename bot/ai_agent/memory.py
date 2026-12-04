# ╔══════════════════════════════════════════════════════════════════╗
# ║   Xypher AI Agent V2 — Scoped Context & Memory Manager           ║
# ║   © 2026 ShadowGamerIND — MIT License                            ║
# ╚══════════════════════════════════════════════════════════════════╝

from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from .database import AgentDatabase
from .security import redact_secrets, sanitize_untrusted_text

logger = logging.getLogger("xypher.ai_agent.memory")

_SENSITIVE_KEY_WORDS = (
    "token",
    "secret",
    "password",
    "passwd",
    "api_key",
    "apikey",
    "private_key",
    "credential",
    "auth",
    "cookie",
    "bearer",
)


def _is_sensitive_key(key: str) -> bool:
    low = (key or "").lower()
    return any(word in low for word in _SENSITIVE_KEY_WORDS)


class AgentMemory:
    """
    Persistent + session-scoped AI V3 memory strictly isolated across:
    - Server memory (guild_id)
    - User memory & preferences (guild_id, user_id)
    - Project memory (guild_id, user_id, project_name)
    """

    def __init__(self, database: AgentDatabase, max_messages: int = 30, retention_hours: int = 24):
        self.db = database
        self.max_messages = max_messages
        self.retention_hours = retention_hours

    async def add_message(
        self,
        guild_id: int,
        user_id: int,
        role: str,
        content: str,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> None:
        conn = await self.db.conn()
        now_iso = datetime.now(timezone.utc).isoformat()
        safe_content = redact_secrets(content)
        await conn.execute(
            """
            INSERT INTO agent_conversation_memory (guild_id, user_id, role, content, metadata, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (guild_id, user_id, role, safe_content, json.dumps(metadata or {}), now_iso),
        )
        await conn.commit()
        await self._prune_user_messages(guild_id, user_id)

    async def get_recent_messages(
        self,
        guild_id: int,
        user_id: int,
        limit: Optional[int] = None,
    ) -> List[Dict[str, str]]:
        """Fetch recent conversation messages strictly for (guild_id, user_id)."""
        conn = await self.db.conn()
        effective_limit = limit or self.max_messages
        async with conn.execute(
            """
            SELECT role, content FROM agent_conversation_memory
            WHERE guild_id = ? AND user_id = ?
            ORDER BY id DESC LIMIT ?
            """,
            (guild_id, user_id, effective_limit),
        ) as cur:
            rows = await cur.fetchall()
        return [{"role": row["role"], "content": row["content"]} for row in reversed(rows)]

    async def record_entity(
        self,
        guild_id: int,
        user_id: int,
        entity_type: str,
        entity_id: Any,
        entity_name: str,
        relation: str = "referenced",
        metadata: Optional[Dict[str, Any]] = None,
    ) -> None:
        """Record a created/modified/referenced Discord entity for follow-up reference resolution."""
        conn = await self.db.conn()
        now_iso = datetime.now(timezone.utc).isoformat()
        await conn.execute(
            """
            INSERT INTO agent_entity_context (
                guild_id, user_id, entity_type, entity_id, entity_name, relation, metadata, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                guild_id,
                user_id,
                entity_type,
                str(entity_id),
                sanitize_untrusted_text(entity_name, max_length=120),
                relation,
                json.dumps(metadata or {}),
                now_iso,
            ),
        )
        await conn.commit()
        # Retain most recent 40 entities per (guild, user)
        await conn.execute(
            """
            DELETE FROM agent_entity_context
            WHERE guild_id = ? AND user_id = ? AND id NOT IN (
                SELECT id FROM agent_entity_context
                WHERE guild_id = ? AND user_id = ?
                ORDER BY id DESC LIMIT 40
            )
            """,
            (guild_id, user_id, guild_id, user_id),
        )
        await conn.commit()

    async def get_recent_entities(
        self,
        guild_id: int,
        user_id: int,
        limit: int = 20,
    ) -> List[Dict[str, Any]]:
        conn = await self.db.conn()
        async with conn.execute(
            """
            SELECT entity_type, entity_id, entity_name, relation, metadata, created_at
            FROM agent_entity_context
            WHERE guild_id = ? AND user_id = ?
            ORDER BY id DESC LIMIT ?
            """,
            (guild_id, user_id, limit),
        ) as cur:
            rows = await cur.fetchall()
        entities = []
        for row in rows:
            entities.append(
                {
                    "type": row["entity_type"],
                    "id": row["entity_id"],
                    "name": row["entity_name"],
                    "relation": row["relation"],
                    "metadata": json.loads(row["metadata"] or "{}"),
                    "created_at": row["created_at"],
                }
            )
        return entities

    async def set_preference(self, guild_id: int, user_id: int, key: str, value: str) -> None:
        if _is_sensitive_key(key):
            raise ValueError("Refusing to store sensitive credentials or secrets in AI memory.")
        conn = await self.db.conn()
        now_iso = datetime.now(timezone.utc).isoformat()
        await conn.execute(
            """
            INSERT INTO agent_user_preferences (guild_id, user_id, pref_key, pref_value, updated_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(guild_id, user_id, pref_key) DO UPDATE SET
                pref_value = excluded.pref_value,
                updated_at = excluded.updated_at
            """,
            (guild_id, user_id, key[:64], redact_secrets(value)[:500], now_iso),
        )
        await conn.commit()

    async def get_preferences(self, guild_id: int, user_id: int) -> Dict[str, str]:
        conn = await self.db.conn()
        async with conn.execute(
            "SELECT pref_key, pref_value FROM agent_user_preferences WHERE guild_id = ? AND user_id = ?",
            (guild_id, user_id),
        ) as cur:
            rows = await cur.fetchall()
        return {row["pref_key"]: row["pref_value"] for row in rows}

    # ── V3 Server-Scoped Memory (guild_id) ─────────────────────────

    async def set_server_memory(
        self,
        guild_id: int,
        key: str,
        value: str,
        updated_by: int = 0,
    ) -> None:
        if _is_sensitive_key(key):
            raise ValueError("Refusing to store sensitive credentials or secrets in server memory.")
        conn = await self.db.conn()
        now_iso = datetime.now(timezone.utc).isoformat()
        await conn.execute(
            """
            INSERT INTO agent_server_memory (guild_id, mem_key, mem_value, updated_by, updated_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(guild_id, mem_key) DO UPDATE SET
                mem_value = excluded.mem_value,
                updated_by = excluded.updated_by,
                updated_at = excluded.updated_at
            """,
            (guild_id, sanitize_untrusted_text(key, 64), redact_secrets(value)[:600], updated_by, now_iso),
        )
        await conn.commit()

    async def get_server_memory(self, guild_id: int) -> Dict[str, str]:
        conn = await self.db.conn()
        async with conn.execute(
            "SELECT mem_key, mem_value FROM agent_server_memory WHERE guild_id = ? ORDER BY updated_at DESC",
            (guild_id,),
        ) as cur:
            rows = await cur.fetchall()
        return {row["mem_key"]: row["mem_value"] for row in rows}

    async def clear_server_memory(self, guild_id: int) -> int:
        conn = await self.db.conn()
        cur = await conn.execute("DELETE FROM agent_server_memory WHERE guild_id = ?", (guild_id,))
        await conn.commit()
        return cur.rowcount or 0

    # ── V3 Project-Scoped Memory (guild_id, user_id, project_name) ─

    async def save_project_memory(
        self,
        guild_id: int,
        user_id: int,
        project_name: str,
        language: str,
        summary: str,
        files: Optional[List[str]] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> None:
        conn = await self.db.conn()
        now_iso = datetime.now(timezone.utc).isoformat()
        clean_name = re.sub(r"[^a-zA-Z0-9._-]+", "-", (project_name or "project").strip())[:64] or "project"
        safe_summary = redact_secrets(summary)[:1200]
        safe_files = [str(f)[:160] for f in (files or [])[:80]]
        safe_meta = {
            k: redact_secrets(str(v))[:300]
            for k, v in (metadata or {}).items()
            if not _is_sensitive_key(k)
        }
        await conn.execute(
            """
            INSERT INTO agent_project_memory (
                guild_id, user_id, project_name, language, summary, files_json, metadata_json, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(guild_id, user_id, project_name) DO UPDATE SET
                language = excluded.language,
                summary = excluded.summary,
                files_json = excluded.files_json,
                metadata_json = excluded.metadata_json,
                updated_at = excluded.updated_at
            """,
            (
                guild_id,
                user_id,
                clean_name,
                sanitize_untrusted_text(language, 40),
                safe_summary,
                json.dumps(safe_files),
                json.dumps(safe_meta),
                now_iso,
            ),
        )
        await conn.commit()

    async def get_project_memory(
        self,
        guild_id: int,
        user_id: int,
        project_name: str,
    ) -> Optional[Dict[str, Any]]:
        conn = await self.db.conn()
        async with conn.execute(
            """
            SELECT project_name, language, summary, files_json, metadata_json, updated_at
            FROM agent_project_memory
            WHERE guild_id = ? AND user_id = ? AND project_name = ?
            """,
            (guild_id, user_id, project_name),
        ) as cur:
            row = await cur.fetchone()
        if not row:
            return None
        return {
            "project_name": row["project_name"],
            "language": row["language"],
            "summary": row["summary"],
            "files": json.loads(row["files_json"] or "[]"),
            "metadata": json.loads(row["metadata_json"] or "{}"),
            "updated_at": row["updated_at"],
        }

    async def list_projects(
        self,
        guild_id: int,
        user_id: int,
        limit: int = 10,
    ) -> List[Dict[str, Any]]:
        conn = await self.db.conn()
        async with conn.execute(
            """
            SELECT project_name, language, summary, files_json, updated_at
            FROM agent_project_memory
            WHERE guild_id = ? AND user_id = ?
            ORDER BY updated_at DESC LIMIT ?
            """,
            (guild_id, user_id, max(1, min(limit, 30))),
        ) as cur:
            rows = await cur.fetchall()
        return [
            {
                "project_name": r["project_name"],
                "language": r["language"],
                "summary": r["summary"],
                "files": json.loads(r["files_json"] or "[]"),
                "updated_at": r["updated_at"],
            }
            for r in rows
        ]

    async def clear_project_memory(
        self,
        guild_id: int,
        user_id: int,
        project_name: Optional[str] = None,
    ) -> int:
        conn = await self.db.conn()
        if project_name:
            cur = await conn.execute(
                "DELETE FROM agent_project_memory WHERE guild_id = ? AND user_id = ? AND project_name = ?",
                (guild_id, user_id, project_name),
            )
        else:
            cur = await conn.execute(
                "DELETE FROM agent_project_memory WHERE guild_id = ? AND user_id = ?",
                (guild_id, user_id),
            )
        await conn.commit()
        return cur.rowcount or 0

    # ── V3 Relevant Previous Conversation Retrieval ────────────────

    async def search_relevant_conversations(
        self,
        guild_id: int,
        user_id: int,
        query: str,
        limit: int = 5,
    ) -> List[Dict[str, str]]:
        """Retrieve relevant earlier messages for (guild_id, user_id) ranked by keyword overlap."""
        tokens = [t for t in re.findall(r"[a-zA-Z0-9_]{3,}", (query or "").lower()) if t not in {"the", "and", "for", "with", "that", "this", "from", "have", "what", "how"}]
        if not tokens:
            return []

        conn = await self.db.conn()
        async with conn.execute(
            """
            SELECT role, content, created_at FROM agent_conversation_memory
            WHERE guild_id = ? AND user_id = ?
            ORDER BY id DESC LIMIT 120
            """,
            (guild_id, user_id),
        ) as cur:
            rows = await cur.fetchall()

        scored: List[tuple[int, Dict[str, str]]] = []
        for r in rows:
            text_low = (r["content"] or "").lower()
            score = sum(1 for tok in set(tokens) if tok in text_low)
            if score > 0:
                scored.append(
                    (
                        score,
                        {
                            "role": r["role"],
                            "content": r["content"][:320],
                            "created_at": r["created_at"],
                        },
                    )
                )

        scored.sort(key=lambda pair: pair[0], reverse=True)
        return [item for _, item in scored[:limit]]

    async def build_context_summary(self, guild_id: int, user_id: int) -> str:
        """Build a concise structured summary of server, user, project, and entity memory."""
        entities = await self.get_recent_entities(guild_id, user_id, limit=15)
        prefs = await self.get_preferences(guild_id, user_id)
        server_mem = await self.get_server_memory(guild_id)
        projects = await self.list_projects(guild_id, user_id, limit=5)

        parts: List[str] = []
        if entities:
            lines = []
            seen = set()
            for ent in entities:
                key = (ent["type"], ent["id"])
                if key in seen:
                    continue
                seen.add(key)
                lines.append(f"- {ent['type']} `{ent['name']}` (id={ent['id']}, {ent['relation']})")
            parts.append("Recently created/referenced resources in THIS server:\n" + "\n".join(lines))

        if prefs:
            pref_lines = [f"- {k}: {v}" for k, v in prefs.items()]
            parts.append("User preferences:\n" + "\n".join(pref_lines))

        if server_mem:
            srv_lines = [f"- {k}: {v}" for k, v in list(server_mem.items())[:8]]
            parts.append("Server memory:\n" + "\n".join(srv_lines))

        if projects:
            proj_lines = [
                f"- `{p['project_name']}` ({p['language']}, {len(p['files'])} files): {p['summary'][:120]}"
                for p in projects
            ]
            parts.append("User's remembered projects:\n" + "\n".join(proj_lines))

        return "\n\n".join(parts)

    async def clear_user_memory(self, guild_id: int, user_id: int) -> Dict[str, int]:
        conn = await self.db.conn()
        c1 = await conn.execute(
            "DELETE FROM agent_conversation_memory WHERE guild_id = ? AND user_id = ?",
            (guild_id, user_id),
        )
        c2 = await conn.execute(
            "DELETE FROM agent_entity_context WHERE guild_id = ? AND user_id = ?",
            (guild_id, user_id),
        )
        c3 = await conn.execute(
            "DELETE FROM agent_user_preferences WHERE guild_id = ? AND user_id = ?",
            (guild_id, user_id),
        )
        c4 = await conn.execute(
            "DELETE FROM agent_project_memory WHERE guild_id = ? AND user_id = ?",
            (guild_id, user_id),
        )
        await conn.commit()
        return {
            "messages_deleted": c1.rowcount or 0,
            "entities_deleted": c2.rowcount or 0,
            "preferences_deleted": c3.rowcount or 0,
            "projects_deleted": c4.rowcount or 0,
        }

    async def clear_guild_memory(self, guild_id: int) -> Dict[str, int]:
        conn = await self.db.conn()
        c1 = await conn.execute("DELETE FROM agent_conversation_memory WHERE guild_id = ?", (guild_id,))
        c2 = await conn.execute("DELETE FROM agent_entity_context WHERE guild_id = ?", (guild_id,))
        c3 = await conn.execute("DELETE FROM agent_user_preferences WHERE guild_id = ?", (guild_id,))
        c4 = await conn.execute("DELETE FROM agent_server_memory WHERE guild_id = ?", (guild_id,))
        c5 = await conn.execute("DELETE FROM agent_project_memory WHERE guild_id = ?", (guild_id,))
        await conn.commit()
        return {
            "messages_deleted": c1.rowcount or 0,
            "entities_deleted": c2.rowcount or 0,
            "preferences_deleted": c3.rowcount or 0,
            "server_entries_deleted": c4.rowcount or 0,
            "projects_deleted": c5.rowcount or 0,
        }

    async def _prune_user_messages(self, guild_id: int, user_id: int) -> None:
        conn = await self.db.conn()
        cutoff = (datetime.now(timezone.utc) - timedelta(hours=self.retention_hours)).isoformat()
        await conn.execute(
            """
            DELETE FROM agent_conversation_memory
            WHERE guild_id = ? AND user_id = ? AND created_at < ?
            """,
            (guild_id, user_id, cutoff),
        )
        await conn.execute(
            """
            DELETE FROM agent_conversation_memory
            WHERE guild_id = ? AND user_id = ? AND id NOT IN (
                SELECT id FROM agent_conversation_memory
                WHERE guild_id = ? AND user_id = ?
                ORDER BY id DESC LIMIT ?
            )
            """,
            (guild_id, user_id, guild_id, user_id, self.max_messages * 2),
        )
        await conn.commit()
