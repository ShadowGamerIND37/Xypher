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
from utils.cv2 import CV2Embed
from utils.emoji import DELETE, TICK, ZWARNING
from discord.ext import commands
from discord import ui
from utils.Tools import *

#class BanView(ui.View):
   # def __init__(self, user, author):
       # super().__init__(timeout=120)
      #  self.user = user
      #  self.author = author
       # self.message = None  
       # self.color = discord.Color.from_rgb(255, 0, 0)

  #  async def interaction_check(self, interaction: discord.Interaction) -> bool:
       # if interaction.user != self.author:
        #    await interaction.response.send_message("You are not allowed to interact with this!", ephemeral=True)
       #     return False
      #  return True

  #  async def on_timeout(self):
     #   for item in self.children:
       #     item.disabled = True
    #    if self.message:
       #     try:
           #     await self.message.edit(view=self)
           # except Exception:
            #    pass

   # @ui.button(label="Ban", style=discord.ButtonStyle.danger)
  #  async def ban(self, interaction: discord.Interaction, button: discord.ui.Button):
       # modal = ReasonModal(user=self.user, author=self.author, view=self)
      #  await interaction.response.send_modal(modal)

   # @ui.button(style=discord.ButtonStyle.gray, emoji=DELETE)
   # async def delete(self, interaction: discord.Interaction, button: discord.ui.Button):
      #  await interaction.message.delete()

#class AlreadyUnbannedView(ui.View):
   # def __init__(self, user, author):
     #   super().__init__(timeout=60)
      #  self.user = user
       # self.author = author
       # self.message = None  

  #  async def interaction_check(self, interaction: discord.Interaction) -> bool:
       # if interaction.user != self.author:
          #  await interaction.response.send_message("You are not allowed to interact with this!", ephemeral=True)
         #   return False
       # return True

   # async def on_timeout(self):
      #  for item in self.children:
       #     item.disabled = True
      #  if self.message:
         #   await self.message.edit(view=self)

   # @ui.button(label="Ban", style=discord.ButtonStyle.danger)
    #async def ban(self, interaction: discord.Interaction, button: discord.ui.Button):
     #   modal = ReasonModal(user=self.user, author=self.author, view=self)
     #   await interaction.response.send_modal(modal)

   # @ui.button(style=discord.ButtonStyle.gray, emoji=DELETE)
   # async def delete(self, interaction: discord.Interaction, button: discord.ui.Button):
     #   await interaction.message.delete()

#class ReasonModal(ui.Modal):
   # def __init__(self, user, author, view):
      #  super().__init__(title="Ban Reason")
     #   self.user = user
      #  self.author = author
      #  self.view = view
      #  self.reason_input = ui.TextInput(label="Reason for Banning", placeholder="Provide a reason for banning or leave it blank for no reason.", required = False, max_length=2000, style=discord.TextStyle.paragraph)
     #   self.add_item(self.reason_input)

    #async def on_submit(self, interaction: discord.Interaction):
      #  reason = self.reason_input.value or "No reason provided"
     #   try:
          #  await self.user.send(f"{ZWARNING} You have been Banned from **{self.author.guild.name}** by **{self.author}**. Reason: {reason or 'No reason provided'}")
         #   dm_status = "Yes"
        #except discord.Forbidden:
         #   dm_status = "No"
       # except discord.HTTPException:
      #      dm_status = "No"

      #  embed = discord.Embed(description=f"** Target User:** [{self.user}](https://discord.com/users/{self.user.id})\n **User Mention:** {self.user.mention}\n** DM Sent:** {dm_status}\n** Reason:** {reason}", color=0xFF0000)
       # embed.set_author(name=f"Successfully Banned {self.user.name}", icon_url=self.user.avatar.url if self.user.avatar else self.user.default_avatar.url)
     #   embed.add_field(name=" Moderator:", value=interaction.user.mention, inline=False)
     #   embed.set_footer(text=f"Requested by {self.author}", icon_url=self.author.avatar.url if self.author.avatar else self.author.default_avatar.url)
     #   embed.timestamp = discord.utils.utcnow()

      #  try:
         #   await interaction.guild.ban(self.user, reason=f"Ban requested by {self.author}")
     #   except discord.NotFound:
      #      pass
    #    except discord.Forbidden:
     #       pass
      #  except discord.HTTPException:
        #    pass

     #   try:
          #  await interaction.response.edit_message(embed=embed, view=self.view)
        #    for item in self.view.children:
         #       item.disabled = True
        #    await interaction.message.edit(view=self.view)
       # except discord.NotFound:
        #    pass
      #  except discord.Forbidden:
       #     pass
     #   except discord.HTTPException:
        #    pass
            

class Unban(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.color = discord.Color.from_rgb(255, 0, 0)

    def get_user_avatar(self, user):
        return user.avatar.url if user.avatar else user.default_avatar.url

    async def _send_ban_state(self, ctx, user, title: str, description: str) -> None:
        embed = discord.Embed(description=description, color=self.color)
        embed.set_author(name=title, icon_url=self.get_user_avatar(user))
        embed.set_footer(text=f"Requested by {ctx.author}", icon_url=self.get_user_avatar(ctx.author))
        await ctx.send(view=CV2Embed.from_embed(embed))

    @commands.hybrid_command(
        name="unban",
        help="Unbans a user from the Server",
        usage="unban <member>",
        aliases=["forgive", "pardon"])
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 10, commands.BucketType.member)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    @commands.guild_only()
    @commands.has_permissions(ban_members=True)
    @commands.bot_has_permissions(ban_members=True)
    async def unban(self, ctx, user: discord.User, *, reason=None):
        try:
            await ctx.guild.fetch_ban(user)
        except discord.NotFound as exc:
            if getattr(exc, "code", None) == 10026:
                await self._send_ban_state(
                    ctx,
                    user,
                    f"{user.name} is Not Banned!",
                    "**Requested user is not currently banned in this server.**",
                )
                return
            raise

        reason_text = reason or "No reason provided"
        try:
            await ctx.guild.unban(
                user,
                reason=f"Unban requested by {ctx.author} for reason: {reason_text}",
            )
        except discord.NotFound as exc:
            if getattr(exc, "code", None) == 10026:
                await self._send_ban_state(
                    ctx,
                    user,
                    f"{user.name} is Already Unbanned!",
                    "This user is no longer banned. Another moderator may have removed the ban before my request completed.",
                )
                return
            raise

        try:
            await user.send(
                f"{TICK} You have been unbanned from **{ctx.guild.name}** by **{ctx.author}**. "
                f"Reason: {reason_text}"
            )
            dm_status = "Yes"
        except (discord.Forbidden, discord.HTTPException):
            dm_status = "No"

        embed = discord.Embed(
            description=(
                f"**{TICK} | Successfully unbanned [{user}](https://discord.com/users/{user.id})**\n"
                f"**Reason:** {reason_text}\n**DM sent:** {dm_status}"
            ),
            color=0xFF0000,
        )
        embed.set_author(name=f"Successfully Unbanned {user.name}", icon_url=self.get_user_avatar(user))
        embed.set_thumbnail(url=ctx.author.display_avatar.url)
        embed.set_footer(text=f"Requested by {ctx.author}", icon_url=self.get_user_avatar(ctx.author))
        embed.timestamp = discord.utils.utcnow()
        await ctx.send(view=CV2Embed.from_embed(embed))


