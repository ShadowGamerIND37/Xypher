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

"""
Xypher Premium Database & Core Helpers (aiosqlite, atomic transactions).

Supports two distinct tiers:
  A) Server Premium (16-digit codes & slots; one active plan per guild)
  B) User Premium   (personal perks following one user across every server)

Previously queued plans remain attached and expire normally; new activation is blocked
while a guild already has active Server Premium.
"""

from __future__ import annotations

import asyncio
import datetime
import hashlib
import json
import os
import re
import secrets
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import aiosqlite

from utils.config import CODE_PEPPER, PERKS

_BOT_DIR = Path(__file__).resolve().parents[1]
DEFAULT_PREMIUM_DB_PATH = str((_BOT_DIR / "db" / "premium.db").resolve())

REDEEM_MAX_FAILED_ATTEMPTS = 5
REDEEM_COOLDOWN_SECONDS = 600  # 10 minutes
GUILD_ALREADY_PREMIUM_MESSAGE = (
    "This server already has active Server Premium. You can activate a slot after the current plan expires; "
    "no slot or code was consumed."
)

_DURATION_PATTERN = re.compile(r"^(\d+)(h|d|w|mo|m|y)$", re.IGNORECASE)


# ---------------------------------------------------------------------------
# Pure Utility Functions (Duration Parsing, Code Generation & Hashing)
# ---------------------------------------------------------------------------


def now_ts() -> int:
    return int(time.time())


def parse_duration(text: str) -> Tuple[Optional[int], Optional[str]]:
    """
    Parse duration strings such as '30d', '12h', '3mo', '1y', 'permanent'.

    Returns (duration_seconds_or_None_for_permanent, error_message_or_None).
    When error_message is not None, parsing failed.
    """
    raw = (text or "").strip().lower()
    if not raw:
        return None, "Duration cannot be empty. Examples: `12h`, `30d`, `3mo`, `1y`, `permanent`."

    if raw in ("permanent", "perm", "lifetime", "forever"):
        return None, None

    match = _DURATION_PATTERN.match(raw)
    if not match:
        return None, (
            f"Invalid duration `{text}`. Supported formats: `12h`, `30d`, `2w`, `3mo`, `1y`, or `permanent`."
        )

    amount = int(match.group(1))
    unit = match.group(2).lower()
    if amount <= 0:
        return None, "Duration must be greater than zero."

    multipliers = {
        "h": 3600,
        "d": 86400,
        "w": 7 * 86400,
        "mo": 30 * 86400,
        "m": 30 * 86400,
        "y": 365 * 86400,
    }
    seconds = amount * multipliers[unit]
    if seconds > 100 * 365 * 86400:
        return None, "Duration exceeds maximum allowed range (100y). Use `permanent` instead."
    return seconds, None


def format_duration_label(duration_seconds: Optional[int]) -> str:
    """Render a compact human-readable label like '3mo', '30d', '12h', or 'permanent'."""
    if duration_seconds is None:
        return "permanent"
    secs = int(duration_seconds)
    if secs <= 0:
        return "0s"
    if secs % (365 * 86400) == 0:
        return f"{secs // (365 * 86400)}y"
    if secs >= 60 * 86400 and secs % (30 * 86400) == 0:
        return f"{secs // (30 * 86400)}mo"
    if secs % (7 * 86400) == 0 and secs < 30 * 86400:
        return f"{secs // (7 * 86400)}w"
    if secs % 86400 == 0:
        return f"{secs // 86400}d"
    if secs % 3600 == 0:
        return f"{secs // 3600}h"
    return f"{secs // 60}m"


def normalize_code(raw_code: str) -> Optional[str]:
    """Strip hyphens/spaces and validate a 16-digit numeric redeem code."""
    digits = re.sub(r"[\s-]+", "", (raw_code or "").strip())
    if len(digits) != 16 or not digits.isdigit():
        return None
    return digits


def format_code(digits_16: str) -> str:
    return f"{digits_16[0:4]}-{digits_16[4:8]}-{digits_16[8:12]}-{digits_16[12:16]}"


def generate_code() -> str:
    """Generate a cryptographically random 16-digit redeem code formatted as XXXX-XXXX-XXXX-XXXX."""
    digits = "".join(str(secrets.randbelow(10)) for _ in range(16))
    return format_code(digits)


