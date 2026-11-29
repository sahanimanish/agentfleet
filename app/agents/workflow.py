"""Ordered multi-stage workflow runner and saved workflow template store."""

from __future__ import annotations

import asyncio
import json
import re
import threading
from pathlib import Path
from typing import Any

from app.agents.dynamic import DynamicAgentRunner
from app.models.plan import WorkflowStage, WorkflowStep, WorkflowTemplate, utc_now_iso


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


async def run_workflow_stages(
    runner: DynamicAgentRunner,
    stages: list[dict[str, Any]],
    *,
    max_parallel: int = 20,
    depth: int = 1,
) -> dict[str, Any]:
    """Run ordered workflow stages where steps inside a stage execute in parallel."""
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

        async def _run_step(step_idx: int, step: dict[str, Any]) -> dict[str, Any]:
            async with sem:
                role = step.get("role") or "researcher"
                prompt = (step.get("prompt") or step.get("task") or "") + context_block
                return await runner.run_agent_async(
                    agent_name=role,
                    task=prompt,
                    role_description=f"{stage_name} - {role}",
                    depth=depth,
                )

        results = list(
            await asyncio.gather(*[_run_step(i, s) for i, s in enumerate(steps)])
        )
        stage_results.append({"stage": stage_name, "results": results})
        for r in results:
            if r.get("output"):
                prior_context.append(f"[{stage_name} / {r.get('agent')}]:\n{r['output']}")

    return {
        "status": "ok",
        "stages": stage_results,
        "summary": prior_context[-1] if prior_context else "",
    }
