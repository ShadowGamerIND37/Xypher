"""Interactive Antinuke help cards, styled like the Premium help menu."""

from __future__ import annotations

from typing import Any, Dict

import discord
from discord.ui import ActionRow, Button, LayoutView, Separator, Select, TextDisplay

from utils.config import SUPPORT_SERVER_URL, VERSION
from utils.cv2 import build_container
from utils.emoji import (
    CROSS,
    HOME,
    LOCK,
    ZARROW,
    ZBAN,
    ZPEOPLE,
    ZSAFE,
    ZSETTINGS,
)


ANTINUKE_HELP_ORDER = [
    "help",
    "status",
    "setup",
    "protections",
    "protection",
    "logs",
    "notify",
    "extraos",
    "whitelist",
    "unwhitelist",
    "whitelisted",
    "whitelistreset",
]

ANTINUKE_HELP_DOCS: Dict[str, Dict[str, Any]] = {
    "help": {
        "title": "antinuke help",
        "short": "Open this interactive Antinuke command guide.",
        "description": "Open the command picker for status, protection controls, ExtraOS, and Antinuke whitelist commands. The guide notes features that are not implemented so it does not imply screenshot-only behavior is available.",
        "usage": "`{prefix}antinuke help` or `/antinuke help`",
        "aliases": "None",
        "permission": "Available to server members",
        "examples": ["`{prefix}antinuke help`", "`/antinuke help`"],
        "emoji": ZSAFE,
    },
    "overview": {
        "title": "Antinuke Guide",
        "short": "Free core protection, Server Premium controls, and whitelist guidance.",
        "description": "The Antinuke catalog contains 51 protections grouped into Core and Advanced. Core enable/disable is free for every guild, including Server-Premium guilds. Active Server Premium keeps those free core protections and adds per-protection switches; without it, customization is locked and all protections use the legacy default-on behavior. A new Server-Premium configuration starts with the 28-on reference defaults. Individual User Premium does not count. Use `/antinuke logs` for a private enforcement-log channel and `/antinuke notify` for owner DMs. ExtraOS grants configuration access, not event immunity. The risk scan is not implemented. The Antinuke whitelist supports members and action filters, not roles.",
        "usage": "`{prefix}antinuke` · `{prefix}antinuke help` · `/antinuke status`",
        "aliases": "`antiwizz`, `anti` (prefix)",
        "permission": "View status/help: anyone; change settings: Antinuke operator access",
        "examples": ["`{prefix}antinuke help`", "`/antinuke enable`", "`/antinuke protections`"],
        "emoji": ZSAFE,
    },
    "status": {
        "title": "antinuke status",
        "short": "View core protection, Server Premium, and ExtraOS status.",
        "description": "Shows whether Antinuke is on, the enabled count, and all 51 protection switches in their Core and Advanced groups. Authorized operators can also see the ExtraOS delegate list and configured alert destinations. Per-protection customization requires active Server Premium; User Premium does not unlock guild settings.",
        "usage": "`{prefix}antinuke` or `/antinuke status`",
        "aliases": "`antiwizz`, `anti` (prefix)",
        "permission": "None to view; Antinuke operator access to change settings",
        "examples": ["`{prefix}antinuke`", "`/antinuke status`"],
        "emoji": ZSAFE,
    },
    "setup": {
        "title": "antinuke enable",
        "short": "Enable the free core protection set; setup does not run a risk scan.",
        "description": "Creates or reuses Xypher's protection role and enables Antinuke. The status UI lists all 51 protections in Core and Advanced groups and reports this guild's effective defaults. The risk scan is not implemented.",
        "usage": "`{prefix}antinuke enable` or `/antinuke enable`",
        "aliases": "None",
        "permission": "Server owner, legacy Extra Owner, or authorized ExtraOS delegate; Xypher needs Administrator",
        "examples": ["`{prefix}antinuke enable`", "`/antinuke enable`"],
        "emoji": ZSETTINGS,
    },
    "protections": {
        "title": "antinuke protections",
        "short": "Review core status and every event protection switch.",
        "description": "Lists all 51 protections, grouped into Core and Advanced, with the effective On/Off state and total enabled count. Free guilds retain default-on behavior. Server Premium keeps those core features and allows per-protection customization; individual User Premium does not count.",
        "usage": "`{prefix}antinuke protections` or `/antinuke protections`",
        "aliases": "None",
        "permission": "Server owner, legacy Extra Owner, or authorized ExtraOS delegate",
        "examples": ["`{prefix}antinuke protections`", "`/antinuke protections`"],
        "emoji": ZBAN,
    },
    "protection": {
        "title": "antinuke protection",
        "short": "Turn one of 51 Core or Advanced protections on or off.",
        "description": "Customizes one protection using searchable autocomplete. Discord shows at most 25 suggestions at once, so type part of a name to filter the full 51-item catalog; `/antinuke protections` lists every switch. Saved overrides are suspended while the guild's Server Premium is inactive.",
        "usage": "`{prefix}antinuke protection <protection> <true|false>` or `/antinuke protection`",
        "aliases": "None",
        "permission": "Active Server Premium and Antinuke operator access",
        "examples": [
            "`{prefix}antinuke protection anti_ban false`",
            "`/antinuke protection protection:anti_ban enabled:false`",
        ],
        "emoji": LOCK,
    },
    "logs": {
        "title": "antinuke logs",
        "short": "Set or disable the private Antinuke log channel.",
        "description": "Route Antinuke enforcement alerts to a private text channel. Supply a channel to enable logging or omit it to disable channel logs. Xypher needs View Channel, Send Messages, and Embed Links in the selected channel.",
        "usage": "`{prefix}antinuke logs [#channel]` or `/antinuke logs [channel]`",
        "aliases": "None",
        "permission": "Server owner, legacy Extra Owner, or authorized ExtraOS delegate",
        "examples": [
            "`{prefix}antinuke logs #security-logs`",
            "`/antinuke logs channel:#security-logs`",
            "`/antinuke logs` to disable channel logging",
        ],
        "emoji": ZSETTINGS,
    },
    "notify": {
        "title": "antinuke notify",
        "short": "Enable or disable direct-message alerts to the server owner.",
        "description": "Choose whether Antinuke enforcement alerts are sent by direct message to the current server owner. Set `enabled` to true or false. This setting is independent of the private log-channel setting.",
        "usage": "`{prefix}antinuke notify <true|false>` or `/antinuke notify enabled:<true|false>`",
        "aliases": "None",
        "permission": "Server owner, legacy Extra Owner, or authorized ExtraOS delegate",
        "examples": [
            "`{prefix}antinuke notify true`",
            "`/antinuke notify enabled:true`",
            "`/antinuke notify enabled:false`",
        ],
        "emoji": ZSETTINGS,
    },
    "extraos": {
        "title": "antinuke extraos",
        "short": "Delegate configuration access without event immunity.",
        "description": "Only the current server owner can manage ExtraOS delegates. Delegates may configure Antinuke and whitelist filters, but event listeners still enforce protection against them.",
        "usage": "`/antinuke extraos add <user>` · `/antinuke extraos remove <user>`",
        "aliases": "None",
        "permission": "Server Owner",
        "examples": [
            "`/antinuke extraos add @Moderator`",
            "`/antinuke extraos remove @Moderator`",
        ],
        "emoji": ZPEOPLE,
    },
    "whitelist": {
        "title": "whitelist",
        "short": "Add a member (not a role) and select Antinuke action filters.",
        "description": "Antinuke whitelist is member-only; role whitelisting is not supported. Add one member, then select the exact action filters they may be exempt from, or use the all-categories button. To change an existing selection, remove and add the member again. This is separate from Automod's role/channel whitelist.",
        "usage": "`{prefix}whitelist <member>` or `/whitelist member:<member>`",
        "aliases": "`wl` (prefix)",
        "permission": "Server owner, legacy Extra Owner, or authorized ExtraOS delegate; Antinuke must be enabled",
        "examples": ["`{prefix}whitelist @Moderator`", "`/whitelist member:@Moderator`"],
        "emoji": ZPEOPLE,
    },
    "unwhitelist": {
        "title": "unwhitelist",
        "short": "Remove a member's Antinuke whitelist entry.",
        "description": "Removes the member's Antinuke whitelist entry so configured event protections can apply to them again. Only members are supported; this does not affect Automod's separate whitelist.",
        "usage": "`{prefix}unwhitelist <member>` or `/unwhitelist member:<member>`",
        "aliases": "`unwl` (prefix)",
        "permission": "Server owner, legacy Extra Owner, or authorized ExtraOS delegate; Antinuke must be enabled",
        "examples": ["`{prefix}unwhitelist @Moderator`", "`/unwhitelist member:@Moderator`"],
        "emoji": CROSS,
    },
    "whitelisted": {
        "title": "whitelisted",
        "short": "List members currently on the Antinuke whitelist.",
        "description": "Lists whitelisted members for this server. The output is a member list; it does not show each member's selected action filters.",
        "usage": "`{prefix}whitelisted` or `/whitelisted`",
        "aliases": "`wlist` (prefix)",
        "permission": "Server owner, legacy Extra Owner, or authorized ExtraOS delegate; Antinuke must be enabled",
        "examples": ["`{prefix}whitelisted`", "`/whitelisted`"],
        "emoji": ZPEOPLE,
    },
    "whitelistreset": {
        "title": "whitelistreset",
        "short": "Remove every member from the Antinuke whitelist.",
        "description": "Deletes all Antinuke whitelist entries for this guild. This does not change Automod's separate role/channel whitelist.",
        "usage": "`{prefix}whitelistreset` or `/whitelistreset`",
        "aliases": "`wlreset` (prefix)",
        "permission": "Server owner, legacy Extra Owner, or authorized ExtraOS delegate; Antinuke must be enabled",
        "examples": ["`{prefix}whitelistreset`", "`/whitelistreset`"],
        "emoji": CROSS,
    },
}


