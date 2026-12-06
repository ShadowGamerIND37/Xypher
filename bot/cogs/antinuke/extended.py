"""Event-driven handlers for the extended Antinuke protection catalog.

The original protection cogs are retained for their existing behaviours. This
cog supplies the additional raid, message, emoji, invite, thread, voice,
AutoMod, guild-configuration, and recovery hooks registered in antinuke_config.
All audit-log enforcement is fail-closed: no actor is punished unless a fresh,
matching audit-log entry identifies them.
"""

from __future__ import annotations

import asyncio
import datetime as dt
import io
import logging
import os
import re
import time
from collections import defaultdict, deque
from typing import Any, Awaitable, Callable, Iterable, Optional

import aiosqlite
import discord
from discord.ext import commands, tasks

from utils.antinuke_alerts import send_antinuke_alert
from utils.antinuke_config import AntinukeAccess, get_antinuke_access


ANTI_DB_PATH = "db/anti.db"
BLOCK_DB_PATH = "db/block.db"

logger = logging.getLogger(__name__)

# Keep the legacy whitelist UI useful for the added event families without
# changing the existing database schema or revoking users' saved exemptions.
_WHITELIST_COLUMNS = {
    "anti_raid": "kick",
    "anti_message_spam": "msgfilter",
    "anti_mention_spam": "msgfilter",
    "anti_links": "msgfilter",
    "anti_invites": "msgfilter",
    "anti_emoji_delete": "mngstemo",
    "anti_sticker_delete": "mngstemo",
    "anti_dangerous_role_grant": "memup",
    "anti_permission_escalation": "rlup",
    "anti_unban": "ban",
    "anti_voice_move": "voice",
    "anti_voice_disconnect": "voice",
    "anti_emoji_create": "mngstemo",
    "anti_emoji_update": "mngstemo",
    "anti_sticker_create": "mngstemo",
    "anti_sticker_update": "mngstemo",
    "anti_invite_create": "serverup",
    "anti_invite_delete": "serverup",
    "anti_thread_create": "chcr",
    "anti_thread_delete": "chdl",
    "anti_stage_change": "serverup",
    "anti_event_change": "serverup",
    "anti_automod_tamper": "serverup",
    "anti_permission_overwrite": "chup",
    "anti_mass_delete": "prune",
    "anti_vanity_change": "serverup",
    "anti_onboarding_change": "serverup",
    "anti_soundboard": "mngstemo",
    "anti_role_ping": "meneve",
    "anti_external_app": "serverup",
    "anti_alt": "kick",
    "anti_webhook_spam": "mngweb",
    "anti_log_tamper": "chup",
}

_DANGEROUS_PERMISSIONS = (
    "administrator",
    "manage_guild",
    "manage_roles",
    "manage_channels",
    "manage_webhooks",
    "ban_members",
    "kick_members",
    "mention_everyone",
    "manage_messages",
    "moderate_members",
)

_URL_RE = re.compile(
    r"(?:https?://|www\.)\S+|(?<![@\w])(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,}(?:/\S*)?",
    re.IGNORECASE,
)
_DISCORD_INVITE_RE = re.compile(
    r"(?:https?://)?(?:www\.)?(?:discord\.gg|discord(?:app)?\.com/invite)/[A-Za-z0-9-]+",
    re.IGNORECASE,
)

_AUDIT_LOOKBACK_SECONDS = 15
_AUDIT_MATCH_DELAY = 0.7


