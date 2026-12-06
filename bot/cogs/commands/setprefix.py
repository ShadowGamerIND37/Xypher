"""Guild custom-prefix command and validation helpers."""

from __future__ import annotations

import discord
from discord.ext import commands

from utils.cv2 import CV2
from utils.emoji import CROSS, TICK
from utils.prefixes import DEFAULT_PREFIXES

MAX_PREFIX_LENGTH = 5


async def load_prefix_config(guild_id: int) -> dict:
    from utils.Tools import getConfig

    return await getConfig(guild_id)


async def store_prefix_config(guild_id: int, prefix: str) -> None:
    from utils.Tools import updateConfig

    await updateConfig(guild_id, {"prefix": prefix})


def validate_prefix(value: str) -> tuple[str | None, str | None]:
    """Normalize a prefix and return (prefix, error). Prefixes must be 1-5 non-space chars."""
    prefix = (value or "").strip()
    if not prefix:
        return None, "The prefix cannot be empty."
    if any(char.isspace() for char in prefix):
        return None, "A prefix cannot contain spaces or other whitespace."
    if len(prefix) > MAX_PREFIX_LENGTH:
        return None, f"A prefix can be at most {MAX_PREFIX_LENGTH} characters long."
    return prefix, None


class SetPrefix(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @commands.command(
        name="setprefix",
        description="Set this server's custom command prefix.",
        help="Custom Prefix: `setprefix <prefix>` (Administrator required).",
    )
    @commands.guild_only()
    @commands.has_guild_permissions(administrator=True)
    async def setprefix(self, ctx: commands.Context, *, prefix: str) -> None:
        """Persist the server prefix used by Xypher's message-command parser."""
        normalized, error = validate_prefix(prefix)
        if error:
            await ctx.send(view=CV2(f"{CROSS} Invalid Prefix", error))
            return

        config = await load_prefix_config(ctx.guild.id)
        previous = config.get("prefix", ">")
        await store_prefix_config(ctx.guild.id, normalized)
        default_prefixes = ", ".join(f"`{item}`" for item in DEFAULT_PREFIXES)
        await ctx.send(
            view=CV2(
                f"{TICK} Server Prefix Updated",
                f"The configured prefix for **{ctx.guild.name}** is now `{normalized}`.\n"
                f"Previous configured prefix: `{previous}`. Built-in prefixes {default_prefixes} remain accepted.",
            )
        )


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(SetPrefix(bot))
