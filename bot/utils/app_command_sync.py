"""Reliable global application-command synchronization helpers."""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Sequence
from typing import Any


async def sync_tree_with_retries(
    tree: Any,
    *,
    retry_delays: Sequence[float] = (5.0, 20.0),
    sleep: Callable[[float], Any] = asyncio.sleep,
    log: Callable[[str], None] | None = None,
) -> list[Any]:
    """Sync a complete local tree, retry transient failures, and verify the result.

    Discord clients can keep invoking stale command definitions when a global
    sync fails. Do not silently mark the tree synced unless Discord returns the
    same top-level command set that the bot attempted to publish.
    """
    local_commands = list(tree.get_commands())
    if not local_commands:
        raise ValueError("Refusing to publish an empty global application-command tree.")
    if len(local_commands) > 100:
        raise ValueError(
            f"Local tree has {len(local_commands)} top-level commands; Discord allows at most 100."
        )

    expected_names = {command.name for command in local_commands}
    last_error: Exception | None = None
    attempts = len(retry_delays) + 1

    for attempt in range(attempts):
        if attempt:
            await sleep(retry_delays[attempt - 1])

        try:
            synced = list(await tree.sync())
        except Exception as exc:
            last_error = exc
            if log is not None:
                log(f"[Slash Sync] Attempt {attempt + 1}/{attempts} failed: {exc}")
            continue

        synced_names = {command.name for command in synced}
        if len(synced) != len(local_commands) or synced_names != expected_names:
            last_error = RuntimeError(
                "Discord returned a different command set than the local tree "
                f"(local={len(local_commands)}, synced={len(synced)})."
            )
            if log is not None:
                log(f"[Slash Sync] Attempt {attempt + 1}/{attempts} did not publish the full local command set.")
            continue

        return synced

    raise RuntimeError(f"Global application-command sync failed after {attempts} attempts.") from last_error