class AntinukeExtended(commands.Cog):
    """Implement the 34 added protection hooks using shared audit enforcement."""

    def __init__(self, bot: commands.Bot, access: AntinukeAccess | None = None) -> None:
        self.bot = bot
        self.access = access or get_antinuke_access()
        self._join_times: dict[int, deque[dt.datetime]] = defaultdict(deque)
        self._raid_until: dict[int, dt.datetime] = {}
        self._message_times: dict[tuple[int, int], deque[dt.datetime]] = defaultdict(deque)
        self._handled_audit_ids: dict[int, dt.datetime] = {}
        self._onboarding_snapshots: dict[int, Any] = {}
        self._onboarding_cursors: dict[int, dt.datetime] = {}
        self._onboarding_lock = asyncio.Lock()
        self._active_cache: dict[int, tuple[float, bool]] = {}
        self._protection_states_cache: dict[int, tuple[float, dict[str, bool]]] = {}
        self._state_cache_ttl = 2.0
        self._next_message_cleanup = 0.0

    async def cog_load(self) -> None:
        await self.access.initialize()
        if not self._poll_onboarding.is_running():
            self._poll_onboarding.start()

    def cog_unload(self) -> None:
        if self._poll_onboarding.is_running():
            self._poll_onboarding.cancel()

    async def _is_blacklisted(self, guild_id: int) -> bool:
        if hasattr(self.access, "is_guild_blacklisted"):
            return await self.access.is_guild_blacklisted(guild_id)
        if not os.path.exists(BLOCK_DB_PATH):
            return False
        try:
            async with aiosqlite.connect(BLOCK_DB_PATH) as db:
                async with db.execute(
                    "SELECT 1 FROM guild_blacklist WHERE guild_id = ?",
                    (str(guild_id),),
                ) as cursor:
                    return await cursor.fetchone() is not None
        except aiosqlite.Error:
            return False

    async def _guild_antinuke_enabled(self, guild: discord.Guild) -> bool:
        now = time.monotonic()
        cached = self._active_cache.get(guild.id)
        if cached and now - cached[0] < self._state_cache_ttl:
            return cached[1]
        if await self._is_blacklisted(guild.id):
            self._active_cache[guild.id] = (now, False)
            return False
        try:
            if hasattr(self.access, "is_antinuke_enabled"):
                enabled = await self.access.is_antinuke_enabled(guild.id)
            else:
                async with aiosqlite.connect(self.access.db_path or ANTI_DB_PATH) as db:
                    async with db.execute(
                        "SELECT status FROM antinuke WHERE guild_id = ?",
                        (guild.id,),
                    ) as cursor:
                        row = await cursor.fetchone()
                enabled = bool(row and row[0])
            self._active_cache[guild.id] = (now, enabled)
            return enabled
        except aiosqlite.Error:
            self._active_cache[guild.id] = (now, False)
            return False

    async def _effective_protection_states(self, guild: discord.Guild) -> dict[str, bool]:
        now = time.monotonic()
        cached = self._protection_states_cache.get(guild.id)
        if cached and now - cached[0] < self._state_cache_ttl:
            return cached[1]
        try:
            states = await self.access.protection_states(guild.id)
        except (aiosqlite.Error, ValueError):
            states = {}
        self._protection_states_cache[guild.id] = (now, states)
        return states

    async def _enabled(self, guild: discord.Guild, protection: str) -> bool:
        if not await self._guild_antinuke_enabled(guild):
            return False
        try:
            return await self.access.is_protection_enabled(guild.id, protection)
        except (aiosqlite.Error, ValueError):
            return False

    async def _is_exempt(
        self,
        guild: discord.Guild,
        user: Any,
        protection: str,
        column: str | None = None,
    ) -> bool:
        if user is None:
            return True
        user_id = getattr(user, "id", None)
        if user_id is None:
            return True
        if user_id == guild.owner_id or (self.bot.user and user_id == self.bot.user.id):
            return True

        whitelist_column = column or _WHITELIST_COLUMNS.get(protection)
        if hasattr(self.access, "is_executor_exempt"):
            try:
                return await self.access.is_executor_exempt(
                    guild.id,
                    user_id,
                    whitelist_column,
                )
            except (aiosqlite.Error, ValueError):
                return False

        try:
            async with aiosqlite.connect(self.access.db_path or ANTI_DB_PATH) as db:
                async with db.execute(
                    "SELECT 1 FROM extraowners WHERE guild_id = ? AND owner_id = ?",
                    (guild.id, user_id),
                ) as cursor:
                    if await cursor.fetchone():
                        return True

                if whitelist_column:
                    # This identifier is selected only from the fixed mapping above.
                    async with db.execute(
                        f"SELECT {whitelist_column} FROM whitelisted_users "
                        "WHERE guild_id = ? AND user_id = ?",
                        (guild.id, user_id),
                    ) as cursor:
                        row = await cursor.fetchone()
                    if row and bool(row[0]):
                        return True
        except aiosqlite.Error:
            # A missing whitelist table should not silently grant exemptions.
            return False
        return False

    @staticmethod
    def _as_id(value: Any) -> int | None:
        if value is None:
            return None
        raw_id = getattr(value, "id", value)
        try:
            return int(raw_id)
        except (TypeError, ValueError):
            return None

    @classmethod
    def _entry_matches(
        cls,
        entry: Any,
        target_id: int | None,
        target_channel_id: int | None = None,
        matcher: Callable[[Any], bool] | None = None,
    ) -> bool:
        if matcher is not None:
            try:
                return bool(matcher(entry))
            except Exception:
                return False
        target = getattr(entry, "target", None)
        if target_id is not None and cls._as_id(target) == target_id:
            return True
        if target_channel_id is not None and cls._as_id(target) == target_channel_id:
            return True
        extra = getattr(entry, "extra", None)
        if target_channel_id is not None:
            for candidate in (
                getattr(extra, "channel", None),
                getattr(extra, "channel_id", None),
                getattr(target, "channel", None),
                getattr(target, "channel_id", None),
            ):
                if cls._as_id(candidate) == target_channel_id:
                    return True
        return target_id is None and target_channel_id is None and matcher is None

    async def _fetch_audit_entry(
        self,
        guild: discord.Guild,
        actions: discord.AuditLogAction | Iterable[discord.AuditLogAction],
        *,
        target_id: int | None = None,
        target_channel_id: int | None = None,
        matcher: Callable[[Any], bool] | None = None,
        delay: float = _AUDIT_MATCH_DELAY,
    ) -> Any | None:
        if delay:
            await asyncio.sleep(delay)
        action_set = {actions} if isinstance(actions, discord.AuditLogAction) else set(actions)
        now = discord.utils.utcnow()
        audit_action = next(iter(action_set)) if len(action_set) == 1 else None
        limit = 20 if audit_action is not None else 50
        try:
            async for entry in guild.audit_logs(action=audit_action, limit=limit):
                created_at = getattr(entry, "created_at", None)
                if created_at is not None and (now - created_at).total_seconds() > _AUDIT_LOOKBACK_SECONDS:
                    break
                if getattr(entry, "action", None) not in action_set:
                    continue
                if self._entry_matches(entry, target_id, target_channel_id, matcher):
                    return entry
        except (discord.Forbidden, discord.HTTPException, AttributeError):
            return None
        except Exception:
            return None
        return None

    async def _ban_executor(
        self,
        guild: discord.Guild,
        executor: Any,
        reason: str,
        *,
        protection: str,
        target: Any = None,
    ) -> None:
        banned = False
        try:
            await guild.ban(executor, reason=f"Antinuke: {reason}")
            banned = True
        except (discord.Forbidden, discord.HTTPException, TypeError):
            pass
        except Exception:
            pass

        outcome = "executor was banned" if banned else "the executor could not be banned"
        await send_antinuke_alert(
            self.bot,
            guild,
            protection,
            executor,
            f"{reason}; {outcome}.",
            target=target,
            access=self.access,
        )

    async def _handle_audit_event(
        self,
        guild: discord.Guild,
        protection: str,
        actions: discord.AuditLogAction | Iterable[discord.AuditLogAction],
        *,
        target_id: int | None = None,
        target_channel_id: int | None = None,
        matcher: Callable[[Any], bool] | None = None,
        recover: Callable[[], Awaitable[Any]] | None = None,
        always_recover: bool = False,
        whitelist_column: str | None = None,
        ignored_executor_ids: set[int] | None = None,
        reason: str | None = None,
        delay: float = _AUDIT_MATCH_DELAY,
    ) -> Any | None:
        if not await self._enabled(guild, protection):
            return None
        entry = await self._fetch_audit_entry(
            guild,
            actions,
            target_id=target_id,
            target_channel_id=target_channel_id,
            matcher=matcher,
            delay=delay,
        )
        executor = getattr(entry, "user", None) if entry is not None else None
        if executor is None:
            return None
        if ignored_executor_ids and self._as_id(executor) in ignored_executor_ids:
            return None
        if await self._is_exempt(guild, executor, protection, whitelist_column):
            return None

        audit_id = self._as_id(entry)
        now = discord.utils.utcnow()
        self._handled_audit_ids = {
            key: timestamp
            for key, timestamp in self._handled_audit_ids.items()
            if (now - timestamp).total_seconds() < 300
        }
        already_punished = audit_id is not None and audit_id in self._handled_audit_ids
        if audit_id is not None and not already_punished:
            self._handled_audit_ids[audit_id] = now

        # Several protections can apply to one audit entry (for example, a
        # logging-channel overwrite). Ban once, but still run every relevant
        # recovery callback so the complete pre-event state is restored.
        if not already_punished:
            await self._ban_executor(
                guild,
                executor,
                reason or protection.replace("_", " "),
                protection=protection,
                target=getattr(entry, "target", None),
            )
        should_recover = always_recover
        if recover is not None and not should_recover:
            should_recover = await self._enabled(guild, "auto_recovery")
        if recover is not None and should_recover:
            try:
                await recover()
            except (discord.Forbidden, discord.HTTPException, OSError, ValueError):
                pass
            except Exception:
                pass
        return entry

    @staticmethod
    def _dangerous_permission_added(before: discord.Permissions, after: discord.Permissions) -> bool:
        return any(
            bool(getattr(after, permission, False)) and not bool(getattr(before, permission, False))
            for permission in _DANGEROUS_PERMISSIONS
        )

    async def _kick_member(
        self,
        member: discord.Member,
        reason: str,
        *,
        protection: str,
    ) -> None:
        kicked = False
        try:
            await member.kick(reason=f"Antinuke: {reason}")
            kicked = True
        except (discord.Forbidden, discord.HTTPException):
            pass
        except Exception:
            pass
        outcome = "member was kicked" if kicked else "the member could not be kicked"
        await send_antinuke_alert(
            self.bot,
            member.guild,
            protection,
            member,
            f"{reason}; {outcome}.",
            access=self.access,
        )

    async def _filter_message(
        self,
        message: discord.Message,
        reason: str,
        timeout: bool,
        *,
        protection: str,
    ) -> None:
        deletion_result = "message was deleted"
        channel = message.channel
        channel_label = getattr(channel, "mention", None)
        if not channel_label:
            channel_name = getattr(channel, "name", None)
            channel_id = getattr(channel, "id", "unknown")
            channel_label = f"#{channel_name}" if channel_name else f"channel {channel_id}"

        bot_member = getattr(message.guild, "me", None)
        permissions_for = getattr(channel, "permissions_for", None)
        missing_manage_messages = False
        if bot_member is not None and callable(permissions_for):
            try:
                permissions = permissions_for(bot_member)
            except Exception:
                permissions = None
            if permissions is not None and not getattr(permissions, "manage_messages", False):
                missing_manage_messages = True
                deletion_result = (
                    f"message was not deleted: bot lacks Manage Messages in {channel_label}; "
                    "the message remains visible"
                )

        if not missing_manage_messages:
            try:
                # Discord's message-delete endpoint does not accept an audit-log reason.
                await message.delete()
            except discord.NotFound:
                deletion_result = "message no longer exists (already removed)"
            except discord.Forbidden as exc:
                logger.warning(
                    "Antinuke could not delete message %s in guild %s: forbidden",
                    getattr(message, "id", "unknown"),
                    getattr(message.guild, "id", "unknown"),
                    exc_info=True,
                )
                deletion_result = (
                    f"Discord denied message deletion (HTTP {exc.status}, code {exc.code}); "
                    f"check Manage Messages and channel access in {channel_label}"
                )
            except discord.HTTPException as exc:
                logger.warning(
                    "Antinuke delete request failed for message %s in guild %s (HTTP %s, code %s)",
                    getattr(message, "id", "unknown"),
                    getattr(message.guild, "id", "unknown"),
                    exc.status,
                    exc.code,
                    exc_info=True,
                )
                deletion_result = (
                    f"message deletion failed (Discord HTTP {exc.status}, code {exc.code}) "
                    "and it may still be visible"
                )
            except Exception as exc:
                logger.exception(
                    "Unexpected Antinuke delete failure for message %s in guild %s",
                    getattr(message, "id", "unknown"),
                    getattr(message.guild, "id", "unknown"),
                )
                deletion_result = (
                    f"message deletion failed ({type(exc).__name__}) and it may still be visible; "
                    "check the bot logs for details"
                )

        timed_out: bool | None = None
        if timeout:
            timed_out = False
            if isinstance(message.author, discord.Member):
                try:
                    await message.author.timeout(
                        dt.timedelta(minutes=1),
                        reason=f"Antinuke: {reason}",
                    )
                    timed_out = True
                except (discord.Forbidden, discord.HTTPException):
                    pass
                except Exception:
                    pass

        outcomes = [deletion_result]
        if timeout:
            outcomes.append(
                "author was timed out"
                if timed_out
                else "author timeout failed (check Moderate Members and channel access)"
            )
        outcome = "; ".join(outcomes)
        await send_antinuke_alert(
            self.bot,
            message.guild,
            protection,
            message.author,
            f"{reason}; {outcome}.",
            target=message,
            access=self.access,
        )

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message) -> None:
        guild = message.guild
        if guild is None or message.author.bot:
            return
        if not await self._guild_antinuke_enabled(guild):
            return

        now = discord.utils.utcnow()
        key = (guild.id, message.author.id)
        message_times = self._message_times[key]
        message_times.append(now)
        while message_times and (now - message_times[0]).total_seconds() > 10:
            message_times.popleft()
        if time.monotonic() >= self._next_message_cleanup:
            cutoff = now - dt.timedelta(minutes=2)
            for tracked_user, timestamps in list(self._message_times.items()):
                if not timestamps or timestamps[-1] < cutoff:
                    self._message_times.pop(tracked_user, None)
            self._next_message_cleanup = time.monotonic() + 60

        protection_states = await self._effective_protection_states(guild)
        enabled = {
            protection: protection_states.get(protection, False)
            for protection in (
                "anti_message_spam",
                "anti_mention_spam",
                "anti_links",
                "anti_invites",
                "anti_role_ping",
            )
        }
        violations: list[tuple[str, str, str, bool]] = []
        if (
            enabled["anti_message_spam"]
            and len(message_times) >= 7
            and (now - message_times[-7]).total_seconds() <= 5
        ):
            violations.append(("anti_message_spam", "msgfilter", "rapid message spam", True))
        if enabled["anti_mention_spam"] and len(message.mentions) >= 5:
            violations.append(("anti_mention_spam", "msgfilter", "mention spam", True))
        if enabled["anti_role_ping"] and (
            len(message.role_mentions) >= 3
            or sum(len(role.members) for role in message.role_mentions) >= 50
        ):
            violations.append(("anti_role_ping", "meneve", "mass role ping", True))
        if enabled["anti_invites"] and _DISCORD_INVITE_RE.search(message.content or ""):
            violations.append(("anti_invites", "msgfilter", "unauthorized Discord invite link", False))
        if enabled["anti_links"] and _URL_RE.search(message.content or ""):
            violations.append(("anti_links", "msgfilter", "unauthorized link", False))
        if not violations:
            return

        # Message Filters and Mention Everyone / Role Ping are separate
        # whitelist choices. Check each affected category independently so a
        # whitelist for one protection family cannot bypass another.
        exemption_cache: dict[str, bool] = {}
        applicable: list[tuple[str, str, str, bool]] = []
        for violation in violations:
            protection, column, _, _ = violation
            if column not in exemption_cache:
                exemption_cache[column] = await self._is_exempt(
                    guild,
                    message.author,
                    protection,
                    column,
                )
            if not exemption_cache[column]:
                applicable.append(violation)
        if not applicable:
            return

        reason = applicable[0][2]
        timeout = any(violation[3] for violation in applicable)
        await self._filter_message(
            message,
            reason,
            timeout,
            protection=applicable[0][0],
        )

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member) -> None:
        guild = member.guild
        if not await self._guild_antinuke_enabled(guild):
            return
        now = discord.utils.utcnow()

        # A rolling 10-second window; only arrivals after the threshold is crossed
        # are quarantined, so a quiet guild does not punish ordinary joins.
        joins = self._join_times[guild.id]
        joins.append(now)
        while joins and (now - joins[0]).total_seconds() > 10:
            joins.popleft()
        if await self._enabled(guild, "anti_raid"):
            if len(joins) >= 8:
                self._raid_until[guild.id] = now + dt.timedelta(seconds=60)
            if self._raid_until.get(guild.id, now) > now:
                if not await self._is_exempt(guild, member, "anti_raid", "kick"):
                    await self._kick_member(
                        member,
                        "rapid join raid detected",
                        protection="anti_raid",
                    )
                    return

        if getattr(member, "bot", False) or not await self._enabled(guild, "anti_alt"):
            return
        created_at = getattr(member, "created_at", None)
        if created_at is None or (now - created_at).total_seconds() >= 7 * 24 * 60 * 60:
            return
        if await self._is_exempt(guild, member, "anti_alt", "kick"):
            return
        await self._kick_member(
            member,
            "new account age is below seven days",
            protection="anti_alt",
        )

    @staticmethod
    def _legacy_protection_from_ban_reason(reason: str) -> str | None:
        """Map legacy core-cog punishment reasons to their protection names."""
        normalized = (reason or "").casefold()
        if "unwhitelisted" not in normalized:
            return None
        reason_map = (
            ("member role update with dangerous permissions", "anti_dangerous_role_grant"),
            ("member ban", "anti_ban"),
            ("member kick", "anti_kick"),
            ("added a bot", "anti_bot_add"),
            ("channel create", "anti_channel_create"),
            ("channel delete", "anti_channel_delete"),
            ("channel update", "anti_channel_update"),
            ("guild update", "anti_guild_update"),
            ("integration create", "anti_integration"),
            ("member prune", "anti_prune"),
            ("role create", "anti_role_create"),
            ("role delete", "anti_role_delete"),
            ("role update", "anti_role_update"),
            ("webhook create", "anti_webhook_create"),
            ("webhook delete", "anti_webhook_delete"),
            ("webhook update", "anti_webhook_update"),
        )
        return next((protection for fragment, protection in reason_map if fragment in normalized), None)

    @commands.Cog.listener()
    async def on_member_ban(self, guild: discord.Guild, user: discord.User) -> None:
        """Report legacy core-cog actions that ban an unwhitelisted executor."""
        bot_user_id = self._as_id(getattr(self.bot, "user", None))
        if bot_user_id is None:
            return
        entry = await self._fetch_audit_entry(
            guild,
            discord.AuditLogAction.ban,
            target_id=user.id,
        )
        if entry is None or self._as_id(getattr(entry, "user", None)) != bot_user_id:
            return
        reason = str(getattr(entry, "reason", "") or "")
        protection = self._legacy_protection_from_ban_reason(reason)
        if protection is None:
            return
        await send_antinuke_alert(
            self.bot,
            guild,
            protection,
            user,
            f"Unauthorized action detected; the legacy Antinuke handler issued this ban ({reason}).",
            access=self.access,
        )

    @commands.Cog.listener()
    async def on_member_unban(self, guild: discord.Guild, user: discord.User) -> None:
        async def reban() -> None:
            try:
                await guild.ban(user, reason="Antinuke: restore ban after unauthorized unban")
            except (discord.Forbidden, discord.HTTPException):
                pass

        await self._handle_audit_event(
            guild,
            "anti_unban",
            discord.AuditLogAction.unban,
            target_id=user.id,
            recover=reban,
            always_recover=True,
            reason="unauthorized unban",
        )

    @commands.Cog.listener()
    async def on_voice_state_update(
        self,
        member: discord.Member,
        before: discord.VoiceState,
        after: discord.VoiceState,
    ) -> None:
        if before.channel is None or before.channel == after.channel:
            return
        if after.channel is None:
            protection = "anti_voice_disconnect"
            action = discord.AuditLogAction.member_disconnect
        elif before.channel is not None:
            protection = "anti_voice_move"
            action = discord.AuditLogAction.member_move
        else:
            return

        def matches(entry: Any) -> bool:
            if self._as_id(getattr(entry, "target", None)) == member.id:
                return True
            created_at = getattr(entry, "created_at", None)
            if created_at is None or (discord.utils.utcnow() - created_at).total_seconds() > 5:
                return False
            extra = getattr(entry, "extra", None)
            if protection == "anti_voice_move":
                return (
                    after.channel is not None
                    and self._as_id(getattr(extra, "channel", None)) == after.channel.id
                )
            return int(getattr(extra, "count", 0) or 0) > 0

        async def restore_voice() -> None:
            try:
                await member.move_to(before.channel, reason="Antinuke: restore unauthorized voice move")
            except (discord.Forbidden, discord.HTTPException):
                pass

        await self._handle_audit_event(
            member.guild,
            protection,
            action,
            target_id=member.id,
            matcher=matches,
            recover=restore_voice,
            always_recover=True,
            ignored_executor_ids={member.id},
            reason=f"unauthorized {protection.replace('_', ' ')}",
        )

    @commands.Cog.listener()
    async def on_member_update(self, before: discord.Member, after: discord.Member) -> None:
        before_roles = {role.id: role for role in before.roles}
        added_roles = [role for role in after.roles if role.id not in before_roles]
        if not any(any(getattr(role.permissions, name, False) for name in _DANGEROUS_PERMISSIONS) for role in added_roles):
            return

        async def remove_dangerous_roles() -> None:
            try:
                await after.remove_roles(*added_roles, reason="Antinuke: remove dangerous role grant")
            except (discord.Forbidden, discord.HTTPException):
                pass

        await self._handle_audit_event(
            after.guild,
            "anti_dangerous_role_grant",
            discord.AuditLogAction.member_role_update,
            target_id=after.id,
            recover=remove_dangerous_roles,
            always_recover=True,
            reason="dangerous role granted to a member",
        )

    @commands.Cog.listener()
    async def on_guild_role_update(self, before: discord.Role, after: discord.Role) -> None:
        if not self._dangerous_permission_added(before.permissions, after.permissions):
            return

        async def restore_role_permissions() -> None:
            current = after.guild.get_role(after.id) or after
            await current.edit(
                permissions=before.permissions,
                reason="Antinuke: revert permission escalation",
            )

        await self._handle_audit_event(
            after.guild,
            "anti_permission_escalation",
            discord.AuditLogAction.role_update,
            target_id=after.id,
            recover=restore_role_permissions,
            always_recover=True,
            whitelist_column="rlup",
            reason="dangerous role permission escalation",
        )

    @commands.Cog.listener()
    async def on_guild_emojis_update(
        self,
        guild: discord.Guild,
        before: list[discord.Emoji],
        after: list[discord.Emoji],
    ) -> None:
        old_by_id = {emoji.id: emoji for emoji in before}
        new_by_id = {emoji.id: emoji for emoji in after}

        for emoji_id in new_by_id.keys() - old_by_id.keys():
            emoji = new_by_id[emoji_id]

            async def remove_created(target: discord.Emoji = emoji) -> None:
                current = guild.get_emoji(target.id) or target
                await current.delete(reason="Antinuke: remove unauthorized emoji")

            await self._handle_audit_event(
                guild,
                "anti_emoji_create",
                discord.AuditLogAction.emoji_create,
                target_id=emoji_id,
                recover=remove_created,
                always_recover=True,
                reason="unauthorized emoji creation",
            )

        for emoji_id in old_by_id.keys() - new_by_id.keys():
            emoji = old_by_id[emoji_id]

            async def restore_deleted(target: discord.Emoji = emoji) -> None:
                image = await target.read()
                await guild.create_custom_emoji(
                    name=target.name,
                    image=image,
                    roles=target.roles,
                    reason="Antinuke: restore deleted emoji",
                )

            await self._handle_audit_event(
                guild,
                "anti_emoji_delete",
                discord.AuditLogAction.emoji_delete,
                target_id=emoji_id,
                recover=restore_deleted,
                reason="unauthorized emoji deletion",
            )

        for emoji_id in old_by_id.keys() & new_by_id.keys():
            old, new = old_by_id[emoji_id], new_by_id[emoji_id]
            if old.name == new.name and old.roles == new.roles:
                continue

            async def restore_updated(target: discord.Emoji = new, previous: discord.Emoji = old) -> None:
                current = guild.get_emoji(target.id) or target
                await current.edit(
                    name=previous.name,
                    roles=previous.roles,
                    reason="Antinuke: restore emoji settings",
                )

            await self._handle_audit_event(
                guild,
                "anti_emoji_update",
                discord.AuditLogAction.emoji_update,
                target_id=emoji_id,
                recover=restore_updated,
                reason="unauthorized emoji update",
            )

    @commands.Cog.listener()
    async def on_guild_stickers_update(
        self,
        guild: discord.Guild,
        before: list[discord.GuildSticker],
        after: list[discord.GuildSticker],
    ) -> None:
        old_by_id = {sticker.id: sticker for sticker in before}
        new_by_id = {sticker.id: sticker for sticker in after}

        for sticker_id in new_by_id.keys() - old_by_id.keys():
            sticker = new_by_id[sticker_id]

            async def remove_created(target: discord.GuildSticker = sticker) -> None:
                current = discord.utils.get(guild.stickers, id=target.id) or target
                await current.delete(reason="Antinuke: remove unauthorized sticker")

            await self._handle_audit_event(
                guild,
                "anti_sticker_create",
                discord.AuditLogAction.sticker_create,
                target_id=sticker_id,
                recover=remove_created,
                always_recover=True,
                reason="unauthorized sticker creation",
            )

        for sticker_id in old_by_id.keys() - new_by_id.keys():
            sticker = old_by_id[sticker_id]

            async def restore_deleted(target: discord.GuildSticker = sticker) -> None:
                from discord import File

                image = await target.read()
                extension = getattr(target.format, "file_extension", "png")
                file = File(io.BytesIO(image), filename=f"{target.name}.{extension}")
                await guild.create_sticker(
                    name=target.name,
                    description=target.description or "Restored by Antinuke",
                    emoji=target.emoji or "🙂",
                    file=file,
                    reason="Antinuke: restore deleted sticker",
                )

            await self._handle_audit_event(
                guild,
                "anti_sticker_delete",
                discord.AuditLogAction.sticker_delete,
                target_id=sticker_id,
                recover=restore_deleted,
                reason="unauthorized sticker deletion",
            )

        for sticker_id in old_by_id.keys() & new_by_id.keys():
            old, new = old_by_id[sticker_id], new_by_id[sticker_id]
            if (old.name, old.description, old.emoji) == (new.name, new.description, new.emoji):
                continue

            async def restore_updated(target: discord.GuildSticker = new, previous: discord.GuildSticker = old) -> None:
                current = discord.utils.get(guild.stickers, id=target.id) or target
                await current.edit(
                    name=previous.name,
                    description=previous.description or "",
                    emoji=previous.emoji or "🙂",
                    reason="Antinuke: restore sticker settings",
                )

            await self._handle_audit_event(
                guild,
                "anti_sticker_update",
                discord.AuditLogAction.sticker_update,
                target_id=sticker_id,
                recover=restore_updated,
                reason="unauthorized sticker update",
            )

    @commands.Cog.listener()
    async def on_invite_create(self, invite: discord.Invite) -> None:
        guild = invite.guild
        if guild is None:
            return

        def matches(entry: Any) -> bool:
            target = getattr(entry, "target", None)
            extra = getattr(entry, "extra", None)
            invite_code = invite.code
            if getattr(target, "code", None) == invite_code or getattr(extra, "code", None) == invite_code:
                return True
            channel_id = getattr(invite.channel, "id", None)
            extra_channel = getattr(extra, "channel", None)
            created_at = getattr(entry, "created_at", None)
            is_recent = created_at is not None and (discord.utils.utcnow() - created_at).total_seconds() <= 15
            return is_recent and channel_id is not None and self._as_id(extra_channel) == channel_id

        async def delete_invite() -> None:
            await invite.delete(reason="Antinuke: remove unauthorized invite")

        await self._handle_audit_event(
            guild,
            "anti_invite_create",
            discord.AuditLogAction.invite_create,
            target_channel_id=getattr(invite.channel, "id", None),
            matcher=matches,
            recover=delete_invite,
            always_recover=True,
            reason="unauthorized invite creation",
        )

    @commands.Cog.listener()
    async def on_invite_delete(self, invite: discord.Invite) -> None:
        guild = invite.guild
        if guild is None:
            return

        def matches(entry: Any) -> bool:
            target = getattr(entry, "target", None)
            extra = getattr(entry, "extra", None)
            invite_code = invite.code
            if getattr(target, "code", None) == invite_code or getattr(extra, "code", None) == invite_code:
                return True
            channel_id = getattr(invite.channel, "id", None)
            created_at = getattr(entry, "created_at", None)
            is_recent = created_at is not None and (discord.utils.utcnow() - created_at).total_seconds() <= 15
            return is_recent and channel_id is not None and self._as_id(getattr(extra, "channel", None)) == channel_id

        async def restore_invite() -> None:
            if invite.channel is None:
                return
            kwargs: dict[str, Any] = {
                "max_age": invite.max_age,
                "max_uses": invite.max_uses,
                "temporary": invite.temporary,
                "unique": True,
                "reason": "Antinuke: replace deleted invite",
            }
            if invite.target_type is not None:
                kwargs["target_type"] = invite.target_type
            if invite.target_user is not None:
                kwargs["target_user"] = invite.target_user
            target_application_id = self._as_id(invite.target_application)
            if target_application_id is not None:
                kwargs["target_application_id"] = target_application_id
            replacement = await invite.channel.create_invite(**kwargs)
            if invite.scheduled_event is not None:
                await replacement.set_scheduled_event(invite.scheduled_event)

        await self._handle_audit_event(
            guild,
            "anti_invite_delete",
            discord.AuditLogAction.invite_delete,
            target_channel_id=getattr(invite.channel, "id", None),
            matcher=matches,
            recover=restore_invite,
            reason="unauthorized invite deletion",
        )

    @commands.Cog.listener()
    async def on_thread_create(self, thread: discord.Thread) -> None:
        async def delete_thread() -> None:
            await thread.delete(reason="Antinuke: remove unauthorized thread")

        await self._handle_audit_event(
            thread.guild,
            "anti_thread_create",
            discord.AuditLogAction.thread_create,
            target_id=thread.id,
            target_channel_id=thread.parent_id,
            recover=delete_thread,
            always_recover=True,
            reason="unauthorized thread creation",
        )

    @commands.Cog.listener()
    async def on_thread_delete(self, thread: discord.Thread) -> None:
        async def restore_thread() -> None:
            parent = thread.parent or thread.guild.get_channel(thread.parent_id)
            if parent is None:
                return
            if isinstance(parent, discord.ForumChannel):
                await parent.create_thread(
                    name=thread.name,
                    content="Thread restored by Antinuke.",
                    auto_archive_duration=thread.auto_archive_duration,
                    reason="Antinuke: restore deleted forum thread",
                )
                return
            starter = await parent.fetch_message(thread.id)
            await starter.create_thread(
                name=thread.name,
                auto_archive_duration=thread.auto_archive_duration,
                reason="Antinuke: restore deleted thread",
            )

        await self._handle_audit_event(
            thread.guild,
            "anti_thread_delete",
            discord.AuditLogAction.thread_delete,
            target_id=thread.id,
            target_channel_id=thread.parent_id,
            recover=restore_thread,
            reason="unauthorized thread deletion",
        )

    @commands.Cog.listener()
    async def on_stage_instance_create(self, stage: discord.StageInstance) -> None:
        async def remove_stage() -> None:
            await stage.delete(reason="Antinuke: remove unauthorized stage")

        await self._handle_audit_event(
            stage.guild,
            "anti_stage_change",
            discord.AuditLogAction.stage_instance_create,
            target_id=stage.id,
            target_channel_id=stage.channel_id,
            recover=remove_stage,
            always_recover=True,
            reason="unauthorized stage instance creation",
        )

    @commands.Cog.listener()
    async def on_stage_instance_update(
        self,
        before: discord.StageInstance,
        after: discord.StageInstance,
    ) -> None:
        async def restore_stage() -> None:
            await after.edit(
                topic=before.topic,
                privacy_level=before.privacy_level,
                reason="Antinuke: restore stage settings",
            )

        await self._handle_audit_event(
            after.guild,
            "anti_stage_change",
            discord.AuditLogAction.stage_instance_update,
            target_id=after.id,
            target_channel_id=after.channel_id,
            recover=restore_stage,
            reason="unauthorized stage update",
        )

    @commands.Cog.listener()
    async def on_stage_instance_delete(self, stage: discord.StageInstance) -> None:
        async def restore_stage() -> None:
            channel = stage.guild.get_channel(stage.channel_id)
            if channel is not None and hasattr(channel, "create_instance"):
                await channel.create_instance(
                    topic=stage.topic,
                    privacy_level=stage.privacy_level,
                    reason="Antinuke: restore deleted stage instance",
                )

        await self._handle_audit_event(
            stage.guild,
            "anti_stage_change",
            discord.AuditLogAction.stage_instance_delete,
            target_id=stage.id,
            target_channel_id=stage.channel_id,
            recover=restore_stage,
            reason="unauthorized stage deletion",
        )

    @commands.Cog.listener()
    async def on_scheduled_event_create(self, event: discord.ScheduledEvent) -> None:
        async def delete_event() -> None:
            await event.delete(reason="Antinuke: remove unauthorized scheduled event")

        await self._handle_audit_event(
            event.guild,
            "anti_event_change",
            discord.AuditLogAction.scheduled_event_create,
            target_id=event.id,
            recover=delete_event,
            always_recover=True,
            reason="unauthorized scheduled event creation",
        )

    @commands.Cog.listener()
    async def on_scheduled_event_update(
        self,
        before: discord.ScheduledEvent,
        after: discord.ScheduledEvent,
    ) -> None:
        async def restore_event() -> None:
            options: dict[str, Any] = {
                "name": before.name,
                "description": before.description or "",
                "start_time": before.start_time,
                "end_time": before.end_time,
                "privacy_level": before.privacy_level,
                "entity_type": before.entity_type,
                "reason": "Antinuke: restore scheduled event settings",
            }
            if before.entity_type is discord.EntityType.external:
                options["location"] = before.location or ""
            else:
                options["channel"] = before.channel_id
            await after.edit(**options)

        await self._handle_audit_event(
            after.guild,
            "anti_event_change",
            discord.AuditLogAction.scheduled_event_update,
            target_id=after.id,
            recover=restore_event,
            reason="unauthorized scheduled event update",
        )

    @commands.Cog.listener()
    async def on_scheduled_event_delete(self, event: discord.ScheduledEvent) -> None:
        async def restore_event() -> None:
            if event.start_time <= discord.utils.utcnow():
                return
            kwargs: dict[str, Any] = {
                "name": event.name,
                "start_time": event.start_time,
                "end_time": event.end_time,
                "entity_type": event.entity_type,
                "privacy_level": event.privacy_level,
                "description": event.description or "",
                "reason": "Antinuke: restore deleted scheduled event",
            }
            if event.entity_type is discord.EntityType.external:
                kwargs["location"] = event.location or ""
            else:
                kwargs["channel"] = event.channel_id
            await event.guild.create_scheduled_event(**kwargs)

        await self._handle_audit_event(
            event.guild,
            "anti_event_change",
            discord.AuditLogAction.scheduled_event_delete,
            target_id=event.id,
            recover=restore_event,
            reason="unauthorized scheduled event deletion",
        )

    @commands.Cog.listener()
    async def on_automod_rule_create(self, rule: discord.AutoModRule) -> None:
        async def delete_rule() -> None:
            await rule.delete(reason="Antinuke: remove unauthorized AutoMod rule")

        await self._handle_audit_event(
            rule.guild,
            "anti_automod_tamper",
            discord.AuditLogAction.automod_rule_create,
            target_id=rule.id,
            recover=delete_rule,
            always_recover=True,
            reason="unauthorized AutoMod rule creation",
        )

    @commands.Cog.listener()
    async def on_automod_rule_update(
        self,
        before: discord.AutoModRule,
        after: discord.AutoModRule,
    ) -> None:
        async def restore_rule() -> None:
            await after.edit(
                name=before.name,
                event_type=before.event_type,
                actions=before.actions,
                trigger=before.trigger,
                enabled=before.enabled,
                exempt_roles=before.exempt_role_ids,
                exempt_channels=before.exempt_channel_ids,
                reason="Antinuke: restore AutoMod rule",
            )

        await self._handle_audit_event(
            after.guild,
            "anti_automod_tamper",
            discord.AuditLogAction.automod_rule_update,
            target_id=after.id,
            recover=restore_rule,
            reason="unauthorized AutoMod rule update",
        )

    @commands.Cog.listener()
    async def on_automod_rule_delete(self, rule: discord.AutoModRule) -> None:
        async def restore_rule() -> None:
            await rule.guild.create_automod_rule(
                name=rule.name,
                event_type=rule.event_type,
                trigger=rule.trigger,
                actions=rule.actions,
                enabled=rule.enabled,
                exempt_roles=rule.exempt_role_ids,
                exempt_channels=rule.exempt_channel_ids,
                reason="Antinuke: restore deleted AutoMod rule",
            )

        await self._handle_audit_event(
            rule.guild,
            "anti_automod_tamper",
            discord.AuditLogAction.automod_rule_delete,
            target_id=rule.id,
            recover=restore_rule,
            reason="unauthorized AutoMod rule deletion",
        )

    @commands.Cog.listener()
    async def on_guild_channel_create(self, channel: discord.abc.GuildChannel) -> None:
        if not channel.overwrites or getattr(channel, "permissions_synced", False):
            return

        async def remove_new_overwrites() -> None:
            current = channel.guild.get_channel(channel.id) or channel
            await current.edit(
                overwrites={},
                reason="Antinuke: remove unauthorized channel permission overwrites",
            )

        await self._handle_audit_event(
            channel.guild,
            "anti_permission_overwrite",
            (
                discord.AuditLogAction.overwrite_create,
                discord.AuditLogAction.channel_create,
            ),
            target_id=channel.id,
            target_channel_id=channel.id,
            recover=remove_new_overwrites,
            always_recover=True,
            whitelist_column="chcr",
            reason="unauthorized channel permission overwrites created",
        )

    @commands.Cog.listener()
    async def on_guild_channel_update(
        self,
        before: discord.abc.GuildChannel,
        after: discord.abc.GuildChannel,
    ) -> None:
        overwrites_changed = before.overwrites != after.overwrites
        if overwrites_changed:
            async def restore_overwrites() -> None:
                await after.edit(
                    overwrites=before.overwrites,
                    reason="Antinuke: restore channel permission overwrites",
                )

            await self._handle_audit_event(
                after.guild,
                "anti_permission_overwrite",
                (
                    discord.AuditLogAction.overwrite_create,
                    discord.AuditLogAction.overwrite_update,
                    discord.AuditLogAction.overwrite_delete,
                    discord.AuditLogAction.channel_update,
                ),
                target_id=after.id,
                target_channel_id=after.id,
                recover=restore_overwrites,
                always_recover=True,
                whitelist_column="chup",
                reason="unauthorized channel permission overwrite change",
            )

        if not await self._enabled(after.guild, "anti_log_tamper"):
            return
        if not await self._is_log_channel(after.guild, after.id):
            return
        changed = overwrites_changed or any(
            getattr(before, attribute, None) != getattr(after, attribute, None)
            for attribute in (
                "name",
                "topic",
                "position",
                "category_id",
                "nsfw",
                "slowmode_delay",
                "rate_limit_per_user",
                "bitrate",
                "user_limit",
            )
        )
        if not changed:
            return

        async def restore_log_channel() -> None:
            options: dict[str, Any] = {
                "name": before.name,
                "position": before.position,
                "category": getattr(before, "category", None),
                "overwrites": before.overwrites,
            }
            for attribute in (
                "topic",
                "nsfw",
                "slowmode_delay",
                "rate_limit_per_user",
                "bitrate",
                "user_limit",
            ):
                if hasattr(before, attribute):
                    options[attribute] = getattr(before, attribute)
            await after.edit(
                **options,
                reason="Antinuke: restore protected log channel",
            )

        await self._handle_audit_event(
            after.guild,
            "anti_log_tamper",
            discord.AuditLogAction.channel_update,
            target_id=after.id,
            recover=restore_log_channel,
            always_recover=True,
            whitelist_column="chup",
            reason="protected log channel tampered with",
        )

    @commands.Cog.listener()
    async def on_guild_channel_delete(self, channel: discord.abc.GuildChannel) -> None:
        if not await self._enabled(channel.guild, "anti_log_tamper"):
            return
        if not await self._is_log_channel(channel.guild, channel.id):
            return
        guild = channel.guild

        async def restore_log_channel() -> None:
            # The core Anti Channel Delete cog may already have cloned this channel.
            await asyncio.sleep(1.0)
            candidates = [
                item for item in guild.channels
                if item.id != channel.id
                and item.name == channel.name
                and getattr(item, "category_id", None) == getattr(channel, "category_id", None)
            ]
            replacement = candidates[-1] if candidates else None
            if replacement is None:
                replacement = await channel.clone(reason="Antinuke: restore deleted logging channel")
                try:
                    await replacement.edit(position=channel.position)
                except (discord.Forbidden, discord.HTTPException):
                    pass
            await self._replace_log_channel_id(guild.id, channel.id, replacement.id)

        await self._handle_audit_event(
            guild,
            "anti_log_tamper",
            discord.AuditLogAction.channel_delete,
            target_id=channel.id,
            recover=restore_log_channel,
            always_recover=True,
            whitelist_column="chdl",
            reason="configured logging channel deleted",
        )

    @commands.Cog.listener()
    async def on_guild_update(self, before: discord.Guild, after: discord.Guild) -> None:
        old_vanity = getattr(before, "vanity_url_code", None)
        new_vanity = getattr(after, "vanity_url_code", None)
        if old_vanity == new_vanity:
            return

        async def restore_vanity() -> None:
            if old_vanity is None:
                return
            await after.edit(
                vanity_code=old_vanity,
                reason="Antinuke: restore server vanity URL",
            )

        await self._handle_audit_event(
            after,
            "anti_vanity_change",
            discord.AuditLogAction.guild_update,
            target_id=after.id,
            recover=restore_vanity,
            always_recover=True,
            whitelist_column="serverup",
            reason="unauthorized vanity URL change",
        )

    @commands.Cog.listener()
    async def on_bulk_message_delete(self, messages: list[discord.Message]) -> None:
        if not messages:
            return
        guild = messages[0].guild
        if guild is None:
            return
        channel_id = getattr(messages[0].channel, "id", None)
        await self._handle_audit_event(
            guild,
            "anti_mass_delete",
            discord.AuditLogAction.message_bulk_delete,
            target_channel_id=channel_id,
            whitelist_column="prune",
            reason=f"bulk deletion of {len(messages)} messages",
        )

    @commands.Cog.listener()
    async def on_raw_app_command_permissions_update(
        self,
        payload: discord.RawAppCommandPermissionsUpdateEvent,
    ) -> None:
        guild = payload.guild
        # Protect external app command permissions, not Xypher's own command setup.
        if self.bot.user and payload.application_id == self.bot.user.id:
            return
        def matches(entry: Any) -> bool:
            target_id = self._as_id(getattr(entry, "target", None))
            return target_id in {payload.application_id, payload.target_id}

        await self._handle_audit_event(
            guild,
            "anti_external_app",
            discord.AuditLogAction.app_command_permission_update,
            target_id=payload.application_id,
            matcher=matches,
            whitelist_column="serverup",
            reason="external application command permissions changed",
        )

    @commands.Cog.listener()
    async def on_soundboard_sound_create(self, sound: discord.SoundboardSound) -> None:
        async def remove_sound() -> None:
            await sound.delete(reason="Antinuke: remove unauthorized soundboard sound")

        await self._handle_audit_event(
            sound.guild,
            "anti_soundboard",
            discord.AuditLogAction.soundboard_sound_create,
            target_id=sound.id,
            recover=remove_sound,
            always_recover=True,
            reason="unauthorized soundboard sound creation",
        )

    @commands.Cog.listener()
    async def on_soundboard_sound_update(
        self,
        before: discord.SoundboardSound,
        after: discord.SoundboardSound,
    ) -> None:
        async def restore_sound() -> None:
            await after.edit(
                name=before.name,
                volume=before.volume,
                emoji=before.emoji,
                reason="Antinuke: restore soundboard sound",
            )

        await self._handle_audit_event(
            after.guild,
            "anti_soundboard",
            discord.AuditLogAction.soundboard_sound_update,
            target_id=after.id,
            recover=restore_sound,
            reason="unauthorized soundboard sound update",
        )

    @commands.Cog.listener()
    async def on_soundboard_sound_delete(self, sound: discord.SoundboardSound) -> None:
        async def restore_sound() -> None:
            image = await sound.read()
            await sound.guild.create_soundboard_sound(
                name=sound.name,
                sound=image,
                volume=sound.volume,
                emoji=sound.emoji,
                reason="Antinuke: restore deleted soundboard sound",
            )

        await self._handle_audit_event(
            sound.guild,
            "anti_soundboard",
            discord.AuditLogAction.soundboard_sound_delete,
            target_id=sound.id,
            recover=restore_sound,
            reason="unauthorized soundboard sound deletion",
        )

    @commands.Cog.listener()
    async def on_webhooks_update(self, channel: discord.abc.GuildChannel) -> None:
        guild = channel.guild
        if not await self._enabled(guild, "anti_webhook_spam"):
            return
        try:
            await asyncio.sleep(_AUDIT_MATCH_DELAY)
            now = discord.utils.utcnow()
            async for entry in guild.audit_logs(
                action=discord.AuditLogAction.webhook_create,
                limit=50,
            ):
                event_age = (now - entry.created_at).total_seconds()
                if event_age > 60:
                    break
                if event_age > 10:
                    continue
                if self._as_id(getattr(getattr(entry, "extra", None), "channel", None)) != channel.id:
                    continue
                executor = getattr(entry, "user", None)
                if executor is None or await self._is_exempt(guild, executor, "anti_webhook_spam", "mngweb"):
                    continue
                recent_entries = []
                async for recent in guild.audit_logs(
                    action=discord.AuditLogAction.webhook_create,
                    limit=100,
                ):
                    if (now - recent.created_at).total_seconds() > 60:
                        break
                    if self._as_id(getattr(recent, "user", None)) == executor.id:
                        recent_entries.append(recent)
                if len(recent_entries) < 4:
                    return
                await self._ban_executor(
                    guild,
                    executor,
                    "webhook creation spam",
                    protection="anti_webhook_spam",
                    target=channel,
                )
                for recent in recent_entries:
                    target_id = self._as_id(getattr(recent, "target", None))
                    if target_id is None:
                        continue
                    try:
                        webhook = await self.bot.fetch_webhook(target_id)
                        await webhook.delete(reason="Antinuke: remove spam webhook")
                    except (discord.Forbidden, discord.HTTPException):
                        pass
                    except Exception:
                        pass
                return
        except (discord.Forbidden, discord.HTTPException):
            return
        except Exception:
            return

    async def _is_log_channel(self, guild: discord.Guild, channel_id: int) -> bool:
        logging_cog = self.bot.get_cog("Logging")
        config = getattr(logging_cog, "config_cache", {}).get(guild.id, {}) if logging_cog else {}
        configured = config.get("log_channels", {}) if isinstance(config, dict) else {}
        try:
            if channel_id in {int(value) for value in configured.values() if value is not None}:
                return True
        except (TypeError, ValueError):
            pass

        for path, table, column in (
            ("db/invite.db", "logging", "channel_id"),
            ("db/automod.db", "automod_logging", "log_channel"),
            ("db/anti.db", "antinuke_logging", "channel_id"),
        ):
            if not os.path.exists(path):
                continue
            try:
                async with aiosqlite.connect(path) as db:
                    async with db.execute(
                        f"SELECT {column} FROM {table} WHERE guild_id = ?",
                        (guild.id,),
                    ) as cursor:
                        row = await cursor.fetchone()
                if row and row[0] is not None and int(row[0]) == channel_id:
                    return True
            except (aiosqlite.Error, TypeError, ValueError):
                continue
        return False

    async def _replace_log_channel_id(self, guild_id: int, old_id: int, new_id: int) -> None:
        logging_cog = self.bot.get_cog("Logging")
        config = getattr(logging_cog, "config_cache", {}).get(guild_id, {}) if logging_cog else {}
        configured = config.get("log_channels", {}) if isinstance(config, dict) else {}
        if logging_cog and any(value is not None and int(value) == old_id for value in configured.values()):
            channels = {
                key: (new_id if value is not None and int(value) == old_id else value)
                for key, value in configured.items()
            }
            await logging_cog._save_log_config(
                guild_id,
                channels,
                dict(config.get("log_enabled", {})),
                list(config.get("ignore_channels", [])),
                list(config.get("ignore_roles", [])),
                list(config.get("ignore_users", [])),
                config.get("auto_delete_duration"),
            )

        for path, table, column in (
            ("db/invite.db", "logging", "channel_id"),
            ("db/automod.db", "automod_logging", "log_channel"),
            ("db/anti.db", "antinuke_logging", "channel_id"),
        ):
            if not os.path.exists(path):
                continue
            try:
                async with aiosqlite.connect(path) as db:
                    await db.execute(
                        f"UPDATE {table} SET {column} = ? WHERE guild_id = ? AND {column} = ?",
                        (new_id, guild_id, old_id),
                    )
                    await db.commit()
            except aiosqlite.Error:
                continue

    @tasks.loop(seconds=20)
    async def _poll_onboarding(self) -> None:
        """Poll audit entries because discord.py has no onboarding gateway event."""
        if not self.bot.is_ready():
            return
        started_at = discord.utils.utcnow()
        async with self._onboarding_lock:
            for guild in list(self.bot.guilds):
                if not await self._enabled(guild, "anti_onboarding_change"):
                    continue
                cursor_time = self._onboarding_cursors.get(guild.id)
                snapshot = self._onboarding_snapshots.get(guild.id)
                if snapshot is None or cursor_time is None:
                    try:
                        self._onboarding_snapshots[guild.id] = await guild.onboarding()
                        self._onboarding_cursors[guild.id] = started_at
                    except (discord.Forbidden, discord.HTTPException):
                        continue
                    except Exception:
                        continue
                    continue

                try:
                    entries = [
                        entry async for entry in guild.audit_logs(after=cursor_time, limit=50)
                    ]
                except (discord.Forbidden, discord.HTTPException):
                    continue
                except Exception:
                    continue

                changed = False
                relevant_actions = {
                    discord.AuditLogAction.onboarding_create,
                    discord.AuditLogAction.onboarding_update,
                    discord.AuditLogAction.onboarding_prompt_create,
                    discord.AuditLogAction.onboarding_prompt_update,
                    discord.AuditLogAction.onboarding_prompt_delete,
                }
                for entry in reversed(entries):
                    if entry.action not in relevant_actions:
                        continue
                    executor = getattr(entry, "user", None)
                    if executor is None or await self._is_exempt(
                        guild, executor, "anti_onboarding_change", "serverup"
                    ):
                        changed = True
                        continue
                    await self._ban_executor(
                        guild,
                        executor,
                        "onboarding configuration changed",
                        protection="anti_onboarding_change",
                        target=guild,
                    )
                    if await self._enabled(guild, "auto_recovery"):
                        try:
                            await guild.edit_onboarding(
                                prompts=snapshot.prompts,
                                default_channels=list(snapshot.default_channel_ids),
                                enabled=snapshot.enabled,
                                mode=snapshot.mode,
                                reason="Antinuke: restore server onboarding settings",
                            )
                        except (discord.Forbidden, discord.HTTPException):
                            pass
                        except Exception:
                            pass
                    break
                if changed:
                    try:
                        self._onboarding_snapshots[guild.id] = await guild.onboarding()
                    except (discord.Forbidden, discord.HTTPException):
                        pass
                    except Exception:
                        pass
                # Use the poll start time so events created while reading the log
                # are captured by the next pass rather than skipped.
                self._onboarding_cursors[guild.id] = started_at

    @_poll_onboarding.before_loop
    async def _before_poll_onboarding(self) -> None:
        await self.bot.wait_until_ready()


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(AntinukeExtended(bot))
