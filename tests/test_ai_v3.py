# ╔══════════════════════════════════════════════════════════════════╗
# ║   Xypher AI V3 — Comprehensive Automated Test Suite              ║
# ║   © 2026 ShadowGamerIND — MIT License                            ║
# ╚══════════════════════════════════════════════════════════════════╝

from __future__ import annotations

import asyncio
import io
import json
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional

import pytest
from PIL import Image

from ai_agent.config import AgentGlobalConfig
from ai_agent.database import AgentDatabase
from ai_agent.generators import (
    SUPPORTED_EXTENSIONS,
    FileGenerator,
    GeneratedFile,
    ProjectGenerator,
    create_zip_bytes,
    inspect_zip_bytes,
    normalize_safe_relpath,
    parse_files_from_ai_response,
    safe_extract_zip,
    validate_file_syntax,
)
from ai_agent.memory import AgentMemory
from ai_agent.models import ProviderMessage
from ai_agent.provider import LLMProvider
from ai_agent.sandbox import (
    DockerSandboxRunner,
    SandboxPolicy,
    SandboxWorkspace,
    build_docker_command,
    verify_command_hardening,
)
from ai_agent.sandbox.security import SecurityError
from ai_agent.tool_registry import ToolRegistry
from ai_agent.tools import register_all_tools
from ai_agent.tools.documents import DocumentAnalyzer
from ai_agent.tools.github_tools import GitHubAnalyzer, parse_github_repo_ref
from ai_agent.tools.research import SearchHit, WebPageContent, WebResearchEngine, extract_readable_text, validate_public_url
from ai_agent.v3 import (
    TaskManager,
    TaskState,
    V3CodeActionView,
    V3PaginatedEmbedView,
    attachments_to_discord_files,
)
from ai_agent.v3.task_manager import TaskConcurrencyLimitError


class ScriptedV3Provider(LLMProvider):
    """Deterministic LLM mock returning pre-scripted responses for V3 workflows."""

    def __init__(self, responses: List[str]):
        self._responses = list(responses)
        self.calls: List[Dict[str, Any]] = []

    async def chat_completion(
        self,
        messages: List[Dict[str, Any]],
        tools: Optional[List[Dict[str, Any]]] = None,
        model: Optional[str] = None,
        temperature: float = 0.3,
        max_tokens: int = 2048,
        timeout: float = 45.0,
    ) -> ProviderMessage:
        self.calls.append({"messages": messages, "model": model})
        text = self._responses.pop(0) if self._responses else ""
        return ProviderMessage(content=text, model=model or "mock-v3-model", usage={"total_tokens": 120})

    async def chat_completion_with_image(
        self,
        prompt: str,
        image_bytes: bytes,
        mime_type: str = "image/png",
        model: Optional[str] = None,
        timeout: float = 45.0,
    ) -> ProviderMessage:
        self.calls.append({"vision_prompt": prompt, "mime_type": mime_type, "size": len(image_bytes)})
        text = self._responses.pop(0) if self._responses else "Vision analysis complete."
        return ProviderMessage(content=text, model=model or "mock-vision-model")

    async def supports_tool_calling(self, model: str) -> bool:
        return True


# ── 1. File Generator, Path Traversal & Syntax Validation ──────────

