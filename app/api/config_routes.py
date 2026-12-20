"""Runtime configuration endpoints (/api/config/*) with coordinator invalidation."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from fastapi import APIRouter, FastAPI, Request
from fastapi.responses import JSONResponse

from app.orchestrator import Orchestrator


async def _json_body(request: Request) -> dict[str, Any]:
    try:
        data = await request.json()
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def register_config_routes(app: FastAPI, orchestrator: Orchestrator) -> None:
    """Register all /api/config/* endpoints."""
    router = APIRouter(tags=["config"])

    @router.get("/api/config")
    def get_config() -> Any:
        return orchestrator.config.to_public_dict()

    @router.post("/api/config/api-key")
    async def set_api_key(request: Request) -> Any:
        data = await _json_body(request)
        api_key = str(data.get("api_key", "")).strip()
        if not api_key:
            return JSONResponse({"error": "Missing 'api_key'."}, status_code=400)
        os.environ["GEMINI_API_KEY"] = api_key
        os.environ["GOOGLE_API_KEY"] = api_key
        if data.get("persist_env"):
            env_path = Path(".env")
            lines = (
                env_path.read_text(encoding="utf-8").splitlines()
                if env_path.exists()
                else []
            )
            filtered = [
                ln
                for ln in lines
                if not ln.startswith("GEMINI_API_KEY=")
                and not ln.startswith("GOOGLE_API_KEY=")
            ]
            filtered.append(f"GEMINI_API_KEY={api_key}")
            env_path.write_text("\n".join(filtered) + "\n", encoding="utf-8")
        orchestrator.invalidate_all_sessions()
        return {"api_key_configured": orchestrator.config.has_api_key()}

    @router.post("/api/config/model")
    async def set_model(request: Request) -> Any:
        data = await _json_body(request)
        model = str(data.get("model", "")).strip()
        if not model:
            return JSONResponse({"error": "Missing 'model'."}, status_code=400)
        orchestrator.config.llm.model = model
        if model not in orchestrator.config.llm.available_models:
            orchestrator.config.llm.available_models.append(model)
        orchestrator.invalidate_all_sessions()
        return {"model": model, "config": orchestrator.config.to_public_dict()}

    @router.post("/api/config/worker")
    async def set_worker_config(request: Request) -> Any:
        data = await _json_body(request)
        worker = orchestrator.config.llm.worker
        if "model" in data:
            worker.model = str(data["model"]).strip()
        if "thinking_level" in data:
            worker.thinking_level = str(data["thinking_level"]).strip()
        if "thinking_budget" in data:
            val = data["thinking_budget"]
            worker.thinking_budget = int(val) if val not in (None, "") else None
        orchestrator.invalidate_all_sessions()
        return {"worker": worker.model_dump()}

    @router.post("/api/config/thinking")
    async def set_thinking_config(request: Request) -> Any:
        data = await _json_body(request)
        thinking = orchestrator.config.llm.thinking
        if "include_thoughts" in data:
            thinking.include_thoughts = bool(data["include_thoughts"])
        if "level" in data:
            thinking.level = str(data["level"]).strip()
        if "budget" in data:
            val = data["budget"]
            thinking.budget = int(val) if val not in (None, "") else None
        orchestrator.invalidate_all_sessions()
        return {"thinking": thinking.model_dump()}

    @router.post("/api/config/tool-call-limit")
    async def set_tool_call_limit(request: Request) -> Any:
        data = await _json_body(request)
        limit = int(data.get("max_tool_calls_per_turn", 20))
        orchestrator.config.budgets.max_tool_calls_per_turn = max(0, limit)
        orchestrator.invalidate_all_sessions()
        return {"max_tool_calls_per_turn": orchestrator.config.budgets.max_tool_calls_per_turn}

    @router.post("/api/config/swarm")
    async def set_swarm_config(request: Request) -> Any:
        data = await _json_body(request)
        sw = orchestrator.config.features.swarm
        if "enabled" in data:
            sw.enabled = bool(data["enabled"])
        if "max_parallel_agents" in data:
            sw.max_parallel_agents = max(1, min(100, int(data["max_parallel_agents"])))
        orchestrator.invalidate_all_sessions()
        return {"swarm": sw.model_dump()}

    @router.post("/api/config/workflow")
    async def set_workflow_config(request: Request) -> Any:
        data = await _json_body(request)
        wf = orchestrator.config.features.workflow
        if "enabled" in data:
            wf.enabled = bool(data["enabled"])
        if "max_parallel_agents" in data:
            wf.max_parallel_agents = max(1, min(100, int(data["max_parallel_agents"])))
        orchestrator.invalidate_all_sessions()
        return {"workflow": wf.model_dump()}

    @router.post("/api/config/expert")
    async def set_expert_config(request: Request) -> Any:
        data = await _json_body(request)
        if "enabled" in data:
            orchestrator.config.features.expert.enabled = bool(data["enabled"])
        orchestrator.invalidate_all_sessions()
        return {"expert": orchestrator.config.features.expert.model_dump()}

    @router.post("/api/config/clarify")
    async def set_clarify_config(request: Request) -> Any:
        data = await _json_body(request)
        if "enabled" in data:
            orchestrator.config.features.clarify.enabled = bool(data["enabled"])
        orchestrator.invalidate_all_sessions()
        return {"clarify": orchestrator.config.features.clarify.model_dump()}

    @router.post("/api/config/goal")
    async def set_goal_config(request: Request) -> Any:
        data = await _json_body(request)
        gl = orchestrator.config.features.goal
        if "enabled" in data:
            gl.enabled = bool(data["enabled"])
        if "max_rounds" in data:
            gl.max_rounds = max(1, min(10, int(data["max_rounds"])))
        if "require_approval" in data:
            gl.require_approval = bool(data["require_approval"])
        orchestrator.invalidate_all_sessions()
        return {"goal": gl.model_dump()}

    @router.post("/api/config/compaction")
    async def set_compaction_config(request: Request) -> Any:
        data = await _json_body(request)
        cp = orchestrator.config.features.compaction
        if "enabled" in data:
            cp.enabled = bool(data["enabled"])
        if "max_history_events" in data:
            cp.max_history_events = max(10, int(data["max_history_events"]))
        if "keep_recent_events" in data:
            cp.keep_recent_events = max(4, int(data["keep_recent_events"]))
        orchestrator.invalidate_all_sessions()
        return {"compaction": cp.model_dump()}

    @router.post("/api/config/features")
    async def set_features_bulk(request: Request) -> Any:
        data = await _json_body(request)
        features = orchestrator.config.features
        for key in ("clarify", "compaction", "swarm", "workflow", "expert", "goal", "hitl", "scheduler"):
            if key in data and isinstance(data[key], dict):
                sub = getattr(features, key)
                for field_name, val in data[key].items():
                    if hasattr(sub, field_name):
                        setattr(sub, field_name, val)
        if "budgets" in data and isinstance(data["budgets"], dict):
            for field_name, val in data["budgets"].items():
                if hasattr(orchestrator.config.budgets, field_name):
                    setattr(orchestrator.config.budgets, field_name, val)
        orchestrator.invalidate_all_sessions()
        return {"config": orchestrator.config.to_public_dict()}

    app.include_router(router)
