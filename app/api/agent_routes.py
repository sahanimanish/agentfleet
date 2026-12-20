"""Agent template CRUD, toggles, model overrides, and MCP attachment routes."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, FastAPI, Request
from fastapi.responses import JSONResponse

from app.orchestrator import Orchestrator


def register_agent_routes(app: FastAPI, orchestrator: Orchestrator) -> None:
    """Register /api/agents and /api/agent/{name}* endpoints."""
    router = APIRouter(tags=["agents"])

    @router.get("/api/agents")
    def list_agents() -> Any:
        agents = []
        for tpl in orchestrator.template_loader.list_templates():
            item = tpl.to_dict(include_instruction=True)
            item["enabled"] = orchestrator.toggles.is_agent_enabled(tpl.name, tpl.enabled)
            item["model"] = orchestrator.toggles.get_agent_model(tpl.name, tpl.model)
            item["mcp_servers"] = orchestrator.mcp_manager.get_agent_mcp(tpl.name)
            agents.append(item)
        return {"agents": agents}

    @router.post("/api/agents/upload")
    async def upload_agent(request: Request) -> Any:
        content_type = request.headers.get("content-type", "")
        if "multipart/form-data" in content_type:
            form = await request.form()
            file = form.get("file")
            if file is None or not hasattr(file, "read"):
                return JSONResponse({"error": "Missing 'file' field."}, status_code=400)
            raw = await file.read(10 * 1024 * 1024 + 1)
            if len(raw) > 10 * 1024 * 1024:
                return JSONResponse({"error": "Agent file exceeds 10 MB limit."}, status_code=413)
            filename = getattr(file, "filename", None) or "custom_agent.md"
            tpl = orchestrator.template_loader.upload_markdown(filename, raw)
            orchestrator.invalidate_all_sessions()
            return JSONResponse({"agent": tpl.to_dict(include_instruction=True)}, status_code=201)

        try:
            data = await request.json()
        except Exception:
            data = {}
        name = str(data.get("name", "")).strip()
        if not name:
            return JSONResponse({"error": "Provide a markdown file or JSON with 'name'."}, status_code=400)
        tpl = orchestrator.template_loader.save_template(
            name,
            description=str(data.get("description") or f"Specialist {name}"),
            instruction=str(data.get("instruction") or f"You are {name}."),
            model=str(data.get("model") or ""),
            enabled=bool(data.get("enabled", True)),
            tools=list(data.get("tools") or ["read_file", "write_file", "list_files"]),
        )
        orchestrator.invalidate_all_sessions()
        return JSONResponse({"agent": tpl.to_dict(include_instruction=True)}, status_code=201)

    @router.post("/api/agent/{name}/toggle")
    async def toggle_agent(name: str, request: Request) -> Any:
        tpl = orchestrator.template_loader.get_template(name)
        if tpl is None:
            return JSONResponse({"error": f"Agent '{name}' not found"}, status_code=404)
        try:
            data = await request.json()
        except Exception:
            data = {}
        current = orchestrator.toggles.is_agent_enabled(tpl.name, tpl.enabled)
        new_val = (not current) if "enabled" not in data else bool(data["enabled"])
        orchestrator.toggles.set_agent_enabled(tpl.name, new_val)
        orchestrator.template_loader.update_frontmatter(tpl.name, enabled=new_val)
        orchestrator.invalidate_all_sessions()
        return {"name": tpl.name, "enabled": new_val}

    @router.post("/api/agent/{name}/model")
    async def set_agent_model(name: str, request: Request) -> Any:
        tpl = orchestrator.template_loader.get_template(name)
        if tpl is None:
            return JSONResponse({"error": f"Agent '{name}' not found"}, status_code=404)
        try:
            data = await request.json()
        except Exception:
            data = {}
        model = str(data.get("model", "")).strip()
        orchestrator.toggles.set_agent_model(tpl.name, model)
        orchestrator.template_loader.update_frontmatter(tpl.name, model=model)
        orchestrator.invalidate_all_sessions()
        return {"name": tpl.name, "model": model}

    @router.delete("/api/agent/{name}")
    def delete_agent(name: str) -> Any:
        ok = orchestrator.template_loader.delete_template(name)
        if not ok:
            return JSONResponse({"error": f"Agent '{name}' not found"}, status_code=404)
        orchestrator.invalidate_all_sessions()
        return {"deleted": True, "name": name}

    @router.get("/api/agent/{name}/mcp")
    def get_agent_mcp(name: str) -> Any:
        if orchestrator.template_loader.get_template(name) is None:
            return JSONResponse({"error": f"Agent '{name}' not found"}, status_code=404)
        return {
            "name": name,
            "mcp_servers": orchestrator.mcp_manager.get_agent_mcp(name),
        }

    @router.post("/api/agent/{name}/mcp")
    async def set_agent_mcp(name: str, request: Request) -> Any:
        if orchestrator.template_loader.get_template(name) is None:
            return JSONResponse({"error": f"Agent '{name}' not found"}, status_code=404)
        try:
            data = await request.json()
        except Exception:
            data = {}
        servers = list(data.get("servers") or [])
        attached = orchestrator.mcp_manager.set_agent_mcp(name, servers)
        orchestrator.invalidate_all_sessions()
        return {"name": name, "mcp_servers": attached}

    app.include_router(router)
