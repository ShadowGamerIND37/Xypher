# ╔══════════════════════════════════════════════════════════════════╗
# ║   Xypher AI Agent V2 Package                                     ║
# ║   © 2026 ShadowGamerIND — MIT License                            ║
# ╚══════════════════════════════════════════════════════════════════╝

from .agent import XypherAgent
from .approvals import ApprovalManager, ApprovalView, requires_confirmation
from .audit import AuditLogger, OperationHistoryManager
from .config import AgentGlobalConfig
from .context import ServerContextBuilder
from .database import AgentDatabase
from .execution import ToolExecutor
from .memory import AgentMemory
from .models import (
    AgentResponse,
    ApprovalRequest,
    ApprovalStatus,
    ExecutionPlan,
    ExecutionPolicy,
    GuildAgentConfig,
    OperationRecord,
    PlannedStep,
    ProviderMessage,
    RiskLevel,
    StepStatus,
    ToolCallRequest,
    ToolContext,
    ToolDefinition,
    ToolResult,
)
from .permissions import PermissionChecker
from .planner import PlanValidator
from .provider import GroqProvider, LLMProvider, ProviderError
from .report_ui import AgentReportView, build_result_embed, build_steps_detail_embed
from .tool_registry import ToolRegistry
from .tools import register_all_tools

__all__ = [
    "XypherAgent",
    "ApprovalManager",
    "ApprovalView",
    "AgentReportView",
    "build_result_embed",
    "build_steps_detail_embed",
    "requires_confirmation",
    "AuditLogger",
    "OperationHistoryManager",
    "AgentGlobalConfig",
    "ServerContextBuilder",
    "AgentDatabase",
    "ToolExecutor",
    "AgentMemory",
    "AgentResponse",
    "ApprovalRequest",
    "ApprovalStatus",
    "ExecutionPlan",
    "ExecutionPolicy",
    "GuildAgentConfig",
    "OperationRecord",
    "PlannedStep",
    "ProviderMessage",
    "RiskLevel",
    "StepStatus",
    "ToolCallRequest",
    "ToolContext",
    "ToolDefinition",
    "ToolResult",
    "PermissionChecker",
    "PlanValidator",
    "GroqProvider",
    "LLMProvider",
    "ProviderError",
    "ToolRegistry",
    "register_all_tools",
]
