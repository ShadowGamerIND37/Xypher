# ╔══════════════════════════════════════════════════════════════════╗
# ║   Xypher Security & Bugfix Regression Tests                      ║
# ║   © 2026 ShadowGamerIND — MIT License                            ║
# ╚══════════════════════════════════════════════════════════════════╝

from __future__ import annotations

import ast
import asyncio
import importlib.util
from pathlib import Path

import pytest

from ai_agent.sandbox.runner import DockerSandboxRunner


REPO_ROOT = Path(__file__).resolve().parent.parent


def _load_module(rel_path: str, mod_name: str):
    full = REPO_ROOT / rel_path
    spec = importlib.util.spec_from_file_location(mod_name, full)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod


# ── 1. High Severity: Bounded Sandbox Stream Reader (Anti-OOM) ─────

@pytest.mark.asyncio
async def test_sandbox_bounded_stream_reader_caps_memory():
    reader = asyncio.StreamReader()
    # Feed 1 MB of output into the stream (simulating runaway container stdout)
    chunk = b"A" * (64 * 1024)
    for _ in range(16):
        reader.feed_data(chunk)
    reader.feed_eof()

    max_bytes = 16 * 1024
    data, truncated = await DockerSandboxRunner._read_stream_bounded(reader, max_bytes=max_bytes)
    assert truncated is True
    assert len(data) == max_bytes
    assert data == b"A" * max_bytes

    # Normal small output is NOT truncated
    small_reader = asyncio.StreamReader()
    small_reader.feed_data(b"hello world\n")
    small_reader.feed_eof()
    small_data, small_trunc = await DockerSandboxRunner._read_stream_bounded(small_reader, max_bytes=max_bytes)
    assert small_trunc is False
    assert small_data == b"hello world\n"


# ── 2. Medium Severity: Safe Calculator & Zero eval() in Bot Cogs ──

def test_calc_safe_arithmetic_blocks_code_execution_and_dos():
    calc_mod = _load_module("bot/cogs/commands/calc.py", "xypher_calc_test")
    safe_eval = calc_mod.safe_eval_arithmetic

    assert safe_eval("2+3*4") == "14"
    assert safe_eval("(10-2)/4") == "2"
    assert safe_eval("10/4") == "2.5"
    assert safe_eval("-5+2") == "-3"

    for dangerous in (
        "__import__('os').system('echo pwned')",
        "().__class__.__base__.__subclasses__()",
        "9**9**9",
        "1/0",
        "1+" * 60 + "1",
        "open('/etc/passwd').read()",
    ):
        with pytest.raises((ValueError, SyntaxError, ZeroDivisionError, OverflowError)):
            safe_eval(dangerous)


def test_no_eval_calls_in_autorole_ai_or_calc():
    for rel in (
        "bot/cogs/commands/autorole.py",
        "bot/cogs/commands/ai.py",
        "bot/cogs/commands/calc.py",
    ):
        src = (REPO_ROOT / rel).read_text(encoding="utf-8")
        tree = ast.parse(src)
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "eval":
                pytest.fail(f"Unsafe eval() call found in {rel}:{node.lineno}")


def test_autorole_and_trivia_parsers_reject_malformed_or_malicious_db_strings():
    # Verify autorole helper safely parses JSON / legacy lists and ignores malicious strings
    autorole_src = (REPO_ROOT / "bot/cogs/commands/autorole.py").read_text(encoding="utf-8")
    ns = {"List": list}
    exec("import ast, json\n", ns)
    tree = ast.parse(autorole_src)
    fn_node = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "_parse_role_id_list")
    exec(compile(ast.Module(body=[fn_node], type_ignores=[]), "autorole.py", "exec"), ns)
    parse_roles = ns["_parse_role_id_list"]

    assert parse_roles("[111, 222]") == [111, 222]
    assert parse_roles("['333', 444]") == [333, 444]
    assert parse_roles("__import__('os').system('id')") == []
    assert parse_roles("not-valid-data") == []
    assert parse_roles(None) == []


# ── 3. Medium Severity: No Blocking requests.get() in Async Cogs ───

