"""MCP gateway client management routes."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, FastAPI, Request
from fastapi.responses import JSONResponse

from app.orchestrator import Orchestrator


def register_mcp_routes(app: FastAPI, orchestrator: Orchestrator) -> None:
    """Register /api/mcp/servers* endpoints."""
    router = APIRouter(tags=["mcp"])

    @router.get("/api/mcp/servers")
    def list_mcp_servers() -> Any:
        return {"servers": orchestrator.mcp_manager.list_servers()}

    @router.post("/api/mcp/servers")
    async def add_mcp_server(request: Request) -> Any:
        try:
            data = await request.json()
        except Exception:
            data = {}
        try:
            entry = orchestrator.mcp_manager.add_or_update_server(data)
            orchestrator.invalidate_all_sessions()
            return JSONResponse({"server": entry}, status_code=201)
        except ValueError as exc:
            return JSONResponse({"error": str(exc)}, status_code=400)

    @router.post("/api/mcp/servers/{name}/toggle")
    async def toggle_mcp_server(name: str, request: Request) -> Any:
        try:
            data = await request.json()
        except Exception:
            data = {}
        enabled = data.get("enabled")
        srv = orchestrator.mcp_manager.toggle_server(name, enabled=enabled)
        if srv is None:
            return JSONResponse({"error": f"MCP server '{name}' not found"}, status_code=404)
        orchestrator.invalidate_all_sessions()
        return {"server": srv}

    @router.delete("/api/mcp/servers/{name}")
    def delete_mcp_server(name: str) -> Any:
        ok = orchestrator.mcp_manager.delete_server(name)
        if not ok:
            return JSONResponse({"error": f"MCP server '{name}' not found"}, status_code=404)
        orchestrator.invalidate_all_sessions()
        return {"deleted": True, "name": name}

    app.include_router(router)
