"""Owner-category command cards, grounded in commands registered by this build."""

from __future__ import annotations

from typing import Any, Optional

import discord
from discord.ui import ActionRow, Button, LayoutView, Select, Separator, TextDisplay

from utils.config import BRAND_NAME, BOT_VERSION, SUPPORT_SERVER_URL
from utils.cv2 import build_container
from utils.emoji import (
    BOOST,
    CAST,
    CODEBASE,
    DELETE,
    DELETE_ALT1,
    EMOTE,
    HANDSHAKE,
    HOME,
    ICONLOAD,
    ICONS_WARNING,
    INDEX,
    INFO,
    KING,
    MESSAGE,
    PREMIUM,
    RED_BUTTON,
    REDRULESBOOK,
    REWIND,
    STAR,
    SYSTEM,
    UNLOCK,
    XYPHER_GLOBAL,
    XYPHERLINKS,
    XYPHER_OWNER,
    XYPHER_SEARCH,
    ZARROW,
    ZBAN,
    ZCOUNTING,
    ZPEOPLE,
    ZPLUS,
)


OWNER_HELP_ORDER = [
    "namestyle",
    "namestyle_show",
    "namestyle_font",
    "namestyle_effect",
    "namestyle_color",
    "namestyle_fonts",
    "namestyle_effects",
    "namestyle_reset",
    "namestyle_all",
    "namestyle_sync",
    "namestyle_global",
    "reload",
    "sync",
    "np",
    "np_add",
    "np_remove",
    "np_status",
    "np_list",
    "np_reset",
    "dm",
    "dmall",
    "dmallstop",
    "dmallstats",
    "owners",
    "slist",
    "mutuals",
    "getinvite",
    "ownerban",
    "ownerunban",
]

