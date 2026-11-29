"""Dynamic skills list, detail, toggle, and upload (.zip, .md, .py) endpoints."""

from __future__ import annotations

from flask import Flask, jsonify, request

from app.orchestrator import Orchestrator


def register_skill_routes(app: Flask, orchestrator: Orchestrator) -> None:
    """Register /api/skills and /api/skill/<name>* endpoints."""

    @app.get("/api/skills")
    def list_skills():
        skills = [
            s.to_dict(include_instructions=False)
            for s in orchestrator.skill_manager.list_skills()
        ]
        return jsonify({"skills": skills})

    @app.get("/api/skill/<name>")
    def get_skill_detail(name: str):
        skill = orchestrator.skill_manager.get_skill(name)
        if skill is None:
            return jsonify({"error": f"Skill '{name}' not found"}), 404
        return jsonify({"skill": skill.to_dict(include_instructions=True)})

    @app.post("/api/skill/<name>/toggle")
    def toggle_skill(name: str):
        skill = orchestrator.skill_manager.get_skill(name)
        if skill is None:
            return jsonify({"error": f"Skill '{name}' not found"}), 404
        data = request.get_json(silent=True) or {}
        new_val = (
            (not skill.enabled) if "enabled" not in data else bool(data["enabled"])
        )
        updated = orchestrator.skill_manager.set_enabled(name, new_val)
        orchestrator.toggles.set_skill_enabled(skill.name, new_val)
        orchestrator.invalidate_all_sessions()
        return jsonify({"name": skill.name, "enabled": updated.enabled if updated else new_val})

    @app.post("/api/skills/upload")
    def upload_skill():
        if "file" not in request.files:
            return jsonify({"error": "No 'file' field provided (.zip, .md, or .py)."}), 400
        f = request.files["file"]
        try:
            skill = orchestrator.skill_manager.upload_skill(
                f.filename or "uploaded_skill.md", f.read()
            )
            orchestrator.invalidate_all_sessions()
            return jsonify({"skill": skill.to_dict(include_instructions=True)}), 201
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400