def hash_code(raw_code: str, pepper: str = CODE_PEPPER) -> str:
    """Compute SHA-256(normalized_16_digits + CODE_PEPPER). Only the hash is stored."""
    digits = normalize_code(raw_code)
    if digits is None:
        raise ValueError("Invalid 16-digit code format.")
    return hashlib.sha256(f"{digits}{pepper}".encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# Async SQLite Premium Database
# ---------------------------------------------------------------------------


class PremiumDatabase:
    """Atomic async SQLite persistence for Xypher Premium."""

    def __init__(self, db_path: str = DEFAULT_PREMIUM_DB_PATH, pepper: str = CODE_PEPPER) -> None:
        self.db_path = db_path
        self.pepper = pepper
        self._initialized = False
        self._write_lock = asyncio.Lock()

    async def initialize(self) -> None:
        if self._initialized:
            return
        os.makedirs(os.path.dirname(self.db_path) or ".", exist_ok=True)
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("PRAGMA journal_mode=WAL")
            await db.execute("PRAGMA foreign_keys=ON")
            await db.execute(
                """
                CREATE TABLE IF NOT EXISTS premium_codes (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    code_hash TEXT NOT NULL UNIQUE,
                    duration_seconds INTEGER,
                    created_by INTEGER NOT NULL,
                    created_for INTEGER,
                    created_at INTEGER NOT NULL,
                    redeemed_by INTEGER,
                    redeemed_at INTEGER,
                    status TEXT NOT NULL DEFAULT 'new'
                )
                """
            )
            await db.execute(
                """
                CREATE TABLE IF NOT EXISTS premium_slots (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    owner_user_id INTEGER NOT NULL,
                    duration_seconds INTEGER,
                    source TEXT NOT NULL,
                    guild_id INTEGER,
                    activated_at INTEGER,
                    expires_at INTEGER,
                    status TEXT NOT NULL DEFAULT 'unused'
                )
                """
            )
            await db.execute(
                """
                CREATE TABLE IF NOT EXISTS premium_guilds (
                    guild_id INTEGER PRIMARY KEY,
                    plans TEXT NOT NULL DEFAULT '[]',
                    current_end INTEGER
                )
                """
            )
            await db.execute(
                """
                CREATE TABLE IF NOT EXISTS premium_users (
                    user_id INTEGER PRIMARY KEY,
                    expires_at INTEGER,
                    granted_by INTEGER NOT NULL,
                    noprefix_enabled INTEGER NOT NULL DEFAULT 1
                )
                """
            )
            await db.execute(
                """
                CREATE TABLE IF NOT EXISTS premium_bot_profile (
                    guild_id INTEGER PRIMARY KEY,
                    nickname TEXT,
                    avatar_set INTEGER NOT NULL DEFAULT 0,
                    banner_set INTEGER NOT NULL DEFAULT 0
                )
                """
            )
            await db.execute(
                """
                CREATE TABLE IF NOT EXISTS premium_attempts (
                    user_id INTEGER PRIMARY KEY,
                    failed_count INTEGER NOT NULL DEFAULT 0,
                    locked_until INTEGER NOT NULL DEFAULT 0
                )
                """
            )
            await db.execute(
                """
                CREATE TABLE IF NOT EXISTS premium_ai_daily_usage (
                    guild_id INTEGER NOT NULL,
                    day_utc TEXT NOT NULL,
                    request_count INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY (guild_id, day_utc)
                )
                """
            )
            # Required indexes on expires_at and guild_id
            await db.execute("CREATE INDEX IF NOT EXISTS idx_premium_slots_expires_at ON premium_slots(expires_at)")
            await db.execute("CREATE INDEX IF NOT EXISTS idx_premium_slots_guild_id ON premium_slots(guild_id)")
            await db.execute("CREATE INDEX IF NOT EXISTS idx_premium_slots_owner ON premium_slots(owner_user_id)")
            await db.execute("CREATE INDEX IF NOT EXISTS idx_premium_guilds_current_end ON premium_guilds(current_end)")
            await db.execute("CREATE INDEX IF NOT EXISTS idx_premium_users_expires_at ON premium_users(expires_at)")
            await db.commit()
        self._initialized = True

    # ---- Rate limit helpers for code redemption ----

    async def _check_redeem_cooldown(self, db: aiosqlite.Connection, user_id: int, ts: int) -> Optional[int]:
        async with db.execute(
            "SELECT failed_count, locked_until FROM premium_attempts WHERE user_id = ?",
            (user_id,),
        ) as cur:
            row = await cur.fetchone()
            if row and int(row[1] or 0) > ts:
                return int(row[1]) - ts
        return None

    async def _record_redeem_failure(self, db: aiosqlite.Connection, user_id: int, ts: int) -> Tuple[int, Optional[int]]:
        async with db.execute(
            "SELECT failed_count, locked_until FROM premium_attempts WHERE user_id = ?",
            (user_id,),
        ) as cur:
            row = await cur.fetchone()
            prev = int(row[0]) if row and int(row[1] or 0) <= ts else 0
        count = prev + 1
        locked_until = (ts + REDEEM_COOLDOWN_SECONDS) if count >= REDEEM_MAX_FAILED_ATTEMPTS else 0
        stored_count = 0 if locked_until else count
        await db.execute(
            """
            INSERT INTO premium_attempts (user_id, failed_count, locked_until)
            VALUES (?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                failed_count = excluded.failed_count,
                locked_until = excluded.locked_until
            """,
            (user_id, stored_count, locked_until),
        )
        return count, (REDEEM_COOLDOWN_SECONDS if locked_until else None)

    async def _clear_redeem_attempts(self, db: aiosqlite.Connection, user_id: int) -> None:
        await db.execute("DELETE FROM premium_attempts WHERE user_id = ?", (user_id,))

    async def _guild_has_active_premium_tx(
        self,
        db: aiosqlite.Connection,
        guild_id: int,
        ts: int,
    ) -> bool:
        """Return whether this guild is already covered by Server Premium in this transaction."""
        async with db.execute(
            "SELECT plans, current_end FROM premium_guilds WHERE guild_id = ?",
            (guild_id,),
        ) as cur:
            row = await cur.fetchone()
        if not row:
            return False

        plans = json.loads(row[0] or "[]")
        if any(plan.get("end") is None or int(plan["end"]) > ts for plan in plans):
            return True
        current_end = row[1]
        return current_end is None or int(current_end) > ts

    # ---- Guild Plan Attachment Helper (inside active transaction) ----

    async def _attach_slot_to_guild_tx(
        self,
        db: aiosqlite.Connection,
        guild_id: int,
        slot_id: int,
        duration_seconds: Optional[int],
        ts: int,
    ) -> Tuple[int, Optional[int], bool]:
        """
        Attach a slot plan inside an open write transaction after checking guild eligibility.
        Returns (start_ts, end_ts_or_None_for_permanent, was_stacked).
        Existing queued plans are preserved, but public activation paths reject a currently
        active guild before reaching this helper.
        """
        async with db.execute(
            "SELECT plans, current_end FROM premium_guilds WHERE guild_id = ?",
            (guild_id,),
        ) as cur:
            row = await cur.fetchone()

        plans: List[Dict[str, Any]] = json.loads(row[0]) if row and row[0] else []
        # Prune any already-ended finite plans
        active_plans = [p for p in plans if p.get("end") is None or int(p["end"]) > ts]

        was_stacked = len(active_plans) > 0
        has_permanent = any(p.get("end") is None for p in active_plans)

        if not active_plans:
            start_ts = ts
        elif has_permanent:
            # Already permanent; stack logically at now with permanent end
            start_ts = ts
        else:
            last_end = max(int(p["end"]) for p in active_plans)
            start_ts = max(ts, last_end)

        end_ts: Optional[int] = None if (duration_seconds is None or has_permanent) else (start_ts + int(duration_seconds))
        active_plans.append({"slot_id": int(slot_id), "start": start_ts, "end": end_ts})

        # Compute overall current_end (None = permanent)
        if any(p.get("end") is None for p in active_plans):
            overall_end: Optional[int] = None
        else:
            overall_end = max(int(p["end"]) for p in active_plans)

        await db.execute(
            """
            INSERT INTO premium_guilds (guild_id, plans, current_end)
            VALUES (?, ?, ?)
            ON CONFLICT(guild_id) DO UPDATE SET
                plans = excluded.plans,
                current_end = excluded.current_end
            """,
            (guild_id, json.dumps(active_plans), overall_end),
        )
        await db.execute(
            """
            UPDATE premium_slots
            SET guild_id = ?, activated_at = ?, expires_at = ?, status = 'active'
            WHERE id = ?
            """,
            (guild_id, start_ts, end_ts, slot_id),
        )
        return start_ts, end_ts, was_stacked

    # ---- Core Public Operations ----

    async def create_code(
        self,
        created_by: int,
        created_for: Optional[int],
        duration_seconds: Optional[int],
    ) -> Dict[str, Any]:
        """Generate a unique 16-digit server premium code and store only its salted SHA-256 hash."""
        await self.initialize()
        ts = now_ts()
        async with self._write_lock:
            async with aiosqlite.connect(self.db_path) as db:
                for _ in range(10):
                    plain_code = generate_code()
                    digest = hash_code(plain_code, self.pepper)
                    try:
                        await db.execute("BEGIN IMMEDIATE")
                        cur = await db.execute(
                            """
                            INSERT INTO premium_codes
                                (code_hash, duration_seconds, created_by, created_for, created_at, status)
                            VALUES (?, ?, ?, ?, ?, 'new')
                            """,
                            (digest, duration_seconds, created_by, created_for, ts),
                        )
                        code_id = int(cur.lastrowid)
                        await db.commit()
                        return {
                            "id": code_id,
                            "code": plain_code,
                            "duration_seconds": duration_seconds,
                            "duration_label": format_duration_label(duration_seconds),
                            "created_by": created_by,
                            "created_for": created_for,
                            "created_at": ts,
                        }
                    except aiosqlite.IntegrityError:
                        await db.rollback()
                        continue
        raise RuntimeError("Failed to generate a unique redeem code.")

    async def redeem_code(self, user_id: int, raw_code: str) -> Dict[str, Any]:
        """
        Atomically redeem a 16-digit server code into an UNUSED slot owned by `user_id`.
        Enforces 5 wrong tries -> 10 minute cooldown.
        """
        await self.initialize()
        ts = now_ts()
        async with self._write_lock:
            async with aiosqlite.connect(self.db_path) as db:
                await db.execute("BEGIN IMMEDIATE")
                remaining = await self._check_redeem_cooldown(db, user_id, ts)
                if remaining is not None:
                    await db.rollback()
                    return {
                        "ok": False,
                        "error_type": "cooldown",
                        "retry_after": remaining,
                        "message": f"Too many failed attempts. Please wait **{remaining // 60}m {remaining % 60}s** before trying again.",
                    }

                digits = normalize_code(raw_code)
                if digits is None:
                    _, locked = await self._record_redeem_failure(db, user_id, ts)
                    await db.commit()
                    return {
                        "ok": False,
                        "error_type": "cooldown" if locked else "invalid_code",
                        "retry_after": locked,
                        "message": (
                            "Too many invalid attempts. You are on a **10 minute** redeem cooldown."
                            if locked
                            else "Invalid code format. Expected a 16-digit code like `1234-5678-9012-3456`."
                        ),
                    }

                digest = hash_code(digits, self.pepper)
                async with db.execute(
                    "SELECT id, duration_seconds, status FROM premium_codes WHERE code_hash = ?",
                    (digest,),
                ) as cur:
                    row = await cur.fetchone()

                if not row:
                    _, locked = await self._record_redeem_failure(db, user_id, ts)
                    await db.commit()
                    return {
                        "ok": False,
                        "error_type": "cooldown" if locked else "invalid_code",
                        "retry_after": locked,
                        "message": (
                            "Too many invalid attempts. You are on a **10 minute** redeem cooldown."
                            if locked
                            else "That Premium code does not exist. Double-check the 16 digits and try again."
                        ),
                    }

                code_id, duration_seconds, status = int(row[0]), row[1], str(row[2])
                if status != "new":
                    await db.rollback()
                    return {
                        "ok": False,
                        "error_type": "already_redeemed",
                        "message": "This Premium code has already been redeemed.",
                    }

                # Atomic conditional UPDATE prevents any double-redeem race
                upd = await db.execute(
                    """
                    UPDATE premium_codes
                    SET status = 'redeemed', redeemed_by = ?, redeemed_at = ?
                    WHERE id = ? AND status = 'new'
                    """,
                    (user_id, ts, code_id),
                )
                if upd.rowcount != 1:
                    await db.rollback()
                    return {
                        "ok": False,
                        "error_type": "already_redeemed",
                        "message": "This Premium code has already been redeemed.",
                    }

                slot_cur = await db.execute(
                    """
                    INSERT INTO premium_slots (owner_user_id, duration_seconds, source, status)
                    VALUES (?, ?, 'code', 'unused')
                    """,
                    (user_id, duration_seconds),
                )
                slot_id = int(slot_cur.lastrowid)
                await self._clear_redeem_attempts(db, user_id)
                await db.commit()
                return {
                    "ok": True,
                    "slot_id": slot_id,
                    "duration_seconds": duration_seconds,
                    "duration_label": format_duration_label(duration_seconds),
                }

    async def add_code_to_guild(self, user_id: int, guild_id: int, raw_code: str) -> Dict[str, Any]:
        """Redeem a code directly to an eligible guild, without stacking on active Server Premium."""
        await self.initialize()
        ts = now_ts()
        async with self._write_lock:
            async with aiosqlite.connect(self.db_path) as db:
                await db.execute("BEGIN IMMEDIATE")
                if await self._guild_has_active_premium_tx(db, guild_id, ts):
                    await db.rollback()
                    return {
                        "ok": False,
                        "error_type": "guild_already_premium",
                        "message": GUILD_ALREADY_PREMIUM_MESSAGE,
                    }
                remaining = await self._check_redeem_cooldown(db, user_id, ts)
                if remaining is not None:
                    await db.rollback()
                    return {
                        "ok": False,
                        "error_type": "cooldown",
                        "retry_after": remaining,
                        "message": f"Too many failed attempts. Please wait **{remaining // 60}m {remaining % 60}s** before trying again.",
                    }

                digits = normalize_code(raw_code)
                if digits is None:
                    _, locked = await self._record_redeem_failure(db, user_id, ts)
                    await db.commit()
                    return {
                        "ok": False,
                        "error_type": "cooldown" if locked else "invalid_code",
                        "retry_after": locked,
                        "message": (
                            "Too many invalid attempts. You are on a **10 minute** redeem cooldown."
                            if locked
                            else "Invalid code format. Expected a 16-digit code like `1234-5678-9012-3456`."
                        ),
                    }

                digest = hash_code(digits, self.pepper)
                async with db.execute(
                    "SELECT id, duration_seconds, status FROM premium_codes WHERE code_hash = ?",
                    (digest,),
                ) as cur:
                    row = await cur.fetchone()

                if not row:
                    _, locked = await self._record_redeem_failure(db, user_id, ts)
                    await db.commit()
                    return {
                        "ok": False,
                        "error_type": "cooldown" if locked else "invalid_code",
                        "retry_after": locked,
                        "message": (
                            "Too many invalid attempts. You are on a **10 minute** redeem cooldown."
                            if locked
                            else "That Premium code does not exist."
                        ),
                    }

                code_id, duration_seconds, status = int(row[0]), row[1], str(row[2])
                if status != "new":
                    await db.rollback()
                    return {
                        "ok": False,
                        "error_type": "already_redeemed",
                        "message": "This Premium code has already been redeemed.",
                    }

                upd = await db.execute(
                    """
                    UPDATE premium_codes
                    SET status = 'redeemed', redeemed_by = ?, redeemed_at = ?
                    WHERE id = ? AND status = 'new'
                    """,
                    (user_id, ts, code_id),
                )
                if upd.rowcount != 1:
                    await db.rollback()
                    return {
                        "ok": False,
                        "error_type": "already_redeemed",
                        "message": "This Premium code has already been redeemed.",
                    }

                slot_cur = await db.execute(
                    """
                    INSERT INTO premium_slots (owner_user_id, duration_seconds, source, status)
                    VALUES (?, ?, 'code', 'unused')
                    """,
                    (user_id, duration_seconds),
                )
                slot_id = int(slot_cur.lastrowid)
                start_ts, end_ts, stacked = await self._attach_slot_to_guild_tx(
                    db, guild_id, slot_id, duration_seconds, ts
                )
                await self._clear_redeem_attempts(db, user_id)
                await db.commit()
                return {
                    "ok": True,
                    "slot_id": slot_id,
                    "guild_id": guild_id,
                    "duration_seconds": duration_seconds,
                    "duration_label": format_duration_label(duration_seconds),
                    "start_ts": start_ts,
                    "expires_at": end_ts,
                    "stacked": stacked,
                }

    async def grant_slot(self, user_id: int, duration_seconds: Optional[int]) -> Dict[str, Any]:
        """Bot Owner grants a server Premium slot directly to a user."""
        await self.initialize()
        async with self._write_lock:
            async with aiosqlite.connect(self.db_path) as db:
                await db.execute("BEGIN IMMEDIATE")
                cur = await db.execute(
                    """
                    INSERT INTO premium_slots (owner_user_id, duration_seconds, source, status)
                    VALUES (?, ?, 'grant', 'unused')
                    """,
                    (user_id, duration_seconds),
                )
                slot_id = int(cur.lastrowid)
                await db.commit()
                return {
                    "ok": True,
                    "slot_id": slot_id,
                    "owner_user_id": user_id,
                    "duration_seconds": duration_seconds,
                    "duration_label": format_duration_label(duration_seconds),
                }

    async def activate_slot(self, user_id: int, guild_id: int, slot_id: Optional[int] = None) -> Dict[str, Any]:
        """Atomically activate an unused slot only when `guild_id` has no active Server Premium."""
        await self.initialize()
        ts = now_ts()
        async with self._write_lock:
            async with aiosqlite.connect(self.db_path) as db:
                await db.execute("BEGIN IMMEDIATE")
                if await self._guild_has_active_premium_tx(db, guild_id, ts):
                    await db.rollback()
                    return {
                        "ok": False,
                        "error_type": "guild_already_premium",
                        "message": GUILD_ALREADY_PREMIUM_MESSAGE,
                    }
                if slot_id is not None:
                    async with db.execute(
                        """
                        SELECT id, duration_seconds FROM premium_slots
                        WHERE id = ? AND owner_user_id = ? AND status = 'unused' AND guild_id IS NULL
                        """,
                        (slot_id, user_id),
                    ) as cur:
                        row = await cur.fetchone()
                else:
                    async with db.execute(
                        """
                        SELECT id, duration_seconds FROM premium_slots
                        WHERE owner_user_id = ? AND status = 'unused' AND guild_id IS NULL
                        ORDER BY id ASC LIMIT 1
                        """,
                        (user_id,),
                    ) as cur:
                        row = await cur.fetchone()

                if not row:
                    await db.rollback()
                    return {
                        "ok": False,
                        "error_type": "no_unused_slot",
                        "message": "You don't have any unused Premium slots. Redeem a code with `/premium redeem <code>` first.",
                    }

                chosen_id, duration_seconds = int(row[0]), row[1]
                start_ts, end_ts, stacked = await self._attach_slot_to_guild_tx(
                    db, guild_id, chosen_id, duration_seconds, ts
                )
                await db.commit()
                return {
                    "ok": True,
                    "slot_id": chosen_id,
                    "guild_id": guild_id,
                    "duration_seconds": duration_seconds,
                    "duration_label": format_duration_label(duration_seconds),
                    "start_ts": start_ts,
                    "expires_at": end_ts,
                    "stacked": stacked,
                }

    async def add_user_premium(
        self,
        user_id: int,
        duration_seconds: Optional[int],
        granted_by: int,
    ) -> Dict[str, Any]:
        """Grant or extend personal User Premium (follows user across servers, never a slot)."""
        await self.initialize()
        ts = now_ts()
        async with self._write_lock:
            async with aiosqlite.connect(self.db_path) as db:
                await db.execute("BEGIN IMMEDIATE")
                async with db.execute(
                    "SELECT expires_at, noprefix_enabled FROM premium_users WHERE user_id = ?",
                    (user_id,),
                ) as cur:
                    existing = await cur.fetchone()

                np_enabled = int(existing[1]) if existing else 1
                if duration_seconds is None:
                    new_expires: Optional[int] = None
                else:
                    if existing and existing[0] is None:
                        new_expires = None  # already permanent
                    else:
                        base = max(ts, int(existing[0])) if existing and existing[0] else ts
                        new_expires = base + int(duration_seconds)

                await db.execute(
                    """
                    INSERT INTO premium_users (user_id, expires_at, granted_by, noprefix_enabled)
                    VALUES (?, ?, ?, ?)
                    ON CONFLICT(user_id) DO UPDATE SET
                        expires_at = excluded.expires_at,
                        granted_by = excluded.granted_by,
                        noprefix_enabled = excluded.noprefix_enabled
                    """,
                    (user_id, new_expires, granted_by, np_enabled),
                )
                await db.commit()
                return {
                    "ok": True,
                    "user_id": user_id,
                    "expires_at": new_expires,
                    "duration_label": format_duration_label(duration_seconds),
                    "noprefix_enabled": bool(np_enabled),
                }

    async def set_user_noprefix(self, user_id: int, enabled: bool) -> bool:
        await self.initialize()
        if not await self.is_user_premium(user_id):
            return False
        async with self._write_lock:
            async with aiosqlite.connect(self.db_path) as db:
                cur = await db.execute(
                    "UPDATE premium_users SET noprefix_enabled = ? WHERE user_id = ?",
                    (1 if enabled else 0, user_id),
                )
                await db.commit()
                return cur.rowcount > 0

    async def remove_guild(self, guild_id: int) -> Dict[str, Any]:
        """Remove all Premium plans from a guild and mark its active slots expired."""
        await self.initialize()
        async with self._write_lock:
            async with aiosqlite.connect(self.db_path) as db:
                await db.execute("BEGIN IMMEDIATE")
                async with db.execute(
                    "SELECT plans FROM premium_guilds WHERE guild_id = ?",
                    (guild_id,),
                ) as cur:
                    row = await cur.fetchone()

                if not row:
                    await db.rollback()
                    return {"ok": False, "message": f"Server `{guild_id}` does not currently have Premium."}

                await db.execute("DELETE FROM premium_guilds WHERE guild_id = ?", (guild_id,))
                await db.execute(
                    "UPDATE premium_slots SET status = 'expired' WHERE guild_id = ? AND status = 'active'",
                    (guild_id,),
                )
                await db.commit()
                return {"ok": True, "guild_id": guild_id}

    async def remove_user_all(self, user_id: int) -> Dict[str, Any]:
        """
        Remove ALL of a user's server slots (stripping their plans from affected servers)
        AND remove their personal User Premium.
        Returns affected_guilds (servers that fully lost Premium as a result).
        """
        await self.initialize()
        ts = now_ts()
        async with self._write_lock:
            async with aiosqlite.connect(self.db_path) as db:
                await db.execute("BEGIN IMMEDIATE")
                async with db.execute(
                    "SELECT id, guild_id FROM premium_slots WHERE owner_user_id = ? AND status IN ('unused', 'active')",
                    (user_id,),
                ) as cur:
                    slot_rows = await cur.fetchall()

                slot_ids = {int(r[0]) for r in slot_rows}
                touched_guilds = {int(r[1]) for r in slot_rows if r[1] is not None}

                user_del = await db.execute("DELETE FROM premium_users WHERE user_id = ?", (user_id,))
                had_user_prem = user_del.rowcount > 0

                if not slot_ids and not had_user_prem:
                    await db.rollback()
                    return {"ok": False, "message": f"User `{user_id}` has no active Premium slots or personal Premium."}

                await db.execute(
                    "UPDATE premium_slots SET status = 'expired' WHERE owner_user_id = ? AND status IN ('unused', 'active')",
                    (user_id,),
                )

                lost_guilds: List[int] = []
                for gid in touched_guilds:
                    async with db.execute(
                        "SELECT plans FROM premium_guilds WHERE guild_id = ?",
                        (gid,),
                    ) as cur:
                        grow = await cur.fetchone()
                    if not grow:
                        continue
                    plans = json.loads(grow[0] or "[]")
                    remaining = [
                        p for p in plans
                        if int(p["slot_id"]) not in slot_ids and (p.get("end") is None or int(p["end"]) > ts)
                    ]
                    if not remaining:
                        await db.execute("DELETE FROM premium_guilds WHERE guild_id = ?", (gid,))
                        lost_guilds.append(gid)
                    else:
                        new_end = None if any(p.get("end") is None for p in remaining) else max(int(p["end"]) for p in remaining)
                        await db.execute(
                            "UPDATE premium_guilds SET plans = ?, current_end = ? WHERE guild_id = ?",
                            (json.dumps(remaining), new_end, gid),
                        )

                await db.commit()
                return {
                    "ok": True,
                    "user_id": user_id,
                    "removed_slots": len(slot_ids),
                    "removed_user_premium": had_user_prem,
                    "lost_guilds": lost_guilds,
                }

    # ---- Status & Listing Queries ----

    async def is_guild_premium(self, guild_id: Optional[int]) -> bool:
        if not guild_id:
            return False
        await self.initialize()
        ts = now_ts()
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute(
                "SELECT plans, current_end FROM premium_guilds WHERE guild_id = ?",
                (guild_id,),
            ) as cur:
                row = await cur.fetchone()
                if not row:
                    return False
                current_end = row[1]
                if current_end is None:
                    return True
                return int(current_end) > ts

    async def is_user_premium(self, user_id: Optional[int]) -> bool:
        if not user_id:
            return False
        await self.initialize()
        ts = now_ts()
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute(
                "SELECT expires_at FROM premium_users WHERE user_id = ?",
                (user_id,),
            ) as cur:
                row = await cur.fetchone()
                if not row:
                    return False
                return row[0] is None or int(row[0]) > ts

    async def is_user_noprefix_enabled(self, user_id: Optional[int]) -> bool:
        if not user_id:
            return False
        await self.initialize()
        ts = now_ts()
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute(
                "SELECT expires_at, noprefix_enabled FROM premium_users WHERE user_id = ?",
                (user_id,),
            ) as cur:
                row = await cur.fetchone()
                if not row or not row[1]:
                    return False
                return row[0] is None or int(row[0]) > ts

    async def get_guild_status(self, guild_id: int) -> Dict[str, Any]:
        await self.initialize()
        ts = now_ts()
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute(
                "SELECT plans, current_end FROM premium_guilds WHERE guild_id = ?",
                (guild_id,),
            ) as cur:
                row = await cur.fetchone()
        if not row:
            return {"active": False, "plans": [], "current_end": None, "stacked_plans": []}
        plans = [p for p in json.loads(row[0] or "[]") if p.get("end") is None or int(p["end"]) > ts]
        if not plans:
            return {"active": False, "plans": [], "current_end": None, "stacked_plans": []}
        current_end = None if any(p.get("end") is None for p in plans) else max(int(p["end"]) for p in plans)
        stacked = [p for p in plans if int(p.get("start", 0)) > ts]
        return {
            "active": True,
            "plans": plans,
            "current_end": current_end,
            "stacked_plans": stacked,
        }

    async def get_user_status(self, user_id: int) -> Dict[str, Any]:
        await self.initialize()
        ts = now_ts()
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                "SELECT * FROM premium_slots WHERE owner_user_id = ? AND status IN ('unused', 'active') ORDER BY id ASC",
                (user_id,),
            ) as cur:
                slot_rows = [dict(r) for r in await cur.fetchall()]

            async with db.execute(
                "SELECT expires_at, granted_by, noprefix_enabled FROM premium_users WHERE user_id = ?",
                (user_id,),
            ) as cur:
                urow = await cur.fetchone()

        unused: List[Dict[str, Any]] = []
        active: List[Dict[str, Any]] = []
        stacked: List[Dict[str, Any]] = []
        for s in slot_rows:
            if s["status"] == "unused":
                unused.append(s)
            elif s["status"] == "active":
                exp = s.get("expires_at")
                if exp is not None and int(exp) <= ts:
                    continue
                if s.get("activated_at") and int(s["activated_at"]) > ts:
                    stacked.append(s)
                else:
                    active.append(s)

        user_prem: Optional[Dict[str, Any]] = None
        if urow and (urow[0] is None or int(urow[0]) > ts):
            user_prem = {
                "expires_at": urow[0],
                "granted_by": int(urow[1]),
                "noprefix_enabled": bool(urow[2]),
            }

        return {
            "unused_slots": unused,
            "active_slots": active,
            "stacked_slots": stacked,
            "user_premium": user_prem,
        }

    async def list_guilds(self) -> List[Dict[str, Any]]:
        await self.initialize()
        ts = now_ts()
        result: List[Dict[str, Any]] = []
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute(
                "SELECT guild_id, plans, current_end FROM premium_guilds ORDER BY COALESCE(current_end, 99999999999) DESC"
            ) as cur:
                rows = await cur.fetchall()
        for gid, raw_plans, current_end in rows:
            plans = [p for p in json.loads(raw_plans or "[]") if p.get("end") is None or int(p["end"]) > ts]
            if not plans:
                continue
            stacked_count = sum(1 for p in plans if int(p.get("start", 0)) > ts)
            result.append(
                {
                    "guild_id": int(gid),
                    "current_end": current_end,
                    "total_plans": len(plans),
                    "stacked_count": stacked_count,
                }
            )
        return result

    async def list_users(self) -> List[Dict[str, Any]]:
        await self.initialize()
        ts = now_ts()
        users_map: Dict[int, Dict[str, Any]] = {}
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute(
                "SELECT owner_user_id, status, activated_at, expires_at FROM premium_slots WHERE status IN ('unused', 'active')"
            ) as cur:
                slot_rows = await cur.fetchall()
            async with db.execute("SELECT user_id, expires_at FROM premium_users") as cur:
                user_rows = await cur.fetchall()

        for uid, status, act_at, exp_at in slot_rows:
            uid = int(uid)
            if status == "active" and exp_at is not None and int(exp_at) <= ts:
                continue
            entry = users_map.setdefault(
                uid,
                {"user_id": uid, "unused": 0, "active": 0, "stacked": 0, "user_premium": False, "user_expires_at": None},
            )
            if status == "unused":
                entry["unused"] += 1
            elif act_at and int(act_at) > ts:
                entry["stacked"] += 1
            else:
                entry["active"] += 1

        for uid, exp_at in user_rows:
            uid = int(uid)
            if exp_at is not None and int(exp_at) <= ts:
                continue
            entry = users_map.setdefault(
                uid,
                {"user_id": uid, "unused": 0, "active": 0, "stacked": 0, "user_premium": False, "user_expires_at": None},
            )
            entry["user_premium"] = True
            entry["user_expires_at"] = exp_at

        return sorted(
            users_map.values(),
            key=lambda e: (e["active"] + e["unused"] + e["stacked"], 1 if e["user_premium"] else 0),
            reverse=True,
        )

    # ---- Bot Per-Server Profile State ----

    async def get_bot_profile(self, guild_id: int) -> Dict[str, Any]:
        await self.initialize()
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute(
                "SELECT nickname, avatar_set, banner_set FROM premium_bot_profile WHERE guild_id = ?",
                (guild_id,),
            ) as cur:
                row = await cur.fetchone()
        if not row:
            return {"guild_id": guild_id, "nickname": None, "avatar_set": False, "banner_set": False}
        return {
            "guild_id": guild_id,
            "nickname": row[0],
            "avatar_set": bool(row[1]),
            "banner_set": bool(row[2]),
        }

    async def update_bot_profile(
        self,
        guild_id: int,
        *,
        nickname: Any = ...,
        avatar_set: Any = ...,
        banner_set: Any = ...,
    ) -> Dict[str, Any]:
        await self.initialize()
        current = await self.get_bot_profile(guild_id)
        new_nick = current["nickname"] if nickname is ... else nickname
        new_av = current["avatar_set"] if avatar_set is ... else bool(avatar_set)
        new_bn = current["banner_set"] if banner_set is ... else bool(banner_set)
        async with self._write_lock:
            async with aiosqlite.connect(self.db_path) as db:
                await db.execute(
                    """
                    INSERT INTO premium_bot_profile (guild_id, nickname, avatar_set, banner_set)
                    VALUES (?, ?, ?, ?)
                    ON CONFLICT(guild_id) DO UPDATE SET
                        nickname = excluded.nickname,
                        avatar_set = excluded.avatar_set,
                        banner_set = excluded.banner_set
                    """,
                    (guild_id, new_nick, 1 if new_av else 0, 1 if new_bn else 0),
                )
                await db.commit()
        return {"guild_id": guild_id, "nickname": new_nick, "avatar_set": new_av, "banner_set": new_bn}

    async def reset_bot_profile_record(self, guild_id: int) -> None:
        await self.initialize()
        async with self._write_lock:
            async with aiosqlite.connect(self.db_path) as db:
                await db.execute("DELETE FROM premium_bot_profile WHERE guild_id = ?", (guild_id,))
                await db.commit()

    # ---- Daily AI Request Counter (for ai_requests_per_day perk) ----

    async def increment_and_check_ai_daily_usage(self, guild_id: int) -> Tuple[bool, int, int]:
        """Increment today's AI request count for `guild_id`. Returns (allowed, used_after, limit)."""
        await self.initialize()
        limit = int(await self.get_limit(guild_id, "ai_requests_per_day"))
        day_utc = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")
        async with self._write_lock:
            async with aiosqlite.connect(self.db_path) as db:
                async with db.execute(
                    "SELECT request_count FROM premium_ai_daily_usage WHERE guild_id = ? AND day_utc = ?",
                    (guild_id, day_utc),
                ) as cur:
                    row = await cur.fetchone()
                used = int(row[0]) if row else 0
                if used >= limit:
                    return False, used, limit
                new_used = used + 1
                await db.execute(
                    """
                    INSERT INTO premium_ai_daily_usage (guild_id, day_utc, request_count)
                    VALUES (?, ?, ?)
                    ON CONFLICT(guild_id, day_utc) DO UPDATE SET request_count = excluded.request_count
                    """,
                    (guild_id, day_utc, new_used),
                )
                await db.commit()
                return True, new_used, limit

    # ---- Perk Limit Lookup ----

    async def get_limit(self, guild_id: Optional[int], key: str, user_id: Optional[int] = None) -> Any:
        """
        Return the active perk value from `config.PERKS` for `guild_id` (and optionally `user_id`).
        Personal perks (`review_chars`, `music_queue_size`, `music_filters`, `music_playlists`)
        also unlock when `user_id` holds User Premium in any server.
        """
        if key not in PERKS:
            raise KeyError(f"Unknown perk key: {key}")
        free_val, prem_val = PERKS[key]
        if guild_id and await self.is_guild_premium(guild_id):
            return prem_val
        personal_keys = {"review_chars", "music_queue_size", "music_filters", "music_playlists"}
        if user_id and key in personal_keys and await self.is_user_premium(user_id):
            return prem_val
        return free_val

    # ---- Expiry Sweep (called every 60s by premium_tasks.py) ----

    async def process_expirations(self, current_ts: Optional[int] = None) -> Dict[str, Any]:
        """
        Sweep expired server plans, promote stacked plans, and expire finished user premium.
        Returns:
          {
            "expired_guilds": [guild_id, ...],      # fully expired servers
            "promoted_guilds": [{"guild_id": ..., "new_end": ...}, ...],
            "expired_users": [user_id, ...],
          }
        """
        await self.initialize()
        ts = current_ts if current_ts is not None else now_ts()
        expired_guilds: List[int] = []
        promoted_guilds: List[Dict[str, Any]] = []
        expired_users: List[int] = []

        async with self._write_lock:
            async with aiosqlite.connect(self.db_path) as db:
                await db.execute("BEGIN IMMEDIATE")

                # 1) Mark individual expired slots
                await db.execute(
                    """
                    UPDATE premium_slots
                    SET status = 'expired'
                    WHERE status = 'active' AND expires_at IS NOT NULL AND expires_at <= ?
                    """,
                    (ts,),
                )

                # 2) Sweep guild plans
                async with db.execute("SELECT guild_id, plans, current_end FROM premium_guilds") as cur:
                    guild_rows = await cur.fetchall()

                for gid, raw_plans, _ in guild_rows:
                    gid = int(gid)
                    plans = json.loads(raw_plans or "[]")
                    remaining = [p for p in plans if p.get("end") is None or int(p["end"]) > ts]
                    if len(remaining) == len(plans):
                        continue  # nothing changed

                    if not remaining:
                        await db.execute("DELETE FROM premium_guilds WHERE guild_id = ?", (gid,))
                        expired_guilds.append(gid)
                    else:
                        new_end = None if any(p.get("end") is None for p in remaining) else max(int(p["end"]) for p in remaining)
                        await db.execute(
                            "UPDATE premium_guilds SET plans = ?, current_end = ? WHERE guild_id = ?",
                            (json.dumps(remaining), new_end, gid),
                        )
                        promoted_guilds.append({"guild_id": gid, "new_end": new_end, "remaining_plans": len(remaining)})

                # 3) Sweep expired user premium
                async with db.execute(
                    "SELECT user_id FROM premium_users WHERE expires_at IS NOT NULL AND expires_at <= ?",
                    (ts,),
                ) as cur:
                    urows = await cur.fetchall()
                for (uid,) in urows:
                    expired_users.append(int(uid))
                if expired_users:
                    await db.execute(
                        "DELETE FROM premium_users WHERE expires_at IS NOT NULL AND expires_at <= ?",
                        (ts,),
                    )

                await db.commit()

        return {
            "expired_guilds": expired_guilds,
            "promoted_guilds": promoted_guilds,
            "expired_users": expired_users,
        }


