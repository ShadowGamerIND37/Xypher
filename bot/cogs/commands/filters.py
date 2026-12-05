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

"""
Xypher Audio Filters Cog — Upgraded with Groove Music's full 14-preset
Lavalink filter suite + interactive Components V2 selector.
"""

from __future__ import annotations

from typing import Dict, List, Optional, Tuple, Union

import discord
from discord import app_commands, ui
from discord.ext import commands
import wavelink

from utils.Tools import blacklist_check, ignore_check
from utils.cv2 import CV2, build_container
from utils.emoji import (
    CHECKMARK as CHECK_MARK,
    CROSS,
    DELETE_ALT1,
    MUSIC_ALT1 as MUSIC,
    TADAA as SPARKLES,
    WARNING,
    ZARROW,
    ZSETTINGS,
)

# Preset metadata: key -> (Display Label, Description)
FILTER_PRESETS: Dict[str, Tuple[str, str]] = {
    "clear": ("Reset Filters", "Clear all active audio filters"),
    "8d": ("8D Audio", "Immersive 360-degree rotating stereo audio"),
    "bassboost": ("BassBoost", "Punchy balanced bass enhancement"),
    "deepbass": ("Deep Bass", "Heavy sub-bass & warm low-end boost"),
    "trebleboost": ("Treble Boost", "Crisp high frequencies & vocals"),
    "nightcore": ("NightCore", "Faster tempo & higher pitch energy"),
    "daycore": ("Daycore", "Relaxed slower tempo & lower pitch"),
    "slowed": ("Slowed + Reverb", "Dreamy slowed tempo with smooth reverb"),
    "vaporwave": ("Vaporwave", "Retro slowed aesthetic with subtle tremolo"),
    "chipmunk": ("Chipmunk", "Playful high-pitched vocal effect"),
    "karaoke": ("Karaoke", "Reduces vocals for sing-along sessions"),
    "soft": ("Soft", "Gentle low-pass smoothing for chill listening"),
    "china": ("China", "Stylized pitched timescale effect"),
    "vibrato": ("Vibrato", "Oscillating pitch modulation"),
    "tremolo": ("Tremolo", "Rhythmic volume oscillation"),
    "rotation": ("Rotation", "Fast stereo channel rotation"),
    "distortion": ("Distortion", "Edgy distorted audio effect"),
    "channelmix": ("Channel Mix", "Blended mono/stereo channel mix"),
}


def build_wavelink_filters(preset: str) -> wavelink.Filters:
    """Construct a wavelink.Filters object for any supported preset key."""
    key = (preset or "clear").strip().lower().replace(" ", "").replace("+", "")
    alias_map = {
        "reset": "clear",
        "off": "clear",
        "none": "clear",
        "8daudio": "8d",
        "bass": "bassboost",
        "slowedreverb": "slowed",
        "slow": "slowed",
        "treble": "trebleboost",
    }
    key = alias_map.get(key, key)

    filters = wavelink.Filters()
    if key == "clear":
        return filters

    if key == "8d":
        filters.rotation.set(rotation_hz=0.2)
    elif key == "bassboost":
        filters.equalizer.set(
            bands=[
                {"band": 0, "gain": 0.2},
                {"band": 1, "gain": 0.15},
                {"band": 2, "gain": 0.1},
                {"band": 3, "gain": 0.05},
                {"band": 4, "gain": 0.0},
                {"band": 5, "gain": -0.05},
                {"band": 6, "gain": -0.1},
                {"band": 7, "gain": -0.1},
                {"band": 8, "gain": -0.1},
                {"band": 9, "gain": -0.1},
                {"band": 10, "gain": -0.1},
                {"band": 11, "gain": -0.1},
                {"band": 12, "gain": -0.1},
                {"band": 13, "gain": -0.1},
                {"band": 14, "gain": -0.1},
            ]
        )
    elif key == "deepbass":
        filters.equalizer.set(
            bands=[
                {"band": 0, "gain": 0.6},
                {"band": 1, "gain": 0.67},
                {"band": 2, "gain": 0.67},
                {"band": 3, "gain": 0.0},
                {"band": 4, "gain": -0.5},
                {"band": 5, "gain": 0.15},
                {"band": 6, "gain": -0.45},
                {"band": 7, "gain": 0.23},
                {"band": 8, "gain": 0.35},
                {"band": 9, "gain": 0.45},
                {"band": 10, "gain": 0.55},
                {"band": 11, "gain": 0.6},
                {"band": 12, "gain": 0.55},
                {"band": 13, "gain": 0.0},
            ]
        )
    elif key == "trebleboost":
        filters.equalizer.set(
            bands=[
                {"band": 0, "gain": -0.25},
                {"band": 1, "gain": -0.25},
                {"band": 2, "gain": -0.25},
                {"band": 3, "gain": -0.25},
                {"band": 4, "gain": -0.15},
                {"band": 5, "gain": 0.0},
                {"band": 6, "gain": 0.25},
                {"band": 7, "gain": 0.35},
                {"band": 8, "gain": 0.45},
                {"band": 9, "gain": 0.55},
                {"band": 10, "gain": 0.65},
                {"band": 11, "gain": 0.75},
                {"band": 12, "gain": 0.75},
                {"band": 13, "gain": 0.75},
                {"band": 14, "gain": 0.75},
            ]
        )
    elif key == "nightcore":
        filters.timescale.set(pitch=1.2, speed=1.2, rate=1.0)
    elif key == "daycore":
        filters.timescale.set(pitch=0.85, speed=0.85, rate=1.0)
    elif key == "slowed":
        filters.timescale.set(speed=0.85, pitch=0.85, rate=1.0)
        filters.low_pass.set(smoothing=20.0)
        filters.equalizer.set(
            bands=[
                {"band": 0, "gain": 0.15},
                {"band": 1, "gain": 0.1},
                {"band": 2, "gain": 0.05},
            ]
        )
    elif key == "vaporwave":
        filters.timescale.set(speed=0.85, pitch=0.8, rate=1.0)
        filters.tremolo.set(depth=0.3, frequency=14.0)
        filters.equalizer.set(bands=[{"band": 0, "gain": 0.3}, {"band": 1, "gain": 0.3}])
    elif key == "chipmunk":
        filters.timescale.set(speed=1.05, pitch=1.35, rate=1.25)
    elif key == "karaoke":
        filters.karaoke.set(level=1.0, mono_level=1.0, filter_band=220.0, filter_width=100.0)
    elif key == "soft":
        filters.low_pass.set(smoothing=20.0)
    elif key == "china":
        filters.timescale.set(speed=0.75, pitch=1.25, rate=1.25)
    elif key == "vibrato":
        filters.vibrato.set(depth=0.75, frequency=4.0)
    elif key == "tremolo":
        filters.tremolo.set(depth=0.5, frequency=14.0)
    elif key == "rotation":
        filters.rotation.set(rotation_hz=5.0)
    elif key == "distortion":
        filters.distortion.set(
            sin_offset=0.0,
            sin_scale=1.0,
            cos_offset=0.0,
            cos_scale=1.0,
            tan_offset=0.0,
            tan_scale=1.0,
            offset=0.0,
            scale=1.0,
        )
    elif key == "channelmix":
        filters.channel_mix.set(
            left_to_left=0.5,
            left_to_right=0.5,
            right_to_left=0.5,
            right_to_right=0.5,
        )
    else:
        raise ValueError(f"Unknown filter preset: {preset}")

    return filters


