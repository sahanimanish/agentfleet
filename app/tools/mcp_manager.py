"""MCP gateway server registry and per-agent MCP attachment manager."""

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any


class McpManager:
    """Manages MCP server configs in servers/mcp_servers.json and agent attachments."""

    def __init__(self, config_file: str | Path) -> None:
        self.config_file = Path(config_file)
        self.config_file.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        if not self.config_file.exists():
            self._save({"servers": [], "agent_attachments": {}})

    def _load(self) -> dict[str, Any]:
        try:
            data = json.loads(self.config_file.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                data.setdefault("servers", [])
                data.setdefault("agent_attachments", {})
                return data
        except Exception:
            pass
        return {"servers": [], "agent_attachments": {}}

    def _save(self, data: dict[str, Any]) -> None:
        self.config_file.write_text(json.dumps(data, indent=2), encoding="utf-8")

    def list_servers(self) -> list[dict[str, Any]]:
        with self._lock:
            return list(self._load().get("servers", []))

    def add_or_update_server(self, payload: dict[str, Any]) -> dict[str, Any]:
        name = str(payload.get("name", "")).strip()
        if not name:
            raise ValueError("MCP server 'name' is required.")
        entry = {
            "name": name,
            "description": str(payload.get("description", "")),
            "transport": str(payload.get("transport", "stdio")),
            "command": str(payload.get("command", "")),
            "args": list(payload.get("args", [])),
            "url": str(payload.get("url", "")),
            "enabled": bool(payload.get("enabled", True)),
            "headers": dict(payload.get("headers", {})),
        }
        with self._lock:
            data = self._load()
            servers = [s for s in data["servers"] if s.get("name") != name]
            servers.append(entry)
            data["servers"] = servers
            self._save(data)
        return entry

    def toggle_server(self, name: str, enabled: bool | None = None) -> dict[str, Any] | None:
        with self._lock:
            data = self._load()
            for srv in data["servers"]:
                if srv.get("name") == name:
                    srv["enabled"] = (not srv.get("enabled", True)) if enabled is None else bool(enabled)
                    self._save(data)
                    return srv
        return None

    def delete_server(self, name: str) -> bool:
        with self._lock:
            data = self._load()
            before = len(data["servers"])
            data["servers"] = [s for s in data["servers"] if s.get("name") != name]
            if len(data["servers"]) == before:
                return False
            for agent, attached in list(data["agent_attachments"].items()):
                data["agent_attachments"][agent] = [n for n in attached if n != name]
            self._save(data)
            return True

    def get_agent_mcp(self, agent_name: str) -> list[str]:
        with self._lock:
            data = self._load()
            return list(data.get("agent_attachments", {}).get(agent_name, []))

    def set_agent_mcp(self, agent_name: str, server_names: list[str]) -> list[str]:
        with self._lock:
            data = self._load()
            valid = {s["name"] for s in data.get("servers", [])}
            cleaned = [n for n in server_names if n in valid]
            data.setdefault("agent_attachments", {})[agent_name] = cleaned
            self._save(data)
            return cleaned
