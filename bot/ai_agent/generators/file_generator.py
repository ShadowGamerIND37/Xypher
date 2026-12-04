# ╔══════════════════════════════════════════════════════════════════╗
# ║   Xypher AI V3 — Dedicated File Generation & Validation Engine   ║
# ║   © 2026 ShadowGamerIND — MIT License                            ║
# ╚══════════════════════════════════════════════════════════════════╝

from __future__ import annotations

import ast
import json
import os
import posixpath
import re
import shutil
import tempfile
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import yaml

from ..models import GeneratedAttachment

SUPPORTED_EXTENSIONS: frozenset[str] = frozenset(
    {
        ".py",
        ".js",
        ".ts",
        ".html",
        ".css",
        ".json",
        ".yaml",
        ".yml",
        ".txt",
        ".md",
        ".csv",
        ".xml",
        ".sql",
        ".sh",
        ".bat",
        ".zip",
        # Extra common project files (Minecraft Java plugins, Docker, config)
        ".java",
        ".properties",
        ".toml",
        ".env.example",
        ".gitignore",
        ".jsx",
        ".tsx",
        ".gradle",
    }
)

_LANG_EXT_MAP: Dict[str, str] = {
    "python": ".py",
    "py": ".py",
    "javascript": ".js",
    "js": ".js",
    "node": ".js",
    "nodejs": ".js",
    "typescript": ".ts",
    "ts": ".ts",
    "html": ".html",
    "css": ".css",
    "json": ".json",
    "yaml": ".yaml",
    "yml": ".yml",
    "text": ".txt",
    "txt": ".txt",
    "markdown": ".md",
    "md": ".md",
    "csv": ".csv",
    "xml": ".xml",
    "sql": ".sql",
    "bash": ".sh",
    "sh": ".sh",
    "shell": ".sh",
    "bat": ".bat",
    "batch": ".bat",
    "java": ".java",
    "dockerfile": ".txt",
}

_CONTENT_TYPE_MAP: Dict[str, str] = {
    ".py": "text/x-python",
    ".js": "application/javascript",
    ".ts": "application/typescript",
    ".html": "text/html",
    ".css": "text/css",
    ".json": "application/json",
    ".yaml": "application/x-yaml",
    ".yml": "application/x-yaml",
    ".txt": "text/plain",
    ".md": "text/markdown",
    ".csv": "text/csv",
    ".xml": "application/xml",
    ".sql": "application/sql",
    ".sh": "application/x-sh",
    ".bat": "application/x-msdos-program",
    ".zip": "application/zip",
    ".java": "text/x-java-source",
}


@dataclass
class GeneratedFile:
    """Single generated source or project file."""
    path: str
    content: str
    description: str = ""

    @property
    def extension(self) -> str:
        low = self.path.lower()
        if low.endswith(".env.example"):
            return ".env.example"
        return Path(low).suffix

    @property
    def size_bytes(self) -> int:
        return len(self.content.encode("utf-8"))

    def to_attachment(self) -> GeneratedAttachment:
        filename = Path(self.path).name or "output.txt"
        return GeneratedAttachment(
            filename=filename,
            content=self.content.encode("utf-8"),
            description=self.description or f"Generated file `{self.path}`",
            content_type=_CONTENT_TYPE_MAP.get(self.extension, "text/plain"),
        )


@dataclass
class FileValidationIssue:
    path: str
    message: str
    line: Optional[int] = None


def normalize_safe_relpath(raw_path: str) -> str:
    """
    Normalize a relative project file path and reject traversal, absolute paths,
    drive letters, null bytes, or unsafe control characters.
    """
    if not raw_path or not isinstance(raw_path, str):
        raise ValueError("File path must be a non-empty string.")
    cleaned = raw_path.replace("\\", "/").strip()
    if "\x00" in cleaned:
        raise ValueError("File path contains null bytes.")
    if re.match(r"^[a-zA-Z]:", cleaned) or cleaned.startswith("/"):
        raise ValueError(f"Absolute paths are forbidden: {raw_path!r}")

    normalized = posixpath.normpath(cleaned)
    if normalized in (".", "..") or normalized.startswith("../") or "/../" in normalized:
        raise ValueError(f"Path traversal detected: {raw_path!r}")

    parts = [p for p in normalized.split("/") if p]
    if not parts:
        raise ValueError(f"Invalid empty path: {raw_path!r}")
    for part in parts:
        if part in (".", "..") or any(ord(c) < 32 for c in part):
            raise ValueError(f"Unsafe path component: {part!r}")
        if len(part) > 120:
            raise ValueError(f"Path component too long: {part[:32]}...")
    if len(parts) > 12:
        raise ValueError(f"Directory nesting too deep (>12): {raw_path!r}")
    return "/".join(parts)


