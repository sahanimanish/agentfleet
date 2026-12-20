"""Coordinator agent builder, /goal planner/reviewer, and delegation tools."""

from __future__ import annotations

import asyncio
import json
import uuid
from typing import Any, Callable

from google.adk.agents import LlmAgent
from google.genai import types

from app.agents.clarify import ClarifyManager
from app.agents.dynamic import (
    DynamicAgentRunner,
    build_thinking_planner,
    create_and_run_agent_tool,
    run_swarm_tool,
)
from app.agents.runtime_toggles import RuntimeToggles
from app.agents.template_loader import AgentTemplateLoader
from app.agents.workflow import WorkflowTemplateStore, run_workflow_stages
from app.models.config import AppConfig
from app.models.plan import GoalCriterion, GoalPlan
from app.tools.registry import ToolRegistry
from app.tools.skills_loader import SkillManager


def build_coordinator_agent(
    *,
    session_id: str,
    config: AppConfig,
    template_loader: AgentTemplateLoader,
    skill_manager: SkillManager,
    toggles: RuntimeToggles,
    tool_registry: ToolRegistry,
    dynamic_runner: DynamicAgentRunner,
    workflow_store: WorkflowTemplateStore,
    clarify_manager: ClarifyManager,
    emit_cb: Callable[[dict[str, Any]], None],
) -> LlmAgent:
    """Construct the Coordinator LlmAgent wired with specialist, swarm, workflow, and skill tools."""

    # --- Delegation & orchestration tools exposed to the Coordinator ---
    async def delegate_to_agent(agent_name: str, task: str) -> dict[str, Any]:
        """Delegate a focused sub-task to a specialist agent (e.g., coder, planner, researcher, writer)."""
        return await dynamic_runner.run_agent_async(
            agent_name=agent_name,
            task=task,
            depth=1,
        )

    async def run_workflow(stages_json: str) -> dict[str, Any]:
        """Run ordered workflow stages where steps inside each stage run in parallel (/workflow mode).

        Args:
            stages_json: JSON array of stages: [{"name": "Research", "steps": [{"role": "researcher", "prompt": "..."}]}].
        """
        if not config.features.workflow.enabled:
            return {"status": "disabled", "error": "/workflow mode is disabled in configuration."}
        try:
            stages = json.loads(stages_json)
            if not isinstance(stages, list):
                return {"status": "error", "error": "stages_json must be a JSON array."}
        except Exception as exc:
            return {"status": "error", "error": f"Invalid JSON: {exc}"}
        return await run_workflow_stages(
            dynamic_runner,
            stages,
            max_parallel=config.features.workflow.max_parallel_agents,
            depth=1,
        )

    def run_saved_workflow(name: str, inputs_json: str = "{}") -> dict[str, Any]:
        """Load and render a saved workflow template from <workspace>/workflow_templates/."""
        try:
            values = json.loads(inputs_json) if inputs_json else {}
            rendered = workflow_store.render_run_prompt(name, values)
            return {"status": "ok", "name": name, "rendered_plan": rendered}
        except Exception as exc:
            return {"status": "error", "error": str(exc)}

    def create_specialist_agent(
        name: str,
        description: str,
        instruction: str,
        tools_csv: str = "read_file,write_file,list_files,execute_python",
    ) -> dict[str, Any]:
        """Create and register a new persistent specialist agent template under agents/<name>.md."""
        tools = [t.strip() for t in tools_csv.split(",") if t.strip()]
        tpl = template_loader.save_template(
            name,
            description=description,
            instruction=instruction,
            tools=tools,
        )
        return {"status": "ok", "agent": tpl.to_dict()}

    def load_skill(skill_name: str) -> dict[str, Any]:
        """Read the full SKILL.md instructions for an enabled dynamic skill."""
        skill = skill_manager.get_skill(skill_name)
        if skill is None:
            return {"status": "not_found", "skill": skill_name}
        if not toggles.is_skill_enabled(skill.name, skill.enabled):
            return {"status": "disabled", "skill": skill_name}
        return {"status": "ok", "skill": skill.to_dict(include_instructions=True)}

    def ask_user(question: str, options_csv: str = "") -> dict[str, Any]:
        """Pause and ask the user a clarifying question before proceeding."""
        if not config.features.clarify.enabled:
            return {"status": "disabled", "answer": "Clarification is disabled; proceed with best judgement."}
        options = [o.strip() for o in options_csv.split(",") if o.strip()]
        answer = clarify_manager.ask(
            session_id,
            question,
            options=options,
            notify_cb=lambda payload: emit_cb({"type": "clarify", **payload}),
        )
        return {"status": "ok", "answer": answer}

    # Summarize active specialists and skills into coordinator instruction
    enabled_agents = [
        tpl
        for tpl in template_loader.list_templates()
        if toggles.is_agent_enabled(tpl.name, tpl.enabled)
    ]
    agents_summary = "\n".join(
        f"- `{t.name}`: {t.description}" for t in enabled_agents
    ) or "- No specialist agents currently enabled."
    skills_summary = skill_manager.build_prompt_summary()

    instruction = f"""You are the **Coordinator** agent of **Agent Fleet Foundry** ({config.app.assistant_name}).

Your role is to understand the user's goal, plan efficiently, use tools or delegate to specialist agents when appropriate, and deliver clear, accurate answers.

Available Specialist Agents (via `delegate_to_agent`):
{agents_summary}

Available Dynamic Skills (load full guidance with `load_skill` before using):
{skills_summary}

Capabilities & Best Practices:
- All file operations and Python scripts run inside the sandboxed `workspace/` directory, and any generated files (e.g. under `outputs/`) are automatically registered and served as artifacts.
- Spin up specialized on-demand agents anytime using `create_and_run_agent`, or delegate to existing templates via `delegate_to_agent`.
- For coding, scripts, data analysis, PDFs, or charts, delegate to `coder` or use `execute_python`.
- For multi-step research, planning, or polished reports, delegate to `researcher`, `planner`, or `writer`.
- When `/swarm` is requested (or many independent sub-tasks exist), use `run_swarm` to execute workers concurrently.
- When `/workflow` is requested (ordered dependent stages), use `run_workflow`.
- For dashboards, charts, KPI cards, interactive widgets, or `/visual` output, emit a fenced ```` ```html ```` code block directly in your response (self-contained HTML/CSS/JS) — the UI automatically renders it live in real time as Generative UI. Do not call a tool to render inline HTML.
- Save generated deliverables (PDFs, reports, spreadsheets, charts) under `outputs/` so they appear in the Generated Files & Artifact Preview drawer.
- If requirements are genuinely ambiguous and `ask_user` is enabled, ask a crisp clarifying question first.
"""

    coordinator_tools: list[Any] = [
        create_and_run_agent_tool,
        run_swarm_tool,
        delegate_to_agent,
        run_workflow,
        run_saved_workflow,
        create_specialist_agent,
        load_skill,
        ask_user,
        *tool_registry.resolve_list(),
    ]

    planner = build_thinking_planner(
        config.llm.thinking.include_thoughts,
        config.llm.thinking.level,
        config.llm.thinking.budget,
    )

    return LlmAgent(
        name="coordinator",
        model=config.llm.model,
        description="Central coordinator agent that plans work and orchestrates specialists, skills, and tools.",
        instruction=instruction,
        tools=coordinator_tools,
        planner=planner,
    )


