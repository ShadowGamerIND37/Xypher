# ╔══════════════════════════════════════════════════════════════════╗
# ║   Xypher AI Agent V2 — Scoped Context & Memory Manager           ║
# ║   © 2026 ShadowGamerIND — MIT License                            ║
# ╚══════════════════════════════════════════════════════════════════╝

from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from .database import AgentDatabase
from .security import redact_secrets, sanitize_untrusted_text

logger = logging.getLogger("xypher.ai_agent.memory")


class AgentMemory:
    """Persistent + session-scoped memory strictly isolated by (guild_id, user_id)."""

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

    async def build_context_summary(self, guild_id: int, user_id: int) -> str:
        """Build a concise structured summary of remembered entities & preferences for this guild+user."""
        entities = await self.get_recent_entities(guild_id, user_id, limit=15)
        prefs = await self.get_preferences(guild_id, user_id)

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
        await conn.commit()
        return {
            "messages_deleted": c1.rowcount or 0,
            "entities_deleted": c2.rowcount or 0,
            "preferences_deleted": c3.rowcount or 0,
        }

    async def clear_guild_memory(self, guild_id: int) -> Dict[str, int]:
        conn = await self.db.conn()
        c1 = await conn.execute("DELETE FROM agent_conversation_memory WHERE guild_id = ?", (guild_id,))
        c2 = await conn.execute("DELETE FROM agent_entity_context WHERE guild_id = ?", (guild_id,))
        c3 = await conn.execute("DELETE FROM agent_user_preferences WHERE guild_id = ?", (guild_id,))
        await conn.commit()
        return {
            "messages_deleted": c1.rowcount or 0,
            "entities_deleted": c2.rowcount or 0,
            "preferences_deleted": c3.rowcount or 0,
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