def test_file_generator_extensions_traversal_validation_and_cleanup():
    for ext in (".py", ".js", ".ts", ".html", ".css", ".json", ".yaml", ".yml", ".txt", ".md", ".csv", ".xml", ".sql", ".sh", ".bat", ".zip"):
        assert ext in SUPPORTED_EXTENSIONS

    # Path traversal & absolute path guards
    for bad in ("../secret.py", "a/../../etc/passwd", "/etc/passwd", "C:\\Windows\\win.ini", "bad\x00name.py"):
        with pytest.raises(ValueError):
            normalize_safe_relpath(bad)
    assert normalize_safe_relpath("app\\routes\\auth.py") == "app/routes/auth.py"

    # Syntax validators (Python, JSON, YAML, XML)
    assert validate_file_syntax(GeneratedFile("ok.py", "def hi():\n    return 42\n")) == []
    assert len(validate_file_syntax(GeneratedFile("bad.py", "def broken(:\n  pass"))) == 1
    assert validate_file_syntax(GeneratedFile("ok.json", '{"a": 1}')) == []
    assert len(validate_file_syntax(GeneratedFile("bad.json", "{bad"))) == 1
    assert validate_file_syntax(GeneratedFile("ok.yaml", "key: value\n")) == []
    assert len(validate_file_syntax(GeneratedFile("bad.xml", "<root><unclosed></root>"))) == 1

    # Multi-file parsing from markdown fences
    md_reply = (
        "### app.py\n```python\nprint('hello')\n```\n\n"
        "### static/style.css\n```css\nbody { color: #fff; }\n```"
    )
    parsed = parse_files_from_ai_response(md_reply)
    assert {f.path for f in parsed} == {"app.py", "static/style.css"}

    # Temp workspace creation & guaranteed cleanup + Discord attachment size guard
    fg = FileGenerator(max_upload_bytes=1024)
    ws = fg.write_to_temp_workspace(parsed)
    assert (ws / "app.py").is_file()
    assert (ws / "static" / "style.css").is_file()
    fg.cleanup_workspace(ws)
    assert not ws.exists()

    oversized = [GeneratedFile("small.txt", "ok"), GeneratedFile("huge.txt", "x" * 2048)]
    atts, warnings = fg.build_discord_attachments(oversized)
    assert len(atts) == 1 and atts[0].filename == "small.txt"
    assert len(warnings) == 1
    dfiles = attachments_to_discord_files(atts)
    assert len(dfiles) == 1 and dfiles[0].filename == "small.txt"


# ── 2. Multi-File Project Generation + Auto-Repair + ZIP Packaging ─

@pytest.mark.asyncio
async def test_multi_file_project_generation_auto_repair_and_zip():
    blueprint = json.dumps(
        {
            "project_name": "flask-portal",
            "language": "python",
            "summary": "Flask web app with login, dashboard, and admin panel.",
            "run_instructions": "pip install -r requirements.txt && python app.py",
            "files": [
                {"path": "app.py", "purpose": "Flask entrypoint"},
                {"path": "templates/index.html", "purpose": "Homepage"},
                {"path": "requirements.txt", "purpose": "Dependencies"},
                {"path": "README.md", "purpose": "Docs"},
            ],
        }
    )
    # Intentionally produce broken Python syntax in app.py to test V3 auto-repair!
    batch_with_bug = json.dumps(
        {
            "files": [
                {"path": "app.py", "content": "from flask import Flask\napp = Flask(__name__)\ndef home(:\n    return 'hi'\n"},
                {"path": "templates/index.html", "content": "<h1>Portal</h1>"},
                {"path": "requirements.txt", "content": "flask>=3.0.0\n"},
                {"path": "README.md", "content": "# Flask Portal\n"},
            ]
        }
    )
    repaired_app = json.dumps(
        {
            "files": [
                {
                    "path": "app.py",
                    "content": "from flask import Flask\napp = Flask(__name__)\n@app.route('/')\ndef home():\n    return 'Portal'\n",
                }
            ]
        }
    )

    provider = ScriptedV3Provider([blueprint, batch_with_bug, repaired_app])
    gen = ProjectGenerator(provider=provider)
    progress_events = []

    async def on_prog(stage, detail, step, total):
        progress_events.append((stage, step, total))

    result = await gen.generate_project(
        request="Create a Flask website with login, dashboard, and admin panel",
        package_zip=True,
        on_progress=on_prog,
    )

    assert result.project_name == "flask-portal"
    assert len(result.files) == 4
    assert result.repaired_files == ["app.py"]
    assert result.validation_issues == []
    assert result.zip_package is not None
    assert result.zip_package.archive_name == "flask-portal.zip"
    assert len(result.attachments) == 1
    assert result.attachments[0].filename == "flask-portal.zip"
    assert len(progress_events) == 4

    # Verify ZIP archive contents cleanly
    insp = inspect_zip_bytes(result.zip_package.zip_bytes)
    assert insp.total_files == 4
    assert any(p.endswith("app.py") for p in insp.file_list)


