"""Shared Antinuke access and premium protection settings.

ExtraOS entries grant Antinuke configuration access only. They deliberately do
not appear in the legacy ``extraowners`` immunity checks used by event listeners.
"""

from __future__ import annotations

import asyncio
import os
import time
from typing import Dict, Optional

import aiosqlite

from utils.premium_db import PremiumDatabase, get_premium_db


DEFAULT_ANTINUKE_DB_PATH = "db/anti.db"

# These are the protection hooks currently loaded by the bot. Their default is
# enabled whenever Antinuke itself is enabled; Server Premium unlocks the option
# to customize each hook independently.
ANTINUKE_PROTECTIONS: Dict[str, str] = {
    "anti_ban": "Anti Ban",
    "anti_kick": "Anti Kick",
    "anti_bot_add": "Anti Bot Add",
    "anti_channel_create": "Anti Channel Create",
    "anti_channel_delete": "Anti Channel Delete",
    "anti_channel_update": "Anti Channel Update",
    "anti_everyone": "Anti Everyone/Here",
    "anti_role_create": "Anti Role Create",
    "anti_role_delete": "Anti Role Delete",
    "anti_role_update": "Anti Role Update",
    "anti_member_update": "Anti Member Update",
    "anti_guild_update": "Anti Guild Update",
    "anti_integration": "Anti Integration",
    "anti_webhook_create": "Anti Webhook Create",
    "anti_webhook_delete": "Anti Webhook Delete",
    "anti_webhook_update": "Anti Webhook Update",
    "anti_prune": "Anti Prune",
}


class ServerPremiumRequired(Exception):
    """Raised when a Server-Premium-only Antinuke setting is changed."""


