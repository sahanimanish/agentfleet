"""MCP gateway client management routes."""

from __future__ import annotations

from flask import Flask, jsonify, request

from app.orchestrator import Orchestrator


def register_mcp_routes(app: Flask, orchestrator: Orchestrator) -> None:
    """Register /api/mcp/servers* endpoints."""

    @app.get("/api/mcp/servers")
    def list_mcp_servers():
        return jsonify({"servers": orchestrator.mcp_manager.list_servers()})

    @app.post("/api/mcp/servers")
    def add_mcp_server():
        data = request.get_json(silent=True) or {}
        try:
            entry = orchestrator.mcp_manager.add_or_update_server(data)
            orchestrator.invalidate_all_sessions()
            return jsonify({"server": entry}), 201
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400

    @app.post("/api/mcp/servers/<name>/toggle")
    def toggle_mcp_server(name: str):
        data = request.get_json(silent=True) or {}
        enabled = data.get("enabled")
        srv = orchestrator.mcp_manager.toggle_server(name, enabled=enabled)
        if srv is None:
            return jsonify({"error": f"MCP server '{name}' not found"}), 404
        orchestrator.invalidate_all_sessions()
        return jsonify({"server": srv})

    @app.delete("/api/mcp/servers/<name>")
    def delete_mcp_server(name: str):
        ok = orchestrator.mcp_manager.delete_server(name)
        if not ok:
            return jsonify({"error": f"MCP server '{name}' not found"}), 404
        orchestrator.invalidate_all_sessions()
        return jsonify({"deleted": True, "name": name})