OWNER_HELP_DOCS: dict[str, dict[str, Any]] = {
    "overview": {
        "title": "Owner category",
        "short": "Owner-only maintenance, broadcasts, No-Prefix, and display-name styling.",
        "description": (
            f"Owner utilities for **{BRAND_NAME}**. Commands in this guide are documented from the live Xypher code, "
            "so permission levels and behavior match what is actually registered. `namestyle` can style the bot's "
            "server profiles and global profile; Discord does not document these style fields for bots, and an API "
            "refusal is reported without saving the rejected style.\n\n"
            "The screenshot-referenced `announce`, `dm all`/`dm stop`, `np audit`, `np servers`, and `np guilds` "
            "utilities are not registered in this build and are intentionally not presented as executable commands. "
            "Open this guide with the prefix-only command `help owner-tools`; the cards show exact usage and permissions. "
            "The available mass-DM commands are `dmall` / `dmallstop` (global scope). The registered `reload` "
            "restarts the process, and `sync` runs the legacy file/config routine rather than slash-command sync."
        ),
        "usage": "`{prefix}help owner-tools`",
        "aliases": "None",
        "permission": "Owner cards are viewable by anyone; the commands themselves enforce their listed permissions",
        "examples": ["`{prefix}help owner-tools`", "`{prefix}help namestyle`"],
        "emoji": HOME,
        "command": None,
    },
    "namestyle": {
        "title": "namestyle",
        "short": "Apply the saved style in this server, or the Sakura / Prism pink-to-violet default.",
        "description": (
            "Applies the saved Discord Display Name Style in this server. The default is Sakura font with a Prism "
            "effect in pink and violet. `show`, `font`, `effect`, `color`, `fonts`, `effects`, `reset`, `all`, "
            "`sync`, and `global` are available as subcommands. Automatic retries run at startup, on guild join, "
            "after gateway reconnect/resume, and every few hours. Discord does not document these fields for bots; "
            "a style is persisted only after Discord accepts the request."
        ),
        "usage": "`{prefix}namestyle [subcommand]`",
        "aliases": "`nm`, `nstyle`, `displaystyle`",
        "permission": "Bot Owner",
        "examples": ["`{prefix}namestyle`", "`{prefix}namestyle show`"],
        "emoji": XYPHER_OWNER,
        "command": "namestyle",
    },
    "namestyle_show": {
        "title": "namestyle show",
        "short": "Show the saved style and cached Change Nickname permission; sends nothing to Discord.",
        "description": "Reads the saved style and the bot's cached Change Nickname / Manage Nicknames permissions. This command makes no API request.",
        "usage": "`{prefix}namestyle show`",
        "aliases": "`status`, `current`",
        "permission": "Bot Owner",
        "examples": ["`{prefix}namestyle show`"],
        "emoji": XYPHER_SEARCH,
        "command": "namestyle show",
    },
    "namestyle_font": {
        "title": "namestyle font",
        "short": "Change the font in this server and apply it.",
        "description": "Changes the font while preserving this server's current saved effect and colors. Use `namestyle fonts` for documented names and IDs; Discord's response is authoritative.",
        "usage": "`{prefix}namestyle font <name>`",
        "aliases": "None",
        "permission": "Bot Owner",
        "examples": ["`{prefix}namestyle font sakura`", "`{prefix}namestyle font jellybean`"],
        "emoji": CODEBASE,
        "command": "namestyle font",
    },
    "namestyle_effect": {
        "title": "namestyle effect",
        "short": "Change the effect in this server and apply it.",
        "description": "Supports Solid, Gradient, Neon, Toon, Pop, Glow, Prism, Gummy, and `none`. Prism and Gummy are documented by one community source only, so Discord may refuse them; the reply includes Discord's response and a refused style is not saved.",
        "usage": "`{prefix}namestyle effect <name>`",
        "aliases": "None",
        "permission": "Bot Owner",
        "examples": ["`{prefix}namestyle effect prism`", "`{prefix}namestyle effect none`"],
        "emoji": BOOST,
        "command": "namestyle effect",
    },
    "namestyle_color": {
        "title": "namestyle color",
        "short": "Set one or two style colors using a name or #RRGGBB.",
        "description": "Color values are sent as integer RGB values. Solid, Neon, Toon, and Pop use one color; the other effects accept one or two colors in this command. Discord can still refuse a color/effect combination.",
        "usage": "`{prefix}namestyle color <colour> [second colour]`",
        "aliases": "`colour`, `colors`, `colours`",
        "permission": "Bot Owner",
        "examples": ["`{prefix}namestyle color blue green`", "`{prefix}namestyle color #FF79C6 #9B59B6`"],
        "emoji": STAR,
        "command": "namestyle color",
    },
    "namestyle_fonts": {
        "title": "namestyle fonts",
        "short": "List documented font names, IDs, and deprecated entries.",
        "description": "Shows the names and Discord IDs in the current community-maintained reference, marks deprecated entries, and flags newer IDs documented by only one current source. This is not an official bot API guarantee; a successful API response is the only confirmation for this bot.",
        "usage": "`{prefix}namestyle fonts`",
        "aliases": "None",
        "permission": "Bot Owner",
        "examples": ["`{prefix}namestyle fonts`"],
        "emoji": REDRULESBOOK,
        "command": "namestyle fonts",
    },
    "namestyle_effects": {
        "title": "namestyle effects",
        "short": "List effect IDs and documented color counts.",
        "description": "Lists effect IDs and documented color counts. The endpoint's documented payload limit is narrower than some effect tables; Prism and Gummy are single-source and may be refused. Failed requests are not saved.",
        "usage": "`{prefix}namestyle effects`",
        "aliases": "None",
        "permission": "Bot Owner",
        "examples": ["`{prefix}namestyle effects`"],
        "emoji": EMOTE,
        "command": "namestyle effects",
    },
    "namestyle_reset": {
        "title": "namestyle reset",
        "short": "Try to clear this server's style; fall back to Default + Solid if Discord refuses.",
        "description": "First asks Discord to clear the style fields. If Discord rejects that request, it tries Default font with a solid white effect. The reply states which request Discord accepted; no failed request is saved.",
        "usage": "`{prefix}namestyle reset`",
        "aliases": "`clear`, `remove`",
        "permission": "Bot Owner",
        "examples": ["`{prefix}namestyle reset`"],
        "emoji": DELETE_ALT1,
        "command": "namestyle reset",
    },
    "namestyle_all": {
        "title": "namestyle all",
        "short": "Apply this server's saved style in every server and list refusals.",
        "description": "Copies the invoking server's saved style (or the default if none is saved) to every guild the bot is in. Requests are paced, accepted styles are saved per guild, and every refusal is listed.",
        "usage": "`{prefix}namestyle all`",
        "aliases": "`everyone`, `everywhere`",
        "permission": "Bot Owner",
        "examples": ["`{prefix}namestyle all`"],
        "emoji": XYPHER_GLOBAL,
        "command": "namestyle all",
    },
    "namestyle_sync": {
        "title": "namestyle sync",
        "short": "Apply the default style to the global profile and every server, overwriting saved server choices.",
        "description": "Applies the default Sakura / Prism pink-to-violet style to the bot's global profile and every guild. Successful requests overwrite saved guild choices; the report lists all refusals and local save errors.",
        "usage": "`{prefix}namestyle sync`",
        "aliases": "`auto`",
        "permission": "Bot Owner",
        "examples": ["`{prefix}namestyle sync`"],
        "emoji": ICONLOAD,
        "command": "namestyle sync",
    },
    "namestyle_global": {
        "title": "namestyle global",
        "short": "Apply the default style to the global profile only (the name shown in DMs).",
        "description": "Targets only the bot's global profile through Discord's current-user profile endpoint. Discord may refuse this for bot accounts; the reply quotes the response and only an accepted style is saved.",
        "usage": "`{prefix}namestyle global`",
        "aliases": "`dm`, `dms`",
        "permission": "Bot Owner",
        "examples": ["`{prefix}namestyle global`"],
        "emoji": XYPHER_GLOBAL,
        "command": "namestyle global",
    },
    "reload": {
        "title": "reload",
        "short": "Restart the Xypher process.",
        "description": "The currently registered `reload` command restarts the whole client process; it does not hot-reload individual cogs.",
        "usage": "`{prefix}reload`",
        "aliases": "None",
        "permission": "Bot Owner",
        "examples": ["`{prefix}reload`"],
        "emoji": REWIND,
        "command": "reload",
    },
    "sync": {
        "title": "sync",
        "short": "Run the legacy owner database/config synchronization routine.",
        "description": "Runs the existing owner maintenance routine over `events.json` and `config.json`. It is not the slash-command publisher; application commands are published by the bot startup flow.",
        "usage": "`{prefix}sync`",
        "aliases": "None",
        "permission": "Bot Owner",
        "examples": ["`{prefix}sync`"],
        "emoji": SYSTEM,
        "command": "sync",
    },
    "np": {
        "title": "np",
        "short": "Manage Global and guild-scoped No-Prefix grants and check your status.",
        "description": "Global grants apply across every server and DMs; guild-scoped grants apply only in the server where `np add guild` is run. Omitting the scope on `add`, `remove`, `status`, or `list` keeps the legacy Global behavior. Owners/staff manage grants; users can check their own grant status and User Premium users can toggle personal No-Prefix. `np reset` clears Global grants only and is Bot Owner only. `autonp guild` remains a separate partner-boost automation feature.",
        "usage": "`{prefix}np [add|remove|status|list|reset|on|off]`",
        "aliases": "`noprefix`",
        "permission": "Owner/staff for grant management; users for their own status; Bot Owner for reset",
        "examples": ["`{prefix}np status guild`", "`{prefix}np add global @User 7d`", "`{prefix}np add guild @User 7d`"],
        "emoji": PREMIUM,
        "command": "np",
    },
    "np_add": {
        "title": "np add",
        "short": "Grant or update a Global or current-guild No-Prefix grant.",
        "description": "`np add <user> [duration]` remains the legacy Global shorthand. `np add global` applies everywhere (including DMs); `np add guild` applies only in the server where you run it and does not modify a Global grant. Choose a duration in the menu or pass one directly, such as `10m`, `7d`, `1m`, or `lifetime`.",
        "usage": "`{prefix}np add <user> [duration]` · `{prefix}np add global <user> [duration]` · `{prefix}np add guild <user> [duration]`",
        "aliases": "None",
        "permission": "Bot Owner or configured No-Prefix staff",
        "examples": ["`{prefix}np add @TrustedStaff 7d`", "`{prefix}np add global 123456789012345678 lifetime`", "`{prefix}np add guild @Moderator 1w`"],
        "emoji": ZPLUS,
        "command": "np add",
    },
    "np_remove": {
        "title": "np remove",
        "short": "Revoke only the selected scope's No-Prefix grant.",
        "description": "`np remove <user>` remains the legacy Global removal. Use `np remove global <user>` to remove only Global access, or `np remove guild <user>` in the target server to remove only that guild's grant. Other scopes are unchanged.",
        "usage": "`{prefix}np remove [global] <user>` · `{prefix}np remove guild <user>`",
        "aliases": "`rm`, `del`, `delete` (Global shorthand/group aliases)",
        "permission": "Bot Owner or configured No-Prefix staff",
        "examples": ["`{prefix}np remove @TrustedStaff`", "`{prefix}np remove guild @Moderator`"],
        "emoji": DELETE_ALT1,
        "command": "np remove",
    },
    "np_status": {
        "title": "np status",
        "short": "Check your Global grant, or a selected scope's grant.",
        "description": "`np status [user]` reports the Global grant by default. Use `np status guild [user]` in a server to inspect only that server's grant. Checking another user requires Bot Owner or configured No-Prefix staff access; a grant in another scope is not included in the result.",
        "usage": "`{prefix}np status [user]` · `{prefix}np status global [user]` · `{prefix}np status guild [user]`",
        "aliases": "`check`, `info` (Global status/group aliases)",
        "permission": "Anyone for their own status; Bot Owner/staff for another user",
        "examples": ["`{prefix}np status`", "`{prefix}np status guild @Moderator`"],
        "emoji": INFO,
        "command": "np status",
    },
    "np_list": {
        "title": "np list",
        "short": "List Global grants or grants for the current server.",
        "description": "`np list` and `np list global` list Global grants. Use `np list guild` in the target server to list only its guild-scoped grants; global grants and partner auto-grants are not included in that list.",
        "usage": "`{prefix}np list [global|guild]`",
        "aliases": "`ls` (group alias)",
        "permission": "Bot Owner or configured No-Prefix staff",
        "examples": ["`{prefix}np list`", "`{prefix}np list guild`"],
        "emoji": INDEX,
        "command": "np list",
    },
    "np_reset": {
        "title": "np reset",
        "short": "Clear all Global No-Prefix grants; guild grants remain.",
        "description": "Removes every Global No-Prefix grant. Guild-scoped grants are unchanged. This destructive action is restricted to Bot Owners.",
        "usage": "`{prefix}np reset`",
        "aliases": "None",
        "permission": "Bot Owner",
        "examples": ["`{prefix}np reset`"],
        "emoji": DELETE,
        "command": "np reset",
    },
    "dm": {
        "title": "dm",
        "short": "Send a plain-text direct message to one user.",
        "description": "Sends plain text to one chosen user. The message is split into consecutive 2,000-character chunks when needed; spaces and line breaks are preserved exactly. Delivery can still fail if the recipient blocks DMs.",
        "usage": "`{prefix}dm <user> <message>`",
        "aliases": "None",
        "permission": "Bot Owner",
        "examples": ["`{prefix}dm @User Hello there!`"],
        "emoji": MESSAGE,
        "command": "dm",
    },
    "dmall": {
        "title": "dmall",
        "short": "Start a confirmed global DM broadcast to unique users across all servers.",
        "description": "Previews scope, unique recipient count, message, and safety checks before sending. Bot accounts are skipped, duplicate users are deduplicated, and the interactive controls support self-test, pause, resume, cancel, and stop.",
        "usage": "`{prefix}dmall <message> [title] [image_url] [guild_id]`",
        "aliases": "None",
        "permission": "Bot Owner",
        "examples": ["`{prefix}dmall Maintenance tonight at 10pm`"],
        "emoji": ZPEOPLE,
        "command": "dmall",
    },
    "dmallstop": {
        "title": "dmallstop",
        "short": "Stop an active global DM broadcast after the current message.",
        "description": "Sets the emergency-stop flag for the currently running `dmall` broadcast. If no broadcast is running, no action is taken.",
        "usage": "`{prefix}dmallstop`",
        "aliases": "None",
        "permission": "Bot Owner",
        "examples": ["`{prefix}dmallstop`"],
        "emoji": RED_BUTTON,
        "command": "dmallstop",
    },
    "dmallstats": {
        "title": "dmallstats",
        "short": "Preview global DM reach, deduplication, and live broadcast status.",
        "description": "Shows unique human recipients, duplicate savings, estimated duration, and the previous broadcast's delivery totals. This command sends no DMs.",
        "usage": "`{prefix}dmallstats`",
        "aliases": "None",
        "permission": "Bot Owner",
        "examples": ["`{prefix}dmallstats`"],
        "emoji": ZCOUNTING,
        "command": "dmallstats",
    },
    "owners": {
        "title": "owners",
        "short": "List configured Bot Owners.",
        "description": "Fetches and lists the owner IDs configured for this bot.",
        "usage": "`{prefix}owners`",
        "aliases": "None",
        "permission": "Bot Owner",
        "examples": ["`{prefix}owners`"],
        "emoji": KING,
        "command": "owners",
    },
    "slist": {
        "title": "slist",
        "short": "List the bot's servers by member count.",
        "description": "Shows the guild list, sorted by member count. This command allows configured owners and staff.",
        "usage": "`{prefix}slist`",
        "aliases": "None",
        "permission": "Bot Owner or configured staff",
        "examples": ["`{prefix}slist`"],
        "emoji": INDEX,
        "command": "slist",
    },
    "mutuals": {
        "title": "mutuals",
        "short": "List servers shared with a user.",
        "description": "Lists cached guilds that the bot and target user share.",
        "usage": "`{prefix}mutuals <user>`",
        "aliases": "`mutual`",
        "permission": "Bot Owner",
        "examples": ["`{prefix}mutuals @User`"],
        "emoji": HANDSHAKE,
        "command": "mutuals",
    },
    "getinvite": {
        "title": "getinvite",
        "short": "Inspect or create an invite for a server.",
        "description": "Lists current invites when available; otherwise attempts to create a limited invite if the bot has permission.",
        "usage": "`{prefix}getinvite <server>`",
        "aliases": "`gi`, `guildinvite`",
        "permission": "Bot Owner",
        "examples": ["`{prefix}getinvite 123456789012345678`"],
        "emoji": XYPHERLINKS,
        "command": "getinvite",
    },
    "ownerban": {
        "title": "ownerban",
        "short": "Force-ban a user from this server by ID.",
        "description": "Attempts to ban the target in the current server; the bot still needs the relevant guild permissions and role position.",
        "usage": "`{prefix}ownerban <user_id> [reason]`",
        "aliases": "`forceban`, `dna`",
        "permission": "Bot Owner",
        "examples": ["`{prefix}ownerban 123456789012345678 Policy violation`"],
        "emoji": ZBAN,
        "command": "ownerban",
    },
    "ownerunban": {
        "title": "ownerunban",
        "short": "Unban a known user from this server.",
        "description": "Attempts to remove the current server's ban for a user available in the bot's user cache.",
        "usage": "`{prefix}ownerunban <user_id> [reason]`",
        "aliases": "`forceunban`",
        "permission": "Bot Owner",
        "examples": ["`{prefix}ownerunban 123456789012345678`"],
        "emoji": UNLOCK,
        "command": "ownerunban",
    },
    # A factual reference card is used by `help announce` (command-not-found).
    # It is intentionally excluded from the executable command picker.
    "announce": {
        "title": "announce (not registered)",
        "short": "The screenshot-referenced announcement command is not available in this build.",
        "description": "There is no `announce` command registered in the current Xypher code. This guide does not claim that the screenshot's cross-server announcement workflow exists.",
        "usage": "Not available",
        "aliases": "None",
        "permission": "Not applicable",
        "examples": [],
        "emoji": ICONS_WARNING,
        "command": None,
    },
}

