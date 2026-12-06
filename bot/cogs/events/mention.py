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

import aiosqlite
import discord
from discord.ext import commands
from discord.ui import ActionRow, Button, LayoutView, Separator, TextDisplay

from utils import getConfig
from utils.Tools import get_ignore_data
from utils.config import (
    BRAND_COLOR,
    BRAND_NAME,
    BOT_VERSION,
    INVITE_URL,
    OWNER_IDS,
    SUPPORT_SERVER_URL,
    BotName,
)
from utils.cv2 import build_container
from utils.emoji import HANDSHAKE, INFO, KING, MENTION, XYPHERLINKS, ZARROW, ZBOT, ZSETTINGS
from utils.prefixes import DEFAULT_PREFIXES


def _owner_label(bot, guild) -> str:
    """Use a cached configured owner name without making an API request per ping."""
    configured_ids = getattr(bot, "owner_ids", None) or OWNER_IDS
    if isinstance(configured_ids, int):
        configured_ids = (configured_ids,)

    names: list[str] = []
    get_user = getattr(bot, "get_user", None)
    get_member = getattr(guild, "get_member", None)
    for raw_id in configured_ids or ():
        try:
            owner_id = int(raw_id)
        except (TypeError, ValueError):
            continue
        owner = get_member(owner_id) if callable(get_member) else None
        owner = owner or (get_user(owner_id) if callable(get_user) else None)
        name = (
            getattr(owner, "display_name", None)
            or getattr(owner, "global_name", None)
            or getattr(owner, "name", None)
        )
        if name:
            clean_name = discord.utils.escape_markdown(str(name), as_needed=True)
            if clean_name not in names:
                names.append(clean_name)

    if names:
        return ", ".join(names)
    return "Bot Owner" if configured_ids else "Not configured"


def _inline_code(value: str) -> str:
    """Render a configured prefix safely as inline code."""
    escaped = str(value).replace("\\", "\\\\").replace("`", "\\`")
    return f"`{escaped}`"


class MentionWelcomeView(LayoutView):
    """Compact bot profile, prefix guide, and link buttons shown for a bare ping."""

    def __init__(self, message: discord.Message, bot, prefix: str):
        super().__init__(timeout=300)
        self.message = message
        self.bot = bot
        self.prefix = str(prefix or ">")

        bot_user = getattr(bot, "user", None)
        display_name = (
            getattr(bot_user, "display_name", None)
            or getattr(bot_user, "name", None)
            or BRAND_NAME
            or BotName
        )
        owner_name = _owner_label(bot, message.guild)
        default_prefixes = ", ".join(_inline_code(value) for value in DEFAULT_PREFIXES)
        server_prefix = _inline_code(self.prefix)

        self.add_item(
            build_container(
                TextDisplay(f"### {ZBOT} {display_name}"),
                TextDisplay(
                    "An all-in-one Discord bot for moderation, security, music, games, and more."
                ),
                Separator(visible=True),
                TextDisplay(
                    f"{KING} **Owner:** {owner_name}\n"
                    f"{ZSETTINGS} **Server Prefix:** {server_prefix}\n"
                    f"{INFO} **Default Prefixes:** {default_prefixes} *(accepted in servers and DMs)*\n"
                    f"{MENTION} **Mention Prefix:** `@{display_name}` works too."
                ),
                Separator(visible=True),
                TextDisplay(
                    f"-# {BRAND_NAME} {BOT_VERSION}\n"
                    f"{ZARROW} Need help? Join the [Support Server]({SUPPORT_SERVER_URL})"
                ),
                accent_color=BRAND_COLOR,
            )
        )
        self.add_item(
            ActionRow(
                Button(
                    label=f"Invite {display_name}",
                    style=discord.ButtonStyle.link,
                    emoji=XYPHERLINKS,
                    url=INVITE_URL,
                ),
                Button(
                    label="Support Server",
                    style=discord.ButtonStyle.link,
                    emoji=HANDSHAKE,
                    url=SUPPORT_SERVER_URL,
                ),
            )
        )


class Mention(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    async def is_blacklisted(self, message):
        async with aiosqlite.connect("db/block.db") as db:
            cursor = await db.execute(
                "SELECT 1 FROM guild_blacklist WHERE guild_id = ?", (message.guild.id,)
            )
            if await cursor.fetchone():
                return True
            cursor = await db.execute(
                "SELECT 1 FROM user_blacklist WHERE user_id = ?", (message.author.id,)
            )
            if await cursor.fetchone():
                return True
        return False

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if message.author.bot or not message.guild:
            return

        if await self.is_blacklisted(message):
            return

        ignore_data = await get_ignore_data(message.guild.id)
        if (
            str(message.author.id) in ignore_data["user"]
            or str(message.channel.id) in ignore_data["channel"]
        ):
            return

        if self.bot.user in message.mentions and len(message.content.strip().split()) == 1:
            data = await getConfig(message.guild.id)
            prefix = data.get("prefix", ">")

            view = MentionWelcomeView(message, self.bot, prefix)
            await message.channel.send(
                view=view,
                allowed_mentions=discord.AllowedMentions.none(),
            )


def setup(bot):
    bot.add_cog(Mention(bot))