def extension_for_language(language: str) -> str:
    return _LANG_EXT_MAP.get((language or "").strip().lower(), ".txt")


def validate_file_syntax(file: GeneratedFile) -> List[FileValidationIssue]:
    """Run static syntax validation on generated files (Python AST, JSON, YAML, XML)."""
    issues: List[FileValidationIssue] = []
    ext = file.extension

    if ext == ".py":
        try:
            ast.parse(file.content, filename=file.path)
        except SyntaxError as exc:
            issues.append(
                FileValidationIssue(
                    path=file.path,
                    message=f"Python syntax error: {exc.msg}",
                    line=exc.lineno,
                )
            )
    elif ext == ".json":
        try:
            json.loads(file.content)
        except json.JSONDecodeError as exc:
            issues.append(
                FileValidationIssue(
                    path=file.path,
                    message=f"Invalid JSON: {exc.msg}",
                    line=exc.lineno,
                )
            )
    elif ext in (".yaml", ".yml"):
        try:
            yaml.safe_load(file.content)
        except yaml.YAMLError as exc:
            issues.append(
                FileValidationIssue(
                    path=file.path,
                    message=f"Invalid YAML: {str(exc).splitlines()[0][:180]}",
                )
            )
    elif ext == ".xml":
        try:
            ET.fromstring(file.content)
        except ET.ParseError as exc:
            issues.append(
                FileValidationIssue(
                    path=file.path,
                    message=f"Invalid XML: {exc}",
                )
            )
    return issues


def _salvage_partial_json_files(text: str) -> List[GeneratedFile]:
    """
    Rescue completed {"path": "...", "content": "..."} entries even when an LLM
    hit max_tokens and truncated the outer JSON array/object.
    """
    rescued: List[GeneratedFile] = []
    # Match individual JSON string fields for path and content (handling escaped chars)
    entry_re = re.compile(
        r'\{\s*"(?:path|filename|name)"\s*:\s*"((?:\\.|[^"\\])+)"\s*,'
        r'\s*"content"\s*:\s*"((?:\\.|[^"\\])*)"'
        r'(?:\s*,\s*"description"\s*:\s*"((?:\\.|[^"\\])*)")?',
        flags=re.DOTALL,
    )
    for m in entry_re.finditer(text):
        try:
            raw_path = json.loads(f'"{m.group(1)}"')
            content = json.loads(f'"{m.group(2)}"')
            desc = json.loads(f'"{m.group(3)}"') if m.group(3) else ""
            safe_path = normalize_safe_relpath(str(raw_path))
        except Exception:
            continue
        rescued.append(GeneratedFile(path=safe_path, content=str(content), description=str(desc)))
    return rescued


