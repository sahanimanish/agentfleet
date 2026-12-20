"""FastAPI application factory (`create_app`) and Uvicorn entrypoint (`main`)."""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import uvicorn
from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api._platform_context import get_platform_context
from app.api.agent_routes import register_agent_routes
from app.api.artifact_routes import register_artifact_routes
from app.api.config_routes import register_config_routes
from app.api.directive_routes import register_directive_routes
from app.api.mcp_routes import register_mcp_routes
from app.api.schedule_routes import register_schedule_routes
from app.api.session_routes import register_session_routes
from app.api.skill_routes import register_skill_routes
from app.api.task_routes import register_task_routes
from app.api.ui_routes import register_ui_routes
from app.api.upload_routes import register_upload_routes
from app.api.workflow_template_routes import register_workflow_template_routes
from app.jobs.artifact_cleanup import ArtifactCleanupJob
from app.jobs.scheduler import create_scheduler
from app.models.config import AppConfig
from app.orchestrator import Orchestrator


def _register_health_route(app: FastAPI, orchestrator: Orchestrator) -> None:
    @app.get("/api/health", tags=["system"])
    def health_check() -> dict[str, Any]:
        ctx = get_platform_context(orchestrator.config)
        return {"status": "ok", **ctx}


def create_app(
    config: AppConfig | None = None,
    *,
    start_jobs: bool = True,
) -> FastAPI:
    """Create and configure the FastAPI application with all API and SPA routes."""
    project_env = Path(__file__).resolve().parent.parent.parent / ".env"
    if project_env.exists():
        load_dotenv(dotenv_path=project_env, override=False)
    load_dotenv(override=False)

    orchestrator = Orchestrator(config=config)
    scheduler = create_scheduler(orchestrator)
    cleanup_job: ArtifactCleanupJob | None = None

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        nonlocal cleanup_job
        if start_jobs:
            cleanup_job = ArtifactCleanupJob(
                orchestrator.artifact_store,
                interval_minutes=orchestrator.config.app.artifact_cleanup_interval_minutes,
                retention_days=orchestrator.config.app.artifact_retention_days,
            )
            cleanup_job.start()
            scheduler.start()
            _app.state.cleanup_job = cleanup_job
        yield
        if start_jobs:
            try:
                scheduler.stop()
            except Exception:
                pass
            if cleanup_job is not None:
                try:
                    cleanup_job.stop()
                except Exception:
                    pass

    api_app = FastAPI(
        title=orchestrator.config.app.name,
        description="Modular Multi-Agent Orchestrator Platform powered by Google ADK, Gemini API, and FastAPI",
        version="0.2.0",
        lifespan=lifespan,
    )

    # Allow local Vite dev server during development
    api_app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://localhost:3000",
            "http://127.0.0.1:3000",
        ],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Attach shared runtime objects for routes and tests
    api_app.state.orchestrator = orchestrator
    api_app.state.scheduler = scheduler

    # Registration order: API routes first, health check, then SPA UI routes
    register_task_routes(api_app, orchestrator)
    register_session_routes(api_app, orchestrator)
    register_agent_routes(api_app, orchestrator)
    register_skill_routes(api_app, orchestrator)
    register_config_routes(api_app, orchestrator)
    register_directive_routes(api_app, orchestrator)
    register_mcp_routes(api_app, orchestrator)
    register_artifact_routes(api_app, orchestrator)
    register_upload_routes(api_app, orchestrator)
    register_workflow_template_routes(api_app, orchestrator)
    register_schedule_routes(api_app, scheduler)
    _register_health_route(api_app, orchestrator)
    register_ui_routes(api_app, orchestrator)

    return api_app


def main() -> None:
    """Run the Agent Fleet Foundry FastAPI server via Uvicorn."""
    api_app = create_app()
    orch: Orchestrator = api_app.state.orchestrator
    uvicorn.run(
        api_app,
        host=orch.config.app.host,
        port=orch.config.app.port,
        log_level="info",
    )
