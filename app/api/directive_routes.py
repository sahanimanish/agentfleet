"""Chat slash-directives discovery route."""

from __future__ import annotations

from flask import Flask, jsonify

from app.agents.style_directives import list_directives
from app.orchestrator import Orchestrator


def register_directive_routes(app: Flask, orchestrator: Orchestrator) -> None:
    """Register GET /api/directives."""

    @app.get("/api/directives")
    def get_directives():
        return jsonify({"directives": list_directives()})
