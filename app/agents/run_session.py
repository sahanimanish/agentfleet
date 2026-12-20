"""RunSession: per-chat session state, lazy ADK Runner, budgets, and SSE event consumption."""

from __future__ import annotations

import asyncio
import contextvars
import inspect
import json
import os
import re
import threading
import time
import uuid
from datetime import datetime, timezone
from typing import Any, Callable

from google.adk.apps.app import (
    App as AdkApp,
    ContextCacheConfig,
    EventsCompactionConfig,
    ResumabilityConfig,
)
from google.adk.runners import RunConfig, Runner
from google.adk.agents.run_config import StreamingMode
from google.adk.sessions import InMemorySessionService
from google.genai import types

from app.agents.clarify import ClarifyManager
from app.agents.compaction import compact_conversation_log
from app.agents.coordinator import (
    build_coordinator_agent,
    draft_goal_plan,
    verify_goal_criteria,
)
from app.agents.dynamic import DynamicAgentRunner
from app.agents.runtime_toggles import RuntimeToggles
from app.agents.streaming_vertex import extract_adk_event_deltas
from app.agents.style_directives import parse_task_directives
from app.agents.template_loader import AgentTemplateLoader
from app.agents.token_usage import SessionTokenStats, extract_usage_from_event
from app.agents.workflow import WorkflowTemplateStore
from app.guardrails.budget import BudgetTracker
from app.guardrails.hitl import HitlGate
from app.guardrails.spawn_hooks import SpawnTracker
from app.guardrails.tool_budget import ToolBudgetExceededError, ToolCallBudget
from app.models.config import AppConfig
from app.models.plan import GoalPlan, TaskStep
from app.observability import trace_operation
from app.tools.file_ops import ArtifactStore, build_file_tools
from app.tools.python_runner import build_python_tools
from app.tools.registry import ToolRegistry
from app.tools.skills_loader import SkillManager


_active_session_var: contextvars.ContextVar["RunSession | None"] = contextvars.ContextVar(
    "active_run_session", default=None
)


def get_active_session() -> "RunSession | None":
    """Return the RunSession bound to the current asyncio execution context."""
    return _active_session_var.get()


def set_active_session(session: "RunSession | None") -> contextvars.Token:
    """Bind a RunSession to the current asyncio execution context."""
    return _active_session_var.set(session)


_MAX_OUTPUT_CHARS = 16_000


def derive_chat_title(prompt: str, max_len: int = 56) -> str:
    """Create a concise, readable chat title from the user's opening message."""
    cleaned = re.sub(r"(?:^|\s)/[a-zA-Z0-9_-]+", " ", prompt or "")
    cleaned = " ".join(cleaned.split()).strip(" -:\t\n")
    if not cleaned:
        return "New Chat"
    if len(cleaned) <= max_len:
        return cleaned
    cut = cleaned[: max_len - 1].rsplit(" ", 1)[0].strip()
    return (cut or cleaned[: max_len - 1]).rstrip(".,;:") + "…"


def _format_output(value: Any, limit: int = _MAX_OUTPUT_CHARS) -> str:
    """Format tool/agent outputs cleanly for live UI streaming and history."""
    if value is None:
        return ""
    if isinstance(value, str):
        text = value
    else:
        try:
            text = json.dumps(value, indent=2, ensure_ascii=False, default=str)
        except Exception:
            text = str(value)
    if len(text) > limit:
        return text[:limit] + f"\n… (truncated, {len(text) - limit} more chars)"
    return text


def _is_error_response(value: Any) -> bool:
    if isinstance(value, dict):
        if str(value.get("status", "")).lower() == "error":
            return True
        if value.get("error"):
            return True
    return False


