"""Runtime configuration endpoints (/api/config/*) with coordinator invalidation."""

from __future__ import annotations

import os
from pathlib import Path

from flask import Flask, jsonify, request

from app.orchestrator import Orchestrator


def register_config_routes(app: Flask, orchestrator: Orchestrator) -> None:
    """Register all /api/config/* endpoints."""

    @app.get("/api/config")
    def get_config():
        return jsonify(orchestrator.config.to_public_dict())

    @app.post("/api/config/api-key")
    def set_api_key():
        data = request.get_json(silent=True) or {}
        api_key = str(data.get("api_key", "")).strip()
        if not api_key:
            return jsonify({"error": "Missing 'api_key'."}), 400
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
        return jsonify({"api_key_configured": orchestrator.config.has_api_key()})

    @app.post("/api/config/model")
    def set_model():
        data = request.get_json(silent=True) or {}
        model = str(data.get("model", "")).strip()
        if not model:
            return jsonify({"error": "Missing 'model'."}), 400
        orchestrator.config.llm.model = model
        if model not in orchestrator.config.llm.available_models:
            orchestrator.config.llm.available_models.append(model)
        orchestrator.invalidate_all_sessions()
        return jsonify({"model": model, "config": orchestrator.config.to_public_dict()})

    @app.post("/api/config/worker")
    def set_worker_config():
        data = request.get_json(silent=True) or {}
        worker = orchestrator.config.llm.worker
        if "model" in data:
            worker.model = str(data["model"]).strip()
        if "thinking_level" in data:
            worker.thinking_level = str(data["thinking_level"]).strip()
        if "thinking_budget" in data:
            val = data["thinking_budget"]
            worker.thinking_budget = int(val) if val not in (None, "") else None
        orchestrator.invalidate_all_sessions()
        return jsonify({"worker": worker.model_dump()})

    @app.post("/api/config/thinking")
    def set_thinking_config():
        data = request.get_json(silent=True) or {}
        thinking = orchestrator.config.llm.thinking
        if "include_thoughts" in data:
            thinking.include_thoughts = bool(data["include_thoughts"])
        if "level" in data:
            thinking.level = str(data["level"]).strip()
        if "budget" in data:
            val = data["budget"]
            thinking.budget = int(val) if val not in (None, "") else None
        orchestrator.invalidate_all_sessions()
        return jsonify({"thinking": thinking.model_dump()})

    @app.post("/api/config/tool-call-limit")
    def set_tool_call_limit():
        data = request.get_json(silent=True) or {}
        limit = int(data.get("max_tool_calls_per_turn", 20))
        orchestrator.config.budgets.max_tool_calls_per_turn = max(0, limit)
        orchestrator.invalidate_all_sessions()
        return jsonify({"max_tool_calls_per_turn": orchestrator.config.budgets.max_tool_calls_per_turn})

    @app.post("/api/config/swarm")
    def set_swarm_config():
        data = request.get_json(silent=True) or {}
        sw = orchestrator.config.features.swarm
        if "enabled" in data:
            sw.enabled = bool(data["enabled"])
        if "max_parallel_agents" in data:
            sw.max_parallel_agents = max(1, min(100, int(data["max_parallel_agents"])))
        orchestrator.invalidate_all_sessions()
        return jsonify({"swarm": sw.model_dump()})

    @app.post("/api/config/workflow")
    def set_workflow_config():
        data = request.get_json(silent=True) or {}
        wf = orchestrator.config.features.workflow
        if "enabled" in data:
            wf.enabled = bool(data["enabled"])
        if "max_parallel_agents" in data:
            wf.max_parallel_agents = max(1, min(100, int(data["max_parallel_agents"])))
        orchestrator.invalidate_all_sessions()
        return jsonify({"workflow": wf.model_dump()})

    @app.post("/api/config/expert")
    def set_expert_config():
        data = request.get_json(silent=True) or {}
        if "enabled" in data:
            orchestrator.config.features.expert.enabled = bool(data["enabled"])
        orchestrator.invalidate_all_sessions()
        return jsonify({"expert": orchestrator.config.features.expert.model_dump()})

    @app.post("/api/config/clarify")
    def set_clarify_config():
        data = request.get_json(silent=True) or {}
        if "enabled" in data:
            orchestrator.config.features.clarify.enabled = bool(data["enabled"])
        orchestrator.invalidate_all_sessions()
        return jsonify({"clarify": orchestrator.config.features.clarify.model_dump()})

    @app.post("/api/config/goal")
    def set_goal_config():
        data = request.get_json(silent=True) or {}
        gl = orchestrator.config.features.goal
        if "enabled" in data:
            gl.enabled = bool(data["enabled"])
        if "max_rounds" in data:
            gl.max_rounds = max(1, min(10, int(data["max_rounds"])))
        if "require_approval" in data:
            gl.require_approval = bool(data["require_approval"])
        orchestrator.invalidate_all_sessions()
        return jsonify({"goal": gl.model_dump()})

    @app.post("/api/config/compaction")
    def set_compaction_config():
        data = request.get_json(silent=True) or {}
        cp = orchestrator.config.features.compaction
        if "enabled" in data:
            cp.enabled = bool(data["enabled"])
        if "summarize_every_n_turns" in data:
            cp.summarize_every_n_turns = max(1, int(data["summarize_every_n_turns"]))
        if "overlap_turns" in data:
            cp.overlap_turns = max(0, int(data["overlap_turns"]))
        if "token_threshold" in data:
            cp.token_threshold = max(1000, int(data["token_threshold"]))
        if "recent_events_verbatim" in data:
            cp.recent_events_verbatim = max(2, int(data["recent_events_verbatim"]))
            cp.keep_recent_events = cp.recent_events_verbatim
        if "max_history_events" in data:
            cp.max_history_events = max(10, int(data["max_history_events"]))
        if "keep_recent_events" in data:
            cp.keep_recent_events = max(4, int(data["keep_recent_events"]))
        orchestrator.invalidate_all_sessions()
        return jsonify({"compaction": cp.model_dump()})

    @app.post("/api/config/features")
    def set_features_bulk():
        data = request.get_json(silent=True) or {}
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
        return jsonify({"config": orchestrator.config.to_public_dict()})
