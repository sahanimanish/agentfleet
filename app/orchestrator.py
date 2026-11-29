"""Process-wide Orchestrator owning config, workspace, sessions, skills, agents, and MCP."""

from __future__ import annotations

import threading
import uuid
from pathlib import Path
from typing import Any, Callable

from app.agents.clarify import ClarifyManager
from app.agents.run_session import RunSession
from app.agents.runtime_toggles import RuntimeToggles
from app.agents.template_loader import AgentTemplateLoader
from app.agents.workflow import WorkflowTemplateStore
from app.guardrails.hitl import HitlGate
from app.models.config import AppConfig, load_config
from app.tools.file_ops import ArtifactStore
from app.tools.mcp_manager import McpManager
from app.tools.skills_loader import SkillManager


class Orchestrator:
    """Central runtime coordinator built once per server/CLI process."""

    def __init__(self, config: AppConfig | None = None) -> None:
        self.config = config or load_config()
        self.artifact_store = ArtifactStore(self.config.app.workspace_root)
        self.template_loader = AgentTemplateLoader(self.config.paths.agents_dir)
        self.skill_manager = SkillManager(self.config.paths.skills_dir)
        self.mcp_manager = McpManager(self.config.paths.mcp_servers_file)
        self.workflow_store = WorkflowTemplateStore(self.config.app.workspace_root)
        self.toggles = RuntimeToggles()
        self.clarify_manager = ClarifyManager()
        self.hitl_gate = HitlGate(
            sensitive_tools=self.config.features.hitl.sensitive_tools,
            enabled=self.config.features.hitl.enabled,
        )

        self._lock = threading.Lock()
        self._sessions: dict[str, RunSession] = {}

    def get_or_create_session(self, session_id: str | None = None) -> RunSession:
        sid = (session_id or "").strip() or f"sess_{uuid.uuid4().hex[:12]}"
        with self._lock:
            session = self._sessions.get(sid)
            if session is None:
                session = RunSession(
                    session_id=sid,
                    config=self.config,
                    artifact_store=self.artifact_store,
                    template_loader=self.template_loader,
                    skill_manager=self.skill_manager,
                    workflow_store=self.workflow_store,
                    toggles=self.toggles,
                    clarify_manager=self.clarify_manager,
                    hitl_gate=self.hitl_gate,
                )
                self._sessions[sid] = session
            return session

    def get_session(self, session_id: str) -> RunSession | None:
        with self._lock:
            return self._sessions.get(session_id)

    def list_sessions(self) -> list[dict[str, Any]]:
        with self._lock:
            sessions = list(self._sessions.values())
        sessions.sort(key=lambda s: s.updated_at, reverse=True)
        return [s.summary_dict() for s in sessions]

    def delete_session(self, session_id: str) -> bool:
        with self._lock:
            return self._sessions.pop(session_id, None) is not None

    def invalidate_all_sessions(self) -> None:
        """Invalidate cached coordinators across sessions when global config/agents change."""
        self.config.bump_version()
        with self._lock:
            for session in self._sessions.values():
                session.invalidate_coordinator()

    async def run(
        self,
        task: str,
        *,
        session_id: str | None = None,
        progress_cb: Callable[[dict[str, Any]], None] | None = None,
        cancel_event: threading.Event | None = None,
        goal_decision: str | None = None,
    ) -> dict[str, Any]:
        """Clear per-run artifact registry, resolve session, and execute turn."""
        self.artifact_store.clear_run_registry()
        session = self.get_or_create_session(session_id)
        return await session.run(
            task,
            progress_cb=progress_cb,
            cancel_event=cancel_event,
            goal_decision=goal_decision,
        )

    @property
    def workspace_path(self) -> Path:
        return self.artifact_store.root
