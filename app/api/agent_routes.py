"""Agent template CRUD, toggles, model overrides, and MCP attachment routes."""

from __future__ import annotations

from flask import Flask, jsonify, request

from app.orchestrator import Orchestrator


def register_agent_routes(app: Flask, orchestrator: Orchestrator) -> None:
    """Register /api/agents and /api/agent/<name>* endpoints."""

    @app.get("/api/agents")
    def list_agents():
        agents = []
        for tpl in orchestrator.template_loader.list_templates():
            item = tpl.to_dict(include_instruction=True)
            item["enabled"] = orchestrator.toggles.is_agent_enabled(tpl.name, tpl.enabled)
            item["model"] = orchestrator.toggles.get_agent_model(tpl.name, tpl.model)
            item["mcp_servers"] = orchestrator.mcp_manager.get_agent_mcp(tpl.name)
            agents.append(item)
        return jsonify({"agents": agents})

    @app.post("/api/agents/upload")
    def upload_agent():
        if "file" in request.files:
            f = request.files["file"]
            tpl = orchestrator.template_loader.upload_markdown(
                f.filename or "custom_agent.md", f.read()
            )
            orchestrator.invalidate_all_sessions()
            return jsonify({"agent": tpl.to_dict(include_instruction=True)}), 201

        data = request.get_json(silent=True) or {}
        name = str(data.get("name", "")).strip()
        if not name:
            return jsonify({"error": "Provide a markdown file or JSON with 'name'."}), 400
        tpl = orchestrator.template_loader.save_template(
            name,
            description=str(data.get("description") or f"Specialist {name}"),
            instruction=str(data.get("instruction") or f"You are {name}."),
            model=str(data.get("model") or ""),
            enabled=bool(data.get("enabled", True)),
            tools=list(data.get("tools") or ["read_file", "write_file", "list_files"]),
        )
        orchestrator.invalidate_all_sessions()
        return jsonify({"agent": tpl.to_dict(include_instruction=True)}), 201

    @app.post("/api/agent/<name>/toggle")
    def toggle_agent(name: str):
        tpl = orchestrator.template_loader.get_template(name)
        if tpl is None:
            return jsonify({"error": f"Agent '{name}' not found"}), 404
        data = request.get_json(silent=True) or {}
        current = orchestrator.toggles.is_agent_enabled(tpl.name, tpl.enabled)
        new_val = (not current) if "enabled" not in data else bool(data["enabled"])
        orchestrator.toggles.set_agent_enabled(tpl.name, new_val)
        orchestrator.template_loader.update_frontmatter(tpl.name, enabled=new_val)
        orchestrator.invalidate_all_sessions()
        return jsonify({"name": tpl.name, "enabled": new_val})

    @app.post("/api/agent/<name>/model")
    def set_agent_model(name: str):
        tpl = orchestrator.template_loader.get_template(name)
        if tpl is None:
            return jsonify({"error": f"Agent '{name}' not found"}), 404
        data = request.get_json(silent=True) or {}
        model = str(data.get("model", "")).strip()
        orchestrator.toggles.set_agent_model(tpl.name, model)
        orchestrator.template_loader.update_frontmatter(tpl.name, model=model)
        orchestrator.invalidate_all_sessions()
        return jsonify({"name": tpl.name, "model": model})

    @app.delete("/api/agent/<name>")
    def delete_agent(name: str):
        ok = orchestrator.template_loader.delete_template(name)
        if not ok:
            return jsonify({"error": f"Agent '{name}' not found"}), 404
        orchestrator.invalidate_all_sessions()
        return jsonify({"deleted": True, "name": name})

    @app.get("/api/agent/<name>/mcp")
    def get_agent_mcp(name: str):
        if orchestrator.template_loader.get_template(name) is None:
            return jsonify({"error": f"Agent '{name}' not found"}), 404
        return jsonify(
            {
                "name": name,
                "mcp_servers": orchestrator.mcp_manager.get_agent_mcp(name),
            }
        )

    @app.post("/api/agent/<name>/mcp")
    def set_agent_mcp(name: str):
        if orchestrator.template_loader.get_template(name) is None:
            return jsonify({"error": f"Agent '{name}' not found"}), 404
        data = request.get_json(silent=True) or {}
        servers = list(data.get("servers") or [])
        attached = orchestrator.mcp_manager.set_agent_mcp(name, servers)
        orchestrator.invalidate_all_sessions()
        return jsonify({"name": name, "mcp_servers": attached})
