"""Saved workflow / swarm template CRUD and run-prompt endpoints."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, FastAPI, Request
from fastapi.responses import JSONResponse

from app.orchestrator import Orchestrator


def register_workflow_template_routes(app: FastAPI, orchestrator: Orchestrator) -> None:
    """Register /api/workflow-templates* endpoints."""
    router = APIRouter(tags=["workflows"])
    wf_store = orchestrator.workflow_store

    @router.get("/api/workflow-templates")
    def list_workflow_templates() -> Any:
        return {"templates": wf_store.list_templates()}

    @router.post("/api/workflow-templates")
    async def create_workflow_template(request: Request) -> Any:
        try:
            data = await request.json()
        except Exception:
            data = {}
        try:
            tpl = wf_store.save_template(data)
            return JSONResponse({"template": tpl.model_dump()}, status_code=201)
        except ValueError as exc:
            return JSONResponse({"error": str(exc)}, status_code=400)

    @router.get("/api/workflow-templates/{name}")
    def get_workflow_template(name: str) -> Any:
        tpl = wf_store.get_template(name)
        if tpl is None:
            return JSONResponse({"error": f"Workflow template '{name}' not found"}, status_code=404)
        return {"template": tpl.model_dump()}

    @router.put("/api/workflow-templates/{name}")
    async def update_workflow_template(name: str, request: Request) -> Any:
        try:
            data = await request.json()
        except Exception:
            data = {}
        data["name"] = name
        try:
            tpl = wf_store.save_template(data)
            return {"template": tpl.model_dump()}
        except ValueError as exc:
            return JSONResponse({"error": str(exc)}, status_code=400)

    @router.delete("/api/workflow-templates/{name}")
    def delete_workflow_template(name: str) -> Any:
        ok = wf_store.delete_template(name)
        if not ok:
            return JSONResponse({"error": f"Workflow template '{name}' not found"}, status_code=404)
        return {"deleted": True, "name": name}

    @router.post("/api/workflow-templates/{name}/run-prompt")
    async def build_workflow_run_prompt(name: str, request: Request) -> Any:
        try:
            data = await request.json()
        except Exception:
            data = {}
        inputs = data.get("inputs") or {}
        try:
            prompt = wf_store.render_run_prompt(name, inputs)
            return {"name": name, "prompt": prompt}
        except FileNotFoundError as exc:
            return JSONResponse({"error": str(exc)}, status_code=404)

    app.include_router(router)
