"""Session list, detail, conversation history, and delete endpoints."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, FastAPI
from fastapi.responses import JSONResponse

from app.orchestrator import Orchestrator


def register_session_routes(app: FastAPI, orchestrator: Orchestrator) -> None:
    """Register /api/sessions and /api/session/{session_id}* endpoints."""
    router = APIRouter(tags=["sessions"])

    @router.get("/api/sessions")
    def list_sessions() -> Any:
        return {"sessions": orchestrator.list_sessions()}

    @router.get("/api/session/{session_id}")
    def get_session_detail(session_id: str) -> Any:
        session = orchestrator.get_session(session_id)
        if session is None:
            return JSONResponse({"error": "Session not found"}, status_code=404)
        data = session.summary_dict()
        data["spawns"] = session.spawns.list_records()
        data["budget"] = session.budget.snapshot()
        data["goal_plan"] = (
            session.pending_goal.model_dump() if session.pending_goal else None
        )
        return data

    @router.get("/api/session/{session_id}/conversation")
    def get_session_conversation(session_id: str) -> Any:
        session = orchestrator.get_session(session_id)
        if session is None:
            return {"session_id": session_id, "messages": []}
        return {
            "session_id": session_id,
            "title": session.title,
            "messages": session.conversation_log,
            "tokens": session.token_stats.snapshot(),
        }

    @router.delete("/api/session/{session_id}")
    def delete_session(session_id: str) -> Any:
        deleted = orchestrator.delete_session(session_id)
        if not deleted:
            return JSONResponse({"error": "Session not found"}, status_code=404)
        return {"deleted": True, "session_id": session_id}

    app.include_router(router)