def parse_files_from_ai_response(raw_text: str) -> List[GeneratedFile]:
    """
    Parse one or multiple generated files from an AI response.
    Supports (in priority order):
      1. Delimiter blocks: `===FILE: path/to/file.ext===` ... `===END_FILE===`
         (immune to JSON string escaping & quote issues!)
      2. Structured JSON: {"files": [{"path": "...", "content": "..."}]}
         plus tolerant partial-JSON salvage if truncated mid-stream.
      3. Labeled fenced blocks:
         `### path/to/file.py`, `### 1. path/to/file.py`, `**path/to/file.py**:`,
         `FILE: path/to/file.py`, or `` `path/to/file.py` `` followed by ```lang ... ```
      4. Fenced blocks with filename on info line: ```python:app.py
    """
    if not raw_text or not raw_text.strip():
        return []

    text = raw_text.strip()
    files: List[GeneratedFile] = []

    # 1) Delimiter block parser (===FILE: path=== ... ===END_FILE===)
    delim_re = re.compile(
        r"===\s*FILE\s*:\s*([^\n=]+?)\s*===\r?\n(.*?)(?:\r?\n===\s*END_FILE\s*===|(?=\r?\n===\s*FILE\s*:)|\Z)",
        flags=re.DOTALL | re.IGNORECASE,
    )
    for m in delim_re.finditer(text):
        raw_path = m.group(1).strip().strip("`'\"* ")
        body = m.group(2)
        # Strip accidental outer markdown fence if model wrapped file body in ```lang ... ```
        fence_wrap = re.match(r"^```[a-zA-Z0-9_.:/-]*\r?\n(.*?)\r?\n```\s*$", body.strip(), flags=re.DOTALL)
        if fence_wrap:
            body = fence_wrap.group(1)
        try:
            safe_path = normalize_safe_relpath(raw_path)
        except ValueError:
            continue
        files.append(GeneratedFile(path=safe_path, content=body))
    if files:
        return _deduplicate_files(files)

    # 2) Structured JSON object extraction
    json_candidates: List[str] = []
    if text.startswith("{"):
        json_candidates.append(text)
    # Match outermost ```json ... ``` blocks greedily to avoid stopping early at inner braces
    for m in re.finditer(r"```(?:json)?\s*\n(\{.*?\})\s*\n```", text, flags=re.DOTALL):
        json_candidates.append(m.group(1))
    first_brace = text.find("{")
    last_brace = text.rfind("}")
    if first_brace != -1 and last_brace > first_brace:
        json_candidates.append(text[first_brace : last_brace + 1])

    for cand in json_candidates:
        try:
            obj = json.loads(cand)
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict) and isinstance(obj.get("files"), list):
            for entry in obj["files"]:
                if not isinstance(entry, dict):
                    continue
                raw_path = entry.get("path") or entry.get("filename") or entry.get("name")
                content = entry.get("content")
                if not raw_path or content is None:
                    continue
                try:
                    safe_path = normalize_safe_relpath(str(raw_path))
                except ValueError:
                    continue
                files.append(
                    GeneratedFile(
                        path=safe_path,
                        content=str(content),
                        description=str(entry.get("description") or ""),
                    )
                )
            if files:
                return _deduplicate_files(files)

    # 2b) Tolerant partial-JSON salvage if response was truncated mid-JSON
    if '"files"' in text and '"content"' in text:
        salvaged = _salvage_partial_json_files(text)
        if salvaged:
            return _deduplicate_files(salvaged)

    # 3) Enhanced labeled fenced code blocks (supports numbering, File:, backticks, bold, colons & blank lines)
    pattern = re.compile(
        r"(?:(?:^|\n)(?:(?:#{1,6}\s*|\*\*|-\s*|\d+\.\s*)*(?:FILE\s*:\s*)?`?([A-Za-z0-9_./-]+\.[A-Za-z0-9_.-]+)`?\*?\*?\s*:?\s*\n+))?"
        r"```([a-zA-Z0-9_.:/-]*)\r?\n(.*?)```",
        flags=re.DOTALL | re.IGNORECASE,
    )
    counter = 0
    for match in pattern.finditer(text):
        header_path, info, code_body = match.group(1), match.group(2) or "", match.group(3)
        chosen_path: Optional[str] = header_path
        if not chosen_path and ":" in info:
            _, maybe_path = info.split(":", 1)
            if "." in maybe_path:
                chosen_path = maybe_path.strip()
        if not chosen_path and "." in info and "/" in info:
            chosen_path = info.strip()
        if not chosen_path:
            # Skip json blocks that look like malformed wrapper JSON instead of real project files
            if info.strip().lower() == "json" and '"files"' in code_body and '"content"' in code_body:
                continue
            counter += 1
            lang_hint = info.split(":")[0].strip().lower()
            ext = extension_for_language(lang_hint)
            chosen_path = f"file_{counter}{ext}"
        try:
            safe_path = normalize_safe_relpath(chosen_path)
        except ValueError:
            continue
        files.append(GeneratedFile(path=safe_path, content=code_body))

    return _deduplicate_files(files)


