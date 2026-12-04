# ╔══════════════════════════════════════════════════════════════════╗
# ║   Xypher AI V3 — Autonomous Coding/Research/Sandbox/GitHub Tools ║
# ║   © 2026 ShadowGamerIND — MIT License                            ║
# ╚══════════════════════════════════════════════════════════════════╝

from __future__ import annotations

from typing import Any, Dict, List

from ..models import GeneratedAttachment, RiskLevel, StepStatus, ToolContext, ToolDefinition, ToolResult
from ..tool_registry import ToolRegistry


def _get_v3(ctx: ToolContext) -> Any:
    bot = getattr(ctx, "bot", None)
    v3 = getattr(bot, "ai_v3", None) if bot is not None else None
    return v3


def _attach_to_context(ctx: ToolContext, attachments: List[GeneratedAttachment]) -> None:
    if not attachments:
        return
    bag = getattr(ctx, "_generated_attachments", None)
    if bag is None:
        bag = []
        setattr(ctx, "_generated_attachments", bag)
    bag.extend(attachments)


async def generate_project_zip_tool(ctx: ToolContext, args: Dict[str, Any]) -> ToolResult:
    v3 = _get_v3(ctx)
    if v3 is None:
        return ToolResult(
            tool_name="generate_project_zip",
            success=False,
            summary="Xypher AI V3 project generator is not initialized.",
            error="V3 orchestrator unavailable.",
            status=StepStatus.FAILED,
        )
    request = str(args["request"]).strip()
    package_zip = bool(args.get("package_zip", True))
    guild_id = getattr(ctx.guild, "id", 0)
    user_id = getattr(ctx.author, "id", 0)
    _, result = await v3.run_project_generation(
        guild_id=guild_id,
        user_id=user_id,
        request=request,
        package_zip=package_zip,
    )
    _attach_to_context(ctx, result.attachments)
    zip_note = (
        f" packaged as downloadable Discord attachment `{result.zip_package.archive_name}` "
        f"({result.zip_package.compressed_bytes / 1024:.1f} KB)."
        if result.zip_package
        else "."
    )
    return ToolResult(
        tool_name="generate_project_zip",
        success=True,
        summary=f"Generated `{result.project_name}` ({result.language}, {len(result.files)} files){zip_note}",
        data={
            "project_name": result.project_name,
            "language": result.language,
            "files": [f.path for f in result.files],
            "file_tree": result.file_tree,
            "archive_name": result.zip_package.archive_name if result.zip_package else None,
            "archive_size_kb": round(result.zip_package.compressed_bytes / 1024, 1) if result.zip_package else None,
            "attached_to_discord": bool(result.attachments),
            "run_instructions": result.run_instructions,
            "validation_issues": len(result.validation_issues),
        },
        verified=True,
    )


async def generate_code_file_tool(ctx: ToolContext, args: Dict[str, Any]) -> ToolResult:
    v3 = _get_v3(ctx)
    if v3 is None:
        return ToolResult(
            tool_name="generate_code_file",
            success=False,
            summary="Xypher AI V3 code generator is not initialized.",
            error="V3 orchestrator unavailable.",
            status=StepStatus.FAILED,
        )
    language = str(args["language"]).strip()
    description = str(args["description"]).strip()
    filename = args.get("filename")
    guild_id = getattr(ctx.guild, "id", 0)
    user_id = getattr(ctx.author, "id", 0)
    _, (gf, issues, _) = await v3.run_code_generation(
        guild_id=guild_id,
        user_id=user_id,
        language=language,
        description=description,
        filename=filename,
    )
    _attach_to_context(ctx, [gf.to_attachment()])
    return ToolResult(
        tool_name="generate_code_file",
        success=True,
        summary=f"Generated `{gf.path}` ({gf.size_bytes} bytes, {len(issues)} syntax issue(s)).",
        data={"path": gf.path, "size_bytes": gf.size_bytes, "issues": [i.message for i in issues]},
        verified=True,
    )


