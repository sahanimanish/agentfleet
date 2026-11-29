"""Human-in-the-loop (HITL) confirmation gate for sensitive tool calls."""

from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass, field
from typing import Any, Callable


@dataclass
class HitlRequest:
    """Pending confirmation request for a sensitive tool invocation."""

    request_id: str
    session_id: str
    tool_name: str
    arguments: dict[str, Any]
    reason: str = ""
    approved: bool | None = None
    event: threading.Event = field(default_factory=threading.Event, repr=False)

    def to_dict(self) -> dict[str, Any]:
        return {
            "request_id": self.request_id,
            "session_id": self.session_id,
            "tool_name": self.tool_name,
            "arguments": self.arguments,
            "reason": self.reason,
            "approved": self.approved,
        }


class HitlGate:
    """Coordinates pausing a worker thread until the user approves or denies a tool call."""

    def __init__(self, sensitive_tools: list[str] | None = None, enabled: bool = True) -> None:
        self.enabled = enabled
        self.sensitive_tools: set[str] = set(sensitive_tools or [])
        self._lock = threading.Lock()
        self._pending: dict[str, HitlRequest] = {}

    def requires_confirmation(self, tool_name: str) -> bool:
        return self.enabled and tool_name in self.sensitive_tools

    def request_approval(
        self,
        session_id: str,
        tool_name: str,
        arguments: dict[str, Any],
        reason: str = "",
        notify_cb: Callable[[dict[str, Any]], None] | None = None,
        timeout: float = 300.0,
    ) -> bool:
        """Block until the user resolves the HITL prompt or timeout elapses."""
        if not self.requires_confirmation(tool_name):
            return True

        req = HitlRequest(
            request_id=uuid.uuid4().hex[:12],
            session_id=session_id,
            tool_name=tool_name,
            arguments=arguments,
            reason=reason or f"Sensitive tool '{tool_name}' requires confirmation.",
        )
        with self._lock:
            self._pending[req.request_id] = req

        if notify_cb is not None:
            notify_cb(req.to_dict())

        resolved = req.event.wait(timeout=timeout)
        with self._lock:
            self._pending.pop(req.request_id, None)
        return bool(resolved and req.approved)

    def resolve(self, request_id: str, approved: bool) -> bool:
        """Resolve a pending confirmation request from an HTTP endpoint."""
        with self._lock:
            req = self._pending.get(request_id)
            if req is None:
                return False
            req.approved = approved
            req.event.set()
            return True

    def list_pending(self, session_id: str | None = None) -> list[dict[str, Any]]:
        with self._lock:
            items = list(self._pending.values())
        if session_id is not None:
            items = [item for item in items if item.session_id == session_id]
        return [item.to_dict() for item in items]
