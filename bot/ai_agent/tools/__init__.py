# ╔══════════════════════════════════════════════════════════════════╗
# ║   Xypher AI Agent V2 — Tool Suite Registration                   ║
# ║   © 2026 ShadowGamerIND — MIT License                            ║
# ╚══════════════════════════════════════════════════════════════════╝

from ..tool_registry import ToolRegistry
from .categories import register_category_tools
from .channels import register_channel_tools
from .inspection import register_inspection_tools
from .messages import register_message_tools
from .moderation import register_moderation_tools
from .permissions import register_permission_tools
from .roles import register_role_tools
from .server import register_server_tools


def register_all_tools(registry: ToolRegistry) -> ToolRegistry:
    """Register all validated Xypher Discord management and inspection tools."""
    register_inspection_tools(registry)
    register_channel_tools(registry)
    register_category_tools(registry)
    register_role_tools(registry)
    register_permission_tools(registry)
    register_message_tools(registry)
    register_moderation_tools(registry)
    register_server_tools(registry)
    return registry
