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
from utils.emoji import ARROWRED, CROSS, DISABLE, ENABLE, MANAGER, TICK, ZPEOPLE, ZSAFE
from discord.ext import commands
from discord.ui import LayoutView, TextDisplay, Separator, Container
import aiosqlite
from utils.Tools import *
from utils.antinuke_config import get_antinuke_access
from utils.cv2 import CV2, build_container





class Whitelist(commands.Cog):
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
        await self.db.execute('''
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
        ''')
        async with self.db.execute("PRAGMA table_info(whitelisted_users)") as cursor:
            existing_columns = {row[1] for row in await cursor.fetchall()}
        missing_columns = [
            column for column in ("msgfilter", "voice") if column not in existing_columns
        ]
        for column in missing_columns:
            try:
                await self.db.execute(
                    f"ALTER TABLE whitelisted_users ADD COLUMN {column} BOOLEAN DEFAULT FALSE"
                )
            except aiosqlite.OperationalError as exc:
                if "duplicate column" not in str(exc).lower():
                    raise
        # Preserve the previous "all categories" exemption only while adding a
        # new column; never reset users' later, explicit filter selections.
        if missing_columns:
            assignments = ", ".join(f"{column} = TRUE" for column in missing_columns)
            await self.db.execute(
                f"UPDATE whitelisted_users SET {assignments} "
                "WHERE ban AND kick AND prune AND botadd AND serverup AND memup "
                "AND chcr AND chdl AND chup AND rlcr AND rldl "
                "AND meneve AND mngweb AND mngstemo"
            )
        await self.db.commit()

    async def cog_unload(self):
        db = getattr(self, "db", None)
        if db is not None:
            await db.close()
            self.db = None

    @commands.hybrid_command(
        name='whitelist',
        aliases=['wl'],
        description="Add a member to the Antinuke whitelist and choose its exempt event filters.",
        help=f"{ZPEOPLE} Add a member (not a role) to the Antinuke whitelist and choose the event filters they should be exempt from. Separate from Automod's whitelist.",
    )

    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 5, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    @commands.guild_only()

    async def whitelist(self, ctx, member: discord.Member = None):
        if ctx.guild.member_count < 2:
            view = CV2(f"{CROSS} Error", "Your Server Doesn't Meet My 30 Member Criteria")
            return await ctx.send(view=view)

        prefix = ctx.prefix or "/"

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
                f"Ohh No! looks like your server doesn't enabled Antinuke\n\nCurrent Status : {CROSS}\n\nTo enable use `{prefix}antinuke enable`"
            )
            return await ctx.send(view=view)

        if not member:
            if ctx.interaction:
                usage = "**Usage**\n`/whitelist member:@member`"
                related = "**Related:** `/whitelisted` lists members · `/unwhitelist member:@member` removes one · `/whitelistreset` clears the list"
            else:
                usage = f"**Usage**\n{ARROWRED} `{prefix}whitelist @member`\n{ARROWRED} `{prefix}wl @member`"
                related = f"**Related:** `{prefix}whitelisted` lists members · `{prefix}unwhitelist @member` removes one · `{prefix}whitelistreset` clears the list"
            view = CV2(
                f"{ZPEOPLE} Antinuke Whitelist",
                "**Member-only:** roles are not supported. Add a member, then select only the Antinuke event filters they should be exempt from; the all-categories button grants every available filter. This is separate from Automod's role/channel whitelist.",
                usage,
                related,
            )
            return await ctx.send(view=view)

        async with self.db.execute(
            "SELECT * FROM whitelisted_users WHERE guild_id = ? AND user_id = ?",
            (ctx.guild.id, member.id)
        ) as cursor:
            data = await cursor.fetchone()

        if data:
            view = CV2(f"{CROSS} Error", f"<@{member.id}> is already a whitelisted member, **Unwhitelist** the user and try again.")
            return await ctx.send(view=view)

        await self.db.execute(
            "INSERT INTO whitelisted_users (guild_id, user_id) VALUES (?, ?)",
            (ctx.guild.id, member.id)
        )
        await self.db.commit()

        options = [
            discord.SelectOption(label="Ban", description="Whitelist a member with ban permission", value="ban"),
            discord.SelectOption(label="Kick", description="Whitelist a member with kick permission", value="kick"),
            discord.SelectOption(label="Prune", description="Whitelist a member with prune permission", value="prune"),
            discord.SelectOption(label="Bot Add", description="Whitelist a member with bot add permission", value="botadd"),
            discord.SelectOption(label="Server Update", description="Whitelist a member with server update permission", value="serverup"),
            discord.SelectOption(label="Member Update", description="Whitelist a member with member update permission", value="memup"),
            discord.SelectOption(label="Channel Create", description="Whitelist a member with channel create permission", value="chcr"),
            discord.SelectOption(label="Channel Delete", description="Whitelist a member with channel delete permission", value="chdl"),
            discord.SelectOption(label="Channel Update", description="Whitelist a member with channel update permission", value="chup"),
            discord.SelectOption(label="Role Create", description="Whitelist a member with role create permission", value="rlcr"),
            discord.SelectOption(label="Role Update", description="Whitelist a member with role update permission", value="rlup"),
            discord.SelectOption(label="Role Delete", description="Whitelist a member with role delete permission", value="rldl"),
            discord.SelectOption(label="Mention Everyone / Role Ping", description="Whitelist a member from everyone and role-ping protections", value="meneve"),
            discord.SelectOption(label="Manage Webhook", description="Whitelist a member with manage webhook permission", value="mngweb"),
            discord.SelectOption(label="Emoji / Sticker / Soundboard", description="Whitelist a member from emoji, sticker, and soundboard protections", value="mngstemo"),
            discord.SelectOption(label="Message Filters", description="Whitelist a member from spam, mention, link, and invite filters", value="msgfilter"),
            discord.SelectOption(label="Voice Move / Disconnect", description="Whitelist a member from Antinuke voice move and disconnect actions", value="voice")
        ]

        select = discord.ui.Select(placeholder="Choose Your Options", min_values=1, max_values=len(options), options=options, custom_id="wl")
        button = discord.ui.Button(label="Add This User To All Categories", style=discord.ButtonStyle.primary, custom_id="catWl")

        action_view = discord.ui.View()
        action_view.add_item(select)
        action_view.add_item(button)

        disabled_list = (
            f"{DISABLE} : **Ban**\n"
            f"{DISABLE} : **Kick**\n"
            f"{DISABLE} : **Prune**\n"
            f"{DISABLE} : **Bot Add**\n"
            f"{DISABLE} : **Server Update**\n"
            f"{DISABLE} : **Member Update**\n"
            f"{DISABLE} : **Channel Create**\n"
            f"{DISABLE} : **Channel Delete**\n"
            f"{DISABLE} : **Channel Update**\n"
            f"{DISABLE} : **Role Create**\n"
            f"{DISABLE} : **Role Delete**\n"
            f"{DISABLE} : **Role Update**\n"
            f"{DISABLE} : **Mention** @everyone\n"
            f"{DISABLE} : **Webhook Management**\n"
            f"{DISABLE} : **Emoji / Sticker / Soundboard**\n"
            f"{DISABLE} : **Message Filters**\n"
            f"{DISABLE} : **Voice Move / Disconnect**"
        )

        wl_view = CV2(
            ctx.guild.name,
            disabled_list,
            f"**Executor:** <@!{ctx.author.id}> │ **Target:** <@!{member.id}>"
        )

        msg = await ctx.send(view=action_view)

        def check(interaction):
            return interaction.user.id == ctx.author.id and interaction.message.id == msg.id

        try:
            interaction = await self.bot.wait_for("interaction", check=check, timeout=60.0)
            if interaction.data["custom_id"] == "catWl":
                
                await self.db.execute(
                    "UPDATE whitelisted_users SET ban = ?, kick = ?, prune = ?, botadd = ?, serverup = ?, memup = ?, chcr = ?, chdl = ?, chup = ?, rlcr = ?, rldl = ?, rlup = ?, meneve = ?, mngweb = ?, mngstemo = ?, msgfilter = ?, voice = ? WHERE guild_id = ? AND user_id = ?",
                    (True, True, True, True, True, True, True, True, True, True, True, True, True, True, True, True, True, ctx.guild.id, member.id)
                )
                await self.db.commit()

                enabled_list = (
                    f"{ENABLE} : **Ban**\n"
                    f"{ENABLE} : **Kick**\n"
                    f"{ENABLE} : **Prune**\n"
                    f"{ENABLE} : **Bot Add**\n"
                    f"{ENABLE} : **Server Update**\n"
                    f"{ENABLE} : **Member Update**\n"
                    f"{ENABLE} : **Channel Create**\n"
                    f"{ENABLE} : **Channel Delete**\n"
                    f"{ENABLE} : **Channel Update**\n"
                    f"{ENABLE} : **Role Create**\n"
                    f"{ENABLE} : **Role Delete**\n"
                    f"{ENABLE} : **Role Update**\n"
                    f"{ENABLE} : **Mention** @everyone\n"
                    f"{ENABLE} : **Webhook Management**\n"
                    f"{ENABLE} : **Emoji / Sticker / Soundboard**\n"
                    f"{ENABLE} : **Message Filters**\n"
                    f"{ENABLE} : **Voice Move / Disconnect**"
                )

                result = CV2(
                    ctx.guild.name,
                    enabled_list,
                    f"**Executor:** <@!{ctx.author.id}> │ **Target:** <@!{member.id}>"
                )
                await interaction.response.edit_message(view=result)
            else:
                
                fields = {
                    'ban': 'Ban',
                    'kick': 'Kick',
                    'prune': 'Prune',
                    'botadd': 'Bot Add',
                    'serverup': 'Server Update',
                    'memup': 'Member Update',
                    'chcr': 'Channel Create',
                    'chdl': 'Channel Delete',
                    'chup': 'Channel Update',
                    'rlcr': 'Role Create',
                    'rldl': 'Role Delete',
                    'rlup': 'Role Update',
                    'meneve': 'Mention Everyone',
                    'mngweb': 'Manage Webhooks',
                    'mngstemo': 'Emoji / Sticker / Soundboard',
                    'msgfilter': 'Message Filters',
                    'voice': 'Voice Move / Disconnect'
                }

                
                status_lines = []
                selected_values = interaction.data["values"]
                for key, name in fields.items():
                    if key in selected_values:
                        status_lines.append(f"{ENABLE} : **{name}**")
                    else:
                        status_lines.append(f"{DISABLE} : **{name}**")

                for value in selected_values:
                    await self.db.execute(
                        f"UPDATE whitelisted_users SET {value} = ? WHERE guild_id = ? AND user_id = ?",
                        (True, ctx.guild.id, member.id)
                    )

                await self.db.commit()

                result = CV2(
                    ctx.guild.name,
                    "\n".join(status_lines),
                    f"**Executor:** <@!{ctx.author.id}> │ **Target:** <@!{member.id}>"
                )
                await interaction.response.edit_message(view=result)
        except TimeoutError:
            await msg.edit(view=None)


    @commands.hybrid_command(
        name='whitelisted',
        aliases=['wlist'],
        description="List members on the Antinuke whitelist.",
        help=f"{ZPEOPLE} List members on the Antinuke whitelist. The list does not show per-action filters.",
    )
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 5, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    @commands.guild_only()
    async def whitelisted(self, ctx):
        if ctx.guild.member_count < 2:
            view = CV2(f"{CROSS} Error", "Your Server Doesn't Meet My 30 Member Criteria")
            return await ctx.send(view=view)

        pre = ctx.prefix or "/"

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
                f"Ohh NO! looks like your server doesn't enabled security\n\nCurrent Status : {CROSS}\n\nTo enable use `{pre}antinuke enable`"
            )
            return await ctx.send(view=view)


        async with self.db.execute(
            "SELECT user_id FROM whitelisted_users WHERE guild_id = ?",
            (ctx.guild.id,)
        ) as cursor:
            data = await cursor.fetchall()

        if not data:
            view = CV2(f"{CROSS} Error", "No whitelisted users found.")
            return await ctx.send(view=view)

        whitelisted_users = [self.bot.get_user(user_id[0]) for user_id in data]
        whitelisted_users_str = ", ".join(f"<@!{user.id}>" for user in whitelisted_users if user)

        view = CV2(f"{ZPEOPLE} Whitelisted Members · {ctx.guild.name}", whitelisted_users_str)
        await ctx.send(view=view)


    @commands.hybrid_command(
        name="whitelistreset",
        aliases=['wlreset'],
        description="Clear this server's Antinuke whitelist.",
        help=f"{ZSAFE} Remove every member from this server's Antinuke whitelist; does not affect Automod's whitelist.",
    )
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 10, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    @commands.guild_only()
    async def whitelistreset(self, ctx):
        if ctx.guild.member_count < 2:
            view = CV2(f"{CROSS} Error", "Your Server Doesn't Meet My 30 Member Criteria")
            return await ctx.send(view=view)

        pre = ctx.prefix or "/"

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
                f"Ohh NO! looks like your server doesn't enabled security\n\nCurrent Status : {CROSS}\n\nTo enable use `{pre}antinuke enable`"
            )
            return await ctx.send(view=view)

        async with self.db.execute(
            "SELECT user_id FROM whitelisted_users WHERE guild_id = ?",
            (ctx.guild.id,)
        ) as cursor:
            data = await cursor.fetchall()


        if not data:
            view = CV2(f"{CROSS} Error", "No whitelisted users found.")
            return await ctx.send(view=view)

        await self.db.execute("DELETE FROM whitelisted_users WHERE guild_id = ?", (ctx.guild.id,))
        await self.db.commit()
        view = CV2(f"{TICK} Success", f"Removed all whitelisted members from {ctx.guild.name}")
        await ctx.send(view=view)

 