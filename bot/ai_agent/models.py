# ╔══════════════════════════════════════════════════════════════════╗
# ║   Xypher AI Agent V2 — Core Data Models                          ║
# ║   © 2026 ShadowGamerIND — MIT License                            ║
# ╚══════════════════════════════════════════════════════════════════╝

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Awaitable, Callable, Dict, List, Optional, Union


class RiskLevel(str, Enum):
    """Risk classification for every registered agent tool."""
    READ = "read"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class ExecutionPolicy(str, Enum):
    """Guild execution confirmation policy."""
    SMART = "smart"
    ALWAYS_CONFIRM = "always_confirm"
    READ_ONLY = "read_only"


class ApprovalStatus(str, Enum):
    """Lifecycle status of an approval request."""
    PENDING = "pending"
    APPROVED = "approved"
    CANCELLED = "cancelled"
    EXPIRED = "expired"
    EXECUTED = "executed"
    FAILED = "failed"


class StepStatus(str, Enum):
    """Execution status of an individual tool step."""
    SUCCESS = "success"
    FAILED = "failed"
    SKIPPED = "skipped"
    PENDING_APPROVAL = "pending_approval"
    DENIED = "denied"


@dataclass
class ToolCallRequest:
    """Normalized representation of a single LLM tool invocation."""
    call_id: str
    tool_name: str
    arguments: Dict[str, Any] = field(default_factory=dict)
    raw_arguments: Optional[str] = None
    parse_error: Optional[str] = None


@dataclass
class ProviderMessage:
    """Normalized LLM assistant turn response."""
    content: str = ""
    tool_calls: List[ToolCallRequest] = field(default_factory=list)
    model: str = ""
    finish_reason: Optional[str] = None
    usage: Dict[str, int] = field(default_factory=dict)
    used_fallback: bool = False


@dataclass
class ToolContext:
    """Validated execution context passed into every tool handler."""
    bot: Any
    guild: Any
    channel: Any
    author: Any
    message: Optional[Any] = None
    request_id: str = ""
    approval_id: Optional[str] = None
    guild_config: Optional["GuildAgentConfig"] = None
    memory: Optional[Any] = None
    audit: Optional[Any] = None
    history_manager: Optional[Any] = None


@dataclass
class ToolResult:
    """Structured result returned by every tool execution."""
    tool_name: str
    success: bool
    summary: str
    data: Dict[str, Any] = field(default_factory=dict)
    error: Optional[str] = None
    target_ids: List[int] = field(default_factory=list)
    previous_state: Optional[Dict[str, Any]] = None
    new_state: Optional[Dict[str, Any]] = None
    reversible: bool = False
    verified: bool = False
    status: StepStatus = StepStatus.SUCCESS
    entities_referenced: List[Dict[str, Any]] = field(default_factory=list)
    operation_id: Optional[str] = None

    def to_llm_payload(self) -> Dict[str, Any]:
        """Produce a compact, safe JSON-serializable payload for the LLM."""
        payload: Dict[str, Any] = {
            "tool": self.tool_name,
            "success": self.success,
            "status": self.status.value,
            "summary": self.summary,
            "verified": self.verified,
        }
        if self.data:
            payload["data"] = self.data
        if self.target_ids:
            payload["target_ids"] = [str(tid) for tid in self.target_ids]
        if self.error:
            payload["error"] = self.error
        if self.operation_id:
            payload["operation_id"] = self.operation_id
        return payload


RiskEvaluator = Callable[[Dict[str, Any]], RiskLevel]
ToolHandler = Callable[[ToolContext, Dict[str, Any]], Awaitable[ToolResult]]


@dataclass
class ToolDefinition:
    """Declarative specification for a registered agent tool."""
    name: str
    description: str
    category: str
    parameters: Dict[str, Any]
    handler: ToolHandler
    risk: Union[RiskLevel, RiskEvaluator] = RiskLevel.READ
    user_permissions: List[str] = field(default_factory=list)
    bot_permissions: List[str] = field(default_factory=list)
    reversible: bool = False
    mutating: bool = False

    def evaluate_risk(self, arguments: Dict[str, Any]) -> RiskLevel:
        if callable(self.risk):
            return self.risk(arguments)
        return self.risk

    def to_openai_schema(self, compact: bool = False) -> Dict[str, Any]:
        if not compact:
            return {
                "type": "function",
                "function": {
                    "name": self.name,
                    "description": self.description,
                    "parameters": self.parameters,
                },
            }

        # Token-efficient schema: keep exact parameter names/types/enums/required, trim verbose prose
        compact_props: Dict[str, Any] = {}
        for prop_name, prop_spec in (self.parameters.get("properties") or {}).items():
            if not isinstance(prop_spec, dict):
                compact_props[prop_name] = prop_spec
                continue
            trimmed: Dict[str, Any] = {}
            for key in ("type", "enum", "items", "minimum", "maximum", "additionalProperties"):
                if key in prop_spec:
                    trimmed[key] = prop_spec[key]
            desc = prop_spec.get("description")
            if isinstance(desc, str) and desc.strip():
                short_desc = desc.strip().split(".")[0]
                if len(short_desc) > 55:
                    short_desc = short_desc[:52].rstrip() + "..."
                trimmed["description"] = short_desc
            compact_props[prop_name] = trimmed

        compact_params: Dict[str, Any] = {
            "type": self.parameters.get("type", "object"),
            "properties": compact_props,
        }
        if self.parameters.get("required"):
            compact_params["required"] = self.parameters["required"]

        short_tool_desc = self.description.strip()
        if len(short_tool_desc) > 90:
            short_tool_desc = short_tool_desc.split(".")[0][:87].rstrip() + "."

        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": short_tool_desc,
                "parameters": compact_params,
            },
        }


