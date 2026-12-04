# ╔══════════════════════════════════════════════════════════════════╗
# ║   Xypher AI V3 — Concurrent Async Task Manager & Cancellation    ║
# ║   © 2026 ShadowGamerIND — MIT License                            ║
# ╚══════════════════════════════════════════════════════════════════╝

from __future__ import annotations

import asyncio
import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Awaitable, Callable, Dict, List, Optional, TypeVar

T = TypeVar("T")


class TaskState(str, Enum):
    QUEUED = "queued"
    PLANNING = "planning"
    RUNNING = "running"
    VERIFYING = "verifying"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


@dataclass
class V3TaskRecord:
    task_id: str
    guild_id: int
    user_id: int
    kind: str
    title: str
    state: TaskState = TaskState.QUEUED
    current_step: int = 0
    total_steps: int = 1
    status_message: str = "Queued..."
    started_monotonic: float = field(default_factory=time.monotonic)
    finished_monotonic: Optional[float] = None
    error: Optional[str] = None
    _async_task: Optional[asyncio.Task[Any]] = field(default=None, repr=False, compare=False)

    @property
    def elapsed_ms(self) -> int:
        end = self.finished_monotonic if self.finished_monotonic is not None else time.monotonic()
        return max(0, int((end - self.started_monotonic) * 1000))

    @property
    def is_active(self) -> bool:
        return self.state in (TaskState.QUEUED, TaskState.PLANNING, TaskState.RUNNING, TaskState.VERIFYING)


class TaskConcurrencyLimitError(RuntimeError):
    """Raised when a user exceeds their per-user concurrent V3 task limit."""


class TaskManager:
    """
    Non-blocking async task manager with global & per-user concurrency caps,
    live progress state tracking, timeout enforcement, and real task cancellation.
    """

    def __init__(
        self,
        max_concurrent_tasks: int = 6,
        max_user_concurrent_tasks: int = 2,
        history_limit: int = 50,
    ):
        self.max_concurrent_tasks = max(1, max_concurrent_tasks)
        self.max_user_concurrent_tasks = max(1, max_user_concurrent_tasks)
        self.history_limit = history_limit
        self._semaphore = asyncio.Semaphore(self.max_concurrent_tasks)
        self._tasks: Dict[str, V3TaskRecord] = {}
        self._lock = asyncio.Lock()

    def active_tasks(self, guild_id: Optional[int] = None, user_id: Optional[int] = None) -> List[V3TaskRecord]:
        result = []
        for rec in self._tasks.values():
            if not rec.is_active:
                continue
            if guild_id is not None and rec.guild_id != guild_id:
                continue
            if user_id is not None and rec.user_id != user_id:
                continue
            result.append(rec)
        return result

    def get_task(self, task_id: str) -> Optional[V3TaskRecord]:
        return self._tasks.get(task_id)

    def recent_tasks(self, guild_id: Optional[int] = None, limit: int = 10) -> List[V3TaskRecord]:
        items = [r for r in self._tasks.values() if guild_id is None or r.guild_id == guild_id]
        items.sort(key=lambda r: r.started_monotonic, reverse=True)
        return items[:limit]

    async def run_managed(
        self,
        guild_id: int,
        user_id: int,
        kind: str,
        title: str,
        coro_factory: Callable[[V3TaskRecord], Awaitable[T]],
        timeout_seconds: Optional[float] = 180.0,
    ) -> tuple[V3TaskRecord, T]:
        """Run an async V3 task under global & per-user concurrency guards with cancellation support."""
        async with self._lock:
            user_active = [r for r in self._tasks.values() if r.user_id == user_id and r.is_active]
            if len(user_active) >= self.max_user_concurrent_tasks:
                active_ids = ", ".join(f"`{r.task_id}`" for r in user_active)
                raise TaskConcurrencyLimitError(
                    f"You already have {len(user_active)} active AI V3 task(s) ({active_ids}). "
                    "Wait for completion or cancel one with `ai cancel <task_id>`."
                )
            task_id = f"v3_{uuid.uuid4().hex[:8]}"
            record = V3TaskRecord(
                task_id=task_id,
                guild_id=guild_id,
                user_id=user_id,
                kind=kind,
                title=title[:120],
            )
            self._tasks[task_id] = record
            self._prune_history()

        async def _runner() -> T:
            async with self._semaphore:
                record.state = TaskState.RUNNING
                record.status_message = "Starting..."
                if timeout_seconds and timeout_seconds > 0:
                    return await asyncio.wait_for(coro_factory(record), timeout=timeout_seconds)
                return await coro_factory(record)

        task: asyncio.Task[T] = asyncio.create_task(_runner(), name=f"xypher-{task_id}")
        record._async_task = task

        try:
            result = await task
            record.state = TaskState.COMPLETED
            record.status_message = "Completed"
            record.finished_monotonic = time.monotonic()
            return record, result
        except asyncio.CancelledError:
            record.state = TaskState.CANCELLED
            record.status_message = "Cancelled by user"
            record.error = "Task cancelled."
            record.finished_monotonic = time.monotonic()
            raise
        except asyncio.TimeoutError:
            record.state = TaskState.FAILED
            record.status_message = "Timed out"
            record.error = f"Task timed out after {int(timeout_seconds or 0)}s."
            record.finished_monotonic = time.monotonic()
            raise
        except Exception as exc:
            record.state = TaskState.FAILED
            record.status_message = "Failed"
            record.error = str(exc)
            record.finished_monotonic = time.monotonic()
            raise

    async def cancel_task(
        self,
        user_id: int,
        task_id: Optional[str] = None,
        guild_id: Optional[int] = None,
        is_admin: bool = False,
    ) -> tuple[bool, str, Optional[V3TaskRecord]]:
        """Cancel a specific running task or the caller's latest active task."""
        target: Optional[V3TaskRecord] = None
        if task_id:
            target = self._tasks.get(task_id.strip())
            if target is None:
                return False, f"No task found with ID `{task_id}`.", None
            if not target.is_active:
                return False, f"Task `{task_id}` is already `{target.state.value}`.", target
            if target.user_id != user_id and not is_admin:
                return False, "You can only cancel your own tasks (unless you are a server administrator).", target
        else:
            candidates = self.active_tasks(guild_id=guild_id, user_id=None if is_admin else user_id)
            if is_admin:
                # Prefer admin's own active task first
                own = [c for c in candidates if c.user_id == user_id]
                if own:
                    candidates = own
            if not candidates:
                return False, "You have no active AI V3 tasks running right now.", None
            candidates.sort(key=lambda r: r.started_monotonic, reverse=True)
            target = candidates[0]

        if target._async_task and not target._async_task.done():
            target._async_task.cancel()
        target.state = TaskState.CANCELLED
        target.status_message = "Cancelled"
        target.finished_monotonic = time.monotonic()
        return True, f"Cancelled task `{target.task_id}` (**{target.title}**).", target

    def _prune_history(self) -> None:
        finished = [r for r in self._tasks.values() if not r.is_active]
        if len(finished) <= self.history_limit:
            return
        finished.sort(key=lambda r: r.started_monotonic)
        for old in finished[: len(finished) - self.history_limit]:
            self._tasks.pop(old.task_id, None)
