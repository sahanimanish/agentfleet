"""Task execution routes: blocking, SSE streaming, cancel, status, and HITL/clarify resume."""

from __future__ import annotations

import threading
import uuid
from typing import Any

from fastapi import APIRouter, FastAPI, Request
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel

from app.api.events import async_stream_events, broker
from app.api.rate_limit import task_rate_limiter
from app.api.state import (
    cancel_run,
    get_task_status,
    register_run,
    run_async,
    store_task,
    unregister_run,
)
from app.orchestrator import Orchestrator


class TaskSubmitRequest(BaseModel):
    task: str = ""
    session_id: str | None = None
    goal_decision: str | None = None


class TaskCancelRequest(BaseModel):
    session_id: str = ""


class HitlResolveRequest(BaseModel):
    request_id: str = ""
    approved: bool = False


class ClarifyResolveRequest(BaseModel):
    question_id: str = ""
    answer: str = ""


class ToolLimitContinueRequest(BaseModel):
    session_id: str = ""
    approve: bool = True


def register_task_routes(app: FastAPI, orchestrator: Orchestrator) -> None:
    """Register /api/task* and /api/status/{session_id} endpoints."""
    router = APIRouter(tags=["tasks"])

    @router.post("/api/task")
    def submit_task(body: TaskSubmitRequest, request: Request) -> Any:
        client_ip = request.client.host if request.client else "local"
        allowed, retry_after = task_rate_limiter.check(client_ip)
        if not allowed:
            return JSONResponse(
                {"error": "Rate limit exceeded. Please retry shortly."},
                status_code=429,
                headers={"Retry-After": str(retry_after)},
            )
        task = body.task.strip()
        if not task:
            return JSONResponse({"error": "Missing 'task' in request body."}, status_code=400)
        session_id = body.session_id or f"sess_{uuid.uuid4().hex[:12]}"

        run = register_run(session_id, channel_id=f"sync_{session_id}")
        try:
            result = run_async(
                orchestrator.run(
                    task,
                    session_id=session_id,
                    cancel_event=run.cancel_event,
                    goal_decision=body.goal_decision,
                )
            )
            store_task(session_id, result)
            return result
        finally:
            unregister_run(session_id)

    @router.post("/api/task/stream")
    async def submit_task_stream(body: TaskSubmitRequest, request: Request) -> Any:
        client_ip = request.client.host if request.client else "local"
        allowed, retry_after = task_rate_limiter.check(client_ip)
        if not allowed:
            return JSONResponse(
                {"error": "Rate limit exceeded. Please retry shortly."},
                status_code=429,
                headers={"Retry-After": str(retry_after)},
            )
        task = body.task.strip()
        if not task:
            return JSONResponse({"error": "Missing 'task' in request body."}, status_code=400)
        session_id = body.session_id or f"sess_{uuid.uuid4().hex[:12]}"
        goal_decision = body.goal_decision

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

        return StreamingResponse(
            async_stream_events(channel),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "X-Accel-Buffering": "no",
            },
        )

    @router.post("/api/task/cancel")
    def cancel_task(body: TaskCancelRequest) -> Any:
        session_id = body.session_id.strip()
        if not session_id:
            return JSONResponse({"error": "Missing 'session_id'."}, status_code=400)
        cancelled = cancel_run(session_id)
        return {"session_id": session_id, "cancelled": cancelled}

    @router.get("/api/status/{session_id}")
    def task_status(session_id: str) -> Any:
        status = get_task_status(session_id)
        session = orchestrator.get_session(session_id)
        status["session"] = session.summary_dict() if session else None
        status["pending_hitl"] = orchestrator.hitl_gate.list_pending(session_id)
        status["pending_clarify"] = orchestrator.clarify_manager.list_pending(session_id)
        return status

    @router.post("/api/task/hitl")
    def resolve_hitl(body: HitlResolveRequest) -> Any:
        req_id = body.request_id.strip()
        ok = orchestrator.hitl_gate.resolve(req_id, body.approved)
        return {"ok": ok, "request_id": req_id, "approved": body.approved}

    @router.post("/api/task/clarify")
    def resolve_clarify(body: ClarifyResolveRequest) -> Any:
        q_id = body.question_id.strip()
        ok = orchestrator.clarify_manager.submit_answer(q_id, body.answer.strip())
        return {"ok": ok, "question_id": q_id}

    @router.post("/api/task/continue")
    def resolve_tool_limit(body: ToolLimitContinueRequest) -> Any:
        session_id = body.session_id.strip()
        session = orchestrator.get_session(session_id)
        if session is None:
            return JSONResponse({"error": "Session not found"}, status_code=404)
        ok = session.resume_tool_limit(body.approve)
        return {"ok": ok, "session_id": session_id, "approve": body.approve}

    app.include_router(router)
