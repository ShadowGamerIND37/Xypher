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
from utils.emoji import TICK
from utils.cv2 import create_error_box, create_success_box
from discord.ext import commands
from utils.Tools import * # Assuming these decorators exist as provided

class Kick(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        # Color is set to Red (255, 0, 0) as requested
        self.color = discord.Color.from_rgb(255, 0, 0)

    @commands.hybrid_command(
        name="kick",
        help="Kicks a member from the server.",
        usage="kick <member> [reason]",
        aliases=["kickmember"])
    @blacklist_check()
    @ignore_check()
    @top_check()
    @commands.has_permissions(kick_members=True)
    @commands.bot_has_permissions(kick_members=True)
    @commands.guild_only()
    async def kick_command(self, ctx, member: discord.Member, *, reason: str = None):
        """Kicks a member from the server with an optional reason."""
        reason = reason or "No reason provided"

        # --- Hierarchy and permission checks ---
        if member == ctx.author:
            return await ctx.send(view=create_error_box("Kick denied", "You cannot kick yourself."))

        if member == self.bot.user:
            return await ctx.send(view=create_error_box("Kick denied", "You cannot kick the bot."))

        if ctx.author.top_role <= member.top_role and ctx.guild.owner != ctx.author:
            return await ctx.send(view=create_error_box("Kick denied", "Your top role must be higher than the member's role."))

        if ctx.guild.me.top_role <= member.top_role:
            return await ctx.send(view=create_error_box("Kick unavailable", "The bot's top role must be higher than the member's role."))

        # --- Attempt to DM the user ---
        try:
            dm_message = f"You have been kicked from **{ctx.guild.name}**. Reason: {reason}"
            await member.send(dm_message)
        except (discord.Forbidden, discord.HTTPException):
            # Fails silently if the user has DMs closed or an error occurs
            pass

        # --- Kick the member ---
        await member.kick(reason=f"Action by {ctx.author.name} | Reason: {reason}")
        
        await ctx.send(
            view=create_success_box(
                f"{TICK} Successfully Kicked {member.display_name}",
                f"{member.mention} has been removed from the server.",
                sections=[f"**Reason:** {reason}", f"**Moderator:** {ctx.author.mention}"],
                accent_color=0x57F287,
            )
        )

# Function to add the cog to your bot
async def setup(bot):
    await bot.add_cog(Kick(bot))
