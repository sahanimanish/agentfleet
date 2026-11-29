"""Per-session token accounting from Gemini/Vertex usage_metadata."""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from typing import Any

from app.guardrails.budget import estimate_cost_usd


@dataclass
class SessionTokenStats:
    """Accumulates prompt, candidate, and thought tokens across turns."""

    input_tokens: int = 0
    output_tokens: int = 0
    thought_tokens: int = 0
    cost_usd: float = 0.0
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    @property
    def total_tokens(self) -> int:
        return self.input_tokens + self.output_tokens

    def add(self, model: str, input_tok: int, output_tok: int, thought_tok: int = 0) -> None:
        with self._lock:
            self.input_tokens += max(0, input_tok)
            self.output_tokens += max(0, output_tok)
            self.thought_tokens += max(0, thought_tok)
            self.cost_usd += estimate_cost_usd(model, input_tok, output_tok)

    def snapshot(self) -> dict[str, int | float]:
        with self._lock:
            return {
                "input_tokens": self.input_tokens,
                "output_tokens": self.output_tokens,
                "thought_tokens": self.thought_tokens,
                "total_tokens": self.total_tokens,
                "cost_usd": round(self.cost_usd, 6),
            }


def extract_usage_from_event(event: Any) -> tuple[int, int, int]:
    """Safely extract (input_tokens, output_tokens, thought_tokens) from an ADK Event."""
    meta = getattr(event, "usage_metadata", None)
    if meta is None:
        return 0, 0, 0
    prompt_tok = int(getattr(meta, "prompt_token_count", 0) or 0)
    cand_tok = int(getattr(meta, "candidates_token_count", 0) or 0)
    thought_tok = int(getattr(meta, "thoughts_token_count", 0) or 0)
    return prompt_tok, cand_tok, thought_tok
