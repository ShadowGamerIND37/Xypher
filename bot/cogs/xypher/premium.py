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

from discord.ext import commands
from utils.emoji import PREMIUM


class _premium(commands.Cog):
    """Help category metadata for Xypher Premium commands."""

    def __init__(self, bot):
        self.bot = bot

    def help_custom(self):
        emoji = PREMIUM
        label = "Premium"
        description = "Server & User Premium slots, perks & profile"
        return emoji, label, description

    @commands.group()
    async def __Premium__(self, ctx: commands.Context):
        """`premium` , `premium perks` , `premium profile` , `premium redeem` , `premium activate` , `premium check` , `premium add` , `premium create` , `premium grant` , `premium guilds` , `premium users` , `premium remove` , `premium noprefix` , `premium help`"""