@pytest.mark.asyncio
async def test_code_debug_and_unified_patch_generation():
    debug_json = json.dumps(
        {
            "root_cause": "ZeroDivisionError when items list is empty.",
            "explanation": "Guard against empty lists before dividing.",
            "files": [
                {
                    "path": "calc.py",
                    "content": "def avg(items):\n    if not items:\n        return 0.0\n    return sum(items) / len(items)\n",
                }
            ],
        }
    )
    provider = ScriptedV3Provider([debug_json])
    gen = ProjectGenerator(provider=provider)
    res = await gen.debug_and_fix(
        problem="ZeroDivisionError: division by zero in avg([])",
        source_files={"calc.py": "def avg(items):\n    return sum(items) / len(items)\n"},
    )
    assert "ZeroDivisionError" in res.root_cause
    assert len(res.fixed_files) == 1
    assert "--- a/calc.py" in res.unified_diff
    assert any(a.filename == "fix.patch" for a in res.attachments)


# ── 3. Hardened ZIP Creation & Zip-Slip / Zip-Bomb Extraction ──────

def test_zip_creation_safe_extract_and_zip_slip_blocking(tmp_path: Path):
    pkg = create_zip_bytes(
        [
            GeneratedFile("src/main.py", "print('ok')\n"),
            GeneratedFile("README.md", "# Demo\n"),
        ],
        project_name="demo_app",
    )
    extracted_paths = safe_extract_zip(pkg.zip_bytes, tmp_path / "out")
    assert len(extracted_paths) == 2
    assert (tmp_path / "out" / "demo_app" / "src" / "main.py").is_file()

    # Craft malicious Zip-Slip archive
    mal_buf = io.BytesIO()
    with zipfile.ZipFile(mal_buf, "w") as zf:
        zf.writestr("../../evil.py", "print('pwned')")
    with pytest.raises(ValueError, match="Zip-Slip"):
        inspect_zip_bytes(mal_buf.getvalue())


# ── 4. Hardened Docker Sandbox Security, Timeout & Cleanup ─────────

@pytest.mark.asyncio
async def test_docker_sandbox_hardening_timeout_and_no_host_fallback(monkeypatch):
    policy = SandboxPolicy(timeout_seconds=5, memory_mb=256, cpus=0.5, pids_limit=64, network_disabled=True)

    # Verify hardened docker command flags
    cmd = build_docker_command(
        container_name="xypher-sbx-test1234",
        workspace_host_dir="/tmp/xypher_test_ws",
        language="python",
        entrypoint="main.py",
        policy=policy,
    )
    verify_command_hardening(cmd, policy)
    assert "--rm" in cmd
    assert "--cap-drop=ALL" in cmd
    assert "no-new-privileges:true" in cmd
    assert "--network" in cmd and "none" in cmd
    assert "--read-only" in cmd
    assert "--user" in cmd and "65534:65534" in cmd
    assert "--privileged" not in cmd
    assert all("docker.sock" not in part for part in cmd)

    # Defense-in-depth validator catches insecure commands
    with pytest.raises(SecurityError):
        verify_command_hardening(["docker", "run", "--privileged", "python:3.11-alpine"], policy)

    # When Docker is unavailable, NEVER execute untrusted code on the host!
    runner = DockerSandboxRunner(policy=policy, enabled=True)
    async def docker_missing():
        return False, "Docker CLI not installed."
    monkeypatch.setattr(runner, "check_docker_available", docker_missing)
    res_unavail = await runner.run_code("print('should not run on host')", language="python")
    assert res_unavail.success is False
    assert res_unavail.sandbox_unavailable is True

    # Simulate timeout & verify force container removal + workspace cleanup
    async def docker_ok():
        return True, "Docker 26.0"
    removed_containers: List[str] = []

    async def fake_run_process(cmd, timeout_seconds, container_name):
        removed_containers.append(container_name)
        return None, "", "", True

    monkeypatch.setattr(runner, "check_docker_available", docker_ok)
    monkeypatch.setattr(runner, "_run_process", fake_run_process)
    res_timeout = await runner.run_code("while True: pass", language="python", timeout_seconds=2)
    assert res_timeout.success is False
    assert res_timeout.timed_out is True
    assert len(removed_containers) == 1

    # SandboxWorkspace context manager deletes temp dir on exit
    ws = SandboxWorkspace()
    with ws:
        root = ws.write_files({"main.py": "print(1)"})
        assert (root / "main.py").is_file()
    assert not root.exists()


