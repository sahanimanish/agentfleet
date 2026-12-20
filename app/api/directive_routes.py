"""Chat slash-directives discovery route."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, FastAPI

from app.agents.style_directives import list_directives
from app.orchestrator import Orchestrator


def register_directive_routes(app: FastAPI, orchestrator: Orchestrator) -> None:
    """Register GET /api/directives."""
    router = APIRouter(tags=["directives"])

    @router.get("/api/directives")
    def get_directives() -> Any:
        return {"directives": list_directives()}

    app.include_router(router)
