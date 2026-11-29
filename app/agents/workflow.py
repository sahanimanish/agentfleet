"""Ordered multi-stage workflow runner, saved workflow template store, and ADK tools."""

from __future__ import annotations

import asyncio
import json
import re
import threading
from pathlib import Path
from typing import Any

from google.adk.agents import LlmAgent
from google.adk.tools import FunctionTool

from app.agents.dynamic import (
    DynamicAgentRunner,
    _dynamic_agent_tools,
    readable_agent_name,
    run_agent,
    taken_agent_names,
    worker_model_choice,
)
from app.agents.streaming_vertex import model_choice_content_config
from app.guardrails.tool_budget import mark_delegation
from app.models.plan import WorkflowStage, WorkflowStep, WorkflowTemplate, utc_now_iso

MAX_WORKFLOW_STAGES = 10
MAX_WORKFLOW_STEPS = 20

WORKFLOW_STEP_PROMPT = """\
You are executing a stage step in a multi-stage workflow.

Overall goal:
{goal}

Your role: {role}
Stage {stage_index} of {total_stages} — Step {step_index} of {total_steps}:
{instructions}

{prior_context}
Rules:
- Focus strictly on your assigned step and build on prior stage outputs when present.
- Verify facts with your tools rather than guessing.
- If you generate files, save them under `outputs/` and return their `/api/files/...` download links.
"""


class WorkflowTemplateStore:
    """Stores reusable /workflow and /swarm templates in <workspace>/workflow_templates/."""

    def __init__(self, workspace_root: str | Path) -> None:
        self.templates_dir = Path(workspace_root) / "workflow_templates"
        self.templates_dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()

    @staticmethod
    def _slug(name: str) -> str:
        slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", name.strip().lower()).strip("_")
        if not slug:
            raise ValueError("Workflow template name cannot be empty.")
        return slug

    def _path_for(self, name: str) -> Path:
        return self.templates_dir / f"{self._slug(name)}.json"

    @staticmethod
    def extract_inputs(text: str) -> list[str]:
        found = re.findall(r"\{\{\s*([a-zA-Z0-9_]+)\s*\}\}", text or "")
        seen: list[str] = []
        for item in found:
            if item not in seen:
                seen.append(item)
        return seen

    def list_templates(self) -> list[dict[str, Any]]:
        with self._lock:
            items: list[dict[str, Any]] = []
            for p in sorted(self.templates_dir.glob("*.json")):
                try:
                    tpl = WorkflowTemplate.model_validate_json(p.read_text(encoding="utf-8"))
                    items.append(tpl.model_dump())
                except Exception:
                    continue
            return items

    def get_template(self, name: str) -> WorkflowTemplate | None:
        p = self._path_for(name)
        if not p.exists():
            return None
        return WorkflowTemplate.model_validate_json(p.read_text(encoding="utf-8"))

    def save_template(self, payload: dict[str, Any]) -> WorkflowTemplate:
        name = self._slug(str(payload.get("name", "")))
        existing = self.get_template(name)
        stages_raw = payload.get("stages") or []
        stages: list[WorkflowStage] = []
        for st in stages_raw:
            steps = [WorkflowStep.model_validate(sp) for sp in st.get("steps", [])]
            stages.append(WorkflowStage(name=st.get("name", "Stage"), steps=steps))

        combined_text = " ".join(
            [
                str(payload.get("goal", "")),
                str(payload.get("prompt_template", "")),
                *[sp.prompt for st in stages for sp in st.steps],
            ]
        )
        inputs = payload.get("inputs") or self.extract_inputs(combined_text)

        tpl = WorkflowTemplate(
            name=name,
            description=str(payload.get("description", "")),
            mode=payload.get("mode", "workflow"),
            goal=str(payload.get("goal", "")),
            inputs=list(inputs),
            stages=stages,
            prompt_template=str(payload.get("prompt_template", "")),
            created_at=existing.created_at if existing else utc_now_iso(),
            updated_at=utc_now_iso(),
        )
        with self._lock:
            self._path_for(name).write_text(
                tpl.model_dump_json(indent=2), encoding="utf-8"
            )
        return tpl

    def delete_template(self, name: str) -> bool:
        with self._lock:
            p = self._path_for(name)
            if not p.exists():
                return False
            p.unlink()
            return True

    def render_run_prompt(self, name: str, values: dict[str, Any]) -> str:
        tpl = self.get_template(name)
        if tpl is None:
            raise FileNotFoundError(f"Workflow template '{name}' not found.")

        def _sub(text: str) -> str:
            out = text
            for k, v in values.items():
                out = re.sub(rf"\{{\{{\s*{re.escape(k)}\s*\}}\}}", str(v), out)
            return out

        if tpl.prompt_template:
            return _sub(tpl.prompt_template)

        lines = [f"/{tpl.mode} {_sub(tpl.goal)}".strip()]
        for idx, stage in enumerate(tpl.stages, start=1):
            lines.append(f"\nStage {idx} ({stage.name}):")
            for step in stage.steps:
                lines.append(f"- [{step.role}] {_sub(step.prompt)}")
        return "\n".join(lines).strip()


