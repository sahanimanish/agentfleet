"""Dynamic agent utilities -- agent running, dynamic creation, and parallel /swarm workers.

Provides helper functions for running ADK agents, a `create_and_run_agent` FunctionTool
that the Coordinator can call to dynamically spin up a new specialist agent at runtime,
and a `run_swarm` FunctionTool for parallel sub-task execution.

Dynamic agents use the active `RunSession` (if available) so they share the same
`InMemorySessionService` and their results are tracked in the session's registries.
When no active session exists (e.g. in standalone tests) the functions fall back to
creating an ephemeral session service.
"""

from __future__ import annotations

import asyncio
import logging
import re
import uuid
from typing import Any, Callable, List, Optional

from google.adk.agents import LlmAgent
from google.adk.planners import BuiltInPlanner
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.adk.tools import FunctionTool
from google.genai import types as genai_types

from app.agents.runtime_toggles import RuntimeToggles
from app.agents.streaming_vertex import model_choice_content_config
from app.agents.template_loader import (
    AgentTemplate,
    AgentTemplateLoader,
    resolve_tools_for_template,
)
from app.guardrails.budget import BudgetTracker
from app.guardrails.spawn_hooks import SpawnTracker
from app.guardrails.tool_budget import mark_delegation
from app.models.config import AppConfig, ModelChoice, SwarmConfig, WorkerConfig
from app.tools.registry import ToolRegistry

# Type alias accepted by LlmAgent.tools
ToolEntry = Any

DYNAMIC_AGENT_MODEL = "gemini-2.5-flash"

MAX_SWARM_SUBTASKS = 100
MAX_SWARM_ROLE_CHARS = 80
MAX_AGENT_NAME_WORDS = 4
MAX_AGENT_NAME_CHARS = 40

SWARM_WORKER_PROMPT = """\
You are one worker in a swarm of agents solving a larger goal in parallel.
Other workers handle the other sub-tasks at the same time, and a coordinator
merges every worker's result into the final answer.

Overall goal:
{goal}

Your sub-task ({index} of {total}):
{task}

Rules:
- Work only on your sub-task; do not attempt the other parts of the goal.
- Use your tools when they help, and verify facts instead of guessing.
- Return a complete, self-contained result the coordinator can merge:
  key findings, data, or content first, then any caveats or open questions.
- If you write files, keep them under `outputs/` and include the `Download:`
  link returned by the tool.
"""

logger = logging.getLogger(__name__)


def build_thinking_planner(
    include_thoughts: bool,
    thinking_level: str,
    thinking_budget: int | None,
) -> BuiltInPlanner | None:
    """Create an ADK BuiltInPlanner from thinking configuration if applicable."""
    kwargs: dict[str, Any] = {}
    if include_thoughts:
        kwargs["include_thoughts"] = True
    if thinking_level:
        kwargs["thinking_level"] = thinking_level
    if thinking_budget is not None:
        kwargs["thinking_budget"] = thinking_budget
    if not kwargs:
        return None
    try:
        return BuiltInPlanner(thinking_config=genai_types.ThinkingConfig(**kwargs))
    except Exception:
        return None


def worker_model_choice(active_session: Any, complexity: str = "") -> ModelChoice:
    """Model and thinking for runtime workers.

    The coordinator rates a worker's task ``simple`` or ``complex``; the model for
    that rating comes from ``worker_tiers``. Unrated work, or a rating with no tier,
    uses ``worker``. The result is always constrained to ``allowed_models``.
    """
    config = getattr(active_session, "config", None)
    worker = getattr(config, "worker", None) or WorkerConfig()
    tiers = getattr(config, "worker_tiers", None) or {}
    level = complexity.strip().lower() if isinstance(complexity, str) else ""
    model = (
        tiers.get(level)
        or worker.model
        or getattr(config, "model", "")
        or DYNAMIC_AGENT_MODEL
    )
    allowed = getattr(config, "allowed_models", None)
    if allowed and model not in allowed:
        logger.warning("Worker model %s is not allowed; using %s", model, allowed[0])
        model = allowed[0]
    return ModelChoice(
        model=model,
        thinking_level=worker.thinking_level,
        thinking_budget=worker.thinking_budget,
    )


# ---- Agent running utilities -------------------------------------------------


