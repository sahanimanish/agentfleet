"""Reference document upload routes with size limits and safe filename sanitization."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from fastapi import APIRouter, FastAPI, File, UploadFile
from fastapi.responses import JSONResponse

from app.orchestrator import Orchestrator

MAX_UPLOAD_BYTES = 25 * 1024 * 1024  # 25 MB


def _sanitize_filename(name: str | None) -> str:
    base = Path(name or "upload.bin").name
    cleaned = re.sub(r"[^a-zA-Z0-9._-]+", "_", base).strip("._")
    return cleaned or "upload.bin"


def register_upload_routes(app: FastAPI, orchestrator: Orchestrator) -> None:
    """Register POST /api/uploads and GET /api/uploads."""
    router = APIRouter(tags=["uploads"])
    store = orchestrator.artifact_store

    @router.post("/api/uploads")
    async def upload_reference_file(file: UploadFile = File(...)) -> Any:
        data = await file.read(MAX_UPLOAD_BYTES + 1)
        if not data:
            return JSONResponse({"error": "Uploaded file is empty."}, status_code=400)
        if len(data) > MAX_UPLOAD_BYTES:
            return JSONResponse(
                {"error": f"File exceeds maximum size of {MAX_UPLOAD_BYTES // (1024 * 1024)} MB."},
                status_code=413,
            )
        safe_name = _sanitize_filename(file.filename)
        rel_path = f"uploads/{safe_name}"
        meta = store.write_bytes(rel_path, data)
        return JSONResponse({"upload": meta}, status_code=201)

    @router.get("/api/uploads")
    def list_uploads() -> Any:
        return {"uploads": store.list_artifacts("uploads")}

    app.include_router(router)