class GrooveFilterView(ui.LayoutView):
    """Interactive Components V2 18-preset audio filter menu (Groove Music style)."""

    def __init__(self, cog: "FilterCog", ctx: commands.Context, current_filter: str) -> None:
        super().__init__(timeout=90)
        self.cog = cog
        self.ctx = ctx
        self.author_id = ctx.author.id
        self.current_filter = current_filter

        options: List[discord.SelectOption] = []
        for key, (label, desc) in FILTER_PRESETS.items():
            options.append(
                discord.SelectOption(
                    label=label,
                    value=key,
                    description=desc[:100],
                    default=(key == current_filter),
                )
            )

        self.select_menu = ui.Select(
            placeholder="Select an audio filter preset...",
            options=options[:25],
        )
        self.select_menu.callback = self._on_select

        reset_btn = ui.Button(label="Reset Filters", style=discord.ButtonStyle.danger, emoji=DELETE_ALT1)
        reset_btn.callback = self._on_reset

        display_active = FILTER_PRESETS.get(current_filter, ("None", ""))[0] if current_filter != "None" else "None"
        container = build_container(
            ui.TextDisplay(f"### {ZSETTINGS} Audio Filter Studio"),
            ui.TextDisplay(
                f"{ZARROW} **Active Filter:** `{display_active}`\n"
                f"{ZARROW} Choose from **18 studio presets** below to transform playback in real time."
            ),
            ui.Separator(visible=True),
            ui.ActionRow(self.select_menu),
            ui.ActionRow(reset_btn),
            accent_color=0x5865F2,
        )
        self.add_item(container)

    async def _guard(self, interaction: discord.Interaction) -> Optional[wavelink.Player]:
        if interaction.user.id != self.author_id:
            await interaction.response.send_message(
                view=CV2(f"{CROSS} Only {self.ctx.author.mention} can control this menu."),
                ephemeral=True,
            )
            return None
        player: Optional[wavelink.Player] = self.ctx.guild.voice_client if self.ctx.guild else None  # type: ignore[assignment]
        if not player or not player.playing:
            await interaction.response.send_message(
                view=CV2(f"{WARNING} Nothing is currently playing."),
                ephemeral=True,
            )
            return None
        if not interaction.user.voice or interaction.user.voice.channel != player.channel:  # type: ignore[union-attr]
            await interaction.response.send_message(
                view=CV2(f"{CROSS} You must be in the same voice channel as me."),
                ephemeral=True,
            )
            return None
        return player

    async def _on_select(self, interaction: discord.Interaction) -> None:
        player = await self._guard(interaction)
        if not player:
            return
        selected = self.select_menu.values[0]
        await interaction.response.defer()
        label = await self.cog.set_guild_filter(self.ctx.guild.id, player, selected)
        await interaction.edit_original_response(
            view=CV2(
                f"{SPARKLES} Filter Updated",
                f"{CHECK_MARK} Applied **{label}** to the player."
                if selected != "clear"
                else f"{CHECK_MARK} All audio filters have been cleared.",
            )
        )
        self.stop()

    async def _on_reset(self, interaction: discord.Interaction) -> None:
        player = await self._guard(interaction)
        if not player:
            return
        await interaction.response.defer()
        await self.cog.set_guild_filter(self.ctx.guild.id, player, "clear")
        await interaction.edit_original_response(
            view=CV2(f"{CHECK_MARK} Filters Cleared", "All audio filters have been reset to default.")
        )
        self.stop()


