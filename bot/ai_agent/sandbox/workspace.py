# ╔══════════════════════════════════════════════════════════════════╗
# ║   Xypher AI V3 — Isolated Sandbox Temporary Workspace Manager    ║
# ║   © 2026 ShadowGamerIND — MIT License                            ║
# ╚══════════════════════════════════════════════════════════════════╝

from __future__ import annotations

import atexit
import os
import shutil
import tempfile
from pathlib import Path
from typing import Dict, Optional, Set

from ..generators.file_generator import normalize_safe_relpath

_ACTIVE_WORKSPACES: Set[str] = set()


def _cleanup_all_workspaces() -> None:
    for path_str in list(_ACTIVE_WORKSPACES):
        shutil.rmtree(path_str, ignore_errors=True)
        _ACTIVE_WORKSPACES.discard(path_str)


atexit.register(_cleanup_all_workspaces)


class SandboxWorkspace:
    """
    Isolated, quota-enforced temporary workspace mounted read-only into a Docker container.
    Automatically destroys all files on exit or error.
    """

    def __init__(self, max_bytes: int = 5 * 1024 * 1024, max_files: int = 50):
        self.max_bytes = max_bytes
        self.max_files = max_files
        self.root: Optional[Path] = None
        self._total_bytes = 0

    def __enter__(self) -> "SandboxWorkspace":
        self.create()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.cleanup()

    def create(self) -> Path:
        if self.root is None:
            path = Path(tempfile.mkdtemp(prefix="xypher_sbx_"))
            # Container runs as uid 65534 (nobody) reading /workspace:ro
            os.chmod(path, 0o755)
            self.root = path
            _ACTIVE_WORKSPACES.add(str(path))
        return self.root

    def write_files(self, files: Dict[str, str]) -> Path:
        root = self.create()
        if len(files) > self.max_files:
            raise ValueError(f"Sandbox file count ({len(files)}) exceeds limit ({self.max_files}).")

        resolved_root = root.resolve()
        for raw_rel, content in files.items():
            safe_rel = normalize_safe_relpath(raw_rel)
            target = (resolved_root / safe_rel).resolve()
            if resolved_root not in target.parents:
                raise ValueError(f"Path escaped sandbox workspace: {raw_rel!r}")
            raw_bytes = content.encode("utf-8")
            self._total_bytes += len(raw_bytes)
            if self._total_bytes > self.max_bytes:
                raise ValueError("Sandbox workspace disk quota exceeded.")
            target.parent.mkdir(parents=True, exist_ok=True)
            # Ensure nested directories & files are world-readable for non-root container UID
            for parent in target.parents:
                if parent == resolved_root:
                    break
                try:
                    os.chmod(parent, 0o755)
                except OSError:
                    pass
            target.write_bytes(raw_bytes)
            try:
                os.chmod(target, 0o644)
            except OSError:
                pass
        return root

    def cleanup(self) -> None:
        if self.root is not None:
            path_str = str(self.root)
            shutil.rmtree(self.root, ignore_errors=True)
            _ACTIVE_WORKSPACES.discard(path_str)
            self.root = None
            self._total_bytes = 0