def _deduplicate_files(files: List[GeneratedFile]) -> List[GeneratedFile]:
    dedup: Dict[str, GeneratedFile] = {}
    for f in files:
        dedup[f.path] = f
    return list(dedup.values())


class FileGenerator:
    """
    Manages safe creation of nested generated files in a temporary workspace,
    validates syntax & Discord upload size constraints, and guarantees cleanup.
    """

    def __init__(self, max_upload_bytes: int = 8 * 1024 * 1024, max_files: int = 80):
        self.max_upload_bytes = max_upload_bytes
        self.max_files = max_files

    def build_file_tree(self, files: List[GeneratedFile], root_name: str = "project") -> str:
        """Render a clean ASCII directory tree for Discord embeds."""
        tree: Dict[str, Any] = {}
        for f in sorted(files, key=lambda x: x.path):
            parts = f.path.split("/")
            node = tree
            for part in parts[:-1]:
                node = node.setdefault(part, {})
            node[parts[-1]] = f.size_bytes

        lines: List[str] = [f"{root_name}/"]

        def _render(node: Dict[str, Any], prefix: str = "") -> None:
            entries = sorted(node.items(), key=lambda kv: (not isinstance(kv[1], dict), kv[0].lower()))
            for idx, (name, val) in enumerate(entries):
                is_last = idx == len(entries) - 1
                branch = "└── " if is_last else "├── "
                if isinstance(val, dict):
                    lines.append(f"{prefix}{branch}{name}/")
                    _render(val, prefix + ("    " if is_last else "│   "))
                else:
                    size_kb = f"{val / 1024:.1f}KB" if val >= 1024 else f"{val}B"
                    lines.append(f"{prefix}{branch}{name} ({size_kb})")

        _render(tree)
        return "\n".join(lines[:60]) + ("\n..." if len(lines) > 60 else "")

    def write_to_temp_workspace(self, files: List[GeneratedFile], prefix: str = "xypher_gen_") -> Path:
        """Materialize generated files into a fresh isolated temporary directory."""
        if len(files) > self.max_files:
            raise ValueError(f"Generated file count ({len(files)}) exceeds maximum ({self.max_files}).")
        root = Path(tempfile.mkdtemp(prefix=prefix))
        total_bytes = 0
        try:
            for f in files:
                rel = normalize_safe_relpath(f.path)
                target = (root / rel).resolve()
                if root.resolve() not in target.parents and target != root.resolve():
                    raise ValueError(f"Resolved path escaped workspace: {rel}")
                raw = f.content.encode("utf-8")
                total_bytes += len(raw)
                if total_bytes > self.max_upload_bytes * 4:
                    raise ValueError("Total generated project size exceeds safe memory/disk limit.")
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(raw)
            return root
        except Exception:
            shutil.rmtree(root, ignore_errors=True)
            raise

    @staticmethod
    def cleanup_workspace(workspace_path: Optional[Path]) -> None:
        if workspace_path is not None:
            shutil.rmtree(workspace_path, ignore_errors=True)

    def build_discord_attachments(
        self,
        files: List[GeneratedFile],
        max_attachments: int = 8,
    ) -> Tuple[List[GeneratedAttachment], List[str]]:
        """Convert generated files into size-checked Discord attachments, returning (attachments, warnings)."""
        attachments: List[GeneratedAttachment] = []
        warnings: List[str] = []
        total = 0

        for f in files[:max_attachments]:
            att = f.to_attachment()
            if att.size_bytes > self.max_upload_bytes:
                warnings.append(
                    f"Skipped `{f.path}` ({att.size_bytes / (1024*1024):.2f} MB exceeds Discord attachment limit)."
                )
                continue
            if total + att.size_bytes > self.max_upload_bytes * 2:
                warnings.append(f"Remaining files omitted from individual attachments to fit Discord limits.")
                break
            total += att.size_bytes
            attachments.append(att)

        if len(files) > max_attachments:
            warnings.append(
                f"Showing {len(attachments)} of {len(files)} files (use ZIP packaging for the complete project)."
            )
        return attachments, warnings
