"""Shared Antinuke access and premium protection settings.

ExtraOS entries grant Antinuke configuration access only. They deliberately do
not appear in the legacy ``extraowners`` immunity checks used by event listeners.
"""

from __future__ import annotations

import asyncio
import os
import time
from contextlib import asynccontextmanager
from typing import Dict, Optional

import aiosqlite

from utils.premium_db import PremiumDatabase, get_premium_db


DEFAULT_ANTINUKE_DB_PATH = "db/anti.db"
DEFAULT_BLOCK_DB_PATH = "db/block.db"

ANTINUKE_CORE_PROTECTIONS: Dict[str, str] = {
    "anti_ban": "Anti Ban",
    "anti_kick": "Anti Kick",
    "anti_bot_add": "Anti Bot Add",
    "anti_channel_delete": "Anti Channel Delete",
    "anti_channel_create": "Anti Channel Create",
    "anti_role_delete": "Anti Role Delete",
    "anti_role_create": "Anti Role Create",
    "anti_webhook_create": "Anti Webhook Create",
    "anti_raid": "Anti Raid",
    "anti_message_spam": "Anti Message Spam",
    "anti_mention_spam": "Anti Mention Spam",
    "anti_links": "Anti Links",
    "anti_invites": "Anti Invites",
    "anti_emoji_delete": "Anti Emoji Delete",
    "anti_channel_update": "Anti Channel Update",
    "anti_role_update": "Anti Role Update",
    "anti_guild_update": "Anti Server Update",
    "anti_prune": "Anti Prune",
    "anti_sticker_delete": "Anti Sticker Delete",
    "anti_dangerous_role_grant": "Anti Dangerous Role Grant",
    "anti_permission_escalation": "Anti Permission Escalation",
}

ANTINUKE_ADVANCED_PROTECTIONS: Dict[str, str] = {
    "anti_unban": "Anti Unban",
    "anti_member_update": "Anti Member Update",
    "anti_voice_move": "Anti Voice Move",
    "anti_voice_disconnect": "Anti Voice Disconnect",
    "anti_emoji_create": "Anti Emoji Create",
    "anti_emoji_update": "Anti Emoji Update",
    "anti_sticker_create": "Anti Sticker Create",
    "anti_sticker_update": "Anti Sticker Update",
    "anti_webhook_update": "Anti Webhook Update",
    "anti_webhook_delete": "Anti Webhook Delete",
    "anti_integration": "Anti Integration",
    "anti_invite_create": "Anti Invite Create",
    "anti_invite_delete": "Anti Invite Delete",
    "anti_thread_create": "Anti Thread Create",
    "anti_thread_delete": "Anti Thread Delete",
    "anti_stage_change": "Anti Stage Change",
    "anti_event_change": "Anti Event Change",
    "anti_automod_tamper": "Anti AutoMod Tamper",
    "anti_permission_overwrite": "Anti Permission Overwrite",
    "anti_mass_delete": "Anti Mass Delete",
    "anti_vanity_change": "Anti Vanity Change",
    "anti_onboarding_change": "Anti Onboarding Change",
    "anti_soundboard": "Anti Soundboard",
    "anti_everyone": "Anti Everyone/Here Ping",
    "anti_role_ping": "Anti Role Ping",
    "anti_external_app": "Anti External App",
    "anti_alt": "Anti Alt",
    "anti_webhook_spam": "Anti Webhook Spam",
    "anti_log_tamper": "Anti Log Tamper",
    "auto_recovery": "Auto Recovery",
}

# Preserve the existing 17 protection IDs and present all 51 controls in the
# same Core/Advanced order as the Antinuke settings UI.
ANTINUKE_PROTECTIONS: Dict[str, str] = {
    **ANTINUKE_CORE_PROTECTIONS,
    **ANTINUKE_ADVANCED_PROTECTIONS,
}