def _safe_args(value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        try:
            # Ensure JSON-serializable snapshot
            return json.loads(json.dumps(value, default=str))
        except Exception:
            return {str(k): str(v) for k, v in value.items()}
    return {}


class RunSession:
    """Maintains persistent ADK state, coordinator caching/invalidation, and telemetry for one chat."""

    def __init__(
        self,
        *,
        session_id: str,
        config: AppConfig,
        artifact_store: ArtifactStore,
        template_loader: AgentTemplateLoader,
        skill_manager: SkillManager,
        workflow_store: WorkflowTemplateStore,
        toggles: RuntimeToggles,
        clarify_manager: ClarifyManager,
        hitl_gate: HitlGate,
    ) -> None:
        self.session_id = session_id
        self.config = config
        self.artifact_store = artifact_store
        self.template_loader = template_loader
        self.skill_manager = skill_manager
        self.workflow_store = workflow_store
        self.toggles = toggles
        self.clarify_manager = clarify_manager
        self.hitl_gate = hitl_gate

        self.created_at = datetime.now(timezone.utc).isoformat()
        self.updated_at = self.created_at
        self.title = "New Chat"
        self.last_turn_duration_sec: float | None = None

        self.adk_session_service = InMemorySessionService()
        self._adk_session_ready = False
        self._coordinator_version: int = -1
        self._coordinator = None
        self._runner: Runner | None = None

        self.token_stats = SessionTokenStats()
        self.budget = BudgetTracker(config.budgets)
        self.tool_budget = ToolCallBudget(limit=config.budgets.max_tool_calls_per_turn)
        self.spawns = SpawnTracker()

        self.conversation_log: list[dict[str, Any]] = []
        self.steps: list[TaskStep] = []
        self.inline_html_widgets: list[dict[str, Any]] = []
        self.pending_goal: GoalPlan | None = None
        self.last_plan: dict[str, Any] | None = None
        self.active_status: str = "idle"  # idle | running | paused | completed | cancelled | error
        self.cancelled: bool = False
        self.agent_registry: set[str] = set()
        self.tool_registry: ToolRegistry | None = None
        self._mcp_toolsets: list[Any] = []

        self._lock = threading.Lock()
        self._active_progress_cb: Callable[[dict[str, Any]], None] | None = None
        self._tool_pause_event: threading.Event | None = None
        self._tool_pause_approved: bool = False

    def invalidate_coordinator(self) -> None:
        """Force rebuilding the coordinator on the next turn after config changes."""
        self._coordinator = None
        self._runner = None
        self._coordinator_version = -1

    def _emit(self, payload: dict[str, Any]) -> None:
        cb = self._active_progress_cb
        if cb is not None:
            cb(payload)

    def emit_progress(
        self, event_type: str, message: str = "", data: dict[str, Any] | None = None
    ) -> None:
        """Emit a structured progress event for dynamic agents and swarm workers."""
        payload = {"type": event_type, "message": message}
        if data:
            payload.update(data)
        self._emit(payload)

    def record_plan(self, plan: dict[str, Any]) -> None:
        """Store the latest completed /swarm or /workflow plan for template saving."""
        self.last_plan = plan

    async def run_agent(self, agent: Any, task: str) -> dict[str, Any]:
        """Run a dynamic or swarm LlmAgent with full live streaming of thoughts, tools, and output."""
        self.agent_registry.add(agent.name)
        self.budget.check_spawn(1)
        role = getattr(agent, "description", "") or agent.name
        model_name = str(getattr(agent, "model", self.config.llm.model))
        record = self.spawns.start(
            agent_name=agent.name,
            role=role,
            depth=1,
            task=task,
        )
        t_agent_start = time.perf_counter()
        agent_step = TaskStep(
            id=record.spawn_id,
            title=agent.name,
            kind="agent",
            author=agent.name,
            status="running",
            detail=role,
            model=model_name,
            args={"task": task},
        )
        with self._lock:
            self.steps.append(agent_step)
        self.emit_progress(
            "agent",
            f"Running agent {agent.name}",
            {
                "status": "started",
                "spawn_id": record.spawn_id,
                "agent": agent.name,
                "model": model_name,
                "role": role,
                "task": task,
                "spawn": record.to_dict(),
                "step": agent_step.model_dump(),
            },
        )

        sub_sid = f"{self.session_id}_sub_{uuid.uuid4().hex[:8]}"
        await self.adk_session_service.create_session(
            app_name="agentfleet",
            user_id="web_user",
            session_id=sub_sid,
        )
        runner = Runner(
            agent=agent,
            app_name="agentfleet",
            session_service=self.adk_session_service,
        )
        trigger = types.Content(role="user", parts=[types.Part.from_text(text=task)])
        sub_step_timers: dict[str, tuple[TaskStep, float]] = {}
        sub_thought_parts: list[str] = []
        sub_partial_parts: list[str] = []
        sub_final_parts: list[str] = []
        sub_last_response_text = ""
        saw_partial_text = False
        open_thought_step: TaskStep | None = None

        run_kwargs: dict[str, Any] = {
            "user_id": "web_user",
            "session_id": sub_sid,
            "new_message": trigger,
        }
        # ADK 2.17.1 StreamingMode.SSE properly preserves tool calls and full final
        # responses while streaming every token live!
        if "run_config" in inspect.signature(runner.run_async).parameters:
            run_kwargs["run_config"] = RunConfig(
                streaming_mode=StreamingMode.SSE,
                include_thoughts_from_other_agents=True,
            )

        try:
            async for event in runner.run_async(**run_kwargs):
                in_t, out_t, th_t = extract_usage_from_event(event)
                if in_t or out_t or th_t:
                    self.token_stats.add(model_name, in_t, out_t, th_t)
                    self.budget.record_usage(model_name, in_t, out_t)

                is_partial = bool(getattr(event, "partial", False))
                is_final = bool(getattr(event, "is_final_response", lambda: False)())
                turn_text_parts: list[str] = []
                deltas = extract_adk_event_deltas(event)
                for item in deltas:
                    ev_type = item["type"]
                    if ev_type == "thought_delta":
                        th_txt = item["text"]
                        sub_thought_parts.append(th_txt)
                        if open_thought_step is None:
                            open_thought_step = TaskStep(
                                id=f"th_{uuid.uuid4().hex[:8]}",
                                title=f"{agent.name} thinking",
                                kind="thought",
                                author=agent.name,
                                parent_agent=record.spawn_id,
                                status="running",
                                thought=th_txt,
                            )
                            with self._lock:
                                self.steps.append(open_thought_step)
                        else:
                            open_thought_step.thought += th_txt
                        self._emit(
                            {
                                **item,
                                "author": agent.name,
                                "parent_agent": record.spawn_id,
                                "spawn_id": record.spawn_id,
                                "step": open_thought_step.model_dump(),
                            }
                        )
                    elif ev_type == "tool_call":
                        if open_thought_step is not None and open_thought_step.status == "running":
                            open_thought_step.status = "done"
                            self._emit(
                                {
                                    "type": "step_update",
                                    "step": open_thought_step.model_dump(),
                                }
                            )
                            open_thought_step = None
                        raw_args = _safe_args(item.get("args", {}))
                        call_id = item.get("call_id") or uuid.uuid4().hex[:8]
                        # ADK 2.x SSE may emit the same function_call twice (partial=True then finalized)
                        if call_id in sub_step_timers:
                            step, _ = sub_step_timers[call_id]
                            step.args = raw_args
                            step.detail = str(raw_args)[:200]
                            self._emit(
                                {
                                    "type": "step_update",
                                    "step": step.model_dump(),
                                }
                            )
                            continue
                        step = TaskStep(
                            id=f"{record.spawn_id}_{call_id}",
                            title=item["tool_name"],
                            kind="tool",
                            author=agent.name,
                            parent_agent=record.spawn_id,
                            status="running",
                            tool_name=item["tool_name"],
                            detail=str(raw_args)[:200],
                            args=raw_args,
                        )
                        with self._lock:
                            self.steps.append(step)
                        sub_step_timers[call_id] = (step, time.perf_counter())
                        self._emit(
                            {
                                **item,
                                "author": agent.name,
                                "parent_agent": record.spawn_id,
                                "spawn_id": record.spawn_id,
                                "args": raw_args,
                                "step": step.model_dump(),
                            }
                        )
                    elif ev_type == "tool_result":
                        cid = item.get("call_id") or ""
                        formatted = _format_output(item.get("response"))
                        is_err = _is_error_response(item.get("response"))
                        if cid in sub_step_timers:
                            step, t0 = sub_step_timers.pop(cid)
                            step.status = "error" if is_err else "done"
                            step.duration_sec = round(time.perf_counter() - t0, 2)
                            step.output = formatted
                            self._emit(
                                {
                                    **item,
                                    "author": agent.name,
                                    "parent_agent": record.spawn_id,
                                    "spawn_id": record.spawn_id,
                                    "output": formatted,
                                    "step": step.model_dump(),
                                }
                            )
                        else:
                            self._emit(
                                {
                                    **item,
                                    "author": agent.name,
                                    "parent_agent": record.spawn_id,
                                    "spawn_id": record.spawn_id,
                                    "output": formatted,
                                }
                            )
                    elif ev_type == "text_delta":
                        if open_thought_step is not None and open_thought_step.status == "running":
                            open_thought_step.status = "done"
                            self._emit(
                                {
                                    "type": "step_update",
                                    "step": open_thought_step.model_dump(),
                                }
                            )
                            open_thought_step = None
                        txt = item["text"]
                        if is_partial:
                            saw_partial_text = True
                            sub_partial_parts.append(txt)
                        else:
                            sub_final_parts.append(txt)
                            turn_text_parts.append(txt)
                        self._emit(
                            {
                                "type": "agent_text_delta",
                                "author": agent.name,
                                "parent_agent": record.spawn_id,
                                "spawn_id": record.spawn_id,
                                "text": txt,
                                "partial": is_partial,
                            }
                        )
                if is_final and turn_text_parts:
                    candidate = "".join(turn_text_parts).strip()
                    if candidate:
                        sub_last_response_text = candidate

            if open_thought_step is not None and open_thought_step.status == "running":
                open_thought_step.status = "done"
                self._emit({"type": "step_update", "step": open_thought_step.model_dump()})

            for step, t0 in sub_step_timers.values():
                step.status = "done"
                step.duration_sec = round(time.perf_counter() - t0, 2)
                self._emit({"type": "step_update", "step": step.model_dump()})

            output = (
                sub_last_response_text
                or "".join(sub_final_parts).strip()
                or "".join(sub_partial_parts).strip()
            )
            agent_step.status = "done"
            agent_step.duration_sec = round(time.perf_counter() - t_agent_start, 2)
            agent_step.output = _format_output(output)
            agent_step.thought = "".join(sub_thought_parts)
            done_rec = self.spawns.finish(record.spawn_id, output_preview=output)
            self.emit_progress(
                "agent",
                f"Completed agent {agent.name}",
                {
                    "status": "completed",
                    "spawn_id": record.spawn_id,
                    "agent": agent.name,
                    "output": agent_step.output,
                    "spawn": done_rec.to_dict() if done_rec else record.to_dict(),
                    "step": agent_step.model_dump(),
                },
            )
            return {"agent": agent.name, "output": output, "session_id": sub_sid}
        except Exception as exc:
            agent_step.status = "error"
            agent_step.duration_sec = round(time.perf_counter() - t_agent_start, 2)
            agent_step.output = str(exc)
            err_rec = self.spawns.finish(record.spawn_id, error=str(exc))
            self.emit_progress(
                "agent",
                f"Agent {agent.name} failed: {exc}",
                {
                    "status": "failed",
                    "spawn_id": record.spawn_id,
                    "agent": agent.name,
                    "output": str(exc),
                    "spawn": err_rec.to_dict() if err_rec else record.to_dict(),
                    "step": agent_step.model_dump(),
                },
            )
            raise

    def _build_tool_guard(self) -> Callable[[str, dict[str, Any]], None]:
        def guard(tool_name: str, args: dict[str, Any]) -> None:
            # 1. Per-turn tool-call budget check
            hit, current, effective = self.tool_budget.increment_and_check()
            if hit:
                pause_ev = threading.Event()
                self._tool_pause_event = pause_ev
                self._tool_pause_approved = False
                self.active_status = "paused"
                self._emit(
                    {
                        "type": "limit",
                        "kind": "tool_call_limit",
                        "current_calls": current,
                        "limit": effective,
                        "message": f"Reached {effective} tool calls in this turn. Continue?",
                    }
                )
                pause_ev.wait(timeout=300.0)
                self._tool_pause_event = None
                if not self._tool_pause_approved:
                    raise ToolBudgetExceededError(
                        "Turn stopped at tool-call limit."
                    )
                self.active_status = "running"

            # 2. HITL confirmation check for sensitive tools
            if self.hitl_gate.requires_confirmation(tool_name):
                approved = self.hitl_gate.request_approval(
                    self.session_id,
                    tool_name,
                    args,
                    notify_cb=lambda req: self._emit({"type": "hitl", **req}),
                )
                if not approved:
                    raise PermissionError(
                        f"User denied execution of sensitive tool '{tool_name}'."
                    )

        return guard

    def resume_tool_limit(self, approve: bool) -> bool:
        if self._tool_pause_event is None:
            return False
        self._tool_pause_approved = approve
        if approve:
            self.tool_budget.grant_more()
        self._tool_pause_event.set()
        return True

    def _ensure_coordinator(self) -> Runner:
        """Lazily build or rebuild coordinator + Runner when config_version changes."""
        if (
            self._runner is not None
            and self._coordinator_version == self.config.config_version
        ):
            return self._runner

        self.budget.limits = self.config.budgets
        self.tool_budget.limit = self.config.budgets.max_tool_calls_per_turn
        self.hitl_gate.enabled = self.config.features.hitl.enabled
        self.hitl_gate.sensitive_tools = set(self.config.features.hitl.sensitive_tools)

        guard_fn = self._build_tool_guard()
        registry = ToolRegistry()
        registry.register_many(build_file_tools(self.artifact_store, guard_fn=guard_fn))
        registry.register_many(
            build_python_tools(
                self.artifact_store,
                emit_artifact=lambda meta: self._emit({"type": "artifact", "artifact": meta}),
                guard_fn=guard_fn,
            )
        )
        self.tool_registry = registry

        dynamic_runner = DynamicAgentRunner(
            config=self.config,
            template_loader=self.template_loader,
            toggles=self.toggles,
            tool_registry=registry,
            budget=self.budget,
            spawns=self.spawns,
            progress_cb=self._emit,
        )

        self._coordinator = build_coordinator_agent(
            session_id=self.session_id,
            config=self.config,
            template_loader=self.template_loader,
            skill_manager=self.skill_manager,
            toggles=self.toggles,
            tool_registry=registry,
            dynamic_runner=dynamic_runner,
            workflow_store=self.workflow_store,
            clarify_manager=self.clarify_manager,
            emit_cb=self._emit,
        )
        compaction_cfg = None
        if self.config.features.compaction.enabled:
            compaction_cfg = EventsCompactionConfig(
                compaction_interval=max(4, self.config.features.compaction.max_history_events),
                overlap_size=max(2, self.config.features.compaction.keep_recent_events),
            )
        adk_app = AdkApp(
            name="agentfleet",
            root_agent=self._coordinator,
            events_compaction_config=compaction_cfg,
            context_cache_config=ContextCacheConfig(),
            resumability_config=ResumabilityConfig(is_resumable=True),
        )
        self._runner = Runner(
            app=adk_app,
            session_service=self.adk_session_service,
            auto_create_session=True,
        )
        self._coordinator_version = self.config.config_version
        return self._runner

    def _on_inline_html(self, widget: dict[str, Any]) -> None:
        self.inline_html_widgets.append(widget)
        self._emit({"type": "inline_html", **widget})

    async def _ensure_adk_session(self) -> None:
        if self._adk_session_ready:
            return
        existing = await self.adk_session_service.get_session(
            app_name="agentfleet",
            user_id="web_user",
            session_id=self.session_id,
        )
        if existing is None:
            await self.adk_session_service.create_session(
                app_name="agentfleet",
                user_id="web_user",
                session_id=self.session_id,
            )
        self._adk_session_ready = True

    def _sync_api_key_env(self) -> None:
        if self.config.is_vertex_ai():
            # ADK 2.x prefers GOOGLE_GENAI_USE_ENTERPRISE over deprecated GOOGLE_GENAI_USE_VERTEXAI
            os.environ["GOOGLE_GENAI_USE_ENTERPRISE"] = "true"
            os.environ.pop("GOOGLE_GENAI_USE_VERTEXAI", None)
            project = self.config.get_vertex_project()
            if project:
                os.environ.setdefault("GOOGLE_CLOUD_PROJECT", project)
            location = self.config.get_vertex_location()
            if location:
                os.environ.setdefault("GOOGLE_CLOUD_LOCATION", location)
            return
        key = self.config.get_api_key()
        if key:
            os.environ.setdefault("GEMINI_API_KEY", key)
            os.environ.setdefault("GOOGLE_API_KEY", key)

    def _consume_event(
        self,
        event: Any,
        *,
        step_timers: dict[str, tuple[TaskStep, float]],
        final_parts: list[str],
        open_thoughts: dict[str, TaskStep],
    ) -> None:
        in_t, out_t, th_t = extract_usage_from_event(event)
        if in_t or out_t or th_t:
            self.token_stats.add(self.config.llm.model, in_t, out_t, th_t)
            self.budget.record_usage(self.config.llm.model, in_t, out_t)

        deltas = extract_adk_event_deltas(event)
        is_partial = bool(getattr(event, "partial", False))

        def _close_thought(auth: str) -> None:
            th_step = open_thoughts.pop(auth, None)
            if th_step is not None and th_step.status == "running":
                th_step.status = "done"
                self._emit({"type": "step_update", "step": th_step.model_dump()})

        for item in deltas:
            ev_type = item["type"]
            author = item.get("author") or "coordinator"
            if ev_type == "text_delta":
                _close_thought(author)
                if not is_partial:
                    final_parts.append(item["text"])
                self._emit(item)
            elif ev_type == "thought_delta":
                th_txt = item["text"]
                th_step = open_thoughts.get(author)
                if th_step is None:
                    th_step = TaskStep(
                        id=f"th_{uuid.uuid4().hex[:8]}",
                        title=f"{author} thinking",
                        kind="thought",
                        author=author,
                        status="running",
                        thought=th_txt,
                    )
                    open_thoughts[author] = th_step
                    with self._lock:
                        self.steps.append(th_step)
                else:
                    th_step.thought += th_txt
                self._emit({**item, "step": th_step.model_dump()})
            elif ev_type == "tool_call":
                _close_thought(author)
                raw_args = _safe_args(item.get("args", {}))
                call_id = item.get("call_id") or uuid.uuid4().hex[:8]
                # ADK 2.x SSE may emit a partial function_call before the finalized one
                if call_id in step_timers:
                    step, _ = step_timers[call_id]
                    step.args = raw_args
                    step.detail = str(raw_args)[:200]
                    self._emit({"type": "step_update", "step": step.model_dump()})
                    continue
                step = TaskStep(
                    id=call_id,
                    title=item["tool_name"],
                    kind="tool",
                    author=author,
                    status="running",
                    tool_name=item["tool_name"],
                    detail=str(raw_args)[:200],
                    args=raw_args,
                )
                with self._lock:
                    self.steps.append(step)
                step_timers[step.id] = (step, time.perf_counter())
                self._emit({**item, "args": raw_args, "step": step.model_dump()})
            elif ev_type == "tool_result":
                cid = item.get("call_id") or ""
                formatted = _format_output(item.get("response"))
                is_err = _is_error_response(item.get("response"))
                if cid in step_timers:
                    step, t0 = step_timers.pop(cid)
                    step.status = "error" if is_err else "done"
                    step.duration_sec = round(time.perf_counter() - t0, 2)
                    step.output = formatted
                    self._emit({**item, "output": formatted, "step": step.model_dump()})
                else:
                    self._emit({**item, "output": formatted})

    async def run(
        self,
        task: str,
        *,
        progress_cb: Callable[[dict[str, Any]], None] | None = None,
        cancel_event: threading.Event | None = None,
        goal_decision: str | None = None,
    ) -> dict[str, Any]:
        """Execute one conversational turn on this session."""
        self._active_progress_cb = progress_cb
        self.active_status = "running"
        self.cancelled = False
        self.tool_budget.reset_turn()
        self.updated_at = datetime.now(timezone.utc).isoformat()
        turn_steps_start = len(self.steps)
        turn_widgets_start = len(self.inline_html_widgets)
        turn_t0 = time.perf_counter()
        session_token = set_active_session(self)

        # Handle /goal approval/cancellation when pending
        if self.pending_goal and self.pending_goal.status == "awaiting_approval":
            decision = (goal_decision or task).strip().lower()
            if decision in {"cancel", "abort", "stop"}:
                self.pending_goal.status = "cancelled"
                reply = "Goal cancelled before execution."
                self._record_turn(task, reply)
                self.active_status = "idle"
                return self._build_result(reply, mode="goal")
            if decision in {"approve", "approve and start", "start", "yes"}:
                self.pending_goal.status = "running"
                task = self.pending_goal.original_prompt
            else:
                # Revise plan with user feedback
                self.pending_goal.objective = f"{self.pending_goal.objective}\nRefinement: {task}"
                self.pending_goal.original_prompt = self.pending_goal.objective
                self._emit({"type": "goal_plan", "plan": self.pending_goal.model_dump()})
                reply = "Updated the goal plan with your feedback. Approve to start or keep refining."
                self._record_turn(task, reply)
                self.active_status = "idle"
                return self._build_result(reply, mode="goal")

        parsed = parse_task_directives(task)
        if self.title == "New Chat" and parsed.clean_prompt:
            self.title = parsed.clean_prompt[:60]

        # /goal mode approval gate before executing
        if (
            parsed.mode == "goal"
            and self.config.features.goal.enabled
            and self.config.features.goal.require_approval
            and not parsed.done_when
            and (self.pending_goal is None or self.pending_goal.status != "running")
        ):
            plan = draft_goal_plan(parsed.clean_prompt, parsed.done_when)
            self.pending_goal = plan
            self._emit({"type": "goal_plan", "plan": plan.model_dump()})
            reply = (
                f"Drafted Goal Plan for: **{plan.objective}**\n\n"
                "Please **Approve and start** or reply with adjustments."
            )
            self._record_turn(task, reply)
            self.active_status = "idle"
            return self._build_result(reply, mode="goal")

        # Validate Gemini API key or Vertex AI project configuration
        if not self.config.has_auth_configured():
            err_msg = (
                "Gemini/Vertex AI auth is not configured. Set either `GEMINI_API_KEY` "
                "or Vertex AI variables (`GOOGLE_GENAI_USE_VERTEXAI=true`, "
                "`GOOGLE_CLOUD_PROJECT`, `GOOGLE_CLOUD_LOCATION`) in your `.env` file "
                "and restart/retry."
            )
            self._emit({"type": "error", "error": err_msg})
            self._record_turn(task, err_msg)
            self.active_status = "error"
            return self._build_result(err_msg, error=err_msg, mode=parsed.mode)

        self._sync_api_key_env()
        await self._ensure_adk_session()
        runner = self._ensure_coordinator()

        prompt_parts = [parsed.clean_prompt]
        if parsed.expert_role:
            prompt_parts.insert(
                0,
                f"[Expert Mode: Act as or delegate directly to a '{parsed.expert_role}' specialist.]",
            )
        if parsed.extra_instructions:
            prompt_parts.append(
                "\n[Directive Instructions]\n" + "\n".join(f"- {i}" for i in parsed.extra_instructions)
            )
        effective_prompt = "\n".join(prompt_parts)

        abort_signal = asyncio.Event()

        async def _watch_cancel() -> None:
            if cancel_event is None:
                return
            while not abort_signal.is_set():
                if cancel_event.is_set():
                    abort_signal.set()
                    break
                await asyncio.sleep(0.15)

        watcher = asyncio.create_task(_watch_cancel())
        step_timers: dict[str, tuple[TaskStep, float]] = {}
        open_thoughts: dict[str, TaskStep] = {}
        final_parts: list[str] = []

        try:
            with trace_operation("run_session.turn", session_id=self.session_id, mode=parsed.mode):
                run_cfg = RunConfig(
                    streaming_mode=StreamingMode.SSE,
                    include_thoughts_from_other_agents=True,
                )
                msg = types.Content(
                    role="user",
                    parts=[types.Part.from_text(text=effective_prompt)],
                )
                run_kwargs: dict[str, Any] = {
                    "user_id": "web_user",
                    "session_id": self.session_id,
                    "new_message": msg,
                    "run_config": run_cfg,
                }
                if "abort_signal" in inspect.signature(runner.run_async).parameters:
                    run_kwargs["abort_signal"] = abort_signal

                async for event in runner.run_async(**run_kwargs):
                    if cancel_event and cancel_event.is_set():
                        self.active_status = "cancelled"
                        self.cancelled = True
                        break
                    self._consume_event(
                        event,
                        step_timers=step_timers,
                        final_parts=final_parts,
                        open_thoughts=open_thoughts,
                    )

            for th_step in open_thoughts.values():
                if th_step.status == "running":
                    th_step.status = "done"
                    self._emit({"type": "step_update", "step": th_step.model_dump()})
            open_thoughts.clear()

            # Mark any remaining open steps complete
            for step, t0 in step_timers.values():
                step.status = "done"
                step.duration_sec = round(time.perf_counter() - t0, 2)
                self._emit({"type": "step_update", "step": step.model_dump()})

            answer = "\n".join(p for p in final_parts if p).strip()
            if not answer and self.active_status == "cancelled":
                answer = "Task cancelled by user."

            # /goal reviewer loop
            if (
                parsed.mode == "goal"
                and self.config.features.goal.enabled
                and answer
                and self.active_status != "cancelled"
            ):
                plan = self.pending_goal or draft_goal_plan(parsed.clean_prompt, parsed.done_when)
                plan.status = "reviewing"
                evals = await verify_goal_criteria(
                    model=self.config.llm.model,
                    plan=plan,
                    answer_text=answer,
                )
                plan.evaluations = evals
                plan.rounds_completed += 1
                plan.status = "completed" if all(e.met for e in evals) else "completed"
                self.pending_goal = plan
                self._emit({"type": "goal_plan", "plan": plan.model_dump()})

            self.last_turn_duration_sec = round(time.perf_counter() - turn_t0, 2)
            self._record_turn(
                task,
                answer,
                steps=[s.model_dump() for s in self.steps[turn_steps_start:]],
                widgets=self.inline_html_widgets[turn_widgets_start:],
                artifacts=self.artifact_store.get_run_registry(),
            )
            if self.active_status != "cancelled":
                self.active_status = "completed"
            return self._build_result(
                answer,
                mode=parsed.mode,
                steps=[s.model_dump() for s in self.steps[turn_steps_start:]],
                widgets=self.inline_html_widgets[turn_widgets_start:],
            )
        except Exception as exc:
            self.active_status = "error"
            err_text = str(exc)
            turn_steps = [s.model_dump() for s in self.steps[turn_steps_start:]]
            self._emit({"type": "error", "error": err_text})
            self._record_turn(
                task,
                f"Error: {err_text}",
                steps=turn_steps,
                widgets=self.inline_html_widgets[turn_widgets_start:],
                artifacts=self.artifact_store.get_run_registry(),
            )
            return self._build_result(
                f"Error: {err_text}",
                error=err_text,
                mode=parsed.mode,
                steps=turn_steps,
                widgets=self.inline_html_widgets[turn_widgets_start:],
            )
        finally:
            abort_signal.set()
            watcher.cancel()
            self._active_progress_cb = None
            _active_session_var.reset(session_token)

    def _record_turn(
        self,
        user_msg: str,
        assistant_msg: str,
        *,
        steps: list[dict[str, Any]] | None = None,
        widgets: list[dict[str, Any]] | None = None,
        artifacts: list[dict[str, Any]] | None = None,
    ) -> None:
        with self._lock:
            if not self.title or self.title == "New Chat":
                self.title = derive_chat_title(user_msg)
            self.conversation_log.append(
                {
                    "id": uuid.uuid4().hex[:10],
                    "role": "user",
                    "content": user_msg,
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                }
            )
            self.conversation_log.append(
                {
                    "id": uuid.uuid4().hex[:10],
                    "role": "assistant",
                    "content": assistant_msg,
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "steps": steps or [],
                    "widgets": widgets or [],
                    "artifacts": artifacts or [],
                }
            )
            self.conversation_log = compact_conversation_log(
                self.conversation_log,
                enabled=self.config.features.compaction.enabled,
                max_events=self.config.features.compaction.max_history_events,
                keep_recent=self.config.features.compaction.keep_recent_events,
            )

    def _build_result(
        self,
        answer: str,
        *,
        mode: str = "chat",
        error: str | None = None,
        steps: list[dict[str, Any]] | None = None,
        widgets: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        return {
            "status": "error" if error else ("cancelled" if self.active_status == "cancelled" else "ok"),
            "session_id": self.session_id,
            "mode": mode,
            "answer": answer,
            "error": error,
            "steps": steps or [],
            "widgets": widgets or [],
            "artifacts": self.artifact_store.get_run_registry(),
            "spawns": self.spawns.list_records(),
            "tokens": self.token_stats.snapshot(),
            "budget": self.budget.snapshot(),
            "duration_sec": self.last_turn_duration_sec,
            "goal_plan": self.pending_goal.model_dump() if self.pending_goal else None,
        }

    def summary_dict(self) -> dict[str, Any]:
        return {
            "session_id": self.session_id,
            "title": self.title,
            "status": self.active_status,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "message_count": len(self.conversation_log),
            "tokens": self.token_stats.snapshot(),
            "duration_sec": self.last_turn_duration_sec,
        }
