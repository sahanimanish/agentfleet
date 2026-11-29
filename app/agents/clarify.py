"""Coordinator ask_user clarifying-question tool and pause/resume manager."""

from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass, field
from typing import Any, Callable


@dataclass
class ClarifyPrompt:
    question_id: str
    session_id: str
    question: str
    options: list[str] = field(default_factory=list)
    answer: str | None = None
    event: threading.Event = field(default_factory=threading.Event, repr=False)

    def to_dict(self) -> dict[str, Any]:
        return {
            "question_id": self.question_id,
            "session_id": self.session_id,
            "question": self.question,
            "options": self.options,
            "answer": self.answer,
        }


class ClarifyManager:
    """Allows the coordinator to pause and ask the user a clarifying question."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._pending: dict[str, ClarifyPrompt] = {}

    def ask(
        self,
        session_id: str,
        question: str,
        options: list[str] | None = None,
        notify_cb: Callable[[dict[str, Any]], None] | None = None,
        timeout: float = 300.0,
    ) -> str:
        item = ClarifyPrompt(
            question_id=uuid.uuid4().hex[:12],
            session_id=session_id,
            question=question,
            options=options or [],
        )
        with self._lock:
            self._pending[item.question_id] = item
        if notify_cb is not None:
            notify_cb(item.to_dict())
        answered = item.event.wait(timeout=timeout)
        with self._lock:
            self._pending.pop(item.question_id, None)
        if not answered or item.answer is None:
            return "User did not reply in time; proceed with best reasonable assumption."
        return item.answer

    def submit_answer(self, question_id: str, answer: str) -> bool:
        with self._lock:
            item = self._pending.get(question_id)
            if item is None:
                return False
            item.answer = answer
            item.event.set()
            return True

    def list_pending(self, session_id: str | None = None) -> list[dict[str, Any]]:
        with self._lock:
            items = list(self._pending.values())
        if session_id:
            items = [i for i in items if i.session_id == session_id]
        return [i.to_dict() for i in items]
