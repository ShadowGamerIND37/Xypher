# ╔══════════════════════════════════════════════════════════════════╗
# ║   Xypher AI Agent V2 — Dynamic Tool Registry & Schema Validator  ║
# ║   © 2026 ShadowGamerIND — MIT License                            ║
# ╚══════════════════════════════════════════════════════════════════╝

from __future__ import annotations

import re
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

from .intent import is_role_reorder_request
from .models import GuildAgentConfig, ToolDefinition
from .security import validate_snowflake

# Regex matchers for phrasing variants (hyphenated, numeric counts, casual shortcuts)
_BULK_MESSAGE_RE = re.compile(
    r"\b(?:clear|clean|cleanup|purge|prune|delete|del|dlt|remove|rm|wipe|erase|nuke|flush|sweep|hatao|saaf)\b.*\b\d+\b"
    r"|\b(?:last|recent|past|previous)\s+\d+\b"
    r"|\bbulk[-_\s]*del(?:ete)?\b",
    re.IGNORECASE,
)
_PERM_AUDIT_RE = re.compile(
    r"\b(?:my|your|bot'?s?)\s+perm(?:s|ission|issions)?\b|\bwhat\s+perm(?:s|issions?)\b|\bcheck\s+perm",
    re.IGNORECASE,
)
_WEATHER_RE = re.compile(
    r"\b(?:weather|temperature|temp|forecast|aqi|air\s*quality|humidity|rain(?:ing)?|monsoon|mausam|mosam|baar?ish|garmi|sardi|uv\s*index)\b",
    re.IGNORECASE,
)
_ZIP_PROJECT_RE = re.compile(
    r"\b(?:zip|\.zip|zip\s*file|archive|download(?:able)?\s+(?:zip|project|code|file)|package\s+(?:as|into)\s+zip|send\s+(?:me\s+)?(?:a\s+)?zip|give\s+(?:me\s+)?(?:a\s+)?zip)\b",
    re.IGNORECASE,
)
_MEDIA_GEN_RE = re.compile(
    r"\b(?:banner|logo|gif|animated\s+(?:gif|banner|image|text)|poster|thumbnail|emblem|wallpaper|png\s+(?:banner|logo|image|card)|"
    r"(?:generate|create|make|draw|design|render)\s+(?:an?\s+)?(?:\w+\s+){0,3}(?:image|png|banner|logo|gif|poster|thumbnail|avatar|icon|graphic|card|badge))\b",
    re.IGNORECASE,
)
_CHANGELOG_VER_RE = re.compile(
    r"\b(?:changelog|change\s*logs?|what'?s\s+new|whats\s+new|release\s*notes?|"
    r"(?:latest|recent|new|bot|your|xypher|what)\s+(?:\w+\s+){0,2}(?:updates?|upgrades?|changes?|version|release)|"
    r"(?:updates?|upgrades?)\s+(?:are\s+)?new\b|"
    r"(?:what|which)\s+version\b|bot\s+version\b|your\s+version\b|version\s+of\s+(?:this\s+|the\s+)?bot)\b",
    re.IGNORECASE,
)
_CHANNEL_OP_RE = re.compile(
    r"\b(?:create|make|add|new|clone|cloning|duplicate|duplicating|dupe|copy|copying|replicate|rename|move|delete|remove|edit)\b"
    r".{0,40}\b(?:channel|channels|vc|voice|text|forum|stage|category|categories|here|this|it)\b"
    r"|\b(?:channel|channels|category|categories)\b.{0,30}\b(?:create|make|clone|duplicate|copy|rename|move|delete)\b",
    re.IGNORECASE,
)

