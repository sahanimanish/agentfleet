"""Run-level budget guardrails: max agents, max depth, tokens, and USD cost."""

from __future__ import annotations

import threading
from dataclasses import dataclass, field

from app.models.config import BudgetsConfig

# Approximate per-1M token pricing (USD) for Gemini API models
MODEL_PRICING_PER_1M: dict[str, tuple[float, float]] = {
    "gemini-2.5-flash": (0.15, 0.60),
    "gemini-2.5-pro": (1.25, 10.00),
    "gemini-2.5-flash-lite": (0.075, 0.30),
    "gemini-2.0-flash": (0.10, 0.40),
}


def estimate_cost_usd(
    model: str, input_tokens: int, output_tokens: int
) -> float:
    """Estimate USD cost for a Gemini API call from token counts."""
    in_rate, out_rate = MODEL_PRICING_PER_1M.get(model, (0.15, 0.60))
    for prefix, rates in MODEL_PRICING_PER_1M.items():
        if model.startswith(prefix):
            in_rate, out_rate = rates
            break
    return (input_tokens / 1_000_000.0) * in_rate + (
        output_tokens / 1_000_000.0
    ) * out_rate


class BudgetExceededError(RuntimeError):
    """Raised when a run exceeds configured agent, depth, token, or cost limits."""


@dataclass
class BudgetTracker:
    """Thread-safe budget tracker for a single orchestration run or session."""

    limits: BudgetsConfig
    agent_count: int = 0
    max_depth_seen: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    @property
    def total_tokens(self) -> int:
        return self.input_tokens + self.output_tokens

    def check_spawn(self, depth: int) -> None:
        """Verify spawning another agent at `depth` does not exceed limits."""
        with self._lock:
            if depth > self.limits.max_depth:
                raise BudgetExceededError(
                    f"Max agent depth ({self.limits.max_depth}) exceeded at depth {depth}."
                )
            if self.agent_count + 1 > self.limits.max_agents:
                raise BudgetExceededError(
                    f"Max agents per run ({self.limits.max_agents}) exceeded."
                )
            self.agent_count += 1
            self.max_depth_seen = max(self.max_depth_seen, depth)

    def record_usage(
        self, model: str, input_tokens: int, output_tokens: int
    ) -> None:
        """Accumulate token and cost usage and enforce limits."""
        with self._lock:
            self.input_tokens += max(0, input_tokens)
            self.output_tokens += max(0, output_tokens)
            self.cost_usd += estimate_cost_usd(model, input_tokens, output_tokens)
            if (
                self.limits.max_tokens_per_run > 0
                and self.total_tokens > self.limits.max_tokens_per_run
            ):
                raise BudgetExceededError(
                    f"Token budget exceeded: {self.total_tokens} > {self.limits.max_tokens_per_run}"
                )
            if (
                self.limits.max_cost_per_run_usd > 0
                and self.cost_usd > self.limits.max_cost_per_run_usd
            ):
                raise BudgetExceededError(
                    f"Cost budget exceeded: ${self.cost_usd:.4f} > ${self.limits.max_cost_per_run_usd:.2f}"
                )

    def snapshot(self) -> dict[str, int | float]:
        with self._lock:
            return {
                "agent_count": self.agent_count,
                "max_depth_seen": self.max_depth_seen,
                "input_tokens": self.input_tokens,
                "output_tokens": self.output_tokens,
                "total_tokens": self.total_tokens,
                "cost_usd": round(self.cost_usd, 6),
            }
