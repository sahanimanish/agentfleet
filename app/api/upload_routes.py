"""Reference document upload routes."""

from __future__ import annotations

from pathlib import Path

from flask import Flask, jsonify, request

from app.orchestrator import Orchestrator


def register_upload_routes(app: Flask, orchestrator: Orchestrator) -> None:
    """Register POST /api/uploads and GET /api/uploads."""
    store = orchestrator.artifact_store

    @app.post("/api/uploads")
    def upload_reference_file():
        if "file" not in request.files:
            return jsonify({"error": "Missing 'file' field in multipart form."}), 400
        f = request.files["file"]
        safe_name = Path(f.filename or "upload.bin").name
        rel_path = f"uploads/{safe_name}"
        meta = store.write_bytes(rel_path, f.read())
        return jsonify({"upload": meta}), 201

    @app.get("/api/uploads")
    def list_uploads():
        return jsonify({"uploads": store.list_artifacts("uploads")})
