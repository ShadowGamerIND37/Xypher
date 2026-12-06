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
from utils.emoji import ARROWRED, BOOST, CAST, GAMES, LEVEL_UP, LOADINGRED, LOCK, MESSAGE, MINECRAFT, MUSIC, NEW, PIN, PREMIUM, SEED, STAR, SWORD, SYSTEM, THUNDER, TICKET, WIFI, ZAI, ZARROW, ZBAN, ZBOT, ZCIRCLE, ZCIRCLE_ALT1, ZCLOUD, ZCOUNTING, ZMODULE, ZPEOPLE, ZROCKET, ZSAFE, ZTADA, ZUNMUTE, ZWRENCH
from discord.ext import commands
from discord import app_commands, Interaction
from difflib import get_close_matches
from contextlib import suppress
from core import Context
from core.xypher import xypher
from core.Cog import Cog
from utils.Tools import getConfig
from itertools import chain
import json
from utils import help as vhelp
from utils import Paginator, DescriptionEmbedPaginator, FieldPagePaginator, TextPaginator
import asyncio
from utils.config import serverLink
from utils.help_formatting import format_command_title, format_command_usage
from utils.prefixes import DEFAULT_PREFIXES
from utils.Tools import *
from utils.cv2 import CV2, CV2Embed
from utils.config import *

color = 0xFF0000
client = xypher()

from utils.config import BotName