async def run_code_sandbox_tool(ctx: ToolContext, args: Dict[str, Any]) -> ToolResult:
    v3 = _get_v3(ctx)
    if v3 is None:
        return ToolResult(
            tool_name="run_code_sandbox",
            success=False,
            summary="Docker sandbox runner is unavailable.",
            error="V3 orchestrator unavailable.",
            status=StepStatus.FAILED,
        )
    guild_id = getattr(ctx.guild, "id", 0)
    user_id = getattr(ctx.author, "id", 0)
    _, res = await v3.run_sandbox_execution(
        guild_id=guild_id,
        user_id=user_id,
        code=str(args["code"]),
        language=str(args.get("language", "python")),
    )
    return ToolResult(
        tool_name="run_code_sandbox",
        success=res.success,
        summary=(
            f"Docker sandbox ({res.language}) exited with code {res.exit_code} in {res.elapsed_ms}ms."
            if res.success
            else (res.error or "Sandbox execution failed.")
        ),
        data={
            "exit_code": res.exit_code,
            "stdout": res.stdout[:2000],
            "stderr": res.stderr[:2000],
            "timed_out": res.timed_out,
            "sandbox_unavailable": res.sandbox_unavailable,
        },
        error=res.error,
        verified=res.success,
        status=StepStatus.SUCCESS if res.success else StepStatus.FAILED,
    )


async def deep_web_research_tool(ctx: ToolContext, args: Dict[str, Any]) -> ToolResult:
    v3 = _get_v3(ctx)
    if v3 is None:
        return ToolResult(
            tool_name="deep_web_research",
            success=False,
            summary="Web research engine is unavailable.",
            error="V3 orchestrator unavailable.",
            status=StepStatus.FAILED,
        )
    if ctx.guild_config and not ctx.guild_config.internet_access:
        return ToolResult(
            tool_name="deep_web_research",
            success=False,
            summary="Internet research is disabled for this server.",
            error="internet_access disabled",
            status=StepStatus.DENIED,
        )
    guild_id = getattr(ctx.guild, "id", 0)
    user_id = getattr(ctx.author, "id", 0)
    _, report = await v3.run_research(
        guild_id=guild_id,
        user_id=user_id,
        query=str(args["query"]),
        include_github=bool(args.get("include_github", False)),
    )
    return ToolResult(
        tool_name="deep_web_research",
        success=report.success,
        summary=report.summary[:600] if report.success else (report.error or "Research failed."),
        data={
            "sources": [{"title": s.title, "url": s.url} for s in report.sources[:6]],
            "pages_read": report.pages_read,
            "summary": report.summary[:2400],
        },
        error=report.error,
        verified=report.success,
        status=StepStatus.SUCCESS if report.success else StepStatus.FAILED,
    )


async def analyze_github_repo_tool(ctx: ToolContext, args: Dict[str, Any]) -> ToolResult:
    v3 = _get_v3(ctx)
    if v3 is None:
        return ToolResult(
            tool_name="analyze_github_repo",
            success=False,
            summary="GitHub analyzer is unavailable.",
            error="V3 orchestrator unavailable.",
            status=StepStatus.FAILED,
        )
    guild_id = getattr(ctx.guild, "id", 0)
    user_id = getattr(ctx.author, "id", 0)
    _, res = await v3.run_github_analysis(
        guild_id=guild_id,
        user_id=user_id,
        repo_ref=str(args["repo"]),
        mode=str(args.get("mode", "explain")),
        instruction=str(args.get("instruction", "")),
        target_file=args.get("target_file"),
    )
    _attach_to_context(ctx, res.attachments)
    return ToolResult(
        tool_name="analyze_github_repo",
        success=res.success,
        summary=f"Analyzed `{res.repo_full_name}` ({res.mode}, {len(res.files_inspected)} files inspected)." if res.success else (res.error or "GitHub analysis failed."),
        data={
            "repo": res.repo_full_name,
            "mode": res.mode,
            "files_inspected": res.files_inspected,
            "summary": res.summary[:2500],
            "has_patch": bool(res.patch_diff),
        },
        error=res.error,
        verified=res.success,
        status=StepStatus.SUCCESS if res.success else StepStatus.FAILED,
    )


async def recall_memory_tool(ctx: ToolContext, args: Dict[str, Any]) -> ToolResult:
    if ctx.memory is None:
        return ToolResult(tool_name="recall_memory", success=False, summary="Memory is unavailable.", status=StepStatus.FAILED)
    guild_id = getattr(ctx.guild, "id", 0)
    user_id = getattr(ctx.author, "id", 0)
    query = str(args.get("query") or "").strip()
    matches = await ctx.memory.search_relevant_conversations(guild_id, user_id, query, limit=5) if query else []
    projects = await ctx.memory.list_projects(guild_id, user_id, limit=5)
    server_mem = await ctx.memory.get_server_memory(guild_id)
    return ToolResult(
        tool_name="recall_memory",
        success=True,
        summary=f"Recalled {len(matches)} relevant message(s), {len(projects)} project(s), and {len(server_mem)} server memory note(s).",
        data={"matches": matches, "projects": projects, "server_memory": server_mem},
        verified=True,
    )


