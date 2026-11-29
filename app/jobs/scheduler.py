"""Scheduled prompt runner stored in <workspace>/schedules.json."""

from __future__ import annotations

import json
import threading
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from app.api.state import run_async
from app.models.plan import ScheduleConfig, utc_now_iso
from app.observability import logger
from app.orchestrator import Orchestrator


class TaskScheduler:
    """Runs scheduled prompts one at a time without overlapping runs."""

    def __init__(self, orchestrator: Orchestrator) -> None:
        self.orchestrator = orchestrator
        self.schedules_file = Path(orchestrator.workspace_path) / "schedules.json"
        self._lock = threading.Lock()
        self._running_ids: set[str] = set()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        if not self.schedules_file.exists():
            self._save_raw([])

    def _load_raw(self) -> list[ScheduleConfig]:
        try:
            items = json.loads(self.schedules_file.read_text(encoding="utf-8"))
            return [ScheduleConfig.model_validate(i) for i in items]
        except Exception:
            return []

    def _save_raw(self, schedules: list[ScheduleConfig]) -> None:
        self.schedules_file.write_text(
            json.dumps([s.model_dump() for s in schedules], indent=2),
            encoding="utf-8",
        )

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._thread = threading.Thread(
            target=self._loop, name="task-scheduler", daemon=True
        )
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def list_schedules(self) -> list[dict[str, Any]]:
        with self._lock:
            return [s.model_dump() for s in self._load_raw()]

    def get_schedule(self, schedule_id: str) -> dict[str, Any] | None:
        with self._lock:
            for s in self._load_raw():
                if s.id == schedule_id:
                    return s.model_dump()
        return None

    def create_schedule(self, payload: dict[str, Any]) -> dict[str, Any]:
        min_iv = self.orchestrator.config.features.scheduler.min_interval_minutes
        interval = max(min_iv, int(payload.get("interval_minutes", 60)))
        sched = ScheduleConfig(
            id=uuid.uuid4().hex[:10],
            name=str(payload.get("name") or "Scheduled Task").strip(),
            prompt=str(payload.get("prompt") or "").strip(),
            cadence=payload.get("cadence", "daily"),
            interval_minutes=interval,
            time_of_day=str(payload.get("time_of_day") or "09:00"),
            day_of_week=int(payload.get("day_of_week", 0)),
            recipient_email=str(payload.get("recipient_email") or ""),
            enabled=bool(payload.get("enabled", True)),
        )
        if not sched.prompt:
            raise ValueError("Schedule prompt cannot be empty.")
        with self._lock:
            all_items = self._load_raw()
            all_items.append(sched)
            self._save_raw(all_items)
        return sched.model_dump()

    def update_schedule(self, schedule_id: str, payload: dict[str, Any]) -> dict[str, Any] | None:
        min_iv = self.orchestrator.config.features.scheduler.min_interval_minutes
        with self._lock:
            items = self._load_raw()
            for idx, s in enumerate(items):
                if s.id == schedule_id:
                    merged = s.model_dump()
                    for key in ("name", "prompt", "cadence", "time_of_day", "day_of_week", "recipient_email", "enabled"):
                        if key in payload:
                            merged[key] = payload[key]
                    if "interval_minutes" in payload:
                        merged["interval_minutes"] = max(min_iv, int(payload["interval_minutes"]))
                    updated = ScheduleConfig.model_validate(merged)
                    items[idx] = updated
                    self._save_raw(items)
                    return updated.model_dump()
        return None

    def set_enabled(self, schedule_id: str, enabled: bool) -> dict[str, Any] | None:
        return self.update_schedule(schedule_id, {"enabled": enabled})

    def delete_schedule(self, schedule_id: str) -> bool:
        with self._lock:
            items = self._load_raw()
            filtered = [s for s in items if s.id != schedule_id]
            if len(filtered) == len(items):
                return False
            self._save_raw(filtered)
            return True

    def run_now(self, schedule_id: str) -> dict[str, Any]:
        with self._lock:
            target = next((s for s in self._load_raw() if s.id == schedule_id), None)
            if target is None:
                raise FileNotFoundError(f"Schedule '{schedule_id}' not found.")
            if schedule_id in self._running_ids:
                return {"status": "already_running", "id": schedule_id}
            self._running_ids.add(schedule_id)

        stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
        session_id = f"sched-{schedule_id}-{stamp}"
        try:
            prompt = target.prompt
            if target.recipient_email:
                prompt += f"\n\n(Target notification recipient: {target.recipient_email})"
            result = run_async(
                self.orchestrator.run(prompt, session_id=session_id)
            )
            status = result.get("status", "ok")
        except Exception as exc:
            status = f"error: {exc}"
            result = {"status": "error", "error": str(exc)}
        finally:
            with self._lock:
                self._running_ids.discard(schedule_id)
                items = self._load_raw()
                for s in items:
                    if s.id == schedule_id:
                        s.last_run_at = utc_now_iso()
                        s.last_status = status
                        s.last_session_id = session_id
                        break
                self._save_raw(items)
        return {"status": status, "session_id": session_id, "result": result}

    def _is_due(self, s: ScheduleConfig, now: datetime) -> bool:
        if not s.enabled or s.id in self._running_ids:
            return False
        last = datetime.fromisoformat(s.last_run_at) if s.last_run_at else None
        if s.cadence == "interval":
            if last is None:
                return True
            return (now - last) >= timedelta(minutes=s.interval_minutes)
        try:
            hh, mm = [int(x) for x in s.time_of_day.split(":", 1)]
        except Exception:
            hh, mm = 9, 0
        if now.hour != hh or now.minute != mm:
            return False
        if s.cadence == "weekly" and now.weekday() != s.day_of_week:
            return False
        if last and last.date() == now.date():
            return False
        return True

    def _loop(self) -> None:
        while not self._stop.wait(30.0):
            if not self.orchestrator.config.features.scheduler.enabled:
                continue
            now = datetime.now(timezone.utc)
            with self._lock:
                due = [s.id for s in self._load_raw() if self._is_due(s, now)]
            for sid in due:
                try:
                    self.run_now(sid)
                except Exception as exc:
                    logger.warning("Scheduled run %s failed: %s", sid, exc)


def create_scheduler(orchestrator: Orchestrator) -> TaskScheduler:
    return TaskScheduler(orchestrator)
