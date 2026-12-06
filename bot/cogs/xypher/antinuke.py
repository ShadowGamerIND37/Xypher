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
from discord.ext import commands

from utils.emoji import TICK, ZPEOPLE, ZSAFE, ZWARNING


class _antinuke(commands.Cog):
    """Help-category entry for Antinuke and its related server protections."""

    def __init__(self, bot):
        self.bot = bot

    def help_custom(self):
        return ZSAFE, "Security Commands", "Core and advanced Antinuke controls"

    @commands.group(
        help=(
            f"{TICK} Core `antinuke enable`/`disable` is free. Customizing individual "
            "protection switches requires active Server Premium.\n\n"
            f"{ZWARNING} Risk scanning is not implemented yet: there is no "
            "`antinuke risks` command, and setup does not post a risk report.\n\n"
            f"{ZPEOPLE} `whitelist <member>` opens an action-filter selector. Only "
            "members are supported; role whitelist is not implemented. `whitelisted` "
            "lists members, `unwhitelist <member>` removes one, and `whitelistreset` "
            "removes all Antinuke whitelist entries. This is separate from Automod's "
            "role/channel whitelist.\n\n"
            "ExtraOS is managed only by the server owner and grants configuration "
            "access, not event-protection immunity. `/antinuke logs [channel]` sets "
            "the private alert channel, and `/antinuke notify <true|false>` controls "
            "owner DM alerts."
        ),
        description="Antinuke configuration, member-only whitelist filters, and feature scope.",
    )
    async def __Antinuke__(self, ctx: commands.Context):
        """Show Antinuke category help."""
        return
