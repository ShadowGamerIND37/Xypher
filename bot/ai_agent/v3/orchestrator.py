# ╔══════════════════════════════════════════════════════════════════╗
# ║   Xypher AI V3 — Unified Autonomous Orchestrator                 ║
# ║   © 2026 ShadowGamerIND — MIT License                            ║
# ╚══════════════════════════════════════════════════════════════════╝

from __future__ import annotations

import logging
import os
from typing import Any, Dict, List, Optional

from ..agent import XypherAgent
from ..generators.file_generator import FileGenerator, FileValidationIssue, GeneratedFile
from ..generators.project_generator import CodeDebugResult, ProgressCallback, ProjectGenerationResult, ProjectGenerator
from ..sandbox.runner import DockerSandboxRunner, SandboxExecutionResult
from ..tools.documents import DocumentAnalysisResult, DocumentAnalyzer
from ..tools.github_tools import GitHubAnalysisResult, GitHubAnalyzer
from ..tools.research import ResearchReport, WebResearchEngine
from .task_manager import TaskManager, V3TaskRecord

logger = logging.getLogger("xypher.ai_agent.v3.orchestrator")


class XypherV3Orchestrator:
    """
    Unified Xypher AI V3 engine extending the existing V2 XypherAgent with:
    - Multi-step AI coding & project generation + auto-repair + ZIP packaging
    - Safe Docker code execution sandbox (Python & Node.js)
    - Live internet & technical documentation research
    - Read-only GitHub repository analysis & unified patch generation
    - Image/Screenshot/OCR/PDF/JSON/CSV/Code/ZIP understanding
    - Concurrent async task management with real cancellation
    - V3 Server/User/Project memory integration
    """

    def __init__(self, agent: XypherAgent):
        self.agent = agent
        self.config = agent.global_config
        self.provider = agent.provider
        self.memory = agent.memory
        self.db = agent.db

        self.file_generator = FileGenerator(max_upload_bytes=self.config.max_upload_bytes)
        self.project_generator = ProjectGenerator(
            provider=self.provider,
            file_generator=self.file_generator,
            max_upload_bytes=self.config.max_upload_bytes,
        )
        self.sandbox = DockerSandboxRunner.from_config(self.config)
        self.research = WebResearchEngine(
            provider=self.provider,
            github_token=self.config.github_token,
        )
        self.github = GitHubAnalyzer(
            provider=self.provider,
            github_token=self.config.github_token,
        )
        self.documents = DocumentAnalyzer(
            provider=self.provider,
            max_bytes=self.config.max_attachment_bytes,
            gemini_api_key=(os.getenv("GOOGLE_API_KEY") or "").strip(),
        )
        self.task_manager = TaskManager(
            max_concurrent_tasks=self.config.max_concurrent_tasks,
            max_user_concurrent_tasks=self.config.max_user_concurrent_tasks,
        )

    async def _guild_model(self, guild_id: int) -> Optional[str]:
        await self.agent.initialize()
        if guild_id:
            cfg = await self.db.get_guild_config(guild_id)
            return cfg.model
        return self.config.model

    async def run_project_generation(
        self,
        guild_id: int,
        user_id: int,
        request: str,
        package_zip: bool = True,
        on_progress: Optional[ProgressCallback] = None,
    ) -> tuple[V3TaskRecord, ProjectGenerationResult]:
        model = await self._guild_model(guild_id)

        async def _work(rec: V3TaskRecord) -> ProjectGenerationResult:
            result = await self.project_generator.generate_project(
                request=request,
                model=model,
                package_zip=package_zip,
                on_progress=on_progress,
            )
            if guild_id:
                try:
                    await self.memory.save_project_memory(
                        guild_id=guild_id,
                        user_id=user_id,
                        project_name=result.project_name,
                        language=result.language,
                        summary=result.summary,
                        files=[f.path for f in result.files],
                        metadata={"run_instructions": result.run_instructions[:250]},
                    )
                except Exception as exc:
                    logger.debug("Project memory save skipped: %s", exc)
            return result

        return await self.task_manager.run_managed(
            guild_id=guild_id,
            user_id=user_id,
            kind="project_create",
            title=request[:80],
            coro_factory=_work,
            timeout_seconds=180.0,
        )

    async def run_code_generation(
        self,
        guild_id: int,
        user_id: int,
        language: str,
        description: str,
        filename: Optional[str] = None,
    ) -> tuple[V3TaskRecord, tuple[GeneratedFile, List[FileValidationIssue], str]]:
        model = await self._guild_model(guild_id)

        async def _work(rec: V3TaskRecord) -> tuple[GeneratedFile, List[FileValidationIssue], str]:
            return await self.project_generator.generate_single_file(
                language=language,
                description=description,
                filename=filename,
                model=model,
            )

        return await self.task_manager.run_managed(
            guild_id=guild_id,
            user_id=user_id,
            kind="code_gen",
            title=f"{language}: {description[:65]}",
            coro_factory=_work,
            timeout_seconds=90.0,
        )

    async def run_debug_fix(
        self,
        guild_id: int,
        user_id: int,
        problem: str,
        source_files: Optional[Dict[str, str]] = None,
    ) -> tuple[V3TaskRecord, CodeDebugResult]:
        model = await self._guild_model(guild_id)

        async def _work(rec: V3TaskRecord) -> CodeDebugResult:
            return await self.project_generator.debug_and_fix(
                problem=problem,
                source_files=source_files,
                model=model,
            )

        return await self.task_manager.run_managed(
            guild_id=guild_id,
            user_id=user_id,
            kind="code_debug",
            title=f"Debug: {problem[:65]}",
            coro_factory=_work,
            timeout_seconds=120.0,
        )

    async def run_sandbox_execution(
        self,
        guild_id: int,
        user_id: int,
        code: str,
        language: str = "python",
        extra_files: Optional[Dict[str, str]] = None,
        entrypoint: Optional[str] = None,
        timeout_seconds: Optional[int] = None,
    ) -> tuple[V3TaskRecord, SandboxExecutionResult]:
        async def _work(rec: V3TaskRecord) -> SandboxExecutionResult:
            return await self.sandbox.run_code(
                code=code,
                language=language,
                extra_files=extra_files,
                entrypoint=entrypoint,
                timeout_seconds=timeout_seconds,
            )

        return await self.task_manager.run_managed(
            guild_id=guild_id,
            user_id=user_id,
            kind="sandbox_run",
            title=f"Sandbox ({language})",
            coro_factory=_work,
            timeout_seconds=float((timeout_seconds or self.config.sandbox_timeout_seconds) + 10),
        )

    async def run_research(
        self,
        guild_id: int,
        user_id: int,
        query: str,
        include_github: bool = False,
    ) -> tuple[V3TaskRecord, ResearchReport]:
        model = await self._guild_model(guild_id)

        async def _work(rec: V3TaskRecord) -> ResearchReport:
            return await self.research.research_topic(
                query=query,
                include_github=include_github,
                model=model,
            )

        return await self.task_manager.run_managed(
            guild_id=guild_id,
            user_id=user_id,
            kind="research",
            title=f"Research: {query[:65]}",
            coro_factory=_work,
            timeout_seconds=90.0,
        )

    async def run_github_analysis(
        self,
        guild_id: int,
        user_id: int,
        repo_ref: str,
        mode: str = "explain",
        instruction: str = "",
        target_file: Optional[str] = None,
    ) -> tuple[V3TaskRecord, GitHubAnalysisResult]:
        model = await self._guild_model(guild_id)

        async def _work(rec: V3TaskRecord) -> GitHubAnalysisResult:
            res = await self.github.analyze_repository(
                repo_ref=repo_ref,
                mode=mode,
                instruction=instruction,
                target_file=target_file,
                model=model,
            )
            if res.success and res.metadata and guild_id:
                try:
                    await self.memory.save_project_memory(
                        guild_id=guild_id,
                        user_id=user_id,
                        project_name=res.metadata.repo,
                        language=res.metadata.language,
                        summary=f"GitHub {res.metadata.full_name}: {res.metadata.description[:200]}",
                        files=res.files_inspected,
                        metadata={"repo_url": res.metadata.html_url},
                    )
                except Exception:
                    pass
            return res

        return await self.task_manager.run_managed(
            guild_id=guild_id,
            user_id=user_id,
            kind="github",
            title=f"GitHub ({mode}): {repo_ref[:60]}",
            coro_factory=_work,
            timeout_seconds=120.0,
        )

    async def run_document_analysis(
        self,
        guild_id: int,
        user_id: int,
        filename: str,
        raw: bytes,
        question: str = "",
    ) -> tuple[V3TaskRecord, DocumentAnalysisResult]:
        model = await self._guild_model(guild_id)

        async def _work(rec: V3TaskRecord) -> DocumentAnalysisResult:
            return await self.documents.analyze_bytes(
                filename=filename,
                raw=raw,
                question=question,
                model=model,
            )

        return await self.task_manager.run_managed(
            guild_id=guild_id,
            user_id=user_id,
            kind="analyze",
            title=f"Analyze: {filename[:60]}",
            coro_factory=_work,
            timeout_seconds=90.0,
        )