OWNER_HELP_COMMANDS = {
    str(doc["command"]).casefold(): key
    for key, doc in OWNER_HELP_DOCS.items()
    if doc.get("command")
}


def owner_help_key(command_name: str) -> Optional[str]:
    """Return the documentation key for an actual command qualified name."""
    return OWNER_HELP_COMMANDS.get((command_name or "").strip().casefold())


class OwnerHelpView(LayoutView):
    """Author-locked, selectable Owner command cards."""

    def __init__(
        self,
        author_id: int,
        prefix: str = ">",
        initial_command: str = "overview",
        timeout: float = 120.0,
    ) -> None:
        super().__init__(timeout=timeout)
        self.author_id = int(author_id)
        self.prefix = prefix or ">"
        self.selected_command = initial_command if initial_command in OWNER_HELP_DOCS else "overview"
        self._rebuild()

    def _command_selects(self) -> list[Select]:
        selects: list[Select] = []
        total = len(OWNER_HELP_ORDER)
        for start in range(0, total, 25):
            keys = OWNER_HELP_ORDER[start : start + 25]
            options = [
                discord.SelectOption(
                    label=OWNER_HELP_DOCS[key]["title"][:100],
                    value=key,
                    description=OWNER_HELP_DOCS[key]["short"][:100],
                    emoji=OWNER_HELP_DOCS[key]["emoji"],
                )
                for key in keys
            ]
            end = start + len(keys)
            select = Select(
                placeholder=f"Commands {start + 1}-{end} of {total}...",
                min_values=1,
                max_values=1,
                options=options,
            )
            select.callback = self._select_callback
            selects.append(select)
        return selects

    def _rebuild(self) -> None:
        self.clear_items()
        doc = OWNER_HELP_DOCS[self.selected_command]
        render_prefix = lambda text: str(text).replace("{prefix}", self.prefix)
        examples = "\n".join(f"{ZARROW} {render_prefix(example)}" for example in doc["examples"])
        detail_text = (
            f"**Usage:** {render_prefix(doc['usage'])}\n"
            f"**Aliases:** {doc['aliases']}\n"
            f"**Required Permission:** {doc['permission']}"
        )
        if examples:
            detail_text += f"\n**Examples:**\n{examples}"
        footer = (
            f"{BRAND_NAME} {BOT_VERSION} · Owner category\n"
            f"{ZARROW} Need help? Join the [Support Server]({SUPPORT_SERVER_URL})"
        )
        parts: list[Any] = [
            TextDisplay(f"**{doc['emoji']} {doc['title']}**"),
            Separator(visible=True),
            TextDisplay(doc["description"]),
            Separator(visible=True),
            TextDisplay(detail_text),
        ]
        for select in self._command_selects():
            parts.append(ActionRow(select))
        parts.extend(
            [
                Separator(visible=True),
                TextDisplay(footer),
                ActionRow(self._categories_button()),
            ]
        )
        self.add_item(build_container(*parts))

    def _categories_button(self) -> Button:
        button = Button(label="Categories", emoji=HOME, style=discord.ButtonStyle.secondary)
        button.callback = self._categories_callback
        return button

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
        values = (interaction.data or {}).get("values", [])
        if not values or values[0] not in OWNER_HELP_DOCS:
            await interaction.response.send_message("That help page is no longer available.", ephemeral=True)
            return
        self.selected_command = values[0]
        self._rebuild()
        await interaction.response.edit_message(view=self)

    async def _categories_callback(self, interaction: discord.Interaction) -> None:
        if not await self._check_user(interaction):
            return
        self.selected_command = "overview"
        self._rebuild()
        await interaction.response.edit_message(view=self)
