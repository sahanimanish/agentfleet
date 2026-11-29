"""Artifact download, list, preview, versions, diff, restore, zip, cleanup, and delete."""

from __future__ import annotations

import uuid

from flask import Flask, Response, jsonify, request, send_file

from app.api.artifact_data import read_artifact_data
from app.api.html_assets import wrap_inline_html_document
from app.api.preview_utils import build_artifact_preview
from app.orchestrator import Orchestrator


def register_artifact_routes(app: Flask, orchestrator: Orchestrator) -> None:
    """Register all /api/artifacts/* and /api/files/* endpoints."""
    store = orchestrator.artifact_store

    @app.post("/api/artifacts/inline-html")
    def create_inline_html():
        data = request.get_json(silent=True) or {}
        html_src = str(data.get("html", "")).strip()
        title = str(data.get("title") or "Interactive View")
        if not html_src:
            return jsonify({"error": "Missing 'html'."}), 400
        rel_path = str(data.get("path") or f"outputs/inline_{uuid.uuid4().hex[:8]}.html")
        doc = wrap_inline_html_document(html_src, title=title)
        meta = store.write_text(rel_path, doc)
        return jsonify({"artifact": meta, "html": doc}), 201

    @app.get("/api/files/<path:filepath>")
    def serve_file(filepath: str):
        try:
            full = store.resolve_safe(filepath)
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 403
        if not full.exists() or not full.is_file():
            return jsonify({"error": "File not found"}), 404
        as_dl = request.args.get("download", "0") in {"1", "true", "yes"}
        return send_file(full, as_attachment=as_dl, download_name=full.name)

    @app.get("/api/artifacts")
    def list_artifacts():
        prefix = request.args.get("prefix", "")
        return jsonify({"artifacts": store.list_artifacts(prefix)})

    @app.get("/api/artifacts/meta/<path:filepath>")
    def artifact_meta(filepath: str):
        try:
            full = store.resolve_safe(filepath)
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 403
        if not full.exists():
            return jsonify({"error": "Artifact not found"}), 404
        norm = store.normalize_rel(full)
        return jsonify(
            {
                "meta": store.get_metadata(norm),
                "versions": store.list_versions(norm),
                "activity": store.get_activity(norm),
            }
        )

    @app.get("/api/artifacts/data/<path:filepath>")
    def artifact_data(filepath: str):
        try:
            full = store.resolve_safe(filepath)
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 403
        if not full.exists():
            return jsonify({"error": "Artifact not found"}), 404
        return jsonify(read_artifact_data(full))

    @app.get("/api/artifacts/version/<int:version>/<path:filepath>")
    def artifact_version(version: int, filepath: str):
        try:
            norm = store.normalize_rel(store.resolve_safe(filepath))
            snap = store.get_version_path(norm, version)
        except (ValueError, FileNotFoundError) as exc:
            return jsonify({"error": str(exc)}), 404
        return send_file(snap, as_attachment=False, download_name=snap.name)

    @app.get("/api/artifacts/diff/<path:filepath>")
    def artifact_diff(filepath: str):
        try:
            norm = store.normalize_rel(store.resolve_safe(filepath))
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 403
        v1 = request.args.get("v1", type=int)
        v2 = request.args.get("v2", type=int)
        return jsonify(store.diff_versions(norm, v1=v1, v2=v2))

    @app.post("/api/artifacts/restore/<path:filepath>")
    def artifact_restore(filepath: str):
        data = request.get_json(silent=True) or {}
        version = data.get("version")
        if version is None:
            return jsonify({"error": "Missing 'version' integer."}), 400
        try:
            norm = store.normalize_rel(store.resolve_safe(filepath))
            meta = store.restore_version(norm, int(version))
            return jsonify({"restored": True, "meta": meta})
        except (ValueError, FileNotFoundError) as exc:
            return jsonify({"error": str(exc)}), 404

    @app.post("/api/artifacts/zip")
    def artifact_zip():
        data = request.get_json(silent=True) or {}
        paths = data.get("paths")
        zip_path = store.create_zip_bundle(paths=paths)
        return send_file(
            zip_path,
            as_attachment=True,
            download_name="agentfleet_artifacts.zip",
        )

    @app.post("/api/artifacts/cleanup")
    def artifact_cleanup():
        data = request.get_json(silent=True) or {}
        days = int(
            data.get("retention_days", orchestrator.config.app.artifact_retention_days)
        )
        removed = store.cleanup_old_artifacts(retention_days=days)
        return jsonify({"removed": removed, "retention_days": days})

    @app.get("/api/artifacts/preview/<path:filepath>")
    def artifact_preview(filepath: str):
        try:
            full = store.resolve_safe(filepath)
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 403
        if not full.exists() or not full.is_file():
            return jsonify({"error": "Artifact not found"}), 404
        norm = store.normalize_rel(full)
        preview = build_artifact_preview(full, norm)
        preview["meta"] = store.get_metadata(norm)
        preview["versions"] = store.list_versions(norm)
        preview["activity"] = store.get_activity(norm)
        if request.args.get("raw") == "1" and "html" in preview:
            return Response(preview["html"], mimetype="text/html")
        return jsonify(preview)

    @app.delete("/api/artifacts/<path:filepath>")
    def delete_artifact(filepath: str):
        try:
            ok = store.delete(filepath)
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 403
        if not ok:
            return jsonify({"error": "Artifact not found"}), 404
        return jsonify({"deleted": True, "path": filepath})