async def run_agent(
    agent: LlmAgent,
    task: str,
    session_id: str | None = None,
) -> dict[str, Any]:
    """Run a single agent via ADK Runner and return its output.

    If an active ``RunSession`` exists (set by the orchestrator), the agent shares
    the session's ``InMemorySessionService`` and its results are recorded in the
    session's registries. Otherwise an ephemeral session service is created for
    backward compatibility.
    """
    from app.agents.run_session import get_active_session

    active_session = get_active_session()

    if active_session is not None:
        active_session.emit_progress(
            "agent",
            f"Dispatching agent {agent.name}",
            {"agent": agent.name, "phase": "dispatch"},
        )
        return await active_session.run_agent(agent, task)

    # Fallback: no active session (e.g. standalone / test usage)
    sid = session_id or "standalone"
    session_service = InMemorySessionService()
    session = await session_service.create_session(
        app_name="agentfleetfoundry",
        user_id=sid,
    )
    logger.info("Running agent '%s' (standalone, session=%s)", agent.name, session.id)

    runner = Runner(
        agent=agent,
        app_name="agentfleetfoundry",
        session_service=session_service,
    )
    trigger = genai_types.Content(
        role="user",
        parts=[genai_types.Part(text=task)],
    )
    output = ""
    async for event in runner.run_async(
        user_id=sid,
        session_id=session.id,
        new_message=trigger,
    ):
        if event.is_final_response() and event.content and event.content.parts:
            for part in event.content.parts:
                if getattr(part, "text", None):
                    output += part.text

    logger.info(
        "Agent '%s' finished (session=%s, output_len=%d)",
        agent.name,
        sid,
        len(output),
    )
    return {"agent": agent.name, "output": output, "session_id": sid}


async def run_agents_parallel(
    agents: list[tuple[LlmAgent, str]],
    session_id: str | None = None,
) -> list[dict[str, Any]]:
    """Run multiple agents in parallel and return their outputs."""
    coros = [run_agent(agent, task, session_id) for agent, task in agents]
    raw_results = await asyncio.gather(*coros, return_exceptions=True)

    results: list[dict[str, Any]] = []
    for (agent, _task), result in zip(agents, raw_results, strict=True):
        if isinstance(result, Exception):
            logger.error("Agent '%s' failed: %s", agent.name, result)
            results.append(
                {
                    "agent": agent.name,
                    "output": f"Error: {result}",
                    "session_id": session_id or "unknown",
                }
            )
        else:
            results.append(result)
    return results


# ---- Naming & tool resolution helpers ----------------------------------------


def readable_agent_name(
    text: str, taken: set[str], fallback: str = "agent"
) -> str:
    """A unique snake_case agent name from a role or task, e.g. ``risk_analyst``.

    ADK agent names must be Python identifiers; ``taken`` is updated in place.
    """
    words = re.findall(r"[a-z0-9]+", text.lower())[:MAX_AGENT_NAME_WORDS]
    base = "_".join(words)[:MAX_AGENT_NAME_CHARS].strip("_") or fallback
    if not base[0].isalpha():
        base = f"{fallback}_{base}"
    name, n = base, 1
    while name in taken:
        n += 1
        name = f"{base}_{n}"
    taken.add(name)
    return name


def taken_agent_names(active_session: Any) -> set[str]:
    return set(getattr(active_session, "agent_registry", None) or ())


def _short_role(task: str) -> str:
    text = " ".join(task.split())
    if len(text) > MAX_SWARM_ROLE_CHARS:
        text = text[: MAX_SWARM_ROLE_CHARS - 1].rstrip() + "\u2026"
    return text


def _dynamic_agent_tools(
    active_session: Any, tool_names: list[str] | None
) -> list[ToolEntry]:
    """Resolve template-style tool names for a runtime-created agent."""
    registry = getattr(active_session, "tool_registry", None) if active_session is not None else None
    mcp_toolsets = getattr(active_session, "_mcp_toolsets", None) if active_session is not None else None
    return resolve_tools_for_template(tool_names, registry, mcp_toolsets=mcp_toolsets)


# ---- Dynamic agent creation tool ---------------------------------------------