class AntinukeAccess:
    """Persistence helpers for ExtraOS delegation and advanced protection settings."""

    def __init__(
        self,
        db_path: str = DEFAULT_ANTINUKE_DB_PATH,
        premium_db: Optional[PremiumDatabase] = None,
    ) -> None:
        self.db_path = str(db_path)
        self.premium_db = premium_db or get_premium_db()
        self._initialized = False
        self._initialize_lock = asyncio.Lock()

    async def initialize(self) -> None:
        if self._initialized:
            return

        async with self._initialize_lock:
            if self._initialized:
                return
            os.makedirs(os.path.dirname(self.db_path) or ".", exist_ok=True)
            async with aiosqlite.connect(self.db_path) as db:
                # Keep these definitions aligned with the existing Antinuke and
                # Extra Owner cogs; IF NOT EXISTS makes this safe for upgrades.
                await db.execute(
                    """
                    CREATE TABLE IF NOT EXISTS antinuke (
                        guild_id INTEGER PRIMARY KEY,
                        status BOOLEAN
                    )
                    """
                )
                await db.execute(
                    """
                    CREATE TABLE IF NOT EXISTS extraowners (
                        guild_id INTEGER PRIMARY KEY,
                        owner_id INTEGER
                    )
                    """
                )
                await db.execute(
                    """
                    CREATE TABLE IF NOT EXISTS antinuke_extraos (
                        guild_id INTEGER NOT NULL,
                        user_id INTEGER NOT NULL,
                        granted_by INTEGER NOT NULL,
                        granted_at INTEGER NOT NULL,
                        PRIMARY KEY (guild_id, user_id)
                    )
                    """
                )
                await db.execute(
                    """
                    CREATE TABLE IF NOT EXISTS antinuke_protection_settings (
                        guild_id INTEGER NOT NULL,
                        protection_key TEXT NOT NULL,
                        enabled INTEGER NOT NULL CHECK (enabled IN (0, 1)),
                        updated_by INTEGER NOT NULL,
                        updated_at INTEGER NOT NULL,
                        PRIMARY KEY (guild_id, protection_key)
                    )
                    """
                )
                await db.commit()
            self._initialized = True

    async def is_server_premium(self, guild_id: Optional[int]) -> bool:
        """Only the guild's active Server Premium plan qualifies (never User Premium)."""
        return await self.premium_db.is_guild_premium(guild_id)

    async def has_config_access(self, guild_id: int, user_id: int, owner_id: int) -> bool:
        """Owner, legacy Extra Owner, or explicitly delegated ExtraOS user."""
        if user_id == owner_id:
            return True
        await self.initialize()
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute(
                "SELECT 1 FROM extraowners WHERE guild_id = ? AND owner_id = ?",
                (guild_id, user_id),
            ) as cursor:
                if await cursor.fetchone():
                    return True
            async with db.execute(
                "SELECT 1 FROM antinuke_extraos WHERE guild_id = ? AND user_id = ?",
                (guild_id, user_id),
            ) as cursor:
                return await cursor.fetchone() is not None

    async def grant_extraos(self, guild_id: int, user_id: int, granted_by: int) -> bool:
        """Grant delegated Antinuke settings access; return False if already granted."""
        await self.initialize()
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute(
                """
                INSERT OR IGNORE INTO antinuke_extraos (guild_id, user_id, granted_by, granted_at)
                VALUES (?, ?, ?, ?)
                """,
                (guild_id, user_id, granted_by, int(time.time())),
            )
            await db.commit()
            return cursor.rowcount > 0

    async def revoke_extraos(self, guild_id: int, user_id: int) -> bool:
        """Revoke delegated Antinuke settings access; return False if not present."""
        await self.initialize()
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute(
                "DELETE FROM antinuke_extraos WHERE guild_id = ? AND user_id = ?",
                (guild_id, user_id),
            )
            await db.commit()
            return cursor.rowcount > 0

    async def list_extraos(self, guild_id: int) -> list[int]:
        await self.initialize()
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute(
                "SELECT user_id FROM antinuke_extraos WHERE guild_id = ? ORDER BY granted_at, user_id",
                (guild_id,),
            ) as cursor:
                rows = await cursor.fetchall()
        return [int(row[0]) for row in rows]

    async def protection_states(self, guild_id: int) -> Dict[str, bool]:
        """Return effective protection states, falling back to all-on without Premium."""
        await self.initialize()
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute(
                "SELECT protection_key, enabled FROM antinuke_protection_settings WHERE guild_id = ?",
                (guild_id,),
            ) as cursor:
                rows = await cursor.fetchall()

        # Core protection remains fail-safe if a Server Premium plan expires. Saved
        # advanced choices are retained and resume if Premium becomes active again.
        if not await self.is_server_premium(guild_id):
            return {key: True for key in ANTINUKE_PROTECTIONS}

        configured = {str(key): bool(enabled) for key, enabled in rows}
        return {key: configured.get(key, True) for key in ANTINUKE_PROTECTIONS}

    async def is_protection_enabled(self, guild_id: int, protection_key: str) -> bool:
        """Return the effective state used by an event listener."""
        if protection_key not in ANTINUKE_PROTECTIONS:
            raise ValueError(f"Unknown Antinuke protection: {protection_key}")

        await self.initialize()
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute(
                """
                SELECT enabled FROM antinuke_protection_settings
                WHERE guild_id = ? AND protection_key = ?
                """,
                (guild_id, protection_key),
            ) as cursor:
                row = await cursor.fetchone()

        if row is None or bool(row[0]):
            return True
        return not await self.is_server_premium(guild_id)

    async def set_protection_enabled(
        self,
        guild_id: int,
        protection_key: str,
        enabled: bool,
        updated_by: int,
    ) -> None:
        """Save an advanced protection override, requiring active Server Premium."""
        if protection_key not in ANTINUKE_PROTECTIONS:
            raise ValueError(f"Unknown Antinuke protection: {protection_key}")
        if not await self.is_server_premium(guild_id):
            raise ServerPremiumRequired

        await self.initialize()
        # Revalidate after any schema/database setup work before persisting.
        if not await self.is_server_premium(guild_id):
            raise ServerPremiumRequired
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                """
                INSERT INTO antinuke_protection_settings
                    (guild_id, protection_key, enabled, updated_by, updated_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(guild_id, protection_key) DO UPDATE SET
                    enabled = excluded.enabled,
                    updated_by = excluded.updated_by,
                    updated_at = excluded.updated_at
                """,
                (guild_id, protection_key, int(enabled), updated_by, int(time.time())),
            )
            await db.commit()


_DEFAULT_ACCESS: Optional[AntinukeAccess] = None


def get_antinuke_access() -> AntinukeAccess:
    global _DEFAULT_ACCESS
    if _DEFAULT_ACCESS is None:
        _DEFAULT_ACCESS = AntinukeAccess()
    return _DEFAULT_ACCESS


async def is_antinuke_protection_enabled(guild_id: int, protection_key: str) -> bool:
    """Convenience wrapper used by the loaded Antinuke event cogs."""
    return await get_antinuke_access().is_protection_enabled(guild_id, protection_key)
