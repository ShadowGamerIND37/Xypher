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

import discord
from utils.emoji import CROSS, MANAGER, REDDOT, TICK, ZPEOPLE, ZSAFE
from discord.ext import commands
from discord.ui import LayoutView, TextDisplay, Separator, Container
import aiosqlite
from utils.Tools import *
from utils.antinuke_config import get_antinuke_access
from utils.cv2 import CV2, build_container





class Unwhitelist(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.access = get_antinuke_access()

    async def cog_load(self):
        await self.initialize_db()

    async def _require_config_access(self, ctx):
        allowed = await self.access.has_config_access(
            ctx.guild.id,
            ctx.author.id,
            ctx.guild.owner_id,
        )
        if not allowed:
            await ctx.send(
                view=CV2(
                    f"{CROSS} Access Denied",
                    "Only the server owner, a legacy Extra Owner, or an authorized ExtraOS delegate can manage Antinuke whitelist settings.",
                )
            )
        return allowed

    #@commands.Cog.listener()
    async def initialize_db(self):
        self.db = await aiosqlite.connect('db/anti.db')

    async def cog_unload(self):
        db = getattr(self, "db", None)
        if db is not None:
            await db.close()
            self.db = None

    @commands.hybrid_command(
        name='unwhitelist',
        aliases=['unwl'],
        description="Remove a member from the Antinuke whitelist.",
        help=f"{ZPEOPLE} Remove a member from the Antinuke whitelist so its selected protections apply to them again; roles are not supported.",
    )
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 10, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    @commands.guild_only()
    async def unwhitelist(self, ctx, member: discord.Member = None):
        if ctx.guild.member_count < 2:
            view = CV2(f"{CROSS} Error", "Your Server Doesn't Meet My 30 Member Criteria")
            return await ctx.send(view=view)

        if not await self._require_config_access(ctx):
            return

        async with self.db.execute(
            "SELECT status FROM antinuke WHERE guild_id = ?",
            (ctx.guild.id,)
        ) as cursor:
            antinuke = await cursor.fetchone()

        if not antinuke or not antinuke[0]:
            view = CV2(
                f"{ctx.guild.name} Security Settings {MANAGER}",
                f"Ohh NO! looks like your server doesn't have Antinuke enabled.\n\nCurrent Status: {CROSS}\n\nTo enable use `/antinuke enable`"
            )
            return await ctx.send(view=view)

        if not member:
            usage = (
                "**Usage**\n`/unwhitelist member:@member`"
                if ctx.interaction
                else f"**Usage**\n{REDDOT} `{ctx.prefix or '>'}unwhitelist @member`\n{REDDOT} `{ctx.prefix or '>'}unwl @member`"
            )
            view = CV2(
                f"{ZSAFE} Antinuke Unwhitelist",
                "Removes this member's Antinuke whitelist entry so configured protections can apply to them again. Members only; role whitelists are not supported. This does not affect the separate Automod whitelist.",
                usage,
            )
            return await ctx.send(view=view)

        async with self.db.execute(
            "SELECT * FROM whitelisted_users WHERE guild_id = ? AND user_id = ?",
            (ctx.guild.id, member.id)
        ) as cursor:
            data = await cursor.fetchone()

        if not data:
            view = CV2(f"{CROSS} Error", f"<@{member.id}> is not a whitelisted member.")
            return await ctx.send(view=view)

        await self.db.execute(
            "DELETE FROM whitelisted_users WHERE guild_id = ? AND user_id = ?",
            (ctx.guild.id, member.id)
        )
        await self.db.commit()

        view = CV2(f"{TICK} Success", f"User <@!{member.id}> has been removed from the whitelist.")
        await ctx.send(view=view)


 