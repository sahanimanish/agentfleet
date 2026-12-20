"""Artifact download, list, preview, versions, diff, restore, zip, cleanup, and delete."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, FastAPI, Query, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse

from app.api.artifact_data import read_artifact_data
from app.api.html_assets import wrap_inline_html_document
from app.api.preview_utils import build_artifact_preview
from app.orchestrator import Orchestrator


def register_artifact_routes(app: FastAPI, orchestrator: Orchestrator) -> None:
    """Register all /api/artifacts/* and /api/files/* endpoints."""
    router = APIRouter(tags=["artifacts"])
    store = orchestrator.artifact_store

    @router.post("/api/artifacts/inline-html")
    async def create_inline_html(request: Request) -> Any:
        try:
            data = await request.json()
        except Exception:
            data = {}
        html_src = str(data.get("html", "")).strip()
        title = str(data.get("title") or "Interactive View")
        if not html_src:
            return JSONResponse({"error": "Missing 'html'."}, status_code=400)
        rel_path = str(data.get("path") or f"outputs/inline_{uuid.uuid4().hex[:8]}.html")
        doc = wrap_inline_html_document(html_src, title=title)
        meta = store.write_text(rel_path, doc)
        return JSONResponse({"artifact": meta, "html": doc}, status_code=201)

    @router.get("/api/files/{filepath:path}")
    def serve_file(filepath: str, download: str = Query("0")) -> Any:
        try:
            full = store.resolve_safe(filepath)
        except ValueError as exc:
            return JSONResponse({"error": str(exc)}, status_code=403)
        if not full.exists() or not full.is_file():
            return JSONResponse({"error": "File not found"}, status_code=404)
        as_dl = download.lower() in {"1", "true", "yes"}
        return FileResponse(
            path=full,
            filename=full.name if as_dl else None,
            content_disposition_type="attachment" if as_dl else "inline",
        )

    @router.get("/api/artifacts")
    def list_artifacts(prefix: str = Query("")) -> Any:
        return {"artifacts": store.list_artifacts(prefix)}

    @router.get("/api/artifacts/meta/{filepath:path}")
    def artifact_meta(filepath: str) -> Any:
        try:
            full = store.resolve_safe(filepath)
        except ValueError as exc:
            return JSONResponse({"error": str(exc)}, status_code=403)
        if not full.exists():
            return JSONResponse({"error": "Artifact not found"}, status_code=404)
        norm = store.normalize_rel(full)
        return {
            "meta": store.get_metadata(norm),
            "versions": store.list_versions(norm),
            "activity": store.get_activity(norm),
        }

    @router.get("/api/artifacts/data/{filepath:path}")
    def artifact_data(filepath: str) -> Any:
        try:
            full = store.resolve_safe(filepath)
        except ValueError as exc:
            return JSONResponse({"error": str(exc)}, status_code=403)
        if not full.exists():
            return JSONResponse({"error": "Artifact not found"}, status_code=404)
        return read_artifact_data(full)

    @router.get("/api/artifacts/version/{version}/{filepath:path}")
    def artifact_version(version: int, filepath: str) -> Any:
        try:
            norm = store.normalize_rel(store.resolve_safe(filepath))
            snap = store.get_version_path(norm, version)
        except (ValueError, FileNotFoundError) as exc:
            return JSONResponse({"error": str(exc)}, status_code=404)
        return FileResponse(path=snap, filename=snap.name, content_disposition_type="inline")

    @router.get("/api/artifacts/diff/{filepath:path}")
    def artifact_diff(
        filepath: str,
        v1: int | None = Query(None),
        v2: int | None = Query(None),
    ) -> Any:
        try:
            norm = store.normalize_rel(store.resolve_safe(filepath))
        except ValueError as exc:
            return JSONResponse({"error": str(exc)}, status_code=403)
        return store.diff_versions(norm, v1=v1, v2=v2)

    @router.post("/api/artifacts/restore/{filepath:path}")
    async def artifact_restore(filepath: str, request: Request) -> Any:
        try:
            data = await request.json()
        except Exception:
            data = {}
        version = data.get("version")
        if version is None:
            return JSONResponse({"error": "Missing 'version' integer."}, status_code=400)
        try:
            norm = store.normalize_rel(store.resolve_safe(filepath))
            meta = store.restore_version(norm, int(version))
            return {"restored": True, "meta": meta}
        except (ValueError, FileNotFoundError) as exc:
            return JSONResponse({"error": str(exc)}, status_code=404)

    @router.post("/api/artifacts/zip")
    async def artifact_zip(request: Request) -> Any:
        try:
            data = await request.json()
        except Exception:
            data = {}
        paths = data.get("paths")
        zip_path = store.create_zip_bundle(paths=paths)
        return FileResponse(
            path=zip_path,
            filename="agentfleet_artifacts.zip",
            media_type="application/zip",
            content_disposition_type="attachment",
        )

    @router.post("/api/artifacts/cleanup")
    async def artifact_cleanup(request: Request) -> Any:
        try:
            data = await request.json()
        except Exception:
            data = {}
        days = int(
            data.get("retention_days", orchestrator.config.app.artifact_retention_days)
        )
        removed = store.cleanup_old_artifacts(retention_days=days)
        return {"removed": removed, "retention_days": days}

    @router.get("/api/artifacts/preview/{filepath:path}")
    def artifact_preview(filepath: str, raw: str = Query("0")) -> Any:
        try:
            full = store.resolve_safe(filepath)
        except ValueError as exc:
            return JSONResponse({"error": str(exc)}, status_code=403)
        if not full.exists() or not full.is_file():
            return JSONResponse({"error": "Artifact not found"}, status_code=404)
        norm = store.normalize_rel(full)
        preview = build_artifact_preview(full, norm)
        preview["meta"] = store.get_metadata(norm)
        preview["versions"] = store.list_versions(norm)
        preview["activity"] = store.get_activity(norm)
        if raw == "1" and "html" in preview:
            return HTMLResponse(content=preview["html"])
        return preview

    @router.delete("/api/artifacts/{filepath:path}")
    def delete_artifact(filepath: str) -> Any:
        try:
            ok = store.delete(filepath)
        except ValueError as exc:
            return JSONResponse({"error": str(exc)}, status_code=403)
        if not ok:
            return JSONResponse({"error": "Artifact not found"}, status_code=404)
        return {"deleted": True, "path": filepath}

    app.include_router(router)
