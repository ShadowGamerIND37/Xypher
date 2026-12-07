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
import json
import aiosqlite
from discord.ext import commands
from utils.config import serverLink
from core import xypher, Cog, Context
from utils.Tools import get_ignore_data
from utils.cv2 import create_error_box, create_info_box, create_warning_box

class Errors(Cog):
  def __init__(self, client: xypher):
    self.client = client

  @commands.Cog.listener()
  async def on_command_error(self, ctx: Context, error):
    if ctx.command is None:
      return
    

    if isinstance(error, commands.CommandNotFound):
      return

    if isinstance(error, commands.MissingRequiredArgument):
      await ctx.send_help(ctx.command)
      ctx.command.reset_cooldown(ctx)
      return

    if isinstance(error, commands.CheckFailure):
      data = await get_ignore_data(ctx.guild.id)
      ch = data["channel"]
      iuser = data["user"]
      cmd = data["command"]
      buser = data["bypassuser"]

      if str(ctx.author.id) in buser:
        return

      if str(ctx.channel.id) in ch:
        await ctx.reply(f"{ctx.author.mention} **This channel was in ignored list try my commands on other channel**.",
                        delete_after=8)
        return

      if str(ctx.author.id) in iuser:
        await ctx.reply(f"{ctx.author.mention} **You are set as an ignored user for this guild. Please try my commands in a different guild.**", delete_after=8)
        return

      if ctx.command.name in cmd or any(alias in cmd for alias in ctx.command.aliases):
        await ctx.reply(f"{ctx.author.mention} **This command is ignored in this guild. Please use other commands or try this command in a different guild**", delete_after=8)
        return

    if isinstance(error, commands.NoPrivateMessage):
      await ctx.reply(
        view=create_warning_box("Server command", "You can't use my commands in DMs."),
        delete_after=20,
      )
      return

    if isinstance(error, commands.TooManyArguments):
      await ctx.send_help(ctx.command)
      ctx.command.reset_cooldown(ctx)
      return

    if isinstance(error, commands.CommandOnCooldown):
      await ctx.reply(
        view=create_warning_box(
          "Command on cooldown",
          f"{ctx.author.mention} Please try this command again in {error.retry_after:.2f} seconds.",
          footer=f"Requested by {ctx.author}",
        ),
        delete_after=10,
      )
      return

    if isinstance(error, commands.MaxConcurrencyReached):
      await ctx.reply(
        view=create_info_box(
          "Command in progress",
          f"{ctx.author.mention} This command is already running. Please let it finish and try again afterward.",
          footer=f"Requested by {ctx.author}",
        ),
        delete_after=10,
      )
      ctx.command.reset_cooldown(ctx)
      return

    if isinstance(error, commands.MissingPermissions):
      missing = [perm.replace("_", " ").replace("guild", "server").title() for perm in error.missing_permissions]
      fmt = "{}, and {}".format(", ".join(missing[:-1]), missing[-1]) if len(missing) > 2 else " and ".join(missing)
      await ctx.reply(
        view=create_error_box(
          "Missing Permissions",
          f"Ops! You don't have {fmt} permission to run the {ctx.command.name} command.",
          footer=f"Requested by {ctx.author}",
        ),
        delete_after=7,
      )
      ctx.command.reset_cooldown(ctx)
      return

    if isinstance(error, commands.BadArgument):
      await ctx.send_help(ctx.command)
      ctx.command.reset_cooldown(ctx)
      return

    if isinstance(error, commands.BotMissingPermissions):
      missing = ", ".join(error.missing_permissions)
      await ctx.reply(
        view=create_error_box(
          "Bot Missing Permissions",
          f"I need {missing} permission to run `{ctx.command.qualified_name}`. Please grant it and try again.",
        ),
        delete_after=7,
      )
      return

    if isinstance(error, discord.HTTPException):
      print(f"[ERROR] HTTPException in {ctx.command}: {error}")
      return

    if isinstance(error, commands.CommandInvokeError):
      original = error.original
      if (
        getattr(ctx.command, "qualified_name", "") == "help"
        and isinstance(original, discord.HTTPException)
        and original.code == 50006
      ):
        # HelpCommand sends a plain-text recovery message for this rendered-card failure.
        return
      print(f"[ERROR] CommandInvokeError in {ctx.command}: {error}")
      print(f"  Original: {original}")
      return