# Lightweight intent-to-category router that slashes LLM token consumption by 65-90%
# while still giving the model every tool it could possibly need for the user's request.
_CATEGORY_KEYWORDS: Dict[str, Tuple[str, ...]] = {
    "channels": (
        "channel", "channels", "text", "voice", "vc", "forum", "stage", "announcement",
        "topic", "slowmode", "nsfw", "bitrate", "rename", "reorder", "clone", "cloning",
        "duplicate", "duplicating", "dupe", "copy", "copying", "replicate", "sync",
        "create", "delete", "remove", "move", "setup", "set up", "build", "make", "add",
        "shop", "store", "gaming", "community", "support", "ticket", "welcome", "rules",
        "logs", "clan", "esports", "club", "study", "template", "server", "complete", "full",
    ),
    "categories": (
        "category", "categories", "section", "group", "layout", "reorganize", "organize",
        "setup", "set up", "build", "shop", "store", "gaming", "community", "clan",
        "esports", "club", "study", "template", "complete", "full", "clone", "cloning",
        "duplicate", "duplicating", "copy", "move", "rename",
    ),
    "roles": (
        "role", "roles", "staff", "admin", "mod", "moderator", "vip", "member", "rank",
        "color", "colour", "hoist", "mentionable", "assign", "give", "grant", "strip",
        "setup", "set up", "shop", "store", "gaming", "community", "clan", "esports", "template",
    ),
    "permissions": (
        "permission", "permissions", "perm", "perms", "private", "lock", "unlock", "lockdown",
        "hide", "unhide", "hidden", "visible", "visibility", "read-only", "readonly", "read only",
        "access", "overwrite", "allow", "deny", "restrict", "staff only", "staff-only", "only",
        "setup", "set up", "shop", "store", "template",
    ),
    "messages": (
        "message", "messages", "msg", "msgs", "chat", "send", "post", "say", "announce",
        "announcement", "embed", "pin", "unpin", "pinned", "purge", "clear", "prune", "clean",
        "cleanup", "clean up", "bulk delete", "bulk-delete", "bulk_delete", "bulk", "wipe",
        "erase", "nuke", "flush", "sweep", "delete", "remove", "del ", "dlt ", "hatao", "saaf",
        "edit message", "this message", "delete this", "pin this", "welcome message", "rules embed",
        "summarize", "summary", "recap", "read chat", "recent messages", "chat history",
        "poll", "vote", "voting", "spam", "flood",
    ),
    "moderation": (
        "kick", "ban", "unban", "softban", "timeout", "untimeout", "mute", "unmute",
        "warn", "warning", "warnings", "modlog", "moderation", "punish", "strike",
        "infraction", "offense", "history", "spammer", "raider", "raid",
        "this user", "this guy", "this person",
    ),
    "server": (
        "webhook", "webhooks", "emoji", "emojis", "emote", "sticker", "stickers",
        "invite", "invites", "nick", "nickname", "server setting", "server name",
        "verification", "afk", "boost", "disconnect", "move voice", "undo", "rollback", "revert",
    ),
    "inspection": (
        "list", "show", "inspect", "check", "audit", "overview", "info", "stats",
        "find", "search", "what", "which", "how many", "recent", "history", "operations",
        "permissions", "perms",
    ),
    "utility": (
        "search", "google", "web", "latest", "news", "weather", "price", "current", "online",
        "remember", "recall", "memory", "earlier", "before",
    ),
    "coding": (
        "code", "script", "program", "project", "zip", "archive", "python", "javascript", "node",
        "nodejs", "typescript", "html", "css", "flask", "fastapi", "website", "webapp", "web app",
        "frontend", "backend", "api", "discord bot", "minecraft", "plugin", "spigot", "paper",
        "sql", "json", "yaml", "csv", "xml", "file", "files", "sandbox", "execute", "run code",
        "debug", "traceback", "refactor", "generate", "requirements.txt", "package.json",
    ),
    "research": (
        "research", "docs", "documentation", "http://", "https://", "read page", "webpage",
        "website", "error", "api docs", "search web", "look up", "lookup", "latest",
    ),
    "github": (
        "github", "github.com", "repo", "repository", "patch", "diff", "pull request", "readme",
        "source code", "audit repo", "find bugs",
    ),
    "v4_live_data": (
        "weather", "temperature", "temp", "forecast", "rain", "raining", "humidity", "humid",
        "aqi", "air quality", "climate", "hot", "cold", "wind", "storm", "monsoon", "snow",
        "sunny", "cloudy", "fog", "foggy", "uv", "uv index", "sunrise", "sunset",
        "mausam", "mosam", "barish", "baarish", "garmi", "sardi", "thand",
        "time in", "local time", "world time", "timezone", "time zone", "clock", "what time",
        "currency", "exchange rate", "forex", "usd", "inr", "eur", "gbp", "jpy", "cad", "aud", "rupee", "dollar", "euro",
        "crypto", "bitcoin", "btc", "ethereum", "eth", "solana", "sol", "doge", "dogecoin", "xrp", "bnb", "coin price",
        "wikipedia", "wiki", "who is", "what is", "biography", "encyclopedia",
        "news", "headlines", "breaking", "happening", "today's news", "latest news",
    ),
    "v4_analytics": (
        "analyze", "analyse", "analysis", "dataset", "data", "csv", "tsv", "statistics", "stats",
        "mean", "median", "outlier", "outliers", "correlation", "correlations", "distribution",
        "chart", "graph", "plot", "bar chart", "line chart", "histogram", "visualize", "visualise",
        "convert json", "convert yaml", "convert csv", "to json", "to yaml", "to csv", "to markdown",
        "calculate", "calc", "math", "sqrt", "sin", "cos", "tan", "log", "factorial",
        "convert", "miles", "km", "celsius", "fahrenheit", "kelvin", "pounds", "kg", "gb", "mb",
        "base64", "encode", "decode", "hash", "sha256", "sha512", "md5", "uuid", "password",
        "keygen", "hex", "url encode", "prettify", "beautify", "minify",
    ),
    "media": (
        "banner", "logo", "gif", "animated", "image", "png", "poster", "thumbnail",
        "avatar", "icon", "emblem", "wallpaper", "graphic", "badge", "draw", "artwork",
    ),
}

