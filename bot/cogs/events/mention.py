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

from utils import getConfig
from utils.config import BotName, INVITE_URL, serverLink
import discord
from utils.emoji import ARROWRED, CODEBASE, HEART3, INDEX, XYPHERLINKS, ZAI
from discord.ui import LayoutView, TextDisplay, Separator, Container, ActionRow, Select
from discord.ext import commands
from utils.Tools import get_ignore_data
import aiosqlite


class MentionSelectView(LayoutView):
    def __init__(self, message, bot, prefix):
        super().__init__(timeout=300)
        self.message = message
        self.bot = bot
        self.prefix = prefix

        self.select = Select(
            placeholder=f"Start With {BotName}",
            options=[
                discord.SelectOption(
                    label="Home",
                    emoji=INDEX,
                    description="Go to the main menu",
                ),
                discord.SelectOption(
                    label="About",
                    emoji=CODEBASE,
                    description=f"Learn about {BotName}",
                ),
                discord.SelectOption(
                    label="Links",
                    emoji=XYPHERLINKS,
                    description="Useful bot links",
                ),
            ],
        )
        self.select.callback = self.on_select

        self.add_item(
            Container(
                TextDisplay(f"**{message.guild.name}**"),
                Separator(visible=True),
                TextDisplay(
                    f"> {HEART3} **Hey {message.author.mention}**\n"
                    f"> {ARROWRED} **Prefix For This Server: `{prefix}`**\n"
                    f"> {ZAI} **AI Agent:** Mention me with any instruction in **any channel**!\n\n"
                    f"___Type `{prefix}help` for more information.___"
                ),
                ActionRow(self.select),
            )
        )

    async def on_select(self, interaction: discord.Interaction):
        if interaction.user.id != self.message.author.id:
            await interaction.response.send_message(
                "This menu is not for you!", ephemeral=True
            )
            return

        selected = interaction.data.get("values", ["Home"])[0]

        if selected == "Home":
            content = (
                f"> {HEART3} **Hey {interaction.user.mention}**\n"
                f"> {ARROWRED} **Prefix For This Server: `{self.prefix}`**\n"
                f"> {ZAI} **AI Agent:** Mention me with any instruction in **any channel**!\n\n"
                f"___Type `{self.prefix}help` for more information.___"
            )
        elif selected == "About":
            content = (
                f"> {ZAI} **{BotName}** is an all-in-one Discord bot with AI Agent V2 server management, "
                "security, moderation, music, games, and web dashboard controls.\n\n"
                f"> {ARROWRED} Use `{self.prefix}help` or mention me with an instruction to get started!"
            )
        elif selected == "Links":
            content = (
                f"> {XYPHERLINKS} **[Invite {BotName}]({INVITE_URL})**\n"
                f"> {ARROWRED} **[Join Support Server]({serverLink})**"
            )

        new_container = Container(
            TextDisplay(f"**{self.message.guild.name}**"),
            Separator(visible=True),
            TextDisplay(content),
            ActionRow(self.select),
        )

        self.clear_items()
        self.add_item(new_container)

        await interaction.response.edit_message(view=self)


class Mention(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.color = 0xFF0000
        self.bot_name = BotName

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

        if (
            self.bot.user in message.mentions
            and len(message.content.strip().split()) == 1
        ):
            guild_id = message.guild.id
            data = await getConfig(guild_id)
            prefix = data["prefix"]

            view = MentionSelectView(message, self.bot, prefix)
            await message.channel.send(view=view)


def setup(bot):
    bot.add_cog(Mention(bot))