# ── 5. Internet Research Engine & SSRF Guards ──────────────────────

@pytest.mark.asyncio
async def test_research_engine_ssrf_guards_and_honest_failure(monkeypatch):
    # SSRF guards block private/loopback/metadata/file URLs
    for blocked in (
        "http://127.0.0.1:8000/secret",
        "http://localhost/admin",
        "http://169.254.169.254/latest/meta-data/",
        "http://10.0.0.5/internal",
        "file:///etc/passwd",
    ):
        ok, err = validate_public_url(blocked)
        assert ok is False and err

    title, text = extract_readable_text("<html><head><title>Docs</title></head><body><script>evil()</script><p>FastAPI Guide</p></body></html>")
    assert title == "Docs"
    assert "FastAPI Guide" in text and "evil()" not in text

    # Live failure reported honestly (never pretends search succeeded)
    engine = WebResearchEngine(provider=ScriptedV3Provider(["should not be called"]))
    async def failing_search(q, max_results=5):
        return [], "Network unreachable"
    monkeypatch.setattr(engine, "search_web", failing_search)
    failed = await engine.research_topic("fastapi docs")
    assert failed.success is False
    assert "Network unreachable" in (failed.error or "")

    # Mocked successful search + page fetch synthesis
    provider = ScriptedV3Provider(["FastAPI is an async Python web framework [1]."])
    engine_ok = WebResearchEngine(provider=provider)
    async def ok_search(q, max_results=5):
        return [SearchHit(title="FastAPI Docs", url="https://fastapi.tiangolo.com", snippet="FastAPI framework")], None
    async def ok_fetch(u, max_chars=7000):
        return WebPageContent(url=u, title="FastAPI", text="FastAPI is high performance.", status_code=200, ok=True)
    monkeypatch.setattr(engine_ok, "search_web", ok_search)
    monkeypatch.setattr(engine_ok, "fetch_webpage", ok_fetch)
    rep = await engine_ok.research_topic("fastapi")
    assert rep.success is True
    assert "[1]" in rep.summary
    assert len(rep.sources) == 1


# ── 6. GitHub Read-Only Analyzer & Patch Generation ────────────────

@pytest.mark.asyncio
async def test_github_analyzer_read_only_and_patch_generation(monkeypatch):
    assert parse_github_repo_ref("https://github.com/pallets/flask") == ("pallets", "flask", None)
    assert parse_github_repo_ref("owner/repo/tree/dev") == ("owner", "repo", "dev")
    assert parse_github_repo_ref("not a valid repo") == (None, None, None)

    patch_reply = json.dumps(
        {
            "summary": "Fixed typo in app.py",
            "files": [{"path": "app.py", "content": "print('fixed')\n"}],
        }
    )
    analyzer = GitHubAnalyzer(provider=ScriptedV3Provider([patch_reply]))

    async def fake_api_get(path: str):
        import base64
        if path == "/repos/acme/demo":
            return 200, {
                "full_name": "acme/demo",
                "description": "Demo repo",
                "default_branch": "main",
                "language": "Python",
                "stargazers_count": 42,
                "forks_count": 5,
                "open_issues_count": 1,
                "html_url": "https://github.com/acme/demo",
            }, None
        if "/git/trees/" in path:
            return 200, {"tree": [{"path": "app.py", "type": "blob"}, {"path": "README.md", "type": "blob"}]}, None
        if "/contents/app.py" in path:
            return 200, {"size": 20, "content": base64.b64encode(b"print('bug')\n").decode()}, None
        if "/contents/README.md" in path:
            return 200, {"size": 10, "content": base64.b64encode(b"# Demo\n").decode()}, None
        return 404, None, "Not found"

    monkeypatch.setattr(analyzer, "_api_get", fake_api_get)
    res = await analyzer.analyze_repository("acme/demo", mode="patch", instruction="fix print")
    assert res.success is True
    assert res.repo_full_name == "acme/demo"
    assert "-print('bug')" in res.patch_diff
    assert "+print('fixed')" in res.patch_diff
    assert any(a.filename.endswith(".patch") for a in res.attachments)


# ── 7. Multimodal Document, Image, PDF, CSV, JSON & ZIP Analyzer ───

