# ╔══════════════════════════════════════════════════════════════════╗
# ║   Xypher AI V3 — Multi-Step AI Coding & Project Generator        ║
# ║   © 2026 ShadowGamerIND — MIT License                            ║
# ╚══════════════════════════════════════════════════════════════════╝

from __future__ import annotations

import difflib
import json
import logging
import re
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable, Dict, List, Optional

from ..models import GeneratedAttachment
from ..provider import LLMProvider, ProviderError
from ..security import redact_secrets
from .file_generator import (
    FileGenerator,
    FileValidationIssue,
    GeneratedFile,
    extension_for_language,
    normalize_safe_relpath,
    parse_files_from_ai_response,
    validate_file_syntax,
)
from .zip_generator import ZipPackageResult, create_zip_bytes

logger = logging.getLogger("xypher.ai_agent.generators.project")

ProgressCallback = Callable[[str, str, int, int], Awaitable[None]]


@dataclass
class ProjectGenerationResult:
    project_name: str
    language: str
    summary: str
    files: List[GeneratedFile] = field(default_factory=list)
    file_tree: str = ""
    zip_package: Optional[ZipPackageResult] = None
    attachments: List[GeneratedAttachment] = field(default_factory=list)
    validation_issues: List[FileValidationIssue] = field(default_factory=list)
    repaired_files: List[str] = field(default_factory=list)
    run_instructions: str = ""
    model_used: str = ""
    warnings: List[str] = field(default_factory=list)


@dataclass
class CodeDebugResult:
    root_cause: str
    explanation: str
    fixed_files: List[GeneratedFile] = field(default_factory=list)
    unified_diff: str = ""
    attachments: List[GeneratedAttachment] = field(default_factory=list)
    model_used: str = ""


def _extract_json_object(raw: str) -> Optional[Dict[str, Any]]:
    if not raw:
        return None
    text = raw.strip()
    candidates = [text]
    candidates.extend(re.findall(r"```(?:json)?\s*(\{.*?\})\s*```", text, flags=re.DOTALL))
    s, e = text.find("{"), text.rfind("}")
    if s != -1 and e > s:
        candidates.append(text[s : e + 1])
    for cand in candidates:
        try:
            obj = json.loads(cand)
            if isinstance(obj, dict):
                return obj
        except json.JSONDecodeError:
            continue
    return None


