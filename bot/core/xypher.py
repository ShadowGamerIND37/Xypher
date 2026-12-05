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

from __future__ import annotations
from discord.ext import commands, tasks
import discord
import aiohttp
import json
import jishaku
import asyncio
import typing
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional
import aiosqlite
from utils.config import OWNER_IDS, BotName
from utils import getConfig, updateConfig
from .Context import Context
from colorama import Fore, Style, init
import importlib
import inspect

init(autoreset=True)

# Corrected the extensions list
extensions: List[str] = [
    "cogs"
]

class xypher(commands.AutoShardedBot):
    def __init__(self, *arg, **kwargs):
        intents = discord.Intents.all()
        intents.presences = True
        intents.members = True
        super().__init__(command_prefix=self.get_prefix,
                         case_insensitive=True,
                         intents=intents,
                         # The status is already set to Do Not Disturb here
                         status=discord.Status.do_not_disturb,
                         strip_after_prefix=True,
                         owner_ids=OWNER_IDS,
                         allowed_mentions=discord.AllowedMentions(
                             everyone=False, replied_user=False, roles=False),
                         sync_commands_debug=True,
                         sync_commands=True,
                         shard_count=1)
        self.status_index = 0
        self.status_list = []
        self._np_cache: Dict[int, Optional[datetime]] = {}
        self._np_cache_loaded: bool = False
        self._np_db_path: str = str((Path(__file__).resolve().parents[1] / "db" / "np.db").resolve())

    async def setup_hook(self):
        await self.load_extensions()
        self.status_task.start()

    async def load_extensions(self):
        for extension in extensions:
            try:
                await self.load_extension(extension)
                print(Fore.GREEN + Style.BRIGHT + f"Loaded extension: {extension}")
            except Exception as e:
                print(f"{Fore.RED}{Style.BRIGHT}Failed to load extension {extension}. {e}")
        print(Fore.GREEN + Style.BRIGHT + "*" * 20)

    @tasks.loop(seconds=30)
    async def status_task(self):
        await self.wait_until_ready()
        if not self.guilds:
            return

        guild = self.guilds[0]  # Use first available guild for prefix
        try:
            config = await getConfig(guild.id)
            prefix = config.get("prefix", ">")
        except:
            prefix = ">"

        user_count = sum(g.member_count or 0 for g in self.guilds)
        guild_count = len(self.guilds)

        self.status_list = [
            (discord.ActivityType.playing, f"{prefix}help | Security in your Server"),
            (discord.ActivityType.watching, f"{user_count} users"),
            (discord.ActivityType.watching, f"{guild_count} servers"),
            (discord.ActivityType.listening, "Killing Nukers"),
            (discord.ActivityType.playing, f"Protector {BotName}"),
        ]

        current = self.status_list[self.status_index % len(self.status_list)]
        # This task only changes the activity, not the online status (dnd, idle, etc.)
        await self.change_presence(activity=discord.Activity(type=current[0], name=current[1]))
        self.status_index += 1

    async def send_raw(self, channel_id: int, content: str, **kwargs) -> typing.Optional[discord.Message]:
        await self.http.send_message(channel_id, content, **kwargs)

    async def invoke_help_command(self, ctx: Context) -> None:
        return await ctx.send_help(ctx.command)

    async def fetch_message_by_channel(self, channel: discord.TextChannel, messageID: int) -> typing.Optional[discord.Message]:
        async for msg in channel.history(limit=1, before=discord.Object(messageID + 1), after=discord.Object(messageID - 1)):
            return msg

    @staticmethod
    def _parse_np_expiry(raw: Optional[str]) -> Optional[datetime]:
        if not raw or str(raw).strip().lower() in ("null", "none", ""):
            return None
        try:
            dt = datetime.fromisoformat(str(raw).strip())
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt.astimezone(timezone.utc)
        except ValueError:
            return None

    async def refresh_np_cache(self, db_path: Optional[str] = None) -> Dict[int, Optional[datetime]]:
        """Load active No-Prefix users into memory (and ensure np table exists)."""
        target = db_path or self._np_db_path
        Path(target).parent.mkdir(parents=True, exist_ok=True)
        cache: Dict[int, Optional[datetime]] = {}
        now = datetime.now(timezone.utc)
        try:
            async with aiosqlite.connect(target) as db:
                await db.execute(
                    """
                    CREATE TABLE IF NOT EXISTS np (
                        id INTEGER PRIMARY KEY,
                        expiry_time TEXT NULL
                    )
                    """
                )
                await db.commit()
                async with db.execute("SELECT id, expiry_time FROM np") as cursor:
                    for uid, raw_exp in await cursor.fetchall():
                        exp_dt = self._parse_np_expiry(raw_exp)
                        if exp_dt is None or exp_dt > now:
                            cache[int(uid)] = exp_dt
        except Exception:
            pass
        self._np_cache = cache
        self._np_cache_loaded = True
        return cache

    async def has_no_prefix(self, user_id: int) -> bool:
        """Return True iff user has active, non-expired Global No-Prefix OR User Premium no-prefix."""
        if not self._np_cache_loaded:
            await self.refresh_np_cache()
        if user_id in self._np_cache:
            exp_dt = self._np_cache[user_id]
            if exp_dt is not None and exp_dt <= datetime.now(timezone.utc):
                # Immediately revoke expired NP without waiting for background loop
                self._np_cache.pop(user_id, None)
                try:
                    async with aiosqlite.connect(self._np_db_path) as db:
                        await db.execute("DELETE FROM np WHERE id = ?", (user_id,))
                        await db.commit()
                except Exception:
                    pass
            else:
                return True

        # Check personal User Premium no-prefix toggle
        try:
            from utils.premium_db import is_user_noprefix_enabled
            if await is_user_noprefix_enabled(user_id):
                return True
        except Exception:
            pass
        return False

    async def get_prefix(self, message: discord.Message):
        is_np = await self.has_no_prefix(message.author.id)
        if message.guild:
            try:
                data = await getConfig(message.guild.id)
                prefix = data.get("prefix", ">")
            except Exception:
                prefix = ">"
            if is_np:
                return commands.when_mentioned_or(prefix, '')(self, message)
            return commands.when_mentioned_or(prefix)(self, message)

        # Direct messages: NP users can omit prefix; others use `>` or `?`
        if is_np:
            return commands.when_mentioned_or('>', '?', '')(self, message)
        return commands.when_mentioned_or('>', '?')(self, message)

    async def is_mention_ai_instruction(self, message: discord.Message) -> bool:
        """
        Return True when a guild message addresses the bot via @mention with a
        natural-language instruction (and does NOT start with the server's text prefix
        or a No-Prefix bot command).
        Those messages are handled by Xypher AI V3 in ANY channel rather than
        getting hijacked by legacy prefix commands.
        """
        if message.author.bot or not message.guild or not self.user:
            return False
        if self.user not in message.mentions:
            return False
        content = (message.content or "").strip()
        if not content:
            return False
        try:
            data = await getConfig(message.guild.id)
            prefix = data.get("prefix", ">")
        except Exception:
            prefix = ">"
        # If the message begins with the server's text prefix (e.g. `?avatar @Xypher`),
        # keep it as a normal prefix command where the bot is just an argument.
        if prefix and content.startswith(prefix):
            return False
        # If an NP user runs a real bot command with the bot as an argument (e.g. `avatar @Xypher`),
        # let normal command processing handle it instead of AI mention routing.
        import re
        mention_prefix_re = rf"^<@!?{self.user.id}>"
        if not re.match(mention_prefix_re, content) and await self.has_no_prefix(message.author.id):
            first_word = content.split()[0].lower()
            if self.get_command(first_word) is not None:
                return False
        # Strip only the bot's own mention(s); bare `@Xypher` stays with Mention cog.
        stripped = re.sub(rf"<@!?{self.user.id}>", "", content).strip()
        return bool(stripped)

    async def process_commands(self, message: discord.Message):
        if message.author.bot:
            return
        if await self.is_mention_ai_instruction(message):
            return
        await super().process_commands(message)

    async def on_message_edit(self, before, after):
        ctx: Context = await self.get_context(after, cls=Context)
        if before.content != after.content:
            if after.guild is None or after.author.bot:
                return
            if ctx.command is None:
                return
            if type(ctx.channel) == "public_thread":
                return
            await self.invoke(ctx)

def setup_bot():
    intents = discord.Intents.all()
    bot = xypher(intents=intents)
    return bot