# A new Server-Premium guild starts with the feature state shown in the supplied
# reference panel (28 enabled). Existing per-guild overrides always take priority.
_DEFAULT_PREMIUM_ENABLED = {
    "anti_ban",
    "anti_kick",
    "anti_bot_add",
    "anti_channel_delete",
    "anti_channel_create",
    "anti_role_delete",
    "anti_role_create",
    "anti_webhook_create",
    "anti_message_spam",
    "anti_mention_spam",
    "anti_emoji_delete",
    "anti_prune",
    "anti_sticker_delete",
    "anti_dangerous_role_grant",
    "anti_permission_escalation",
    "anti_emoji_create",
    "anti_emoji_update",
    "anti_sticker_create",
    "anti_sticker_update",
    "anti_webhook_update",
    "anti_webhook_delete",
    "anti_integration",
    "anti_mass_delete",
    "anti_vanity_change",
    "anti_external_app",
    "anti_webhook_spam",
    "anti_log_tamper",
    "auto_recovery",
}
DEFAULT_PREMIUM_PROTECTION_STATES: Dict[str, bool] = {
    key: key in _DEFAULT_PREMIUM_ENABLED for key in ANTINUKE_PROTECTIONS
}


class ServerPremiumRequired(Exception):
    """Raised when a Server-Premium-only Antinuke setting is changed."""