class ProjectGenerator:
    """
    Autonomous multi-step AI Coding Engine:
    1. Plans complete project architecture (nested folders, deps, README).
    2. Generates complete, real, non-placeholder source files in batches.
    3. Runs static syntax validation (Python AST, JSON, YAML, XML).
    4. Automatically repairs syntax errors via targeted LLM self-correction.
    5. Packages into a clean ZIP archive and/or Discord file attachments.
    """

    def __init__(
        self,
        provider: LLMProvider,
        file_generator: Optional[FileGenerator] = None,
        max_upload_bytes: int = 8 * 1024 * 1024,
    ):
        self.provider = provider
        self.max_upload_bytes = max_upload_bytes
        self.file_generator = file_generator or FileGenerator(max_upload_bytes=max_upload_bytes)

    async def generate_project(
        self,
        request: str,
        model: Optional[str] = None,
        package_zip: bool = True,
        max_files: int = 18,
        on_progress: Optional[ProgressCallback] = None,
    ) -> ProjectGenerationResult:
        """Plan, generate, validate, auto-repair, and package a complete multi-file project."""
        total_steps = 4
        model_used = model or ""

        if on_progress:
            await on_progress("planning", "Designing project architecture & file manifest...", 1, total_steps)

        blueprint = await self._plan_project_blueprint(request, model=model, max_files=max_files)
        project_name = str(blueprint.get("project_name") or "xypher-project").strip()
        language = str(blueprint.get("language") or "python").strip()
        summary = str(blueprint.get("summary") or f"Generated project for: {request[:120]}").strip()
        run_instructions = str(blueprint.get("run_instructions") or "").strip()
        planned_files: List[Dict[str, str]] = blueprint.get("files") or []

        if on_progress:
            await on_progress(
                "generating",
                f"Generating {len(planned_files)} file(s) for `{project_name}`...",
                2,
                total_steps,
            )

        generated_files, gen_model = await self._generate_files_in_batches(
            request=request,
            project_name=project_name,
            language=language,
            summary=summary,
            planned_files=planned_files,
            model=model,
        )
        model_used = gen_model or model_used

        if not generated_files:
            raise ProviderError("The AI model did not return any parseable project files.")

        if on_progress:
            await on_progress(
                "validating",
                f"Validating syntax & structure of {len(generated_files)} file(s)...",
                3,
                total_steps,
            )

        generated_files, remaining_issues, repaired = await self._validate_and_repair(
            generated_files,
            model=model,
        )

        # Materialize & verify on temp workspace then immediately clean up
        temp_ws = None
        try:
            temp_ws = self.file_generator.write_to_temp_workspace(generated_files)
        finally:
            self.file_generator.cleanup_workspace(temp_ws)

        if on_progress:
            await on_progress(
                "packaging",
                "Packaging verified project archive & summary...",
                4,
                total_steps,
            )

        file_tree = self.file_generator.build_file_tree(generated_files, root_name=project_name)
        zip_pkg: Optional[ZipPackageResult] = None
        attachments: List[GeneratedAttachment] = []
        warnings: List[str] = []

        if package_zip or len(generated_files) > 3:
            zip_pkg = create_zip_bytes(
                generated_files,
                project_name=project_name,
                max_zip_bytes=self.max_upload_bytes,
            )
            attachments.append(
                zip_pkg.to_attachment(
                    description=f"Complete `{project_name}` project ({zip_pkg.file_count} files)"
                )
            )
        else:
            attachments, warnings = self.file_generator.build_discord_attachments(generated_files)

        return ProjectGenerationResult(
            project_name=project_name,
            language=language,
            summary=redact_secrets(summary),
            files=generated_files,
            file_tree=file_tree,
            zip_package=zip_pkg,
            attachments=attachments,
            validation_issues=remaining_issues,
            repaired_files=repaired,
            run_instructions=redact_secrets(run_instructions),
            model_used=model_used,
            warnings=warnings,
        )

    async def _plan_project_blueprint(
        self,
        request: str,
        model: Optional[str],
        max_files: int,
    ) -> Dict[str, Any]:
        sys_prompt = (
            "You are Xypher AI V3, a principal software architect. "
            "Plan a clean, complete, production-ready project structure for the user's request.\n"
            f"Keep the project between 2 and {max_files} well-organized files. "
            "Always include dependency files (requirements.txt or package.json or pom.xml) and README.md.\n"
            "Never hardcode real secrets or tokens; use environment variables and .env.example.\n"
            "Respond ONLY with valid JSON matching:\n"
            '{"project_name": "slug-name", "language": "python|javascript|typescript|html|java|...", '
            '"summary": "1-2 sentence overview", "run_instructions": "exact shell steps to run", '
            '"files": [{"path": "relative/path.ext", "purpose": "concise role"}]}'
        )
        resp = await self.provider.chat_completion(
            messages=[
                {"role": "system", "content": sys_prompt},
                {"role": "user", "content": request},
            ],
            tools=None,
            model=model,
            temperature=0.2,
            max_tokens=1200,
        )
        parsed = _extract_json_object(resp.content)
        if parsed and isinstance(parsed.get("files"), list) and parsed["files"]:
            cleaned_files = []
            for item in parsed["files"][:max_files]:
                if not isinstance(item, dict) or not item.get("path"):
                    continue
                try:
                    rel = normalize_safe_relpath(str(item["path"]))
                except ValueError:
                    continue
                cleaned_files.append({"path": rel, "purpose": str(item.get("purpose") or "")})
            if cleaned_files:
                parsed["files"] = cleaned_files
                return parsed

        # Safe fallback blueprint if model returned non-JSON
        return {
            "project_name": "xypher-project",
            "language": "python",
            "summary": f"Project generated for: {request[:120]}",
            "run_instructions": "See README.md for setup and execution instructions.",
            "files": [
                {"path": "main.py", "purpose": "Main application entrypoint"},
                {"path": "requirements.txt", "purpose": "Dependencies"},
                {"path": "README.md", "purpose": "Documentation and usage"},
            ],
        }

    async def _generate_files_in_batches(
        self,
        request: str,
        project_name: str,
        language: str,
        summary: str,
        planned_files: List[Dict[str, str]],
        model: Optional[str],
        batch_size: int = 3,
    ) -> tuple[List[GeneratedFile], str]:
        all_generated: List[GeneratedFile] = []
        seen_paths: set = set()
        effective_batch = 4 if len(planned_files) <= 4 else batch_size
        manifest_text = "\n".join(f"- {f['path']}: {f.get('purpose', '')}" for f in planned_files)
        model_used = model or ""

        for start in range(0, len(planned_files), effective_batch):
            raw_batch = planned_files[start : start + effective_batch]
            batch = [f for f in raw_batch if f["path"] not in seen_paths]
            if not batch:
                continue
            batch_paths = ", ".join(f["path"] for f in batch)
            already_generated = [f.path for f in all_generated]

            sys_prompt = (
                "You are Xypher AI V4, an expert full-stack software engineer.\n"
                "Generate COMPLETE, WORKING, production-quality code for ONLY the requested batch of files.\n"
                "STRICT RULES:\n"
                "- Write full implementations — NEVER write TODO stubs, placeholders, or '# implement here'.\n"
                "- Ensure imports, routes, templates, and symbols match the full project manifest cleanly.\n"
                "- Never hardcode real API keys, tokens, or credentials.\n"
                "- Output EVERY file using this EXACT delimiter format (no JSON escaping needed!):\n"
                "===FILE: exact/path.ext===\n"
                "<complete raw file content>\n"
                "===END_FILE==="
            )
            user_prompt = (
                f"Project: {project_name} ({language})\n"
                f"Goal: {request}\n"
                f"Summary: {summary}\n\n"
                f"Full Project Manifest:\n{manifest_text}\n\n"
                f"Already generated: {', '.join(already_generated) or 'none'}\n"
                f"GENERATE THESE EXACT FILES NOW: {batch_paths}"
            )

            resp = await self.provider.chat_completion(
                messages=[
                    {"role": "system", "content": sys_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                tools=None,
                model=model,
                temperature=0.2,
                max_tokens=4096,
            )
            model_used = resp.model or model_used
            parsed_batch = parse_files_from_ai_response(resp.content)

            # Fallback salvage: if batch returned 0 parseable files, generate each planned file cleanly!
            if not parsed_batch:
                for item in batch:
                    target_path = item["path"]
                    purpose = item.get("purpose") or "Project source file"
                    try:
                        retry_resp = await self.provider.chat_completion(
                            messages=[
                                {
                                    "role": "system",
                                    "content": (
                                        f"Write the complete, working content of `{target_path}` ({purpose}). "
                                        f"Output ONLY:\n===FILE: {target_path}===\n<file content>\n===END_FILE==="
                                    ),
                                },
                                {
                                    "role": "user",
                                    "content": f"Project: {project_name} ({language})\nGoal: {request}\nManifest:\n{manifest_text}",
                                },
                            ],
                            tools=None,
                            model=model,
                            temperature=0.2,
                            max_tokens=2400,
                        )
                        model_used = retry_resp.model or model_used
                        retry_files = parse_files_from_ai_response(retry_resp.content)
                        if retry_files:
                            retry_files[0].path = target_path
                            parsed_batch.append(retry_files[0])
                        elif retry_resp.content and retry_resp.content.strip():
                            raw_body = re.sub(r"^```[a-zA-Z0-9_.:/-]*\r?\n|\r?\n```$", "", retry_resp.content.strip())
                            parsed_batch.append(GeneratedFile(path=target_path, content=raw_body, description=purpose))
                    except Exception as exc:
                        logger.warning("Fallback single-file generation failed for %s: %s", target_path, exc)

            all_generated.extend(parsed_batch)
            seen_paths.update(gf.path for gf in parsed_batch)

        # Deduplicate preserving last version
        by_path: Dict[str, GeneratedFile] = {}
        for f in all_generated:
            by_path[f.path] = f
        return list(by_path.values()), model_used

    async def _validate_and_repair(
        self,
        files: List[GeneratedFile],
        model: Optional[str],
        max_repair_rounds: int = 1,
    ) -> tuple[List[GeneratedFile], List[FileValidationIssue], List[str]]:
        current = list(files)
        repaired_paths: List[str] = []

        for _ in range(max_repair_rounds + 1):
            all_issues: List[FileValidationIssue] = []
            broken_files: Dict[str, List[FileValidationIssue]] = {}
            for f in current:
                issues = validate_file_syntax(f)
                if issues:
                    all_issues.extend(issues)
                    broken_files[f.path] = issues

            if not broken_files:
                return current, [], repaired_paths

            if len(repaired_paths) >= len(broken_files) * max_repair_rounds and max_repair_rounds == 0:
                return current, all_issues, repaired_paths

            # Attempt targeted auto-repair for broken files
            next_files: List[GeneratedFile] = []
            did_repair_any = False
            for f in current:
                if f.path not in broken_files:
                    next_files.append(f)
                    continue
                err_desc = "; ".join(
                    f"{iss.message}" + (f" (line {iss.line})" if iss.line else "")
                    for iss in broken_files[f.path]
                )
                try:
                    fixed = await self._repair_single_file(f, err_desc, model=model)
                    if fixed is not None:
                        next_files.append(fixed)
                        repaired_paths.append(f.path)
                        did_repair_any = True
                        continue
                except Exception as exc:
                    logger.debug("Auto-repair skipped for %s: %s", f.path, exc)
                next_files.append(f)

            current = next_files
            if not did_repair_any:
                break

        final_issues: List[FileValidationIssue] = []
        for f in current:
            final_issues.extend(validate_file_syntax(f))
        return current, final_issues, repaired_paths

    async def _repair_single_file(
        self,
        file: GeneratedFile,
        error_description: str,
        model: Optional[str],
    ) -> Optional[GeneratedFile]:
        resp = await self.provider.chat_completion(
            messages=[
                {
                    "role": "system",
                    "content": (
                        "Fix the syntax error in the provided file. Output ONLY:\n"
                        f"===FILE: {file.path}===\n<complete fixed file content>\n===END_FILE==="
                    ),
                },
                {
                    "role": "user",
                    "content": (
                        f"File: {file.path}\n"
                        f"Validation error: {error_description}\n\n"
                        f"Current content:\n```\n{file.content}\n```"
                    ),
                },
            ],
            tools=None,
            model=model,
            temperature=0.1,
            max_tokens=2400,
        )
        parsed = parse_files_from_ai_response(resp.content)
        if parsed:
            repaired = parsed[0]
            repaired.path = file.path
            return repaired
        return None

    async def generate_single_file(
        self,
        language: str,
        description: str,
        filename: Optional[str] = None,
        model: Optional[str] = None,
    ) -> tuple[GeneratedFile, List[FileValidationIssue], str]:
        """Generate a single clean, validated code file."""
        ext = extension_for_language(language)
        default_name = filename or f"solution{ext}"
        safe_name = normalize_safe_relpath(default_name)

        resp = await self.provider.chat_completion(
            messages=[
                {
                    "role": "system",
                    "content": (
                        f"You are Xypher AI V3. Write clean, complete, production-ready {language} code. "
                        "Return ONLY valid JSON: "
                        '{"files": [{"path": "' + safe_name + '", "content": "...", "description": "..."}]}'
                    ),
                },
                {"role": "user", "content": description},
            ],
            tools=None,
            model=model,
            temperature=0.2,
            max_tokens=2400,
        )
        parsed = parse_files_from_ai_response(resp.content)
        if parsed:
            gf = parsed[0]
            gf.path = safe_name
        else:
            cleaned = re.sub(r"^```[a-zA-Z0-9_-]*\s*|\s*```$", "", resp.content.strip())
            gf = GeneratedFile(path=safe_name, content=cleaned, description=description[:120])

        repaired_list, issues, _ = await self._validate_and_repair([gf], model=model)
        return repaired_list[0], issues, resp.model or (model or "")

    async def debug_and_fix(
        self,
        problem: str,
        source_files: Optional[Dict[str, str]] = None,
        model: Optional[str] = None,
    ) -> CodeDebugResult:
        """Diagnose tracebacks/bugs in code or uploaded project files, return fixed files + unified diff."""
        files_context = ""
        if source_files:
            chunks = []
            for path, content in list(source_files.items())[:12]:
                chunks.append(f"--- FILE: {path} ---\n{content[:5000]}")
            files_context = "\n\n".join(chunks)

        sys_prompt = (
            "You are Xypher AI V3, a senior debugging & reliability engineer.\n"
            "Analyze the traceback/problem and source code carefully. Identify the exact root cause "
            "and provide complete fixed file contents (never partial diffs inside `content`).\n"
            "Respond ONLY with valid JSON:\n"
            '{"root_cause": "concise root cause", "explanation": "clear fix explanation", '
            '"files": [{"path": "file.py", "content": "full fixed content"}]}'
        )
        user_prompt = f"Problem / Traceback:\n{problem}\n"
        if files_context:
            user_prompt += f"\nSource Files:\n{files_context}"

        resp = await self.provider.chat_completion(
            messages=[
                {"role": "system", "content": sys_prompt},
                {"role": "user", "content": user_prompt},
            ],
            tools=None,
            model=model,
            temperature=0.15,
            max_tokens=2800,
        )
        obj = _extract_json_object(resp.content) or {}
        root_cause = str(obj.get("root_cause") or "Identified issue in provided code.")
        explanation = str(obj.get("explanation") or resp.content[:1500])
        fixed_files = parse_files_from_ai_response(resp.content)
        if fixed_files:
            fixed_files, _, _ = await self._validate_and_repair(fixed_files, model=model)

        # Build unified git-style diff against provided original files
        diff_blocks: List[str] = []
        orig_map = source_files or {}
        for ff in fixed_files:
            if ff.path in orig_map:
                diff = list(
                    difflib.unified_diff(
                        orig_map[ff.path].splitlines(keepends=True),
                        ff.content.splitlines(keepends=True),
                        fromfile=f"a/{ff.path}",
                        tofile=f"b/{ff.path}",
                    )
                )
                if diff:
                    diff_blocks.append("".join(diff))

        attachments: List[GeneratedAttachment] = []
        if len(fixed_files) > 3:
            pkg = create_zip_bytes(fixed_files, project_name="xypher-fixed-code", max_zip_bytes=self.max_upload_bytes)
            attachments.append(pkg.to_attachment("Fixed source files archive"))
        else:
            attachments, _ = self.file_generator.build_discord_attachments(fixed_files)

        unified_diff = "\n".join(diff_blocks)
        if unified_diff:
            attachments.append(
                GeneratedAttachment(
                    filename="fix.patch",
                    content=unified_diff.encode("utf-8"),
                    description="Unified git patch",
                    content_type="text/x-diff",
                )
            )

        return CodeDebugResult(
            root_cause=redact_secrets(root_cause),
            explanation=redact_secrets(explanation),
            fixed_files=fixed_files,
            unified_diff=redact_secrets(unified_diff),
            attachments=attachments,
            model_used=resp.model or (model or ""),
        )