class AntinukeHelpView(LayoutView):
    """Author-locked command cards with a command picker and category button."""

    def __init__(
        self, author_id: int, prefix: str = ">", timeout: float = 120.0
    ) -> None:
        super().__init__(timeout=timeout)
        self.author_id = author_id
        self.prefix = prefix or ">"
        self.selected_command = "overview"
        self._rebuild()

    def _commands_select(self) -> Select:
        options = [
            discord.SelectOption(
                label=ANTINUKE_HELP_DOCS[key]["title"],
                value=key,
                description=ANTINUKE_HELP_DOCS[key]["short"][:100],
                emoji=ANTINUKE_HELP_DOCS[key]["emoji"],
            )
            for key in ANTINUKE_HELP_ORDER
        ]
        select = Select(
            placeholder="Select a command for details...",
            min_values=1,
            max_values=1,
            options=options,
        )
        select.callback = self._select_callback
        return select

    def _categories_button(self) -> Button:
        button = Button(
            label="Overview",
            emoji=HOME,
            style=discord.ButtonStyle.secondary,
        )
        button.callback = self._categories_callback
        return button

    def _rebuild(self) -> None:
        self.clear_items()
        doc = ANTINUKE_HELP_DOCS[self.selected_command]
        def render_prefix(text: str) -> str:
            return text.replace("{prefix}", self.prefix)

        examples = "\n".join(
            f"{ZARROW} {render_prefix(example)}" for example in doc["examples"]
        )
        detail_text = (
            f"**Usage:** {render_prefix(doc['usage'])}\n"
            f"**Aliases:** {doc['aliases']}\n"
            f"**Required Permission:** {doc['permission']}\n"
            f"**Examples:**\n{examples}"
        )
        footer_text = (
            f"Xypher v{VERSION} · Security category\n"
            f"{ZARROW} Need help? Join the [Support Server]({SUPPORT_SERVER_URL})"
        )
        self.add_item(
            build_container(
                TextDisplay(f"**{doc['emoji']} {doc['title']}**"),
                Separator(visible=True),
                TextDisplay(doc["description"]),
                Separator(visible=True),
                TextDisplay(detail_text),
                ActionRow(self._commands_select()),
                Separator(visible=True),
                TextDisplay(footer_text),
                ActionRow(self._categories_button()),
            )
        )

    async def _check_user(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id == self.author_id:
            return True
        await interaction.response.send_message(
            "You must run this help command to interact with it.",
            ephemeral=True,
        )
        return False

    async def _select_callback(self, interaction: discord.Interaction) -> None:
        if not await self._check_user(interaction):
            return
        self.selected_command = interaction.data["values"][0]
        self._rebuild()
        await interaction.response.edit_message(view=self)

    async def _categories_callback(self, interaction: discord.Interaction) -> None:
        if not await self._check_user(interaction):
            return
        self.selected_command = "overview"
        self._rebuild()
        await interaction.response.edit_message(view=self)