# ---------------------------------------------------------------------------
# Singleton Convenience Wrappers (importable from anywhere in Xypher)
# ---------------------------------------------------------------------------

_DEFAULT_DB: Optional[PremiumDatabase] = None


def get_premium_db() -> PremiumDatabase:
    global _DEFAULT_DB
    if _DEFAULT_DB is None:
        _DEFAULT_DB = PremiumDatabase()
    return _DEFAULT_DB


async def is_guild_premium(guild_id: Optional[int]) -> bool:
    return await get_premium_db().is_guild_premium(guild_id)


async def is_user_premium(user_id: Optional[int]) -> bool:
    return await get_premium_db().is_user_premium(user_id)


async def is_user_noprefix_enabled(user_id: Optional[int]) -> bool:
    return await get_premium_db().is_user_noprefix_enabled(user_id)


async def get_limit(guild_id: Optional[int], key: str, user_id: Optional[int] = None) -> Any:
    return await get_premium_db().get_limit(guild_id, key, user_id=user_id)


async def create_code(created_by: int, created_for: Optional[int], duration_seconds: Optional[int]) -> Dict[str, Any]:
    return await get_premium_db().create_code(created_by, created_for, duration_seconds)


async def redeem_code(user_id: int, raw_code: str) -> Dict[str, Any]:
    return await get_premium_db().redeem_code(user_id, raw_code)


