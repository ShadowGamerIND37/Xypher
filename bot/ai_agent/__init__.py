# ╔══════════════════════════════════════════════════════════════════╗
# ║   Xypher AI V3 Package (V2 Server Agent + V3 Coding & Research)  ║
# ║   © 2026 ShadowGamerIND — MIT License                            ║
# ╚══════════════════════════════════════════════════════════════════╝

from .agent import XypherAgent
from .approvals import ApprovalManager, ApprovalView, requires_confirmation
from .audit import AuditLogger, OperationHistoryManager
from .config import AgentGlobalConfig, ProviderEndpointConfig
from .context import ServerContextBuilder
from .database import AgentDatabase
from .execution import ToolExecutor
from .generators import (
    SUPPORTED_EXTENSIONS,
    CodeDebugResult,
    FileGenerator,
    GeneratedFile,
    MediaGenerationResult,
    ProjectGenerationResult,
    ProjectGenerator,
    create_zip_bytes,
    generate_banner,
    generate_gif,
    generate_image,
    generate_logo,
    inspect_zip_bytes,
    safe_extract_zip,
)
from .release_info import (
    AI_ENGINE_VERSION,
    BOT_FULL_VERSION,
    BOT_VERSION,
    RELEASES,
    ChangelogBrowserView,
    ReleaseNote,
    build_changelog_embed,
    build_version_embed,
    format_changelog_markdown,
    get_release,
)
from .memory import AgentMemory
from .models import (
    AgentResponse,
    ApprovalRequest,
    ApprovalStatus,
    ExecutionPlan,
    ExecutionPolicy,
    GeneratedAttachment,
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
from .output_engine import (
    AIChatOutputView,
    ExtractedCodeBlock,
    OutputTheme,
    build_output_embeds,
    classify_response,
    convert_markdown_tables,
    extract_code_blocks,
    format_ai_output,
    humanize_latex_math,
    package_code_blocks_as_file,
    paginate_markdown,
    should_use_rich_embed,
    split_plain_markdown,
    strip_markdown_for_plain_copy,
)
from .permissions import PermissionChecker
from .planner import PlanValidator
from .provider import (
    GroqProvider,
    LLMProvider,
    MultiProviderRouter,
    OpenAICompatibleProvider,
    ProviderError,
    create_provider,
)
from .report_ui import AgentReportView, build_result_embed, build_result_embeds, build_steps_detail_embed
from .sandbox import DockerSandboxRunner, SandboxExecutionResult, SandboxPolicy, SandboxWorkspace
from .tool_registry import ToolRegistry
from .tools import register_all_tools
from .tools.documents import DocumentAnalysisResult, DocumentAnalyzer
from .tools.github_tools import GitHubAnalysisResult, GitHubAnalyzer
from .tools.research import ResearchReport, WebResearchEngine
from .v3 import (
    DiscordProgressTracker,
    ProjectDeliveryView,
    TaskManager,
    TaskState,
    V3CodeActionView,
    V3PaginatedEmbedView,
    V3TaskRecord,
    XypherV3Orchestrator,
    attachments_to_discord_files,
)
from .v4 import (
    DataAnalysisResult,
    DataAnalyzer,
    LiveDataEngine,
    convert_data_format,
    convert_units,
    render_bar_chart,
    render_histogram_chart,
    render_line_chart,
    scientific_calculate,
    text_crypto_utility,
)

__all__ = [
    "XypherAgent",
    "XypherV3Orchestrator",
    "ApprovalManager",
    "ApprovalView",
    "AgentReportView",
    "AIChatOutputView",
    "ExtractedCodeBlock",
    "OutputTheme",
    "build_output_embeds",
    "classify_response",
    "convert_markdown_tables",
    "extract_code_blocks",
    "format_ai_output",
    "humanize_latex_math",
    "package_code_blocks_as_file",
    "paginate_markdown",
    "should_use_rich_embed",
    "strip_markdown_for_plain_copy",
    "build_result_embed",
    "build_steps_detail_embed",
    "requires_confirmation",
    "AuditLogger",
    "OperationHistoryManager",
    "AgentGlobalConfig",
    "ProviderEndpointConfig",
    "ServerContextBuilder",
    "AgentDatabase",
    "ToolExecutor",
    "AgentMemory",
    "AgentResponse",
    "ApprovalRequest",
    "ApprovalStatus",
    "ExecutionPlan",
    "ExecutionPolicy",
    "GeneratedAttachment",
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
    "OpenAICompatibleProvider",
    "LLMProvider",
    "ProviderError",
    "create_provider",
    "ToolRegistry",
    "register_all_tools",
    "SUPPORTED_EXTENSIONS",
    "FileGenerator",
    "GeneratedFile",
    "ProjectGenerator",
    "ProjectGenerationResult",
    "CodeDebugResult",
    "create_zip_bytes",
    "inspect_zip_bytes",
    "safe_extract_zip",
    "DockerSandboxRunner",
    "SandboxExecutionResult",
    "SandboxPolicy",
    "SandboxWorkspace",
    "WebResearchEngine",
    "ResearchReport",
    "GitHubAnalyzer",
    "GitHubAnalysisResult",
    "DocumentAnalyzer",
    "DocumentAnalysisResult",
    "TaskManager",
    "TaskState",
    "V3TaskRecord",
    "DiscordProgressTracker",
    "ProjectDeliveryView",
    "V3CodeActionView",
    "V3PaginatedEmbedView",
    "attachments_to_discord_files",
]