class AntinukeAccess:
    """Persistence helpers for ExtraOS delegation and per-protection settings."""

    def __init__(
        self,
        db_path: str = DEFAULT_ANTINUKE_DB_PATH,
        premium_db: Optional[PremiumDatabase] = None,
    ) -> None:
        self.db_path = str(db_path)
        self.premium_db = premium_db or get_premium_db()
        self._initialized = False
        self._db: aiosqlite.Connection | None = None
        self._block_db: aiosqlite.Connection | None = None
        self._initialize_lock = asyncio.Lock()
        self._block_db_lock = asyncio.Lock()
        self._write_lock = asyncio.Lock()
        self._cache_ttl = 2.0
        self._premium_cache: dict[int, tuple[float, bool]] = {}
        self._protection_cache: dict[tuple[int, str], tuple[float, bool]] = {}
        self._status_cache: dict[int, tuple[float, bool]] = {}
        self._blacklist_cache: dict[int, tuple[float, bool]] = {}
        self._exemption_cache: dict[tuple[int, int, str | None], tuple[float, bool]] = {}
        self._cache_locks: dict[tuple[str, object], asyncio.Lock] = {}
        self._next_cache_cleanup = 0.0

    async def initialize(self) -> None:
        if self._initialized and self._db is not None:
            return

        async with self._initialize_lock:
            if self._initialized and self._db is not None:
                return
            os.makedirs(os.path.dirname(self.db_path) or ".", exist_ok=True)
            if self._db is None:
                # Keep one worker thread for the Antinuke database instead of
                # starting a new aiosqlite thread for every gateway event.
                self._db = await aiosqlite.connect(self.db_path)
            db = self._db
            try:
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
                await db.execute(
                    """
                    CREATE TABLE IF NOT EXISTS antinuke_alert_settings (
                        guild_id INTEGER PRIMARY KEY,
                        log_channel_id INTEGER,
                        owner_notifications INTEGER NOT NULL DEFAULT 0
                            CHECK (owner_notifications IN (0, 1))
                    )
                    """
                )
                await db.execute(
                    """
                    CREATE TABLE IF NOT EXISTS whitelisted_users (
                        guild_id INTEGER,
                        user_id INTEGER,
                        ban BOOLEAN DEFAULT FALSE,
                        kick BOOLEAN DEFAULT FALSE,
                        prune BOOLEAN DEFAULT FALSE,
                        botadd BOOLEAN DEFAULT FALSE,
                        serverup BOOLEAN DEFAULT FALSE,
                        memup BOOLEAN DEFAULT FALSE,
                        chcr BOOLEAN DEFAULT FALSE,
                        chdl BOOLEAN DEFAULT FALSE,
                        chup BOOLEAN DEFAULT FALSE,
                        rlcr BOOLEAN DEFAULT FALSE,
                        rlup BOOLEAN DEFAULT FALSE,
                        rldl BOOLEAN DEFAULT FALSE,
                        meneve BOOLEAN DEFAULT FALSE,
                        mngweb BOOLEAN DEFAULT FALSE,
                        mngstemo BOOLEAN DEFAULT FALSE,
                        msgfilter BOOLEAN DEFAULT FALSE,
                        voice BOOLEAN DEFAULT FALSE,
                        PRIMARY KEY (guild_id, user_id)
                    )
                    """
                )
                async with db.execute("PRAGMA table_info(whitelisted_users)") as cursor:
                    whitelist_columns = {str(row[1]) for row in await cursor.fetchall()}
                missing_columns = [
                    column
                    for column in ("msgfilter", "voice")
                    if column not in whitelist_columns
                ]
                for column in missing_columns:
                    try:
                        await db.execute(
                            f"ALTER TABLE whitelisted_users ADD COLUMN {column} BOOLEAN DEFAULT FALSE"
                        )
                    except aiosqlite.OperationalError as exc:
                        if "duplicate column" not in str(exc).lower():
                            raise
                if missing_columns:
                    assignments = ", ".join(f"{column} = TRUE" for column in missing_columns)
                    await db.execute(
                        f"UPDATE whitelisted_users SET {assignments} "
                        "WHERE ban AND kick AND prune AND botadd AND serverup AND memup "
                        "AND chcr AND chdl AND chup AND rlcr AND rlup AND rldl "
                        "AND meneve AND mngweb AND mngstemo"
                    )
                await db.commit()
                self._initialized = True
            except Exception:
                await db.close()
                self._db = None
                self._initialized = False
                raise

    @asynccontextmanager
    async def connection(self):
        """Yield the shared Antinuke connection without closing its worker thread."""
        await self.initialize()
        assert self._db is not None
        yield self._db

    @asynccontextmanager
    async def block_connection(self):
        """Yield the shared blacklist connection used by hot event listeners."""
        if self._block_db is None:
            async with self._block_db_lock:
                if self._block_db is None:
                    os.makedirs(os.path.dirname(DEFAULT_BLOCK_DB_PATH) or ".", exist_ok=True)
                    self._block_db = await aiosqlite.connect(DEFAULT_BLOCK_DB_PATH)
        assert self._block_db is not None
        yield self._block_db

    async def close(self) -> None:
        """Close shared SQLite workers during bot shutdown or cog teardown."""
        async with self._initialize_lock:
            db, self._db = self._db, None
            self._initialized = False
            if db is not None:
                await db.close()
        async with self._block_db_lock:
            block_db, self._block_db = self._block_db, None
            if block_db is not None:
                await block_db.close()
        self._premium_cache.clear()
        self._protection_cache.clear()
        self._status_cache.clear()
        self._blacklist_cache.clear()
        self._exemption_cache.clear()
        self._cache_locks.clear()
        self._next_cache_cleanup = 0.0

    def _cleanup_caches(self, now: float) -> None:
        if now < self._next_cache_cleanup:
            return
        caches = (
            ("premium", self._premium_cache, self._cache_ttl),
            ("protection", self._protection_cache, self._cache_ttl),
            ("status", self._status_cache, self._cache_ttl),
            ("blacklist", self._blacklist_cache, 5.0),
            ("exemption", self._exemption_cache, self._cache_ttl),
        )
        for cache_name, cache, ttl in caches:
            for key, (created_at, _) in tuple(cache.items()):
                if now - created_at < ttl:
                    continue
                cache.pop(key, None)
                lock_key = (cache_name, key)
                lock = self._cache_locks.get(lock_key)
                if lock is not None and not lock.locked():
                    self._cache_locks.pop(lock_key, None)
        self._next_cache_cleanup = now + self._cache_ttl

    def _cached(self, cache: dict, key: object, ttl: float | None = None) -> bool | None:
        now = time.monotonic()
        self._cleanup_caches(now)
        item = cache.get(key)
        if item is None or now - item[0] >= (ttl or self._cache_ttl):
            return None
        return bool(item[1])

    def _lock_for(self, cache_name: str, key: object) -> asyncio.Lock:
        lock_key = (cache_name, key)
        lock = self._cache_locks.get(lock_key)
        if lock is None:
            lock = asyncio.Lock()
            self._cache_locks[lock_key] = lock
        return lock

    def invalidate_premium_cache(self, guild_id: int) -> None:
        """Forget entitlement-dependent cache entries after a premium change."""
        self._premium_cache.pop(guild_id, None)
        for key in tuple(self._protection_cache):
            if key[0] == guild_id:
                self._protection_cache.pop(key, None)

    async def is_server_premium(self, guild_id: Optional[int]) -> bool:
        """Only the guild's active Server Premium plan qualifies (never User Premium)."""
        if guild_id is None:
            return False
        cached = self._cached(self._premium_cache, guild_id)
        if cached is not None:
            return cached
        async with self._lock_for("premium", guild_id):
            cached = self._cached(self._premium_cache, guild_id)
            if cached is not None:
                return cached
            enabled = bool(await self.premium_db.is_guild_premium(guild_id))
            self._premium_cache[guild_id] = (time.monotonic(), enabled)
            return enabled

    async def is_antinuke_enabled(self, guild_id: int) -> bool:
        """Read the guild master switch with a short TTL for gateway-event bursts."""
        cached = self._cached(self._status_cache, guild_id)
        if cached is not None:
            return cached
        async with self._lock_for("status", guild_id):
            cached = self._cached(self._status_cache, guild_id)
            if cached is not None:
                return cached
            try:
                async with self.connection() as db:
                    async with db.execute(
                        "SELECT status FROM antinuke WHERE guild_id = ?",
                        (guild_id,),
                    ) as cursor:
                        row = await cursor.fetchone()
                enabled = bool(row and row[0])
            except aiosqlite.Error:
                enabled = False
            self._status_cache[guild_id] = (time.monotonic(), enabled)
            return enabled

    async def is_guild_blacklisted(self, guild_id: int) -> bool:
        """Check the block list without opening a worker thread for each event."""
        cached = self._cached(self._blacklist_cache, guild_id, ttl=5.0)
        if cached is not None:
            return cached
        async with self._lock_for("blacklist", guild_id):
            cached = self._cached(self._blacklist_cache, guild_id, ttl=5.0)
            if cached is not None:
                return cached
            try:
                async with self.block_connection() as db:
                    async with db.execute(
                        "SELECT 1 FROM guild_blacklist WHERE guild_id = ?",
                        (str(guild_id),),
                    ) as cursor:
                        blocked = await cursor.fetchone() is not None
            except aiosqlite.Error:
                blocked = False
            self._blacklist_cache[guild_id] = (time.monotonic(), blocked)
            return blocked

    async def is_executor_exempt(
        self,
        guild_id: int,
        user_id: int,
        whitelist_column: str | None = None,
    ) -> bool:
        """Check legacy Extra Owners and a fixed whitelist action column."""
        valid_columns = {
            "ban", "kick", "prune", "botadd", "serverup", "memup", "chcr", "chdl",
            "chup", "rlcr", "rlup", "rldl", "meneve", "mngweb", "mngstemo",
            "msgfilter", "voice",
        }
        if whitelist_column is not None and whitelist_column not in valid_columns:
            raise ValueError(f"Unknown Antinuke whitelist column: {whitelist_column}")
        cache_key = (guild_id, user_id, whitelist_column)
        cached = self._cached(self._exemption_cache, cache_key)
        if cached is not None:
            return cached
        async with self._lock_for("exemption", cache_key):
            cached = self._cached(self._exemption_cache, cache_key)
            if cached is not None:
                return cached
            exempt = False
            try:
                async with self.connection() as db:
                    async with db.execute(
                        "SELECT 1 FROM extraowners WHERE guild_id = ? AND owner_id = ?",
                        (guild_id, user_id),
                    ) as cursor:
                        exempt = await cursor.fetchone() is not None
                    if not exempt and whitelist_column is not None:
                        async with db.execute(
                            f"SELECT {whitelist_column} FROM whitelisted_users "
                            "WHERE guild_id = ? AND user_id = ?",
                            (guild_id, user_id),
                        ) as cursor:
                            row = await cursor.fetchone()
                        exempt = bool(row and row[0])
            except aiosqlite.Error:
                exempt = False
            self._exemption_cache[cache_key] = (time.monotonic(), exempt)
            return exempt

    async def has_config_access(self, guild_id: int, user_id: int, owner_id: int) -> bool:
        """Owner, legacy Extra Owner, or explicitly delegated ExtraOS user."""
        if user_id == owner_id:
            return True
        async with self.connection() as db:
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
        async with self._write_lock:
            async with self.connection() as db:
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
        async with self._write_lock:
            async with self.connection() as db:
                cursor = await db.execute(
                    "DELETE FROM antinuke_extraos WHERE guild_id = ? AND user_id = ?",
                    (guild_id, user_id),
                )
                await db.commit()
                return cursor.rowcount > 0

    async def list_extraos(self, guild_id: int) -> list[int]:
        async with self.connection() as db:
            async with db.execute(
                "SELECT user_id FROM antinuke_extraos WHERE guild_id = ? ORDER BY granted_at, user_id",
                (guild_id,),
            ) as cursor:
                rows = await cursor.fetchall()
        return [int(row[0]) for row in rows]

    async def get_antinuke_alert_settings(self, guild_id: int) -> tuple[int | None, bool]:
        """Return the configured log channel ID and owner-DM toggle."""
        async with self.connection() as db:
            async with db.execute(
                """
                SELECT log_channel_id, owner_notifications
                FROM antinuke_alert_settings
                WHERE guild_id = ?
                """,
                (guild_id,),
            ) as cursor:
                row = await cursor.fetchone()
        if row is None:
            return None, False
        channel_id = int(row[0]) if row[0] is not None else None
        return channel_id, bool(row[1])

    async def set_antinuke_log_channel(self, guild_id: int, channel_id: int | None) -> None:
        """Set or disable the guild's private Antinuke log destination."""
        if channel_id is not None and int(channel_id) <= 0:
            raise ValueError("Antinuke log channel IDs must be positive integers")
        normalized_channel_id = int(channel_id) if channel_id is not None else None
        async with self._write_lock:
            async with self.connection() as db:
                await db.execute(
                    """
                    INSERT INTO antinuke_alert_settings (guild_id, log_channel_id)
                    VALUES (?, ?)
                    ON CONFLICT(guild_id) DO UPDATE SET
                        log_channel_id = excluded.log_channel_id
                    """,
                    (guild_id, normalized_channel_id),
                )
                await db.commit()

    async def set_antinuke_owner_notifications(self, guild_id: int, enabled: bool) -> None:
        """Enable or disable Antinuke direct-message alerts to the server owner."""
        async with self._write_lock:
            async with self.connection() as db:
                await db.execute(
                    """
                    INSERT INTO antinuke_alert_settings (guild_id, owner_notifications)
                    VALUES (?, ?)
                    ON CONFLICT(guild_id) DO UPDATE SET
                        owner_notifications = excluded.owner_notifications
                    """,
                    (guild_id, int(bool(enabled))),
                )
                await db.commit()

    async def protection_states(self, guild_id: int) -> Dict[str, bool]:
        """Return effective protection states, falling back to all-on without Premium."""
        async with self.connection() as db:
            async with db.execute(
                "SELECT protection_key, enabled FROM antinuke_protection_settings WHERE guild_id = ?",
                (guild_id,),
            ) as cursor:
                rows = await cursor.fetchall()

        # A lapse returns every protection to the free default-on behavior. Saved
        # per-protection choices are retained and resume when Premium is active again.
        if not await self.is_server_premium(guild_id):
            return {key: True for key in ANTINUKE_PROTECTIONS}

        configured = {str(key): bool(enabled) for key, enabled in rows}
        return {
            key: configured.get(key, DEFAULT_PREMIUM_PROTECTION_STATES[key])
            for key in ANTINUKE_PROTECTIONS
        }

    async def is_protection_enabled(self, guild_id: int, protection_key: str) -> bool:
        """Return a cached effective state without creating per-event DB threads."""
        if protection_key not in ANTINUKE_PROTECTIONS:
            raise ValueError(f"Unknown Antinuke protection: {protection_key}")
        cache_key = (guild_id, protection_key)
        cached = self._cached(self._protection_cache, cache_key)
        if cached is not None:
            return cached
        async with self._lock_for("protection", cache_key):
            cached = self._cached(self._protection_cache, cache_key)
            if cached is not None:
                return cached
            premium = await self.is_server_premium(guild_id)
            try:
                async with self.connection() as db:
                    async with db.execute(
                        """
                        SELECT enabled FROM antinuke_protection_settings
                        WHERE guild_id = ? AND protection_key = ?
                        """,
                        (guild_id, protection_key),
                    ) as cursor:
                        row = await cursor.fetchone()
                if row is not None:
                    enabled = bool(row[0]) or not premium
                elif not premium:
                    enabled = True
                else:
                    enabled = DEFAULT_PREMIUM_PROTECTION_STATES[protection_key]
            except aiosqlite.Error:
                enabled = False
            self._protection_cache[cache_key] = (time.monotonic(), enabled)
            return enabled

    async def set_protection_enabled(
        self,
        guild_id: int,
        protection_key: str,
        enabled: bool,
        updated_by: int,
    ) -> None:
        """Save a per-protection override, requiring active Server Premium."""
        if protection_key not in ANTINUKE_PROTECTIONS:
            raise ValueError(f"Unknown Antinuke protection: {protection_key}")
        # Setting changes must not be denied because an earlier event cached a
        # just-expired entitlement (or a recent activation cached as non-premium).
        self.invalidate_premium_cache(guild_id)
        if not await self.is_server_premium(guild_id):
            raise ServerPremiumRequired

        await self.initialize()
        # Force a fresh entitlement read immediately before persisting.
        self.invalidate_premium_cache(guild_id)
        if not await self.is_server_premium(guild_id):
            raise ServerPremiumRequired
        async with self._write_lock:
            async with self.connection() as db:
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
        self._protection_cache.pop((guild_id, protection_key), None)