@pytest.mark.asyncio
async def test_document_and_image_understanding():
    provider = ScriptedV3Provider(["Screenshot shows a blue square.", "CSV contains 2 users."])
    analyzer = DocumentAnalyzer(provider=provider, max_bytes=1024 * 1024)

    # Real PNG image -> Pillow metadata + Vision AI
    img_buf = io.BytesIO()
    Image.new("RGB", (64, 48), color=(0, 128, 255)).save(img_buf, format="PNG")
    img_res = await analyzer.analyze_bytes("shot.png", img_buf.getvalue(), question="What is this?")
    assert img_res.success is True
    assert img_res.extraction.metadata["width"] == 64
    assert "blue square" in img_res.analysis

    # CSV parsing + AI analysis
    csv_res = await analyzer.analyze_bytes("users.csv", b"id,name\n1,Alice\n2,Bob\n")
    assert csv_res.success is True
    assert csv_res.extraction.metadata["row_count"] == 2
    assert csv_res.extraction.metadata["columns"] == ["id", "name"]

    # JSON & source code syntax diagnostics
    json_ext = analyzer.extract_from_bytes("data.json", b'{"ok": true}')
    assert json_ext.error is None and json_ext.metadata["root_type"] == "object"
    bad_py = analyzer.extract_from_bytes("broken.py", b"def x(:\n pass\n")
    assert len(bad_py.warnings) == 1

    # Unsupported extension & oversize rejection
    unsup = analyzer.extract_from_bytes("malware.exe", b"MZ...")
    assert unsup.error is not None
    too_big = DocumentAnalyzer(max_bytes=10).extract_from_bytes("big.txt", b"012345678901234")
    assert too_big.error is not None

    # Real PDF text extraction via pypdf
    from pypdf import PdfWriter
    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    pdf_buf = io.BytesIO()
    writer.write(pdf_buf)
    pdf_ext = analyzer.extract_from_bytes("doc.pdf", pdf_buf.getvalue())
    assert pdf_ext.kind == "pdf"
    assert pdf_ext.metadata["pages"] == 1


# ── 8. Advanced V3 Server / User / Project Memory & Secret Blocking

@pytest.mark.asyncio
async def test_v3_advanced_memory_separation_search_and_secret_blocking(tmp_path: Path):
    db_path = str(tmp_path / "v3_mem.db")
    cfg = AgentGlobalConfig(db_path=db_path)
    db = AgentDatabase(db_path, cfg)
    await db.initialize()
    mem = AgentMemory(db)

    # Server vs User vs Project separation
    await mem.set_server_memory(100, "style_guide", "Use Python 3.11 + type hints", updated_by=1)
    await mem.set_preference(100, 1, "framework", "FastAPI")
    await mem.save_project_memory(100, 1, "shop-api", "python", "FastAPI e-commerce backend", files=["main.py", "models.py"])
    await mem.add_message(100, 1, "user", "Let's build the FastAPI shop backend with SQLite")
    await mem.add_message(100, 2, "user", "Different user conversation about Rust")

    # Strict secret-key rejection
    with pytest.raises(ValueError, match="Refusing to store sensitive"):
        await mem.set_preference(100, 1, "discord_token", "fake_val")
    with pytest.raises(ValueError, match="Refusing to store sensitive"):
        await mem.set_server_memory(100, "openai_api_key", "sk-1234567890")

    # Relevant conversation retrieval strictly scoped to (guild_id, user_id)
    hits = await mem.search_relevant_conversations(100, 1, "FastAPI SQLite")
    assert len(hits) == 1 and "FastAPI" in hits[0]["content"]
    assert await mem.search_relevant_conversations(100, 1, "Rust") == []

    summary = await mem.build_context_summary(100, 1)
    assert "Use Python 3.11" in summary
    assert "FastAPI" in summary
    assert "shop-api" in summary

    cleared = await mem.clear_user_memory(100, 1)
    assert cleared["projects_deleted"] == 1
    assert await mem.list_projects(100, 1) == []
    # Server memory survives user clear!
    assert "style_guide" in await mem.get_server_memory(100)
    await db.close()


# ── 9. Concurrent Async Task Manager & Real Cancellation ───────────

