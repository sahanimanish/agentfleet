"""Periodic artifact cleanup background job."""

from __future__ import annotations

import threading

from app.observability import logger
from app.tools.file_ops import ArtifactStore


class ArtifactCleanupJob:
    """Periodically prunes expired artifacts according to retention policy."""

    def __init__(
        self,
        store: ArtifactStore,
        *,
        interval_minutes: int = 60,
        retention_days: int = 30,
    ) -> None:
        self.store = store
        self.interval_sec = max(60, interval_minutes * 60)
        self.retention_days = retention_days
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._thread = threading.Thread(
            target=self._loop, name="artifact-cleanup", daemon=True
        )
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def _loop(self) -> None:
        while not self._stop.wait(self.interval_sec):
            try:
                removed = self.store.cleanup_old_artifacts(self.retention_days)
                if removed:
                    logger.info("Artifact cleanup removed %d expired file(s).", removed)
            except Exception as exc:
                logger.warning("Artifact cleanup failed: %s", exc)