class FilterCog(commands.Cog):
    """Studio audio filters for Lavalink/Wavelink players."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.active_filters: Dict[int, str] = {}

    async def set_guild_filter(self, guild_id: int, player: wavelink.Player, preset: str) -> str:
        filters = build_wavelink_filters(preset)
        await player.set_filters(filters)
        key = preset.strip().lower()
        if key in ("clear", "reset", "off", "none"):
            self.active_filters.pop(guild_id, None)
            return "Reset Filters"
        self.active_filters[guild_id] = key
        return FILTER_PRESETS.get(key, (preset.title(), ""))[0]

    async def apply_filter(self, ctx: commands.Context, filter_name: str):
        player: Union[wavelink.Player, None] = ctx.voice_client  # type: ignore[assignment]
        if not player or not player.playing:
            await ctx.send(view=CV2(f"{WARNING} I'm not playing anything right now."))
            return

        if ctx.author.voice is None or ctx.author.voice.channel != player.channel:
            await ctx.send(view=CV2(f"{CROSS} You need to be in the same voice channel as me."))
            return

        # Premium perk: advanced music filters (Server OR User Premium); clearing is always free
        if filter_name.strip().lower() not in ("clear", "reset", "off", "none"):
            try:
                from utils.premium_db import get_limit
                from utils.premium_tasks import build_perk_limit_embed
                if not await get_limit(ctx.guild.id, "music_filters", user_id=ctx.author.id):
                    await ctx.send(
                        embed=build_perk_limit_embed("Advanced Audio Filters", "Disabled", "Enabled (Server or User Premium)")
                    )
                    return
            except Exception:
                pass

        try:
            label = await self.set_guild_filter(ctx.guild.id, player, filter_name)
        except ValueError:
            valid = ", ".join(f"`{k}`" for k in FILTER_PRESETS.keys())
            await ctx.send(view=CV2(f"{CROSS} Unknown Filter", f"Available presets:\n{valid}"))
            return

        if filter_name.strip().lower() in ("clear", "reset", "off", "none"):
            await ctx.send(view=CV2(f"{CHECK_MARK} Filters Disabled", "All audio filters have been reset."))
        else:
            await ctx.send(view=CV2(f"{SPARKLES} Filter Enabled", f"Audio filter set to **{label}**."))

    @commands.hybrid_group(
        name="filter",
        aliases=["filters", "eq"],
        invoke_without_command=True,
        help="Open the interactive audio filter menu or apply a filter preset directly.",
    )
    @app_commands.describe(preset="Optional filter preset name (e.g. bassboost, nightcore, 8d, slowed, clear)")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def filter(self, ctx: commands.Context, preset: Optional[str] = None):
        if preset:
            await self.apply_filter(ctx, preset)
            return

        player: Union[wavelink.Player, None] = ctx.voice_client  # type: ignore[assignment]
        if not player or not player.playing:
            await ctx.send(view=CV2(f"{WARNING} Play a song first to apply audio filters."))
            return
        if ctx.author.voice is None or ctx.author.voice.channel != player.channel:
            await ctx.send(view=CV2(f"{CROSS} You need to be in the same voice channel as me."))
            return

        current = self.active_filters.get(ctx.guild.id, "None")
        await ctx.send(view=GrooveFilterView(self, ctx, current))

    @filter.command(help="Open the interactive filter selector or apply a specific preset.")
    @app_commands.describe(preset="Optional filter preset to apply immediately")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def enable(self, ctx: commands.Context, preset: Optional[str] = None):
        if preset:
            await self.apply_filter(ctx, preset)
            return

        player: Union[wavelink.Player, None] = ctx.voice_client  # type: ignore[assignment]
        if not player or not player.playing:
            await ctx.send(view=CV2(f"{WARNING} I'm not playing anything right now."))
            return

        if ctx.author.voice is None or ctx.author.voice.channel != player.channel:
            await ctx.send(view=CV2(f"{CROSS} You need to be in the same voice channel as me."))
            return

        current = self.active_filters.get(ctx.guild.id, "None")
        await ctx.send(view=GrooveFilterView(self, ctx, current))

    @filter.command(help="Disable all active audio filters.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def disable(self, ctx: commands.Context):
        await self.apply_filter(ctx, "clear")


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(FilterCog(bot))
