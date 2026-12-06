"""Help-menu category for Bot Owner tools and their prefix-based usage."""

from __future__ import annotations

from discord.ext import commands

from utils.emoji import XYPHER_OWNER


class _owner(commands.Cog):
    """A help-only category; executable commands keep their existing cogs/checks."""

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    def help_custom(self) -> tuple[str, str, str]:
        return (
            XYPHER_OWNER,
            "Owner Commands",
            "Bot-owner utilities, No-Prefix management, and global maintenance.",
        )

    def help_entries(self, prefix: str) -> list[tuple[str, str]]:
        prefix = prefix or ">"
        return [
            (
                "Open the interactive owner guide",
                f"Use `{prefix}help owner-tools` to browse command details, examples, and required permissions.",
            ),
            (
                "No-Prefix management",
                f"`{prefix}np status [user]` · `{prefix}np add global <user> [duration]` · "
                f"`{prefix}np add guild <user> [duration]` · `{prefix}np reset`\n"
                "Grant management needs Bot Owner or configured No-Prefix staff access; reset is Bot Owner only.",
            ),
            (
                "Bot name style",
                f"`{prefix}namestyle` · `{prefix}namestyle font <name>` · "
                f"`{prefix}namestyle effect <name>` · `{prefix}namestyle color <colour>`\n"
                "Name-style operations are Bot Owner only.",
            ),
            (
                "Owner administration",
                f"`{prefix}reload` · `{prefix}sync` · `{prefix}owners` · `{prefix}slist` · "
                f"`{prefix}getinvite <server>` · `{prefix}ownerban <user_id>` · `{prefix}ownerunban <user_id>`\n"
                "These commands are Bot Owner only; some also require guild permissions.",
            ),
            (
                "Global messaging",
                f"`{prefix}dm <user> <message>` · `{prefix}dmall <message>` · "
                f"`{prefix}dmallstats` · `{prefix}dmallstop`\n"
                "Global broadcasts are Bot Owner only and include confirmation/stop controls.",
            ),
        ]
