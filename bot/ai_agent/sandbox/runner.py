# ╔══════════════════════════════════════════════════════════════════╗
# ║   Xypher AI V3 — Async Docker Sandbox Execution Runner           ║
# ║   © 2026 ShadowGamerIND — MIT License                            ║
# ╚══════════════════════════════════════════════════════════════════╝

from __future__ import annotations

import asyncio
import logging
import shutil
import time
import uuid
from dataclasses import dataclass
from typing import Dict, List, Optional

from ..config import AgentGlobalConfig
from ..security import redact_secrets
from .security import SandboxPolicy, build_docker_command, normalize_sandbox_language
from .workspace import SandboxWorkspace

logger = logging.getLogger("xypher.ai_agent.sandbox.runner")


@dataclass
class SandboxExecutionResult:
    success: bool
    language: str
    entrypoint: str
    exit_code: Optional[int] = None
    stdout: str = ""
    stderr: str = ""
    timed_out: bool = False
    sandbox_unavailable: bool = False
    elapsed_ms: int = 0
    error: Optional[str] = None
    container_name: str = ""


class DockerSandboxRunner:
    """
    Executes AI-generated Python or Node.js code strictly inside isolated Docker containers.
    NEVER falls back to executing untrusted code on the bot host.
    """

    def __init__(
        self,
        policy: Optional[SandboxPolicy] = None,
        enabled: bool = True,
    ):
        self.policy = policy or SandboxPolicy()
        self.enabled = enabled

    @classmethod
    def from_config(cls, config: AgentGlobalConfig) -> "DockerSandboxRunner":
        policy = SandboxPolicy(
            timeout_seconds=config.sandbox_timeout_seconds,
            memory_mb=config.sandbox_memory_mb,
            cpus=config.sandbox_cpus,
            pids_limit=config.sandbox_pids_limit,
            tmpfs_mb=config.sandbox_tmpfs_mb,
            network_disabled=config.sandbox_network_disabled,
            python_image=config.sandbox_python_image,
            node_image=config.sandbox_node_image,
        )
        return cls(policy=policy, enabled=config.sandbox_enabled)

    async def check_docker_available(self) -> tuple[bool, str]:
        """Verify Docker CLI & daemon are reachable without blocking the event loop."""
        if not self.enabled:
            return False, "Docker sandbox is disabled by configuration (`AI_SANDBOX_ENABLED=false`)."
        if shutil.which("docker") is None:
            return False, "Docker CLI is not installed on this host. Untrusted AI code will never run directly on the host."
        try:
            proc = await asyncio.create_subprocess_exec(
                "docker",
                "info",
                "--format",
                "{{.ServerVersion}}",
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=5.0)
            if proc.returncode == 0:
                ver = stdout.decode("utf-8", errors="replace").strip()
                return True, f"Docker {ver}"
            err = stderr.decode("utf-8", errors="replace").strip()
            return False, f"Docker daemon is not reachable: {err[:160]}"
        except Exception as exc:
            return False, f"Docker availability check failed: {exc}"

    async def _force_remove_container(self, container_name: str) -> None:
        if not container_name or shutil.which("docker") is None:
            return
        try:
            proc = await asyncio.create_subprocess_exec(
                "docker",
                "rm",
                "-f",
                container_name,
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.DEVNULL,
            )
            await asyncio.wait_for(proc.communicate(), timeout=5.0)
        except Exception:
            pass

    @staticmethod
    async def _read_stream_bounded(
        stream: Optional[asyncio.StreamReader],
        max_bytes: int,
    ) -> tuple[bytes, bool]:
        """
        Incrementally read from a subprocess pipe while strictly capping RAM usage to `max_bytes`.
        Once `max_bytes` is reached, remaining bytes are drained in small chunks and discarded so
        the child process never deadlocks on a full pipe and host memory stays bounded.
        """
        if stream is None:
            return b"", False
        buf = bytearray()
        truncated = False
        chunk_size = 8192
        while True:
            chunk = await stream.read(chunk_size)
            if not chunk:
                break
            remaining = max_bytes - len(buf)
            if remaining > 0:
                buf.extend(chunk[:remaining])
                if len(chunk) > remaining:
                    truncated = True
            else:
                truncated = True
        return bytes(buf), truncated

    async def _run_process(
        self,
        cmd: List[str],
        timeout_seconds: int,
        container_name: str,
    ) -> tuple[Optional[int], str, str, bool]:
        """Spawn container subprocess, read bounded stdout/stderr, enforce hard timeout, and force-destroy container."""
        # Cap raw bytes buffered per stream to avoid OOM from runaway container output
        max_stream_bytes = max(16 * 1024, self.policy.max_output_chars * 4)
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        out_task = asyncio.create_task(self._read_stream_bounded(proc.stdout, max_stream_bytes))
        err_task = asyncio.create_task(self._read_stream_bounded(proc.stderr, max_stream_bytes))
        wait_task = asyncio.create_task(proc.wait())

        try:
            (raw_out, out_trunc), (raw_err, err_trunc), returncode = await asyncio.wait_for(
                asyncio.gather(out_task, err_task, wait_task),
                timeout=float(timeout_seconds),
            )
            out_str = raw_out.decode("utf-8", errors="replace")
            err_str = raw_err.decode("utf-8", errors="replace")
            if out_trunc:
                out_str += "\n...[stdout truncated: output size limit exceeded]"
            if err_trunc:
                err_str += "\n...[stderr truncated: output size limit exceeded]"
            return returncode, out_str, err_str, False
        except asyncio.TimeoutError:
            try:
                proc.kill()
            except ProcessLookupError:
                pass
            await self._force_remove_container(container_name)
            for t in (out_task, err_task, wait_task):
                if not t.done():
                    t.cancel()
            results = await asyncio.gather(out_task, err_task, wait_task, return_exceptions=True)
            raw_out = results[0][0] if isinstance(results[0], tuple) else b""
            raw_err = results[1][0] if isinstance(results[1], tuple) else b""
            return (
                None,
                raw_out.decode("utf-8", errors="replace"),
                raw_err.decode("utf-8", errors="replace"),
                True,
            )
        except asyncio.CancelledError:
            try:
                proc.kill()
            except ProcessLookupError:
                pass
            for t in (out_task, err_task, wait_task):
                if not t.done():
                    t.cancel()
            await self._force_remove_container(container_name)
            raise

    async def run_code(
        self,
        code: str,
        language: str = "python",
        extra_files: Optional[Dict[str, str]] = None,
        entrypoint: Optional[str] = None,
        timeout_seconds: Optional[int] = None,
    ) -> SandboxExecutionResult:
        """Run code safely inside an isolated Docker container and clean up all artifacts."""
        start = time.monotonic()
        try:
            norm_lang = normalize_sandbox_language(language)
        except ValueError as exc:
            return SandboxExecutionResult(
                success=False,
                language=language,
                entrypoint=entrypoint or "",
                error=str(exc),
            )

        entry = entrypoint or ("main.py" if norm_lang == "python" else "main.js")
        available, reason = await self.check_docker_available()
        if not available:
            return SandboxExecutionResult(
                success=False,
                language=norm_lang,
                entrypoint=entry,
                sandbox_unavailable=True,
                elapsed_ms=int((time.monotonic() - start) * 1000),
                error=reason,
            )

        files: Dict[str, str] = dict(extra_files or {})
        files[entry] = code
        container_name = f"xypher-sbx-{uuid.uuid4().hex[:12]}"
        effective_timeout = max(2, min(int(timeout_seconds or self.policy.timeout_seconds), self.policy.timeout_seconds))

        try:
            with SandboxWorkspace(max_bytes=self.policy.max_workspace_bytes) as ws:
                ws_root = ws.write_files(files)
                cmd = build_docker_command(
                    container_name=container_name,
                    workspace_host_dir=str(ws_root),
                    language=norm_lang,
                    entrypoint=entry,
                    policy=self.policy,
                )
                exit_code, stdout, stderr, timed_out = await self._run_process(
                    cmd=cmd,
                    timeout_seconds=effective_timeout,
                    container_name=container_name,
                )
        except Exception as exc:
            await self._force_remove_container(container_name)
            return SandboxExecutionResult(
                success=False,
                language=norm_lang,
                entrypoint=entry,
                elapsed_ms=int((time.monotonic() - start) * 1000),
                error=redact_secrets(str(exc)),
                container_name=container_name,
            )

        max_chars = self.policy.max_output_chars
        clean_out = redact_secrets(stdout[:max_chars])
        clean_err = redact_secrets(stderr[:max_chars])
        elapsed_ms = int((time.monotonic() - start) * 1000)

        if timed_out:
            return SandboxExecutionResult(
                success=False,
                language=norm_lang,
                entrypoint=entry,
                exit_code=None,
                stdout=clean_out,
                stderr=clean_err,
                timed_out=True,
                elapsed_ms=elapsed_ms,
                error=f"Execution timed out after {effective_timeout}s and the container was terminated.",
                container_name=container_name,
            )

        return SandboxExecutionResult(
            success=(exit_code == 0),
            language=norm_lang,
            entrypoint=entry,
            exit_code=exit_code,
            stdout=clean_out,
            stderr=clean_err,
            timed_out=False,
            elapsed_ms=elapsed_ms,
            error=None if exit_code == 0 else f"Process exited with code {exit_code}.",
            container_name=container_name,
        )