async def activate_slot(user_id: int, guild_id: int, slot_id: Optional[int] = None) -> Dict[str, Any]:
    return await get_premium_db().activate_slot(user_id, guild_id, slot_id=slot_id)


async def add_code_to_guild(user_id: int, guild_id: int, raw_code: str) -> Dict[str, Any]:
    return await get_premium_db().add_code_to_guild(user_id, guild_id, raw_code)


async def grant_slot(user_id: int, duration_seconds: Optional[int]) -> Dict[str, Any]:
    return await get_premium_db().grant_slot(user_id, duration_seconds)


async def add_user_premium(user_id: int, duration_seconds: Optional[int], granted_by: int) -> Dict[str, Any]:
    return await get_premium_db().add_user_premium(user_id, duration_seconds, granted_by)


async def remove_user_all(user_id: int) -> Dict[str, Any]:
    return await get_premium_db().remove_user_all(user_id)


async def remove_guild(guild_id: int) -> Dict[str, Any]:
    return await get_premium_db().remove_guild(guild_id)


async def list_guilds() -> List[Dict[str, Any]]:
    return await get_premium_db().list_guilds()


async def list_users() -> List[Dict[str, Any]]:
    return await get_premium_db().list_users()


async def get_user_status(user_id: int) -> Dict[str, Any]:
    return await get_premium_db().get_user_status(user_id)


async def get_guild_status(guild_id: int) -> Dict[str, Any]:
    return await get_premium_db().get_guild_status(guild_id)
