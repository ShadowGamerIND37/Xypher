# ╔══════════════════════════════════════════════════════════════════╗
# ║   Xypher AI V3 — Docker Sandbox Security Policy & Validator      ║
# ║   © 2026 ShadowGamerIND — MIT License                            ║
# ╚══════════════════════════════════════════════════════════════════╝

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import List

from ..generators.file_generator import normalize_safe_relpath

SUPPORTED_SANDBOX_LANGUAGES: frozenset[str] = frozenset({"python", "py", "javascript", "js", "node", "nodejs"})

_FORBIDDEN_TOKENS: tuple[str, ...] = (
    "--privileged",
    "/var/run/docker.sock",
    "docker.sock",
    "--pid=host",
    "--net=host",
    "--network=host",
    "--ipc=host",
)


@dataclass(frozen=True)
class SandboxPolicy:
    """Strict isolation constraints enforced on every AI-generated code container."""
    timeout_seconds: int = 20
    memory_mb: int = 256
    cpus: float = 0.5
    pids_limit: int = 64
    tmpfs_mb: int = 64
    network_disabled: bool = True
    read_only_root: bool = True
    non_root_uid_gid: str = "65534:65534"
    max_workspace_bytes: int = 5 * 1024 * 1024
    max_output_chars: int = 12_000
    python_image: str = "python:3.11-alpine"
    node_image: str = "node:20-alpine"


def normalize_sandbox_language(language: str) -> str:
    low = (language or "").strip().lower()
    if low in ("python", "py"):
        return "python"
    if low in ("javascript", "js", "node", "nodejs"):
        return "node"
    raise ValueError(f"Unsupported sandbox language: {language!r}. Supported: python, node/javascript.")


def build_docker_command(
    container_name: str,
    workspace_host_dir: str,
    language: str,
    entrypoint: str,
    policy: SandboxPolicy,
) -> List[str]:
    """
    Construct a hardened, non-root, unprivileged `docker run` argument vector.
    Never passes host environment variables, credentials, or Docker socket mounts.
    """
    if not re.match(r"^[a-zA-Z0-9_.-]{4,64}$", container_name):
        raise ValueError(f"Invalid container name: {container_name!r}")

    norm_lang = normalize_sandbox_language(language)
    safe_entry = normalize_safe_relpath(entrypoint)

    cmd: List[str] = [
        "docker",
        "run",
        "--rm",
        "--name",
        container_name,
        "--init",
        "--user",
        policy.non_root_uid_gid,
        "--cap-drop=ALL",
        "--security-opt",
        "no-new-privileges:true",
        "--memory",
        f"{policy.memory_mb}m",
        "--memory-swap",
        f"{policy.memory_mb}m",
        "--cpus",
        f"{policy.cpus:.2f}",
        "--pids-limit",
        str(policy.pids_limit),
        "--tmpfs",
        f"/tmp:rw,noexec,nosuid,size={policy.tmpfs_mb}m",
        "-e",
        "HOME=/tmp",
        "-e",
        "PYTHONDONTWRITEBYTECODE=1",
        "-e",
        "PYTHONUNBUFFERED=1",
        "-w",
        "/workspace",
        "-v",
        f"{workspace_host_dir}:/workspace:ro",
    ]

    if policy.read_only_root:
        cmd.append("--read-only")

    if policy.network_disabled:
        cmd.extend(["--network", "none"])

    if norm_lang == "python":
        cmd.extend([policy.python_image, "python3", "-I", f"/workspace/{safe_entry}"])
    else:
        cmd.extend([policy.node_image, "node", f"/workspace/{safe_entry}"])

    verify_command_hardening(cmd, policy)
    return cmd


def verify_command_hardening(cmd: List[str], policy: SandboxPolicy) -> None:
    """Defense-in-depth assertion verifying every container command meets isolation guarantees."""
    joined = " ".join(cmd)
    for bad in _FORBIDDEN_TOKENS:
        if bad in joined:
            raise SecurityError(f"Forbidden Docker flag/mount detected in sandbox command: {bad}")

    required_flags = ("--rm", "--cap-drop=ALL", "no-new-privileges:true", "--user", "--memory", "--cpus", "--pids-limit")
    for flag in required_flags:
        if flag not in cmd:
            raise SecurityError(f"Missing required sandbox hardening flag: {flag}")

    if policy.network_disabled and ("--network" not in cmd or "none" not in cmd):
        raise SecurityError("Sandbox network isolation must be set to `--network none`.")

    if policy.read_only_root and "--read-only" not in cmd:
        raise SecurityError("Sandbox root filesystem must be read-only.")


class SecurityError(RuntimeError):
    """Raised when a sandbox container command violates security invariants."""