@pytest.mark.asyncio
async def test_v3_task_manager_concurrency_limits_and_cancellation():
    tm = TaskManager(max_concurrent_tasks=4, max_user_concurrent_tasks=1)
    started = asyncio.Event()

    async def slow_job(rec):
        started.set()
        await asyncio.sleep(5.0)
        return "done"

    task_fut = asyncio.create_task(tm.run_managed(1, 42, "project_create", "Slow build", slow_job, timeout_seconds=10.0))
    await started.wait()

    # Second concurrent task by same user hits per-user concurrency cap cleanly
    with pytest.raises(TaskConcurrencyLimitError):
        await tm.run_managed(1, 42, "code_gen", "Second job", slow_job)

    # Another user in another guild runs concurrently without blocking!
    async def fast_job(rec):
        return "fast-ok"
    rec2, res2 = await tm.run_managed(2, 99, "code_gen", "Other user", fast_job)
    assert res2 == "fast-ok" and rec2.state == TaskState.COMPLETED

    # Cancel user 42's running task cleanly
    ok, msg, cancelled_rec = await tm.cancel_task(user_id=42, guild_id=1)
    assert ok is True and cancelled_rec is not None
    with pytest.raises(asyncio.CancelledError):
        await task_fut
    assert cancelled_rec.state == TaskState.CANCELLED


# ── 10. Unified V2 + V3 Tool Registry & Interactive UI Views ───────

@pytest.mark.asyncio
async def test_unified_v3_tool_registry_and_views():
    reg = ToolRegistry()
    register_all_tools(reg)
    names = set(reg.list_names())
    # All 64 V2 tools + 6 V3 tools + 14 V4 tools + 5 V5 Media/Release tools = 89 registered tools
    assert len(names) == 89
    for expected in (
        "generate_project_zip",
        "generate_code_file",
        "run_code_sandbox",
        "deep_web_research",
        "analyze_github_repo",
        "recall_memory",
    ):
        assert expected in names

    coding_schemas = reg.get_openai_schemas(instruction="Create a Flask website with login and send as a ZIP", compact=True)
    coding_names = {s["function"]["name"] for s in coding_schemas}
    assert "generate_project_zip" in coding_names

    # Verify V3 UI Views instantiate cleanly inside running event loop
    import discord
    view = V3CodeActionView(requester_id=1, language="python", code="print(1)", filename="app.py")
    assert any(c.label == "Dismiss" for c in view.children)
    pview = V3PaginatedEmbedView([discord.Embed(title="P1"), discord.Embed(title="P2")], requester_id=1)
    assert any(c.label == "Next" for c in pview.children)


def test_ai_cog_registers_all_v2_and_v3_commands_without_conflicts():
    import ast

    ai_cog_path = Path(__file__).resolve().parent.parent / "bot" / "cogs" / "commands" / "ai.py"
    tree = ast.parse(ai_cog_path.read_text(encoding="utf-8"))
    subcommands: List[str] = []
    all_triggers: List[str] = []

    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for dec in node.decorator_list:
                if (
                    isinstance(dec, ast.Call)
                    and isinstance(dec.func, ast.Attribute)
                    and dec.func.attr == "command"
                    and isinstance(dec.func.value, ast.Name)
                    and dec.func.value.id == "ai"
                ):
                    cmd_name = None
                    aliases: List[str] = []
                    for kw in dec.keywords:
                        if kw.arg == "name" and isinstance(kw.value, ast.Constant):
                            cmd_name = str(kw.value.value)
                        elif kw.arg == "aliases" and isinstance(kw.value, (ast.List, ast.Tuple)):
                            aliases = [str(elt.value) for elt in kw.value.elts if isinstance(elt, ast.Constant)]
                    if cmd_name:
                        subcommands.append(cmd_name)
                        all_triggers.append(cmd_name)
                        all_triggers.extend(aliases)

    # Zero duplicate command names or aliases
    assert len(all_triggers) == len(set(all_triggers)), f"Duplicate AI command/alias detected: {all_triggers}"

    sub_set = set(subcommands)
    for required in (
        # V2 & existing commands preserved
        "agent",
        "policy",
        "history",
        "undo",
        "memory",
        "status",
        "analyze",
        "code",
        "explain",
        "activate",
        "deactivate",
        # V3 new commands added cleanly
        "create",
        "zip",
        "debug",
        "research",
        "github",
        "run",
        "cancel",
    ):
        assert required in sub_set, f"Missing AI command: {required}"