_FOLLOWUP_RE = re.compile(
    r"\b(?:that|those|them|it|same|again|previous|last|undo|revert|rollback)\b",
    re.IGNORECASE,
)
_CORE_INSPECTION_TOOLS: Set[str] = {"get_server_info", "find_resource"}
_UNDO_TOOLS: Set[str] = {"undo_last_operation", "list_recent_operations"}


class ToolRegistry:
    """Explicit registry of validated Discord & utility tools exposed to the AI agent."""

    def __init__(self):
        self._tools: Dict[str, ToolDefinition] = {}

    def register(self, tool: ToolDefinition) -> None:
        if tool.name in self._tools:
            raise ValueError(f"Duplicate tool registration attempted: {tool.name}")
        self._tools[tool.name] = tool

    def get(self, name: str) -> Optional[ToolDefinition]:
        return self._tools.get(name)

    def list_tools(self) -> List[ToolDefinition]:
        return list(self._tools.values())

    def list_names(self) -> List[str]:
        return list(self._tools.keys())

    def select_categories_for_instruction(
        self,
        instruction: str,
        recent_categories: Optional[Iterable[str]] = None,
    ) -> Tuple[Set[str], Set[str]]:
        """
        Determine relevant tool categories & pinned tool names for an instruction.
        Returns (selected_categories, always_include_tool_names).
        """
        low = (instruction or "").lower()
        selected: Set[str] = set()
        pinned: Set[str] = set(_CORE_INSPECTION_TOOLS)

        if is_role_reorder_request(instruction):
            selected.add("roles")
            pinned.update({"move_role_position", "list_roles", "inspect_role"})

        for cat, keywords in _CATEGORY_KEYWORDS.items():
            if any(kw in low for kw in keywords):
                selected.add(cat)

        # Regex safety nets for bulk message deletion / cleanup / permission audits
        if _BULK_MESSAGE_RE.search(low):
            selected.add("messages")
            pinned.update({"purge_messages", "delete_message", "fetch_recent_messages"})
        if _PERM_AUDIT_RE.search(low):
            selected.add("inspection")
            pinned.add("check_my_permissions")
        if _WEATHER_RE.search(low):
            selected.add("v4_live_data")
            pinned.add("get_live_weather")
        if _ZIP_PROJECT_RE.search(low):
            selected.add("coding")
            pinned.update({"generate_project_zip", "generate_code_file"})
        if _MEDIA_GEN_RE.search(low):
            selected.add("media")
            pinned.update({"generate_banner", "generate_logo", "generate_gif", "generate_image"})
        if _CHANGELOG_VER_RE.search(low):
            selected.add("utility")
            pinned.add("get_bot_version_and_changelog")
        if _CHANNEL_OP_RE.search(low):
            selected.add("channels")
            pinned.update(
                {
                    "clone_channel",
                    "create_channel",
                    "bulk_create_channels",
                    "edit_channel",
                    "move_channel",
                    "delete_channel",
                }
            )
            if any(w in low for w in ("category", "categories", "layout")):
                selected.add("categories")
                pinned.update({"create_category", "clone_category_layout"})
        if "this channel" in low or "in here" in low:
            selected.add("channels")
            if not any(w in low for w in ("clone", "duplicate", "copy", "rename", "move", "replicate")):
                selected.update({"messages", "permissions"})

        # Discord mentions (<#id>, <@&id>, <@id>) strongly signal server actions
        if "<#" in low:
            selected.update({"channels", "permissions", "messages"})
        if "<@&" in low:
            selected.update({"roles", "permissions"})
        if "<@" in low and "<@&" not in low:
            selected.update({"moderation", "roles", "server"})

        # Replied-to message context ("@Xypher warn this user / delete this / pin this")
        if "[replied-to message context:" in low:
            if any(w in low for w in ("warn", "ban", "kick", "mute", "timeout", "punish", "user", "guy")):
                selected.add("moderation")
            if any(w in low for w in ("delete", "remove", "pin", "unpin", "edit", "embed", "send", "message")):
                selected.add("messages")
            if any(w in low for w in ("role", "give", "assign")):
                selected.add("roles")

        # Undo / rollback shortcuts
        if any(w in low for w in ("undo", "rollback", "revert")):
            pinned.update(_UNDO_TOOLS)

        # Follow-up references inherit recent categories or core structure tools
        if _FOLLOWUP_RE.search(low):
            if recent_categories:
                selected.update(recent_categories)
            elif not selected:
                selected.update({"channels", "categories", "roles"})

        # If any mutating server category matched, also include inspect helpers if helpful
        if selected & {"channels", "categories"}:
            pinned.update({"list_channels", "list_categories", "inspect_category"})
        if selected & {"roles", "permissions"}:
            pinned.update({"list_roles", "inspect_channel_permissions"})

        return selected, pinned

    def get_openai_schemas(
        self,
        guild_config: Optional[GuildAgentConfig] = None,
        instruction: Optional[str] = None,
        recent_categories: Optional[Iterable[str]] = None,
        compact: bool = False,
    ) -> List[Dict[str, Any]]:
        selected_cats: Optional[Set[str]] = None
        pinned_names: Set[str] = set()
        if instruction is not None:
            selected_cats, pinned_names = self.select_categories_for_instruction(
                instruction,
                recent_categories=recent_categories,
            )

        matched_tools: List[ToolDefinition] = []
        for tool in self._tools.values():
            if guild_config is not None:
                if tool.name in guild_config.disabled_tools:
                    continue
                if guild_config.allowed_tools and tool.name not in guild_config.allowed_tools:
                    continue
                if tool.name in ("web_search", "deep_web_research") and not guild_config.internet_access:
                    continue

            if selected_cats is not None:
                if tool.category not in selected_cats and tool.name not in pinned_names:
                    continue

            matched_tools.append(tool)

        # Order intent-matched / mutating action tools BEFORE generic read-only inspection tools
        # so downstream tool-limit compaction never drops the primary tools needed for the request.
        if selected_cats is not None:
            def _priority(t: ToolDefinition) -> Tuple[int, int]:
                in_pinned_action = t.name in pinned_names and t.name not in _CORE_INSPECTION_TOOLS and t.mutating
                in_selected_action = t.category in selected_cats and t.mutating
                in_selected_read = t.category in selected_cats and t.category != "inspection"
                if in_pinned_action:
                    tier = 0
                elif in_selected_action:
                    tier = 1
                elif in_selected_read:
                    tier = 2
                elif t.name in pinned_names and t.name not in _CORE_INSPECTION_TOOLS:
                    tier = 3
                else:
                    tier = 4
                return (tier, 0 if t.mutating else 1)

            matched_tools.sort(key=_priority)

        return [t.to_openai_schema(compact=compact) for t in matched_tools]

    def catalog(self) -> List[Dict[str, Any]]:
        """Return metadata catalog for dashboard UI & inspection."""
        items = []
        for t in self._tools.values():
            items.append(
                {
                    "name": t.name,
                    "category": t.category,
                    "description": t.description,
                    "mutating": t.mutating,
                    "reversible": t.reversible,
                    "default_risk": t.risk.value if not callable(t.risk) else "dynamic",
                    "user_permissions": list(t.user_permissions),
                    "bot_permissions": list(t.bot_permissions),
                }
            )
        return items

    def validate_arguments(self, tool_name: str, arguments: Any) -> Tuple[bool, Dict[str, Any], List[str]]:
        """Validate tool arguments strictly against the registered JSON schema."""
        tool = self.get(tool_name)
        if tool is None:
            return False, {}, [f"Unknown or unregistered tool: `{tool_name}`."]

        if not isinstance(arguments, dict):
            return False, {}, ["Tool arguments must be a JSON object."]

        schema = tool.parameters or {}
        properties: Dict[str, Any] = schema.get("properties") or {}
        required: List[str] = schema.get("required") or []

        errors: List[str] = []
        cleaned: Dict[str, Any] = {}

        # Reject unknown keys when additionalProperties is explicitly False
        if schema.get("additionalProperties") is False:
            unknown = [k for k in arguments if k not in properties]
            if unknown:
                errors.append(f"Unexpected argument(s): {', '.join(unknown)}.")

        for req in required:
            if req not in arguments or arguments[req] is None or arguments[req] == "":
                errors.append(f"Missing required argument `{req}`.")

        for key, value in arguments.items():
            if key not in properties:
                continue
            prop_schema = properties[key]
            if value is None:
                cleaned[key] = None
                continue
            ok, coerced, err = self._validate_value(key, value, prop_schema)
            if not ok:
                errors.append(err or f"Invalid value for `{key}`.")
            else:
                cleaned[key] = coerced

        return len(errors) == 0, cleaned, errors

    @classmethod
    def _validate_value(cls, key: str, value: Any, schema: Dict[str, Any]) -> Tuple[bool, Any, Optional[str]]:
        expected_type = schema.get("type")
        is_snowflake = bool(schema.get("x-snowflake"))

        if is_snowflake:
            sf, err = validate_snowflake(value)
            if err:
                return False, None, f"Argument `{key}`: {err}"
            return True, str(sf), None

        if expected_type == "string":
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                value = str(value)
            if not isinstance(value, str):
                return False, None, f"Argument `{key}` must be a string."
            if "minLength" in schema and len(value) < schema["minLength"]:
                return False, None, f"Argument `{key}` must be at least {schema['minLength']} characters."
            if "maxLength" in schema and len(value) > schema["maxLength"]:
                return False, None, f"Argument `{key}` must be at most {schema['maxLength']} characters."
            if "enum" in schema and value not in schema["enum"]:
                return False, None, f"Argument `{key}` must be one of {schema['enum']}."
            return True, value, None

        if expected_type == "integer":
            if isinstance(value, bool):
                return False, None, f"Argument `{key}` must be an integer, not boolean."
            if isinstance(value, str) and value.strip().lstrip("-").isdigit():
                value = int(value.strip())
            if not isinstance(value, int):
                return False, None, f"Argument `{key}` must be an integer."
            if "minimum" in schema and value < schema["minimum"]:
                return False, None, f"Argument `{key}` must be >= {schema['minimum']}."
            if "maximum" in schema and value > schema["maximum"]:
                return False, None, f"Argument `{key}` must be <= {schema['maximum']}."
            return True, value, None

        if expected_type == "number":
            if isinstance(value, bool):
                return False, None, f"Argument `{key}` must be a number."
            try:
                num = float(value)
            except (TypeError, ValueError):
                return False, None, f"Argument `{key}` must be a number."
            if "minimum" in schema and num < schema["minimum"]:
                return False, None, f"Argument `{key}` must be >= {schema['minimum']}."
            if "maximum" in schema and num > schema["maximum"]:
                return False, None, f"Argument `{key}` must be <= {schema['maximum']}."
            return True, num, None

        if expected_type == "boolean":
            if isinstance(value, bool):
                return True, value, None
            if isinstance(value, str) and value.lower() in ("true", "false"):
                return True, value.lower() == "true", None
            return False, None, f"Argument `{key}` must be a boolean."

        if expected_type == "array":
            if not isinstance(value, list):
                return False, None, f"Argument `{key}` must be a list."
            if "minItems" in schema and len(value) < schema["minItems"]:
                return False, None, f"Argument `{key}` must contain at least {schema['minItems']} item(s)."
            if "maxItems" in schema and len(value) > schema["maxItems"]:
                return False, None, f"Argument `{key}` must contain at most {schema['maxItems']} item(s)."
            item_schema = schema.get("items")
            coerced_list = []
            for idx, item in enumerate(value):
                if item_schema:
                    ok, c_item, err = cls._validate_value(f"{key}[{idx}]", item, item_schema)
                    if not ok:
                        return False, None, err
                    coerced_list.append(c_item)
                else:
                    coerced_list.append(item)
            return True, coerced_list, None

        if expected_type == "object":
            if not isinstance(value, dict):
                return False, None, f"Argument `{key}` must be an object."
            return True, value, None

        return True, value, None
