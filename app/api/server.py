"""Flask application factory (`create_app`) and server entrypoint (`main`)."""

from __future__ import annotations

from pathlib import Path

from dotenv import load_dotenv
from flask import Flask, jsonify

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


def _register_health_route(app: Flask, orchestrator: Orchestrator) -> None:
    @app.get("/api/health")
    def health_check():
        ctx = get_platform_context(orchestrator.config)
        return jsonify({"status": "ok", **ctx})


def create_app(
    config: AppConfig | None = None,
    *,
    start_jobs: bool = True,
) -> Flask:
    """Create and configure the Flask application with all 13 route modules."""
    load_dotenv()

    app_dir = Path(__file__).resolve().parent.parent
    flask_app = Flask(
        __name__,
        template_folder=str(app_dir / "templates"),
        static_folder=str(app_dir / "static"),
    )
    flask_app.config["JSON_SORT_KEYS"] = False

    orchestrator = Orchestrator(config=config)
    scheduler = create_scheduler(orchestrator)

    # Registration order: UI routes first, health check last
    register_ui_routes(flask_app, orchestrator)
    register_task_routes(flask_app, orchestrator)
    register_session_routes(flask_app, orchestrator)
    register_agent_routes(flask_app, orchestrator)
    register_skill_routes(flask_app, orchestrator)
    register_config_routes(flask_app, orchestrator)
    register_directive_routes(flask_app, orchestrator)
    register_mcp_routes(flask_app, orchestrator)
    register_artifact_routes(flask_app, orchestrator)
    register_upload_routes(flask_app, orchestrator)
    register_workflow_template_routes(flask_app, orchestrator)
    register_schedule_routes(flask_app, scheduler)
    _register_health_route(flask_app, orchestrator)

    if start_jobs:
        cleanup_job = ArtifactCleanupJob(
            orchestrator.artifact_store,
            interval_minutes=orchestrator.config.app.artifact_cleanup_interval_minutes,
            retention_days=orchestrator.config.app.artifact_retention_days,
        )
        cleanup_job.start()
        scheduler.start()
        flask_app.extensions["cleanup_job"] = cleanup_job

    flask_app.extensions["orchestrator"] = orchestrator
    flask_app.extensions["scheduler"] = scheduler
    return flask_app


def main() -> None:
    """Run the Agent Fleet Foundry Flask server."""
    flask_app = create_app()
    orch: Orchestrator = flask_app.extensions["orchestrator"]
    flask_app.run(
        host=orch.config.app.host,
        port=orch.config.app.port,
        debug=False,
        threaded=True,
    )
