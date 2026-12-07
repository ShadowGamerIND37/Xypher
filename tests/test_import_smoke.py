"""Smoke tests for package import order after removing the utils/core cycle."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path


def test_utils_first_import_does_not_create_a_core_cycle(tmp_path: Path) -> None:
    bot_dir = Path(__file__).resolve().parents[1] / "bot"
    (tmp_path / "db").mkdir()
    env = {**os.environ, "PYTHONPATH": str(bot_dir)}
    script = """
import utils.paginators
import utils.paginator
from core import Cog, Context, xypher
from ai_agent.release_info import BOT_VERSION, RELEASES
import cogs.commands.filters
import cogs.commands.groove_music
import cogs.commands.music
assert BOT_VERSION == \"v3.0B\"
assert RELEASES[0].version == \"v3.0B\"
assert callable(xypher)
"""
    result = subprocess.run(
        [sys.executable, "-c", script],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
