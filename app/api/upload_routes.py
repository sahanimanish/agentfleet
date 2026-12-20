"""Reference document upload routes."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import APIRouter, FastAPI, File, UploadFile
from fastapi.responses import JSONResponse

from app.orchestrator import Orchestrator


def register_upload_routes(app: FastAPI, orchestrator: Orchestrator) -> None:
    """Register POST /api/uploads and GET /api/uploads."""
    router = APIRouter(tags=["uploads"])
    store = orchestrator.artifact_store

    @router.post("/api/uploads")
    async def upload_reference_file(file: UploadFile = File(...)) -> Any:
        safe_name = Path(file.filename or "upload.bin").name
        rel_path = f"uploads/{safe_name}"
        meta = store.write_bytes(rel_path, await file.read())
        return JSONResponse({"upload": meta}, status_code=201)

    @router.get("/api/uploads")
    def list_uploads() -> Any:
        return {"uploads": store.list_artifacts("uploads")}

    app.include_router(router)
