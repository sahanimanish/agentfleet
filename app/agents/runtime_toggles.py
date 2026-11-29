"""Runtime enable/disable toggles and model overrides for agents and skills."""

from __future__ import annotations

import threading


class RuntimeToggles:
    """Thread-safe runtime state overrides for agents and skills."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.agent_enabled: dict[str, bool] = {}
        self.agent_models: dict[str, str] = {}
        self.skill_enabled: dict[str, bool] = {}

    def set_agent_enabled(self, name: str, enabled: bool) -> None:
        with self._lock:
            self.agent_enabled[name] = enabled

    def is_agent_enabled(self, name: str, default: bool = True) -> bool:
        with self._lock:
            return self.agent_enabled.get(name, default)

    def set_agent_model(self, name: str, model: str) -> None:
        with self._lock:
            self.agent_models[name] = model

    def get_agent_model(self, name: str, default: str = "") -> str:
        with self._lock:
            return self.agent_models.get(name, default)

    def set_skill_enabled(self, name: str, enabled: bool) -> None:
        with self._lock:
            self.skill_enabled[name] = enabled

    def is_skill_enabled(self, name: str, default: bool = True) -> bool:
        with self._lock:
            return self.skill_enabled.get(name, default)