async def create_and_run_agent(
    name: str,
    role: str,
    system_prompt: str,
    task: str,
    tool_names: Optional[List[str]] = None,
    complexity: str = "",
) -> str:
    """Dynamically create a new specialist agent and run it on a task.

    Use this tool when none of the pre-built sub-agents (researcher, coder,
    planner, writer) are suitable for a task. This creates a brand-new LlmAgent
    with the given system prompt, equips it only with the explicitly allowed
    tool categories, runs it, and returns the output.

    Args:
        name: A unique identifier for the new agent (e.g. "translator").
        role: A short description of the agent's role (e.g. "Language translator").
        system_prompt: Detailed instructions for the agent describing what it
            should do and how it should behave.
        task: The specific task or question to send to the agent.
        tool_names: Optional template-style tool category or tool names to pass to
            the agent (e.g. ["file_ops", "code_execution", "generative_ui"]).
            If omitted, the dynamic agent receives no tools.
        complexity: "simple" for lookups, extraction, formatting or short
            summaries; "complex" for multi-step reasoning, analysis, code,
            or long reports. Picks the model the agent runs on.

    Returns:
        The agent's text output after completing the task.
    """
    from app.agents.run_session import get_active_session

    active_session = get_active_session()
    tools = _dynamic_agent_tools(active_session, tool_names)
    taken = taken_agent_names(active_session)
    if not name.isidentifier() or name in taken:
        name = readable_agent_name(name or role, taken)

    worker = worker_model_choice(active_session, complexity)
    agent = LlmAgent(
        name=name,
        model=worker.model,
        description=role,
        instruction=system_prompt,
        tools=list(tools),
        generate_content_config=model_choice_content_config(worker),
    )

    if active_session is not None:
        active_session.emit_progress(
            "agent_created",
            f"Created dynamic agent {agent.name}",
            {
                "agent": agent.name,
                "role": role,
                "phase": "created",
                "model": worker.model,
            },
        )

    result = await run_agent(agent, task)
    return result["output"]


# Expose as an ADK FunctionTool so the Coordinator can call it
create_and_run_agent_tool = mark_delegation(FunctionTool(create_and_run_agent))


# ---- Swarm: parallel workers for independent sub-tasks -----------------------


def _swarm_settings(active_session: Any) -> SwarmConfig:
    config = getattr(active_session, "config", None)
    return getattr(config, "swarm", None) or SwarmConfig()


def _swarm_report(goal: str, tasks: list[str], results: list[Any]) -> str:
    sections = [f"Swarm results for the goal: {goal}"]
    for index, (task, result) in enumerate(zip(tasks, results, strict=True), start=1):
        if isinstance(result, BaseException):
            logger.error("Swarm worker %d failed: %s", index, result)
            status, output = "failed", f"Error: {result}"
        else:
            output = result.get("output", "").strip()
            status = "completed" if output else "no output"
        sections.append(
            f"## Sub-task {index} ({status})\n"
            f"Task: {task}\n\n"
            f"{output or '(the worker returned no text)'}"
        )
    return "\n\n".join(sections)


async def run_swarm(
    goal: str,
    subtasks: List[str],
    tool_names: Optional[List[str]] = None,
    complexity: str = "",
) -> str:
    """Split work across a swarm of agents that run their sub-tasks in parallel.

    Use this when a request breaks down into independent parts (separate topics,
    files, entities, sections or options). One worker agent is created per
    sub-task and the workers run at the same time, up to the configured parallel
    limit; extra workers start as others finish. Each worker sees the overall goal
    plus only its own sub-task, so every sub-task must be self-contained.

    Args:
        goal: The overarching goal shared across all workers.
        subtasks: List of self-contained sub-task prompts.
        tool_names: Optional template-style tool categories for every worker
            ("file_ops", "code_execution", "generative_ui", "mcp"). If omitted,
            workers get no tools.
        complexity: "simple" or "complex" for the sub-tasks; picks the model
            every worker runs on.

    Returns:
        The workers' results, one section per sub-task.
    """
    from app.agents.run_session import get_active_session

    active_session = get_active_session()
    settings = _swarm_settings(active_session)
    if not settings.enabled:
        return "Error: swarm is disabled in Configuration. Complete the task without run_swarm."

    tasks = [t.strip() for t in (subtasks or []) if isinstance(t, str) and t.strip()]
    if not tasks:
        return "Error: run_swarm needs at least one non-empty sub-task."
    if len(tasks) > MAX_SWARM_SUBTASKS:
        return (
            f"Error: run_swarm accepts at most {MAX_SWARM_SUBTASKS} sub-tasks; "
            f"got {len(tasks)}. Merge related sub-tasks and call it again."
        )

    tools = _dynamic_agent_tools(active_session, tool_names)
    swarm_id = uuid.uuid4().hex[:6]
    batch = f"swarm-{swarm_id}"
    workers: list[tuple[LlmAgent, str]] = []
    taken = taken_agent_names(active_session)
    worker = worker_model_choice(active_session, complexity)

    for index, task in enumerate(tasks, start=1):
        agent = LlmAgent(
            name=readable_agent_name(task, taken, fallback="worker"),
            model=worker.model,
            generate_content_config=model_choice_content_config(worker),
            instruction=SWARM_WORKER_PROMPT.format(
                goal=goal, task=task, index=index, total=len(tasks)
            ),
            tools=list(tools),
        )
        workers.append((agent, task))

    parallel = max(1, min(settings.max_parallel_agents, len(workers)))
    logger.info(
        "Swarm %s started: %d workers, %d at a time, tools=%s",
        swarm_id,
        len(workers),
        parallel,
        tool_names,
    )
    slots = asyncio.Semaphore(parallel)

    async def run_worker(agent: LlmAgent, task: str) -> dict[str, Any]:
        async with slots:
            if active_session is not None:
                active_session.emit_progress(
                    "agent_created",
                    f"Created swarm agent {agent.name}",
                    {
                        "agent": agent.name,
                        "role": _short_role(task),
                        "phase": "created",
                        "batch": batch,
                        "batch_size": len(workers),
                        "model": worker.model,
                    },
                )
            return await run_agent(agent, task)

    results = await asyncio.gather(
        *(run_worker(agent, task) for agent, task in workers),
        return_exceptions=True,
    )
    logger.info("Swarm %s finished", swarm_id)

    record = getattr(active_session, "record_plan", None)
    succeeded = all(
        not isinstance(r, BaseException) and (r.get("output") or "").strip()
        for r in results
    )
    if callable(record) and succeeded and not getattr(active_session, "cancelled", False):
        record(
            {
                "kind": "swarm",
                "goal": goal,
                "subtasks": tasks,
                "tool_names": list(tool_names or []),
            }
        )
    return _swarm_report(goal, tasks, list(results))