@dataclass
class PlannedStep:
    """Validated step inside an execution or approval plan."""
    step_index: int
    tool_name: str
    arguments: Dict[str, Any]
    risk_level: RiskLevel
    description: str
    affected_resources: List[Dict[str, str]] = field(default_factory=list)
    requires_approval: bool = False
    call_id: str = ""


@dataclass
class ExecutionPlan:
    """Structured multi-step plan produced for confirmation or execution."""
    plan_id: str
    guild_id: int
    channel_id: int
    requester_id: int
    instruction: str
    steps: List[PlannedStep] = field(default_factory=list)
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    @property
    def max_risk(self) -> RiskLevel:
        order = [
            RiskLevel.READ,
            RiskLevel.LOW,
            RiskLevel.MEDIUM,
            RiskLevel.HIGH,
            RiskLevel.CRITICAL,
        ]
        if not self.steps:
            return RiskLevel.READ
        return max(self.steps, key=lambda s: order.index(s.risk_level)).risk_level


@dataclass
class ApprovalRequest:
    """Persistent approval request bound to an exact plan hash, guild, and requester."""
    approval_id: str
    guild_id: int
    channel_id: int
    requester_id: int
    plan_hash: str
    plan: ExecutionPlan
    summary: str
    affected_resources: List[Dict[str, str]]
    status: ApprovalStatus = ApprovalStatus.PENDING
    approved_by: Optional[int] = None
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    expires_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    resolved_at: Optional[datetime] = None


@dataclass
class OperationRecord:
    """Recorded operation entry for auditability and rollback."""
    operation_id: str
    plan_id: str
    guild_id: int
    user_id: int
    tool_name: str
    target_ids: List[int]
    previous_state: Optional[Dict[str, Any]]
    new_state: Optional[Dict[str, Any]]
    reversible: bool
    rolled_back: bool
    approval_id: Optional[str]
    status: str
    result_summary: str
    error: Optional[str]
    created_at: str


@dataclass
class GuildAgentConfig:
    """Effective AI Agent configuration for a specific guild."""
    guild_id: int
    enabled: bool = True
    provider: str = "groq"
    model: str = "openai/gpt-oss-120b"
    execution_policy: ExecutionPolicy = ExecutionPolicy.SMART
    max_tool_calls: int = 15
    max_plan_steps: int = 20
    max_execution_seconds: int = 90
    max_retries: int = 3
    approval_ttl_seconds: int = 300
    rate_limit_per_minute: int = 15
    memory_enabled: bool = True
    internet_access: bool = True
    allowed_tools: List[str] = field(default_factory=list)
    disabled_tools: List[str] = field(default_factory=list)
    allowed_roles: List[int] = field(default_factory=list)


@dataclass
class GeneratedAttachment:
    """File/ZIP artifact generated during AI V3 execution for Discord upload."""
    filename: str
    content: bytes
    description: str = ""
    content_type: str = "application/octet-stream"

    @property
    def size_bytes(self) -> int:
        return len(self.content)


@dataclass
class AgentResponse:
    """Final response returned by XypherAgent.handle_instruction."""
    text: str
    request_id: str
    results: List[ToolResult] = field(default_factory=list)
    pending_approval: Optional[ApprovalRequest] = None
    failed_steps: List[ToolResult] = field(default_factory=list)
    skipped_steps: List[ToolResult] = field(default_factory=list)
    verified_summary: Optional[str] = None
    model_used: Optional[str] = None
    iterations: int = 0
    error: Optional[str] = None
    elapsed_ms: int = 0
    instruction: str = ""
    policy_used: str = "smart"
    tokens_used: int = 0
    requester_id: int = 0
    attachments: List[GeneratedAttachment] = field(default_factory=list)
