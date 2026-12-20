"""Dynamic skills list, detail, toggle, and upload (.zip, .md, .py) endpoints."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, FastAPI, File, Request, UploadFile
from fastapi.responses import JSONResponse

from app.orchestrator import Orchestrator


def register_skill_routes(app: FastAPI, orchestrator: Orchestrator) -> None:
    """Register /api/skills and /api/skill/{name}* endpoints."""
    router = APIRouter(tags=["skills"])

    @router.get("/api/skills")
    def list_skills() -> Any:
        skills = [
            s.to_dict(include_instructions=False)
            for s in orchestrator.skill_manager.list_skills()
        ]
        return {"skills": skills}

    @router.get("/api/skill/{name}")
    def get_skill_detail(name: str) -> Any:
        skill = orchestrator.skill_manager.get_skill(name)
        if skill is None:
            return JSONResponse({"error": f"Skill '{name}' not found"}, status_code=404)
        return {"skill": skill.to_dict(include_instructions=True)}

    @router.post("/api/skill/{name}/toggle")
    async def toggle_skill(name: str, request: Request) -> Any:
        skill = orchestrator.skill_manager.get_skill(name)
        if skill is None:
            return JSONResponse({"error": f"Skill '{name}' not found"}, status_code=404)
        try:
            data = await request.json()
        except Exception:
            data = {}
        new_val = (not skill.enabled) if "enabled" not in data else bool(data["enabled"])
        updated = orchestrator.skill_manager.set_enabled(name, new_val)
        orchestrator.toggles.set_skill_enabled(skill.name, new_val)
        orchestrator.invalidate_all_sessions()
        return {"name": skill.name, "enabled": updated.enabled if updated else new_val}

    @router.post("/api/skills/upload")
    async def upload_skill(file: UploadFile = File(...)) -> Any:
        raw = await file.read(10 * 1024 * 1024 + 1)
        if len(raw) > 10 * 1024 * 1024:
            return JSONResponse({"error": "Skill archive exceeds 10 MB limit."}, status_code=413)
        try:
            skill = orchestrator.skill_manager.upload_skill(
                file.filename or "uploaded_skill.md", raw
            )
            orchestrator.invalidate_all_sessions()
            return JSONResponse({"skill": skill.to_dict(include_instructions=True)}, status_code=201)
        except ValueError as exc:
            return JSONResponse({"error": str(exc)}, status_code=400)

    app.include_router(router)
