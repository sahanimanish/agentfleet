"""UI page routes rendering Jinja templates with shared navigation context."""

from __future__ import annotations

from flask import Flask, render_template

from app.orchestrator import Orchestrator


def _nav_context(orchestrator: Orchestrator, active_page: str) -> dict:
    agents = orchestrator.template_loader.list_templates()
    skills = orchestrator.skill_manager.list_skills()
    return {
        "active_page": active_page,
        "app_name": orchestrator.config.app.name,
        "assistant_name": orchestrator.config.app.assistant_name,
        "agent_count": len(agents),
        "skill_count": len(skills),
        "config": orchestrator.config.to_public_dict(),
    }


def register_ui_routes(app: Flask, orchestrator: Orchestrator) -> None:
    """Register all HTML UI page routes."""

    @app.get("/")
    @app.get("/chat")
    def page_chat():
        return render_template("chat.html", **_nav_context(orchestrator, "chat"))

    @app.get("/sessions")
    def page_sessions():
        return render_template("sessions.html", **_nav_context(orchestrator, "sessions"))

    @app.get("/artifacts")
    def page_artifacts():
        return render_template("artifacts.html", **_nav_context(orchestrator, "artifacts"))

    @app.get("/workflows")
    def page_workflows():
        return render_template("workflows.html", **_nav_context(orchestrator, "workflows"))

    @app.get("/schedules")
    def page_schedules():
        return render_template("schedules.html", **_nav_context(orchestrator, "schedules"))

    @app.get("/agents")
    def page_agents():
        return render_template("agents.html", **_nav_context(orchestrator, "agents"))

    @app.get("/skills")
    def page_skills():
        return render_template("skills.html", **_nav_context(orchestrator, "skills"))

    @app.get("/mcp")
    def page_mcp():
        return render_template("mcp.html", **_nav_context(orchestrator, "mcp"))

    @app.get("/config")
    def page_config():
        return render_template("config.html", **_nav_context(orchestrator, "config"))