def register_v3_tools(registry: ToolRegistry) -> None:
    """Register Xypher AI V3 coding, file/ZIP, sandbox, research, GitHub & memory tools."""
    v3_tools = [
        ToolDefinition(
            name="generate_project_zip",
            description="Plan, generate, validate, and package a complete multi-file software project (Python, JS/Node, Flask, FastAPI, Discord bot, HTML/CSS, Minecraft plugin) as a Discord ZIP attachment.",
            category="coding",
            parameters={
                "type": "object",
                "properties": {
                    "request": {"type": "string", "minLength": 5, "maxLength": 2000, "description": "Detailed project specification"},
                    "package_zip": {"type": "boolean", "description": "Package all generated files into a ZIP archive (default true)"},
                },
                "required": ["request"],
                "additionalProperties": False,
            },
            handler=generate_project_zip_tool,
            risk=RiskLevel.READ,
            mutating=False,
        ),
        ToolDefinition(
            name="generate_code_file",
            description="Generate a single validated source/config file (.py, .js, .ts, .html, .css, .json, .yaml, .sql, .sh, .md, etc.) and attach it directly to Discord.",
            category="coding",
            parameters={
                "type": "object",
                "properties": {
                    "language": {"type": "string", "minLength": 1, "maxLength": 40, "description": "Programming language or file format"},
                    "description": {"type": "string", "minLength": 3, "maxLength": 1500, "description": "What the file should implement"},
                    "filename": {"type": "string", "maxLength": 120, "description": "Optional filename such as app.py or schema.sql"},
                },
                "required": ["language", "description"],
                "additionalProperties": False,
            },
            handler=generate_code_file_tool,
            risk=RiskLevel.READ,
            mutating=False,
        ),
        ToolDefinition(
            name="run_code_sandbox",
            description="Execute Python or Node.js code safely inside an isolated non-root Docker container with CPU, memory, network, and timeout limits.",
            category="coding",
            parameters={
                "type": "object",
                "properties": {
                    "language": {"type": "string", "enum": ["python", "javascript", "node"], "description": "Runtime language"},
                    "code": {"type": "string", "minLength": 1, "maxLength": 20000, "description": "Code to execute inside sandbox"},
                },
                "required": ["language", "code"],
                "additionalProperties": False,
            },
            handler=run_code_sandbox_tool,
            risk=RiskLevel.READ,
            mutating=False,
        ),
        ToolDefinition(
            name="deep_web_research",
            description="Search the live web & technical documentation, read top pages safely, and return a cited summary with source links.",
            category="research",
            parameters={
                "type": "object",
                "properties": {
                    "query": {"type": "string", "minLength": 2, "maxLength": 400, "description": "Search query or public documentation URL"},
                    "include_github": {"type": "boolean", "description": "Also search GitHub repositories"},
                },
                "required": ["query"],
                "additionalProperties": False,
            },
            handler=deep_web_research_tool,
            risk=RiskLevel.READ,
            mutating=False,
        ),
        ToolDefinition(
            name="analyze_github_repo",
            description="Inspect a public GitHub repository (read-only): explain architecture, audit bugs, generate docs, or produce a unified Git patch.",
            category="github",
            parameters={
                "type": "object",
                "properties": {
                    "repo": {"type": "string", "minLength": 3, "maxLength": 200, "description": "owner/repo or https://github.com/owner/repo"},
                    "mode": {"type": "string", "enum": ["explain", "bugs", "docs", "patch"], "description": "Analysis mode"},
                    "instruction": {"type": "string", "maxLength": 600, "description": "Optional specific focus or patch instruction"},
                    "target_file": {"type": "string", "maxLength": 200, "description": "Optional specific file path inside repo"},
                },
                "required": ["repo"],
                "additionalProperties": False,
            },
            handler=analyze_github_repo_tool,
            risk=RiskLevel.READ,
            mutating=False,
        ),
        ToolDefinition(
            name="recall_memory",
            description="Search relevant earlier conversations, saved projects, and server-level AI memory for this guild and user.",
            category="utility",
            parameters={
                "type": "object",
                "properties": {
                    "query": {"type": "string", "maxLength": 200, "description": "Keywords to search previous conversations"},
                },
                "additionalProperties": False,
            },
            handler=recall_memory_tool,
            risk=RiskLevel.READ,
            mutating=False,
        ),
    ]
    for tool in v3_tools:
        registry.register(tool)