class HelpCommand(commands.HelpCommand):

  async def send_ignore_message(self, ctx, ignore_type: str):
    if ignore_type == "channel":
      await ctx.reply(f"This channel is ignored.", mention_author=False)
    elif ignore_type == "command":
      await ctx.reply(f"{ctx.author.mention} This Command, Channel, or You have been ignored here.", delete_after=6)
    elif ignore_type == "user":
      await ctx.reply(f"You are ignored.", mention_author=False)

  async def on_help_command_error(self, ctx, error):
    if isinstance(error, commands.CommandInvokeError):
      original = error.original
      if isinstance(original, discord.HTTPException) and original.code == 50006:
        # A component/embed help page can become empty if its source metadata is
        # unavailable. Reply with a plain, non-empty fallback instead of
        # allowing Discord's 50006 error to cascade through the command handler.
        prefix = ctx.prefix or ">"
        try:
          await ctx.send(
            f"The help page could not be rendered. Try `{prefix}help` or `{prefix}help <command>` again.",
            allowed_mentions=discord.AllowedMentions.none(),
          )
        except discord.HTTPException:
          pass
        return

    errors = [
      commands.CommandOnCooldown, commands.CommandNotFound,
      discord.HTTPException, commands.CommandInvokeError
    ]
    if not type(error) in errors:
      await self.context.reply(f"Unknown Error Occurred\n{error.original}",
                               mention_author=False)
    else:
      if type(error) == commands.CommandOnCooldown:
        return
    return await super().on_help_command_error(ctx, error)

  async def command_not_found(self, string: str) -> None:
    ctx = self.context
    check_ignore = await ignore_check().predicate(ctx)
    check_blacklist = await blacklist_check().predicate(ctx)

    if not check_blacklist:
        return

    if not check_ignore:
        await self.send_ignore_message(ctx, "command")
        return

    if string.strip().casefold() in {"owner-tools", "ownertools", "ownerhelp"}:
      from cogs.commands.owner_help import OwnerHelpView
      await ctx.reply(
        view=OwnerHelpView(ctx.author.id, prefix=ctx.prefix or ">", initial_command="overview"),
        allowed_mentions=discord.AllowedMentions.none(),
      )
      return

    if string.strip().casefold() == "announce":
      from cogs.commands.owner_help import OwnerHelpView
      await ctx.reply(
        view=OwnerHelpView(ctx.author.id, prefix=ctx.prefix or ">", initial_command="announce"),
        allowed_mentions=discord.AllowedMentions.none(),
      )
      return

    cmds = (str(cmd) for cmd in self.context.bot.walk_commands())
    matches = get_close_matches(string, cmds)

    embed = CV2Embed(
        title=f"{BotName} Helper",
        description=f">>> **Ops! Command not found with the name** `{string}`.",
        color=0xFF0000
    )

    await ctx.reply(view=embed, mention_author=True)

  async def send_bot_help(self, mapping):
    ctx = self.context
    check_ignore = await ignore_check().predicate(ctx)
    check_blacklist = await blacklist_check().predicate(ctx)

    if not check_blacklist:
      return

    if not check_ignore:
      await self.send_ignore_message(ctx, "command")
      return

    # Show loading message
    loading_embed = CV2(f"{LOADINGRED} Loading help Menu...")
    loading_msg = await ctx.reply(view=loading_embed)

    # Wait 2 seconds
    await asyncio.sleep(2)

    # Delete loading message
    with suppress(discord.NotFound):
      await loading_msg.delete()

    if self.context.guild is not None:
      data = await getConfig(self.context.guild.id)
      prefix = data.get("prefix", ">")
      prefix_label = "Server Prefix"
    else:
      prefix = self.context.prefix or ">"
      prefix_label = "Prefix Used"
    filtered = await self.filter_commands(self.context.bot.walk_commands(), sort=True)
    default_prefixes = ", ".join(f"`{item}`" for item in DEFAULT_PREFIXES)

    embed = CV2Embed(
        description=(
         f"**{ARROWRED} __Start {BotName} Today__**\n"        
         f"**{ZARROW} Antinuke status:** `{prefix}antinuke` · **setup:** `{prefix}antinuke enable`\n"
         f"**{ZARROW} {prefix_label}:** `{prefix}`\n"
         f"**Default Prefixes:** {default_prefixes} (also accepted in servers and DMs).\n"
         f"**How to use:** Prefix commands start with `{prefix}` (example: `{prefix}avatar`); use `{prefix}help <command>` for details.\n"
         f"**Owner Commands:** `{prefix}help owner-tools` (public reference; each command enforces its listed permissions).\n"
         f"**Custom Prefix:** `{prefix}setprefix <prefix>` (Administrator required).\n"
         f"**{ZARROW} Total Commands:** `{len(set(self.context.bot.walk_commands()))}`\n"),         
        color=0xFF0000)
    
    embed.add_field(
        name=f"{ZCLOUD} Main Features",
        value=f">>> \n {ZSAFE} `»` Security\n" 
              f" {ZBOT} `»` Automoderation\n"
              f" {ZWRENCH} `»` Utility\n" 
              f" {MUSIC} `»` Music\n"
              f" {WIFI} `»` Autoreact & responder\n"
              f" {SWORD} `»` Moderation\n"
              f" {ZPEOPLE} `»` Autorole & Invc\n"
              f" {ZROCKET} `»` Fun\n"
              f" {GAMES} `»` Games\n" 
              f" {ZBAN} `»` Ignore Channels\n"
              f" {WIFI} `»` Server\n"
              f" {ZUNMUTE} `»` Voice\n"
              f" {SEED} `»` Welcomer\n"  
              f" {ZTADA} `»` Giveaway\n"
              f" {TICKET} `»` Ticket {NEW}\n"
              f" {ZPEOPLE} `»` Invite Tracker {NEW}\n"
              f" {PREMIUM} `»` Premium {NEW}\n"
    )
    
    embed.add_field(
        name=f" {ZMODULE} Extra Features",
        value=f">>> \n {CAST} `»` Advance Logging\n"
              f" {STAR} `»` Vanityroles\n"
              f" {ZCOUNTING} `»` Counting {NEW}\n"
              f" {SYSTEM} `»` J2C {NEW}\n"
              f" {ZAI} `»` AI {NEW}\n"
              f" {BOOST} `»` Boost {NEW}\n"
              f" {LEVEL_UP} `»` Leveling {NEW}\n"
              f" {PIN} `»` Sticky {NEW}\n"
              f" {THUNDER} `»` Verification {NEW}\n"
              f" {LOCK} `»` Encryption {NEW}\n" 
              f" {MINECRAFT} `»` Minecraft {NEW}\n"
              f" {MESSAGE} `»` Joindm {NEW}\n"
              f" {ZCIRCLE} `»` Birthday {NEW}\n"
              f" {ZCIRCLE_ALT1} `»` Customrole\n"           
    )

    embed.set_footer(
      text=f"Requested By {self.context.author} | [Support](https://discord.gg/hp3Z8GZeef)",
    )
    
    view = vhelp.View(mapping=mapping, ctx=self.context, homeembed=embed, ui=2)
    await ctx.reply(view=view)

  async def send_command_help(self, command):
    ctx = self.context
    check_ignore = await ignore_check().predicate(ctx)
    check_blacklist = await blacklist_check().predicate(ctx)

    if not check_blacklist:
      return

    if not check_ignore:
      await self.send_ignore_message(ctx, "command")
      return

    from cogs.commands.owner_help import OwnerHelpView, owner_help_key
    owner_doc_key = owner_help_key(getattr(command, "qualified_name", ""))
    if owner_doc_key:
      await ctx.reply(
        view=OwnerHelpView(
          ctx.author.id,
          prefix=ctx.prefix or ">",
          initial_command=owner_doc_key,
        ),
        mention_author=False,
        allowed_mentions=discord.AllowedMentions.none(),
      )
      return

    help_text = (command.help or "").strip() or (command.description or "").strip()
    xypher = f">>> {help_text or 'No help found for this command.'}"
    embed = CV2Embed(
        title=format_command_title(command),
        description=xypher,
        color=color)
    alias = ' & '.join(command.aliases)

    embed.add_field(name="**Alt cmd**",
                      value=f"```{alias}```" if command.aliases else "No Alt cmd",
                      inline=False)
    usage = format_command_usage(command, getattr(self.context, "prefix", None))
    embed.add_field(name="**Usage**",
                      value=f"```{usage}```\n")
    embed.set_footer(text="<[] = optional | < > = required • Use Prefix Before Commands.")
    await self.context.reply(view=embed, mention_author=False)

  def get_command_signature(self, command: commands.Command) -> str:
    parent = command.full_parent_name
    if len(command.aliases) > 0:
      aliases = ' | '.join(command.aliases)
      fmt = f'[{command.name} | {aliases}]'
      if parent:
        fmt = f'{parent}'
      alias = f'[{command.name} | {aliases}]'
    else:
      alias = command.name if not parent else f'{parent} {command.name}'
    return f'{alias} {command.signature}'

  def common_command_formatting(self, embed_like, command):
    embed_like.title = self.get_command_signature(command)
    if command.description:
      embed_like.description = f'{command.description}\n\n{command.help}'
    else:
      embed_like.description = command.help or 'No help found...'

  async def send_group_help(self, group):
    ctx = self.context
    check_ignore = await ignore_check().predicate(ctx)
    check_blacklist = await blacklist_check().predicate(ctx)

    if not check_blacklist:
      return

    if not check_ignore:
      await self.send_ignore_message(ctx, "command")
      return

    entries = [
        (
            f"`{self.context.prefix}{cmd.qualified_name}`\n",
            f"{cmd.short_doc if cmd.short_doc else ''}\n\u200b"
        )
        for cmd in group.commands
      ]

    count = len(group.commands)

    embeds = FieldPagePaginator(
      entries=entries,
      title=f"{group.qualified_name.title()} [{count}]",
      description="< > Duty | [ ] Optional\n",
      per_page=4
    ).get_pages()   
    
    paginator = Paginator(ctx, embeds)
    await paginator.paginate()

  async def send_cog_help(self, cog):
    ctx = self.context
    check_ignore = await ignore_check().predicate(ctx)
    check_blacklist = await blacklist_check().predicate(ctx)

    if not check_blacklist:
      return

    if not check_ignore:
      await self.send_ignore_message(ctx, "command")
      return

    # Owner-facing tools share a single reference card so owner permissions,
    # current command names, and API limitations stay visible in one place.
    qualified_name = getattr(cog, "qualified_name", "").lower()
    if qualified_name in ("owner", "noprefix", "global", "dmall", "namestyle"):
      from cogs.commands.owner_help import OwnerHelpView
      initial = {
        "noprefix": "np",
        "dmall": "dmall",
        "namestyle": "namestyle",
      }.get(qualified_name, "overview")
      await ctx.reply(
        view=OwnerHelpView(ctx.author.id, prefix=ctx.prefix or ">", initial_command=initial),
        allowed_mentions=discord.AllowedMentions.none(),
      )
      return

    # Interactive feature guides use the same detailed CV2 card style.
    if qualified_name in ("premium", "_premium"):
      from cogs.commands.premium import PremiumHelpView
      view = PremiumHelpView(ctx.author.id)
      msg = await ctx.reply(embed=view.build_overview_embed(), view=view)
      view.message = msg
      return

    if qualified_name in ("antinuke", "_antinuke", "security commands"):
      from cogs.commands.antinuke_help import AntinukeHelpView
      await ctx.reply(
        view=AntinukeHelpView(ctx.author.id, prefix=ctx.prefix or ">"),
        allowed_mentions=discord.AllowedMentions.none(),
      )
      return

    entries = [(
      f"> `{self.context.prefix}{cmd.qualified_name}`",
      f"-# Description : {cmd.short_doc if cmd.short_doc else ''}"
      f"\n\u200b",
    ) for cmd in cog.get_commands()]
    paginator = Paginator(source=FieldPagePaginator(
      entries=entries,
      title=f"{BRAND_NAME}'s {cog.qualified_name.title()} ({len(cog.get_commands())})",
      description="`<..> Required | [..] Optional`\n\n",
      color=0xFF0000,
      per_page=4),
                          ctx=self.context)
    await paginator.paginate()


class Help(Cog, name="help"):

  def __init__(self, client: xypher):
    self._original_help_command = client.help_command
    attributes = {
      'name': "help",
      'aliases': ['h'],
      'cooldown': commands.CooldownMapping.from_cooldown(1, 5, commands.BucketType.user),
      'help': 'Shows help about bot, a command, or a category'
    }
    client.help_command = HelpCommand(command_attrs=attributes)
    client.help_command.cog = self

  async def cog_unload(self):
    self.help_command = self._original_help_command