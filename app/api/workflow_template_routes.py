"""Saved workflow / swarm template CRUD and run-prompt endpoints."""

from __future__ import annotations

from flask import Flask, jsonify, request

from app.orchestrator import Orchestrator


def register_workflow_template_routes(app: Flask, orchestrator: Orchestrator) -> None:
    """Register /api/workflow-templates* endpoints."""
    wf_store = orchestrator.workflow_store

    @app.get("/api/workflow-templates")
    def list_workflow_templates():
        return jsonify({"templates": wf_store.list_templates()})

    @app.post("/api/workflow-templates")
    def create_workflow_template():
        data = request.get_json(silent=True) or {}
        try:
            tpl = wf_store.save_template(data)
            return jsonify({"template": tpl.model_dump()}), 201
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400

    @app.get("/api/workflow-templates/<name>")
    def get_workflow_template(name: str):
        tpl = wf_store.get_template(name)
        if tpl is None:
            return jsonify({"error": f"Workflow template '{name}' not found"}), 404
        return jsonify({"template": tpl.model_dump()})

    @app.put("/api/workflow-templates/<name>")
    def update_workflow_template(name: str):
        data = request.get_json(silent=True) or {}
        data["name"] = name
        try:
            tpl = wf_store.save_template(data)
            return jsonify({"template": tpl.model_dump()})
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400

    @app.delete("/api/workflow-templates/<name>")
    def delete_workflow_template(name: str):
        ok = wf_store.delete_template(name)
        if not ok:
            return jsonify({"error": f"Workflow template '{name}' not found"}), 404
        return jsonify({"deleted": True, "name": name})

    @app.post("/api/workflow-templates/<name>/run-prompt")
    def build_workflow_run_prompt(name: str):
        data = request.get_json(silent=True) or {}
        inputs = data.get("inputs") or {}
        try:
            prompt = wf_store.render_run_prompt(name, inputs)
            return jsonify({"name": name, "prompt": prompt})
        except FileNotFoundError as exc:
            return jsonify({"error": str(exc)}), 404