def _parse_step_spec(raw_step: Any) -> tuple[str, str]:
    if isinstance(raw_step, dict):
        role = str(raw_step.get("role") or "Specialist").strip()
        instr = str(raw_step.get("prompt") or raw_step.get("task") or "").strip()
        return role, instr
    text = str(raw_step or "").strip()
    if "|" in text:
        role_part, instr_part = text.split("|", 1)
        return role_part.strip() or "Specialist", instr_part.strip()
    return "Specialist", text


async def run_workflow(
    goal: str,
    stages: list[list[str]],
    tool_names: list[str] | None = None,
    stage_complexity: list[str] | None = None,
) -> str:
    """Run ordered workflow stages where steps inside each stage execute in parallel.

    Args:
        goal: The overarching goal for the workflow.
        stages: Ordered list of stages, each a list of `"Role | instructions"` strings
            (up to MAX_WORKFLOW_STAGES stages and MAX_WORKFLOW_STEPS steps total).
        tool_names: Optional template-style tool categories passed to every step.
        stage_complexity: Optional list of `"simple"` or `"complex"` ratings per stage.
    """
    from app.agents.run_session import get_active_session

    active_session = get_active_session()
    wf_cfg = getattr(getattr(active_session, "config", None), "workflow", None)
    if wf_cfg is not None and not wf_cfg.enabled:
        return "Error: workflow is disabled in Configuration."

    if not stages or len(stages) > MAX_WORKFLOW_STAGES:
        return f"Error: run_workflow requires 1..{MAX_WORKFLOW_STAGES} stages."

    total_steps = sum(len(st) for st in stages if isinstance(st, list))
    if total_steps == 0 or total_steps > MAX_WORKFLOW_STEPS:
        return f"Error: run_workflow requires 1..{MAX_WORKFLOW_STEPS} total steps."

    parallel = max(1, min(wf_cfg.max_parallel_agents if wf_cfg else 20, 100))
    sem = asyncio.Semaphore(parallel)
    tools = _dynamic_agent_tools(active_session, tool_names)
    taken = taken_agent_names(active_session)

    prior_outputs: list[str] = []
    sections: list[str] = [f"Workflow results for the goal: {goal}"]

    for stage_idx, stage_steps in enumerate(stages, start=1):
        comp = (
            stage_complexity[stage_idx - 1]
            if stage_complexity and stage_idx - 1 < len(stage_complexity)
            else ""
        )
        worker = worker_model_choice(active_session, comp)
        prior_block = (
            "Earlier stage results:\n" + "\n---\n".join(prior_outputs)
            if prior_outputs
            else ""
        )

        async def _run_step(step_idx: int, raw_step: Any) -> dict[str, Any]:
            role, instr = _parse_step_spec(raw_step)
            agent = LlmAgent(
                name=readable_agent_name(role, taken, fallback="step"),
                model=worker.model,
                description=role,
                generate_content_config=model_choice_content_config(worker),
                instruction=WORKFLOW_STEP_PROMPT.format(
                    goal=goal,
                    role=role,
                    stage_index=stage_idx,
                    total_stages=len(stages),
                    step_index=step_idx,
                    total_steps=len(stage_steps),
                    instructions=instr,
                    prior_context=prior_block,
                ),
                tools=list(tools),
            )
            async with sem:
                return await run_agent(agent, instr or goal)

        results = await asyncio.gather(
            *(_run_step(i, s) for i, s in enumerate(stage_steps, start=1)),
            return_exceptions=True,
        )
        stage_lines = [f"## Stage {stage_idx}"]
        for step_idx, (raw_step, res) in enumerate(
            zip(stage_steps, results, strict=True), start=1
        ):
            role, instr = _parse_step_spec(raw_step)
            if isinstance(res, BaseException):
                out = f"Error: {res}"
            else:
                out = (res.get("output") or "").strip()
                if out:
                    prior_outputs.append(f"[Stage {stage_idx} - {role}]:\n{out}")
            stage_lines.append(f"### Step {step_idx} ({role})\n{out or '(no output)'}")
        sections.append("\n\n".join(stage_lines))

    record = getattr(active_session, "record_plan", None)
    if callable(record) and not getattr(active_session, "cancelled", False):
        record(
            {
                "kind": "workflow",
                "goal": goal,
                "stages": stages,
                "tool_names": list(tool_names or []),
            }
        )
    return "\n\n".join(sections)


