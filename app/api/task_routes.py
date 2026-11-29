"""Task execution routes: blocking, SSE streaming, cancel, status, and HITL/clarify resume."""

from __future__ import annotations

import threading
import uuid

from flask import Flask, Response, jsonify, request, stream_with_context

from app.api.events import broker, stream_events
from app.api.state import (
    cancel_run,
    get_task_status,
    register_run,
    run_async,
    store_task,
    unregister_run,
)
from app.orchestrator import Orchestrator


def register_task_routes(app: Flask, orchestrator: Orchestrator) -> None:
    """Register /api/task* and /api/status/<session_id> endpoints."""

    @app.post("/api/task")
    def submit_task():
        data = request.get_json(silent=True) or {}
        task = str(data.get("task", "")).strip()
        if not task:
            return jsonify({"error": "Missing 'task' in request body."}), 400
        session_id = str(data.get("session_id") or f"sess_{uuid.uuid4().hex[:12]}")
        goal_decision = data.get("goal_decision")

        run = register_run(session_id, channel_id=f"sync_{session_id}")
        try:
            result = run_async(
                orchestrator.run(
                    task,
                    session_id=session_id,
                    cancel_event=run.cancel_event,
                    goal_decision=goal_decision,
                )
            )
            store_task(session_id, result)
            return jsonify(result)
        finally:
            unregister_run(session_id)

    @app.post("/api/task/stream")
    def submit_task_stream():
        data = request.get_json(silent=True) or {}
        task = str(data.get("task", "")).strip()
        if not task:
            return jsonify({"error": "Missing 'task' in request body."}), 400
        session_id = str(data.get("session_id") or f"sess_{uuid.uuid4().hex[:12]}")
        goal_decision = data.get("goal_decision")

        channel = broker.subscribe()
        run = register_run(session_id, channel_id=channel.channel_id)

        def _worker() -> None:
            def _progress(ev: dict) -> None:
                ev_type = ev.get("type", "message")
                broker.publish(channel.channel_id, ev_type, ev)

            try:
                result = run_async(
                    orchestrator.run(
                        task,
                        session_id=session_id,
                        progress_cb=_progress,
                        cancel_event=run.cancel_event,
                        goal_decision=goal_decision,
                    )
                )
            except Exception as exc:
                result = {
                    "status": "error",
                    "session_id": session_id,
                    "answer": f"Error: {exc}",
                    "error": str(exc),
                }
            finally:
                store_task(session_id, result)
                unregister_run(session_id)
                broker.publish(channel.channel_id, "done", {"result": result})

        threading.Thread(
            target=_worker, name=f"task-worker-{session_id}", daemon=True
        ).start()

        return Response(
            stream_with_context(stream_events(channel)),
            status=200,
            mimetype="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "X-Accel-Buffering": "no",
            },
        )

    @app.post("/api/task/cancel")
    def cancel_task():
        data = request.get_json(silent=True) or {}
        session_id = str(data.get("session_id", "")).strip()
        if not session_id:
            return jsonify({"error": "Missing 'session_id'."}), 400
        cancelled = cancel_run(session_id)
        return jsonify({"session_id": session_id, "cancelled": cancelled})

    @app.get("/api/status/<session_id>")
    def task_status(session_id: str):
        status = get_task_status(session_id)
        session = orchestrator.get_session(session_id)
        status["session"] = session.summary_dict() if session else None
        status["pending_hitl"] = orchestrator.hitl_gate.list_pending(session_id)
        status["pending_clarify"] = orchestrator.clarify_manager.list_pending(session_id)
        return jsonify(status)

    @app.post("/api/task/hitl")
    def resolve_hitl():
        data = request.get_json(silent=True) or {}
        req_id = str(data.get("request_id", "")).strip()
        approved = bool(data.get("approved", False))
        ok = orchestrator.hitl_gate.resolve(req_id, approved)
        return jsonify({"ok": ok, "request_id": req_id, "approved": approved})

    @app.post("/api/task/clarify")
    def resolve_clarify():
        data = request.get_json(silent=True) or {}
        q_id = str(data.get("question_id", "")).strip()
        answer = str(data.get("answer", "")).strip()
        ok = orchestrator.clarify_manager.submit_answer(q_id, answer)
        return jsonify({"ok": ok, "question_id": q_id})

    @app.post("/api/task/continue")
    def resolve_tool_limit():
        data = request.get_json(silent=True) or {}
        session_id = str(data.get("session_id", "")).strip()
        approve = bool(data.get("approve", True))
        session = orchestrator.get_session(session_id)
        if session is None:
            return jsonify({"error": "Session not found"}), 404
        ok = session.resume_tool_limit(approve)
        return jsonify({"ok": ok, "session_id": session_id, "approve": approve})
