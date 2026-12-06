from __future__ import annotations

import asyncio
import importlib.util
from pathlib import Path
from types import SimpleNamespace

import pytest


ROOT = Path(__file__).resolve().parents[1]
_HELPER_PATH = ROOT / "bot" / "utils" / "app_command_sync.py"
_SPEC = importlib.util.spec_from_file_location("app_command_sync_test_module", _HELPER_PATH)
assert _SPEC is not None and _SPEC.loader is not None
_SYNC_MODULE = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_SYNC_MODULE)


def test_command_sync_retries_transient_errors_and_verifies_published_names():
    class FakeTree:
        def __init__(self):
            self.commands = [SimpleNamespace(name="antinuke"), SimpleNamespace(name="premium")]
            self.calls = 0

        def get_commands(self):
            return self.commands

        async def sync(self):
            self.calls += 1
            if self.calls == 1:
                raise RuntimeError("temporary API failure")
            return list(self.commands)

    async def _run():
        tree = FakeTree()
        waits: list[float] = []
        logs: list[str] = []

        async def fake_sleep(delay: float) -> None:
            waits.append(delay)

        synced = await _SYNC_MODULE.sync_tree_with_retries(
            tree,
            retry_delays=(3.0,),
            sleep=fake_sleep,
            log=logs.append,
        )

        assert {command.name for command in synced} == {"antinuke", "premium"}
        assert tree.calls == 2
        assert waits == [3.0]
        assert "temporary API failure" in logs[0]

    asyncio.run(_run())


def test_command_sync_refuses_to_publish_more_than_discords_global_limit():
    class OversizedTree:
        def __init__(self):
            self.commands = [SimpleNamespace(name=f"command-{index}") for index in range(101)]
            self.calls = 0

        def get_commands(self):
            return self.commands

        async def sync(self):
            self.calls += 1
            return list(self.commands)

    async def _run():
        tree = OversizedTree()
        with pytest.raises(ValueError, match="allows at most 100"):
            await _SYNC_MODULE.sync_tree_with_retries(tree, retry_delays=())
        assert tree.calls == 0

    asyncio.run(_run())