run_workflow_tool = mark_delegation(FunctionTool(run_workflow))


def list_saved_workflows() -> list[dict[str, Any]]:
    """List saved workflow and swarm templates in <workspace>/workflow_templates/."""
    from app.agents.run_session import get_active_session

    session = get_active_session()
    if session is None:
        return []
    return session.workflow_store.list_templates()


def run_saved_workflow(name: str, inputs_json: str = "{}") -> dict[str, Any]:
    """Render a saved workflow template from <workspace>/workflow_templates/ with input values."""
    from app.agents.run_session import get_active_session

    session = get_active_session()
    if session is None:
        return {"status": "error", "error": "No active session"}
    try:
        values = json.loads(inputs_json) if inputs_json else {}
        rendered = session.workflow_store.render_run_prompt(name, values)
        return {"status": "ok", "name": name, "rendered_plan": rendered}
    except Exception as exc:
        return {"status": "error", "error": str(exc)}


list_saved_workflows_tool = FunctionTool(list_saved_workflows)
run_saved_workflow_tool = FunctionTool(run_saved_workflow)


async def run_workflow_stages(
    runner: DynamicAgentRunner,
    stages: list[dict[str, Any]],
    *,
    max_parallel: int = 20,
    depth: int = 1,
) -> dict[str, Any]:
    """Compatibility helper to run dict-shaped workflow stages via DynamicAgentRunner."""
    sem = asyncio.Semaphore(max(1, min(max_parallel, 100)))
    prior_context: list[str] = []
    stage_results: list[dict[str, Any]] = []

    for stage_idx, stage in enumerate(stages, start=1):
        stage_name = stage.get("name") or f"Stage {stage_idx}"
        steps = stage.get("steps") or []
        context_block = (
            "\n\nPrior stage outputs:\n" + "\n---\n".join(prior_context)
            if prior_context
            else ""
        )

        async def _run_step(step: dict[str, Any]) -> dict[str, Any]:
            async with sem:
                role = step.get("role") or "researcher"
                prompt = (step.get("prompt") or step.get("task") or "") + context_block
                return await runner.run_agent_async(
                    agent_name=role,
                    task=prompt,
                    role_description=f"{stage_name} - {role}",
                    depth=depth,
                )

        results = list(await asyncio.gather(*[_run_step(s) for s in steps]))
        stage_results.append({"stage": stage_name, "results": results})
        for r in results:
            if r.get("output"):
                prior_context.append(f"[{stage_name} / {r.get('agent')}]:\n{r['output']}")

    return {
        "status": "ok",
        "stages": stage_results,
        "summary": prior_context[-1] if prior_context else "",
    }