_DEFAULT_ACCESS: Optional[AntinukeAccess] = None


def get_antinuke_access() -> AntinukeAccess:
    global _DEFAULT_ACCESS
    if _DEFAULT_ACCESS is None:
        _DEFAULT_ACCESS = AntinukeAccess()
    return _DEFAULT_ACCESS


@asynccontextmanager
async def antinuke_db_connection():
    """Yield the shared Antinuke SQLite connection without spawning a worker per event."""
    async with get_antinuke_access().connection() as db:
        yield db


@asynccontextmanager
async def block_db_connection():
    """Yield the shared blacklist SQLite connection for event listeners."""
    async with get_antinuke_access().block_connection() as db:
        yield db


async def is_antinuke_enabled(guild_id: int) -> bool:
    """Read the guild's master switch with short-lived burst caching."""
    return await get_antinuke_access().is_antinuke_enabled(guild_id)


async def is_antinuke_guild_blacklisted(guild_id: int) -> bool:
    """Read the guild blacklist with short-lived burst caching."""
    return await get_antinuke_access().is_guild_blacklisted(guild_id)


async def is_antinuke_executor_exempt(
    guild_id: int,
    user_id: int,
    whitelist_column: str | None = None,
) -> bool:
    """Check legacy Extra Owner and Antinuke whitelist exemptions."""
    return await get_antinuke_access().is_executor_exempt(guild_id, user_id, whitelist_column)


async def is_antinuke_protection_enabled(guild_id: int, protection_key: str) -> bool:
    """Convenience wrapper used by the loaded Antinuke event cogs."""
    return await get_antinuke_access().is_protection_enabled(guild_id, protection_key)
