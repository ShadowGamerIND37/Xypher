# ╔══════════════════════════════════════════════════════════════════╗
# ║   Xypher AI Agent V2 — Dynamic Tool Registry & Schema Validator  ║
# ║   © 2026 ShadowGamerIND — MIT License                            ║
# ╚══════════════════════════════════════════════════════════════════╝

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

from .models import GuildAgentConfig, ToolDefinition
from .security import validate_snowflake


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

    def get_openai_schemas(self, guild_config: Optional[GuildAgentConfig] = None) -> List[Dict[str, Any]]:
        schemas: List[Dict[str, Any]] = []
        for tool in self._tools.values():
            if guild_config is not None:
                if tool.name in guild_config.disabled_tools:
                    continue
                if guild_config.allowed_tools and tool.name not in guild_config.allowed_tools:
                    continue
                if tool.name == "web_search" and not guild_config.internet_access:
                    continue
            schemas.append(tool.to_openai_schema())
        return schemas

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
