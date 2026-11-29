"""Session list, detail, conversation history, and delete endpoints."""

from __future__ import annotations

from flask import Flask, jsonify

from app.orchestrator import Orchestrator


def register_session_routes(app: Flask, orchestrator: Orchestrator) -> None:
    """Register /api/sessions and /api/session/<session_id>* endpoints."""

    @app.get("/api/sessions")
    def list_sessions():
        return jsonify({"sessions": orchestrator.list_sessions()})

    @app.get("/api/session/<session_id>")
    def get_session_detail(session_id: str):
        session = orchestrator.get_session(session_id)
        if session is None:
            return jsonify({"error": "Session not found"}), 404
        data = session.summary_dict()
        data["spawns"] = session.spawns.list_records()
        data["budget"] = session.budget.snapshot()
        data["goal_plan"] = (
            session.pending_goal.model_dump() if session.pending_goal else None
        )
        return jsonify(data)

    @app.get("/api/session/<session_id>/conversation")
    def get_session_conversation(session_id: str):
        session = orchestrator.get_session(session_id)
        if session is None:
            return jsonify({"session_id": session_id, "messages": []})
        return jsonify(
            {
                "session_id": session_id,
                "title": session.title,
                "messages": session.conversation_log,
                "tokens": session.token_stats.snapshot(),
            }
        )

    @app.delete("/api/session/<session_id>")
    def delete_session(session_id: str):
        deleted = orchestrator.delete_session(session_id)
        if not deleted:
            return jsonify({"error": "Session not found"}), 404
        return jsonify({"deleted": True, "session_id": session_id})
