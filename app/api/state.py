"""Shared API server state: background asyncio loop, active run tracking, and task store."""

from __future__ import annotations

import asyncio
import threading
from dataclasses import dataclass, field
from typing import Any, Coroutine, TypeVar

T = TypeVar("T")

_loop_lock = threading.Lock()
_bg_loop: asyncio.AbstractEventLoop | None = None
_bg_thread: threading.Thread | None = None


def get_event_loop() -> asyncio.AbstractEventLoop:
    """Return a singleton background asyncio event loop running on a daemon thread."""
    global _bg_loop, _bg_thread
    with _loop_lock:
        if _bg_loop is None or _bg_loop.is_closed():
            _bg_loop = asyncio.new_event_loop()
            ready = threading.Event()

            def _runner() -> None:
                asyncio.set_event_loop(_bg_loop)
                ready.set()
                _bg_loop.run_forever()

            _bg_thread = threading.Thread(
                target=_runner, name="agentfleet-asyncio", daemon=True
            )
            _bg_thread.start()
            ready.wait(timeout=5.0)
        return _bg_loop


def run_async(coro: Coroutine[Any, Any, T]) -> T:
    """Execute an async coroutine on the shared background loop and wait for result."""
    loop = get_event_loop()
    future = asyncio.run_coroutine_threadsafe(coro, loop)
    return future.result()


@dataclass
class ActiveRun:
    session_id: str
    channel_id: str
    cancel_event: threading.Event = field(default_factory=threading.Event)
    finished: threading.Event = field(default_factory=threading.Event)


_runs_lock = threading.Lock()
_active_runs: dict[str, ActiveRun] = {}
_task_history: dict[str, dict[str, Any]] = {}


def register_run(session_id: str, channel_id: str) -> ActiveRun:
    run = ActiveRun(session_id=session_id, channel_id=channel_id)
    with _runs_lock:
        _active_runs[session_id] = run
    return run


def unregister_run(session_id: str) -> None:
    with _runs_lock:
        run = _active_runs.pop(session_id, None)
        if run is not None:
            run.finished.set()


def cancel_run(session_id: str) -> bool:
    with _runs_lock:
        run = _active_runs.get(session_id)
        if run is None:
            return False
        run.cancel_event.set()
        return True


def is_run_active(session_id: str) -> bool:
    with _runs_lock:
        return session_id in _active_runs


def store_task(session_id: str, result: dict[str, Any]) -> None:
    with _runs_lock:
        _task_history[session_id] = result


def get_task_status(session_id: str) -> dict[str, Any]:
    with _runs_lock:
        active = session_id in _active_runs
        last_result = _task_history.get(session_id)
    return {
        "session_id": session_id,
        "running": active,
        "last_result": last_result,
    }
