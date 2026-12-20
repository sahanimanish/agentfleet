"""Scheduled prompt CRUD, enable/disable, and run-now endpoints."""

from __future__ import annotations

import threading
from typing import Any

from fastapi import APIRouter, FastAPI, Request
from fastapi.responses import JSONResponse

from app.jobs.scheduler import TaskScheduler


def register_schedule_routes(app: FastAPI, scheduler: TaskScheduler) -> None:
    """Register /api/schedules* endpoints."""
    router = APIRouter(tags=["schedules"])

    @router.get("/api/schedules")
    def list_schedules() -> Any:
        return {"schedules": scheduler.list_schedules()}

    @router.post("/api/schedules")
    async def create_schedule(request: Request) -> Any:
        try:
            data = await request.json()
        except Exception:
            data = {}
        try:
            item = scheduler.create_schedule(data)
            return JSONResponse({"schedule": item}, status_code=201)
        except ValueError as exc:
            return JSONResponse({"error": str(exc)}, status_code=400)

    @router.get("/api/schedules/{schedule_id}")
    def get_schedule(schedule_id: str) -> Any:
        item = scheduler.get_schedule(schedule_id)
        if item is None:
            return JSONResponse({"error": "Schedule not found"}, status_code=404)
        return {"schedule": item}

    @router.put("/api/schedules/{schedule_id}")
    async def update_schedule(schedule_id: str, request: Request) -> Any:
        try:
            data = await request.json()
        except Exception:
            data = {}
        item = scheduler.update_schedule(schedule_id, data)
        if item is None:
            return JSONResponse({"error": "Schedule not found"}, status_code=404)
        return {"schedule": item}

    @router.post("/api/schedules/{schedule_id}/enabled")
    async def toggle_schedule_enabled(schedule_id: str, request: Request) -> Any:
        try:
            data = await request.json()
        except Exception:
            data = {}
        current = scheduler.get_schedule(schedule_id)
        if current is None:
            return JSONResponse({"error": "Schedule not found"}, status_code=404)
        enabled = (
            (not current["enabled"])
            if "enabled" not in data
            else bool(data["enabled"])
        )
        updated = scheduler.set_enabled(schedule_id, enabled)
        return {"schedule": updated}

    @router.delete("/api/schedules/{schedule_id}")
    def delete_schedule(schedule_id: str) -> Any:
        ok = scheduler.delete_schedule(schedule_id)
        if not ok:
            return JSONResponse({"error": "Schedule not found"}, status_code=404)
        return {"deleted": True, "id": schedule_id}

    @router.post("/api/schedules/{schedule_id}/run")
    def run_schedule_now(schedule_id: str) -> Any:
        if scheduler.get_schedule(schedule_id) is None:
            return JSONResponse({"error": "Schedule not found"}, status_code=404)
        threading.Thread(
            target=scheduler.run_now,
            args=(schedule_id,),
            name=f"sched-run-{schedule_id}",
            daemon=True,
        ).start()
        return JSONResponse({"triggered": True, "id": schedule_id}, status_code=202)

    app.include_router(router)
