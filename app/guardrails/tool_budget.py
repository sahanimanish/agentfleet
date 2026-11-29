"""Per-turn tool-call budget guardrail that pauses a run and asks to continue."""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from typing import TypeVar

T = TypeVar("T")


def mark_delegation(tool: T) -> T:
    """Tag an ADK FunctionTool or callable as a sub-agent delegation tool."""
    setattr(tool, "_is_delegation", True)
    return tool


class ToolBudgetExceededError(RuntimeError):
    """Raised when the user declines to continue after hitting the tool-call cap."""


@dataclass
class ToolCallBudget:
    """Tracks tool invocations in the current turn and supports pause/resume."""

    limit: int = 20  # 0 disables the cap
    calls_in_turn: int = 0
    _granted_extra: int = 0
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def reset_turn(self) -> None:
        with self._lock:
            self.calls_in_turn = 0
            self._granted_extra = 0

    def increment_and_check(self) -> tuple[bool, int, int]:
        """Increment tool call counter and return (limit_hit, current, effective_limit)."""
        with self._lock:
            self.calls_in_turn += 1
            if self.limit <= 0:
                return False, self.calls_in_turn, 0
            effective = self.limit + self._granted_extra
            return self.calls_in_turn > effective, self.calls_in_turn, effective

    def grant_more(self, extra: int | None = None) -> int:
        """Allow another batch of tool calls after user confirmation."""
        with self._lock:
            bump = extra if extra is not None else max(1, self.limit)
            self._granted_extra += bump
            return self.limit + self._granted_extra