@pytest.mark.asyncio
async def test_zip_delimiters_truncation_salvage_auto_zip_and_download_ui():
    """Verify delimiter parsing, truncated JSON salvage, auto-ZIP fallback, Download ZIP button & ProjectDeliveryView."""
    from ai_agent.agent import XypherAgent
    from ai_agent.generators.file_generator import parse_files_from_ai_response
    from ai_agent.models import AgentResponse
    from ai_agent.report_ui import AgentReportView, build_result_embed
    from ai_agent.v3.progress import ProjectDeliveryView

    # 1) Delimiter block parser handles quotes/HTML/JSON without escaping breakage
    delim_raw = (
        "===FILE: index.html===\n"
        '<!doctype html><h1 class="hero">Hello "World"</h1>\n'
        "===END_FILE===\n"
        "===FILE: src/app.py===\n"
        'print("quotes \\n and backslashes")\n'
        "===END_FILE===\n"
    )
    parsed_delim = parse_files_from_ai_response(delim_raw)
    assert [f.path for f in parsed_delim] == ["index.html", "src/app.py"]
    assert 'class="hero"' in parsed_delim[0].content

    # 2) Truncated JSON salvage rescues completed files instead of failing with []
    truncated_json = '{"files": [{"path": "main.py", "content": "print(42)"}, {"path": "cut.py", "content": "broken mid'
    salvaged = parse_files_from_ai_response(truncated_json)
    assert len(salvaged) == 1
    assert salvaged[0].path == "main.py"
    assert salvaged[0].content == "print(42)"

    # 3) Auto-ZIP fallback strips hallucinated fake download links & attaches real downloadable .zip
    llm_reply = (
        "Here is your calculator app! [Download calc.zip](https://fake.invalid/calc.zip)\n\n"
        "**1. `index.html`:**\n\n```html\n<h1>Calc</h1>\n```\n\n"
        "**2. `app.js`:**\n\n```js\nconsole.log(1+1);\n```"
    )
    cleaned_text, atts = XypherAgent._ensure_zip_download_if_requested(
        instruction="build a calculator website and send me a zip",
        final_text=llm_reply,
        attachments=[],
    )
    assert "fake.invalid" not in cleaned_text
    assert len(atts) == 1
    assert atts[0].filename.endswith(".zip")
    assert atts[0].size_bytes > 50

    # 4) AgentReportView + build_result_embed render Download ZIP button & field for ZIP attachments
    resp = AgentResponse(
        text="Built your project archive!",
        request_id="req_zip_1",
        attachments=atts,
        instruction="build a calculator website and send me a zip",
    )
    emb = build_result_embed(resp)
    assert emb is not None
    assert any("Downloadable ZIP Ready" in f.name for f in emb.fields)
    rview = AgentReportView(response=resp, requester_id=123)
    assert any(getattr(c, "label", "") == "Download ZIP" for c in rview.children)

    # 5) ProjectDeliveryView includes both Inspect File dropdown and Download ZIP button
    dview = ProjectDeliveryView(requester_id=123, attachments=atts, generated_files=parsed_delim)
    has_select = any(hasattr(c, "options") for c in dview.children)
    has_download = any("Download ZIP" in (getattr(c, "label", "") or "") for c in dview.children)
    assert has_select is True
    assert has_download is True

    # 6) Smart markdown splitter preserves open ```python fences across chunks
    import ast
    from pathlib import Path

    ai_src = (Path(__file__).resolve().parent.parent / "bot" / "cogs" / "commands" / "ai.py").read_text(encoding="utf-8")
    tree = ast.parse(ai_src)
    fn_node = next(
        n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "_smart_split_markdown"
    )
    ns: dict = {}
    exec(compile(ast.Module(body=[fn_node], type_ignores=[]), "<smart_split>", "exec"), ns)
    long_code = "Here is a huge script:\n```python\n" + "\n".join(f"x_{i} = {i} * 2" for i in range(250)) + "\n```"
    chunks = ns["_smart_split_markdown"](long_code, limit=800)
    assert len(chunks) >= 3
    for chunk in chunks:
        assert len(chunk) <= 810
        assert chunk.count("```") % 2 == 0, f"Unbalanced code fence in chunk:\n{chunk}"