run_swarm_tool = mark_delegation(FunctionTool(run_swarm))


# ---- Compatibility runner for workflow stages & template delegation ----------


class DynamicAgentRunner:
    """Runs template-defined specialist LlmAgents via `run_agent`."""

    def __init__(
        self,
        *,
        config: AppConfig,
        template_loader: AgentTemplateLoader,
        toggles: RuntimeToggles,
        tool_registry: ToolRegistry,
        budget: BudgetTracker,
        spawns: SpawnTracker,
        progress_cb: Callable[[dict[str, Any]], None] | None = None,
    ) -> None:
        self.config = config
        self.template_loader = template_loader
        self.toggles = toggles
        self.tool_registry = tool_registry
        self.budget = budget
        self.spawns = spawns
        self.progress_cb = progress_cb

    def _resolve_worker_model(self, template: AgentTemplate | None = None) -> str:
        if template is not None:
            override = self.toggles.get_agent_model(template.name, template.model)
            if override:
                return override
        return self.config.llm.worker.model or self.config.llm.model

    async def run_agent_async(
        self,
        *,
        agent_name: str,
        task: str,
        role_description: str = "",
        instruction_override: str = "",
        depth: int = 1,
        tool_names: list[str] | None = None,
        model_override: str = "",
    ) -> dict[str, Any]:
        tpl = self.template_loader.get_template(agent_name)
        if tpl is not None and not self.toggles.is_agent_enabled(tpl.name, tpl.enabled):
            return {
                "status": "disabled",
                "agent": agent_name,
                "output": f"Agent '{agent_name}' is currently disabled.",
            }

        role = role_description or (tpl.description if tpl else f"Specialist {agent_name}")
        instruction = instruction_override or (
            tpl.instruction
            if tpl
            else f"You are {agent_name}: {role}. Complete the assigned task accurately."
        )
        model = model_override or self._resolve_worker_model(tpl)
        tools = resolve_tools_for_template(
            tool_names if tool_names is not None else (tpl.tools if tpl else None),
            self.tool_registry,
        )
        planner = build_thinking_planner(
            self.config.llm.thinking.include_thoughts,
            self.config.llm.worker.thinking_level or self.config.llm.thinking.level,
            self.config.llm.worker.thinking_budget
            if self.config.llm.worker.thinking_budget is not None
            else self.config.llm.thinking.budget,
        )
        safe_name = "".join(c if c.isalnum() or c == "_" else "_" for c in agent_name) or "worker"
        agent = LlmAgent(
            name=safe_name,
            model=model,
            description=role,
            instruction=instruction,
            tools=tools,
            planner=planner,
        )
        res = await run_agent(agent, task)
        return {"status": "ok", **res}