def test_no_blocking_requests_in_steal_leveling_and_extra_github():
    for rel in ("bot/cogs/commands/steal.py", "bot/cogs/commands/leveling.py"):
        src = (REPO_ROOT / rel).read_text(encoding="utf-8")
        tree = ast.parse(src)
        for node in ast.walk(tree):
            if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "requests":
                pytest.fail(f"Blocking requests.{node.attr} found in {rel}:{node.lineno}")

    extra_src = (REPO_ROOT / "bot/cogs/commands/extra.py").read_text(encoding="utf-8")
    extra_tree = ast.parse(extra_src)
    for node in ast.walk(extra_tree):
        if isinstance(node, ast.AsyncFunctionDef) and node.name == "github":
            for child in ast.walk(node):
                if isinstance(child, ast.Attribute) and isinstance(child.value, ast.Name) and child.value.id == "requests":
                    pytest.fail(f"Blocking requests.{child.attr} found in extra.py github() at line {child.lineno}")


# ── 4. Medium & Low Severity: Xypher.py Startup Guard, Webhook & Requirements ─

def test_xypher_entry_has_reconnect_guard_and_safe_webhook():
    src = (REPO_ROOT / "bot/Xypher.py").read_text(encoding="utf-8")
    assert "_startup_initialized" in src
    assert 'if _startup_initialized:' in src
    assert 'webhook_url.startswith(("https://discord.com/api/webhooks/"' in src


def test_requirements_files_clean_of_stdlib_duplicates_and_discord_ui():
    forbidden = {"asyncio", "datetime", "typing", "collection", "pathlib", "discord.ui"}
    normalized_manifests = {}
    for rel in ("bot/requirements.txt", "requirements.txt"):
        lines = [
            line.strip()
            for line in (REPO_ROOT / rel).read_text(encoding="utf-8").splitlines()
            if line.strip() and not line.strip().startswith("#")
        ]
        normalized = [line.split("==")[0].split(">=")[0].split("<=")[0].strip().lower() for line in lines]
        for bad in forbidden:
            assert bad not in normalized, f"Invalid/stdlib package '{bad}' found in {rel}"
        assert len(normalized) == len(set(normalized)), f"Duplicate entries found in {rel}: {normalized}"
        normalized_manifests[rel] = normalized

    assert not any(
        line.startswith(("-r ", "--requirement "))
        for line in (REPO_ROOT / "bot/requirements.txt").read_text(encoding="utf-8").splitlines()
    ), "The bot manifest must install without relying on parent-directory files"
    assert normalized_manifests["bot/requirements.txt"] == normalized_manifests["requirements.txt"]


def test_birthdays_json_utf8_valid_and_read_db_handles_utf16_bom(tmp_path):
    """Verify bot/jsondb/birthdays.json is clean UTF-8 and Birthday.read_db survives UTF-16 BOM / corrupt files."""
    import json

    bday_json = REPO_ROOT / "bot/jsondb/birthdays.json"
    parsed = json.loads(bday_json.read_text(encoding="utf-8"))
    assert isinstance(parsed, dict)

    # Extract read_db & write_db from Birthday.py without loading discord runtime
    src = (REPO_ROOT / "bot/cogs/commands/Birthday.py").read_text(encoding="utf-8")
    tree = ast.parse(src)
    ns = {"os": __import__("os"), "json": json}
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name in ("read_db", "write_db"):
            exec(compile(ast.Module(body=[node], type_ignores=[]), "<Birthday>", "exec"), ns)

    # 1) Empty UTF-16 LE BOM file (exact bytes from production crash: b'\xff\xfe\r\x00\n\x00')
    bom_empty = tmp_path / "birthdays_empty.json"
    bom_empty.write_bytes(b"\xff\xfe\r\x00\n\x00")
    assert ns["read_db"](str(bom_empty)) == {}
    assert bom_empty.read_text(encoding="utf-8").strip() == "{}"

    # 2) Valid UTF-16 LE JSON file gets decoded AND auto-healed to clean UTF-8
    bom_data = tmp_path / "birthdays_data.json"
    bom_data.write_bytes('{"123": "05-20-2000"}'.encode("utf-16"))
    assert ns["read_db"](str(bom_data)) == {"123": "05-20-2000"}
    assert not bom_data.read_bytes().startswith(b"\xff\xfe")


def test_giveaway_and_media_never_pass_content_with_components_v2():
    """Discord forbids passing `content` alongside LayoutView (IS_COMPONENTS_V2 / error 50035)."""
    import re

    for rel in ("bot/cogs/commands/giveaway.py", "bot/cogs/commands/Media.py"):
        src = (REPO_ROOT / rel).read_text(encoding="utf-8")
        for lineno, line in enumerate(src.splitlines(), 1):
            if re.search(r"\.(send|edit|reply)\s*\(\s*(content\s*=|f?[\"\'])", line) and "view=" in line:
                pytest.fail(f"IS_COMPONENTS_V2 violation (content + view) in {rel}:{lineno}: {line.strip()}")