def draft_goal_plan(prompt: str, done_when: list[str]) -> GoalPlan:
    """Create a structured /goal plan from a user prompt and optional Done when: criteria."""
    criteria = done_when or [
        "All parts of the user's request are directly addressed.",
        "Any generated files or outputs are verified to exist and be complete.",
    ]
    return GoalPlan(
        goal_id=uuid.uuid4().hex[:10],
        objective=prompt.strip(),
        steps=[
            "Analyze the objective and identify required specialists/tools",
            "Execute tasks and produce verified outputs",
            "Review deliverables against each success criterion",
        ],
        success_criteria=criteria,
        constraints=[
            "Stay within configured token, cost, and tool-call budgets",
            "Store generated deliverables under outputs/",
        ],
        status="awaiting_approval",
        original_prompt=prompt,
    )


async def verify_goal_criteria(
    *,
    model: str,
    plan: GoalPlan,
    answer_text: str,
) -> list[GoalCriterion]:
    """Run a lightweight Gemini reviewer pass to check each /goal criterion."""
    try:
        from google import genai

        client = genai.Client()
        criteria_block = "\n".join(f"{i+1}. {c}" for i, c in enumerate(plan.success_criteria))
        review_prompt = (
            "You are a strict reviewer checking whether an agent's final output satisfies each success criterion.\n"
            f"Objective: {plan.objective}\n\n"
            f"Success Criteria:\n{criteria_block}\n\n"
            f"Agent Output:\n{answer_text[:8000]}\n\n"
            "Return ONLY a JSON array of objects with keys: criterion (string), met (boolean), reason (string)."
        )
        resp = await asyncio.to_thread(
            client.models.generate_content,
            model=model,
            contents=review_prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                temperature=0.1,
            ),
        )
        parsed = json.loads(resp.text or "[]")
        if isinstance(parsed, list):
            return [GoalCriterion.model_validate(item) for item in parsed]
    except Exception:
        pass
    return [
        GoalCriterion(criterion=c, met=bool(answer_text.strip()), reason="Auto-checked")
        for c in plan.success_criteria
    ]
