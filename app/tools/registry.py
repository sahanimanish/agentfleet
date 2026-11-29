"""Pluggable tool registry with budget & HITL wrapping."""

from __future__ import annotations

from typing import Any, Callable


class ToolRegistry:
    """Central extensible registry for agent tools.

    New tools can be registered dynamically via `register(name, fn)` without
    modifying the coordinator or agent templates.
    """

    def __init__(self) -> None:
        self._tools: dict[str, Callable[..., Any]] = {}

    def register(self, name: str, fn: Callable[..., Any]) -> None:
        self._tools[name] = fn

    def register_many(self, mapping: dict[str, Callable[..., Any]]) -> None:
        for name, fn in mapping.items():
            self._tools[name] = fn

    def get(self, name: str) -> Callable[..., Any] | None:
        return self._tools.get(name)

    def resolve_list(self, names: list[str] | None = None) -> list[Callable[..., Any]]:
        if not names:
            return list(self._tools.values())
        return [self._tools[n] for n in names if n in self._tools]

    def list_names(self) -> list[str]:
        return sorted(self._tools.keys())
