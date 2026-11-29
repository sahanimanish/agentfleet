"""Structured logging, run tracing, and observability helpers."""

from __future__ import annotations

import json
import logging
import sys
import time
import uuid
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any, Iterator


def configure_logging(level: int = logging.INFO) -> logging.Logger:
    """Configure root logger for structured readable output."""
    logger = logging.getLogger("agentfleet")
    if not logger.handlers:
        handler = logging.StreamHandler(sys.stdout)
        formatter = logging.Formatter(
            "%(asctime)s [%(levelname)s] %(name)s: %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
        handler.setFormatter(formatter)
        logger.addHandler(handler)
    logger.setLevel(level)
    return logger


logger = configure_logging()


@dataclass
class TraceSpan:
    """Lightweight trace span for agent runs and tool calls."""

    name: str
    trace_id: str
    span_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    attributes: dict[str, Any] = field(default_factory=dict)
    start_time: float = field(default_factory=time.perf_counter)
    end_time: float | None = None
    status: str = "ok"
    error: str | None = None

    @property
    def duration_ms(self) -> float:
        end = self.end_time if self.end_time is not None else time.perf_counter()
        return round((end - self.start_time) * 1000.0, 2)


@contextmanager
def trace_operation(
    name: str, trace_id: str | None = None, **attributes: Any
) -> Iterator[TraceSpan]:
    """Context manager that logs structured start/end telemetry for an operation."""
    span = TraceSpan(
        name=name,
        trace_id=trace_id or uuid.uuid4().hex[:16],
        attributes=dict(attributes),
    )
    try:
        yield span
    except Exception as exc:
        span.status = "error"
        span.error = str(exc)
        span.end_time = time.perf_counter()
        logger.warning(
            "trace_error %s",
            json.dumps(
                {
                    "span": span.name,
                    "trace_id": span.trace_id,
                    "duration_ms": span.duration_ms,
                    "error": span.error,
                    "attrs": span.attributes,
                }
            ),
        )
        raise
    else:
        span.end_time = time.perf_counter()
        logger.debug(
            "trace_ok %s",
            json.dumps(
                {
                    "span": span.name,
                    "trace_id": span.trace_id,
                    "duration_ms": span.duration_ms,
                    "attrs": span.attributes,
                }
            ),
        )
