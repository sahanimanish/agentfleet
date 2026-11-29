"""Runtime state tracking for spawned sub-agents in the orchestration pipeline."""

from __future__ import annotations

import threading
import time
import uuid
from dataclasses import dataclass, field
from typing import Any


@dataclass
class SpawnRecord:
    """Tracks one sub-agent spawn inside a session or run."""

    spawn_id: str
    agent_name: str
    role: str
    depth: int
    task: str
    status: str = "running"  # running / completed / failed
    started_at: float = field(default_factory=time.time)
    finished_at: float | None = None
    output_preview: str = ""
    error: str = ""

    def to_dict(self) -> dict[str, Any]:
        duration = (
            round((self.finished_at or time.time()) - self.started_at, 3)
        )
        return {
            "spawn_id": self.spawn_id,
            "agent_name": self.agent_name,
            "role": self.role,
            "depth": self.depth,
            "task": self.task[:240],
            "status": self.status,
            "duration_sec": duration,
            "output_preview": self.output_preview,
            "error": self.error,
        }


class SpawnTracker:
    """Thread-safe registry of spawned sub-agents."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._records: dict[str, SpawnRecord] = {}

    def start(self, agent_name: str, role: str, depth: int, task: str) -> SpawnRecord:
        record = SpawnRecord(
            spawn_id=uuid.uuid4().hex[:10],
            agent_name=agent_name,
            role=role,
            depth=depth,
            task=task,
        )
        with self._lock:
            self._records[record.spawn_id] = record
        return record

    def finish(
        self,
        spawn_id: str,
        *,
        output_preview: str = "",
        error: str = "",
    ) -> SpawnRecord | None:
        with self._lock:
            rec = self._records.get(spawn_id)
            if rec is None:
                return None
            rec.finished_at = time.time()
            rec.status = "failed" if error else "completed"
            rec.output_preview = output_preview[:300]
            rec.error = error
            return rec

    def list_records(self) -> list[dict[str, Any]]:
        with self._lock:
            return [r.to_dict() for r in self._records.values()]
