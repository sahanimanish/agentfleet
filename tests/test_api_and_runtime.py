"""Comprehensive test suite for Agent Fleet Foundry core modules and Flask API."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.agents.style_directives import list_directives, parse_task_directives
from app.agents.template_loader import AgentTemplateLoader
from app.api.server import create_app
from app.guardrails.budget import BudgetExceededError, BudgetTracker
from app.guardrails.tool_budget import ToolCallBudget
from app.models.config import AppConfig, BudgetsConfig
from app.tools.file_ops import ArtifactStore
from app.tools.skills_loader import SkillManager


@pytest.fixture()
def tmp_config(tmp_path: Path) -> AppConfig:
    agents_dir = tmp_path / "agents"
    skills_dir = tmp_path / "skills"
    workspace = tmp_path / "workspace"
    mcp_file = tmp_path / "servers" / "mcp_servers.json"

    loader = AgentTemplateLoader(agents_dir)
    loader.save_template(
        "coder",
        description="Writes code and builds dashboards",
        instruction="Write clean code.",
        tools=["read_file", "write_file"],
    )
    loader.save_template(
        "researcher",
        description="Researches files and data",
        instruction="Research thoroughly.",
        tools=["read_file", "list_files"],
    )

    skill_dir = skills_dir / "sample_skill"
    skill_dir.mkdir(parents=True)
    (skill_dir / "SKILL.md").write_text(
        "---\nname: sample_skill\ndescription: A sample skill\nenabled: true\n---\n\nFollow steps.\n",
        encoding="utf-8",
    )

    cfg = AppConfig()
    cfg.app.workspace_root = str(workspace)
    cfg.app.upload_dir = str(workspace / "uploads")
    cfg.paths.agents_dir = str(agents_dir)
    cfg.paths.skills_dir = str(skills_dir)
    cfg.paths.mcp_servers_file = str(mcp_file)
    return cfg


@pytest.fixture()
def client(tmp_config: AppConfig):
    flask_app = create_app(config=tmp_config, start_jobs=False)
    flask_app.config["TESTING"] = True
    with flask_app.test_client() as test_client:
        yield test_client


def test_parse_directives_styles_and_modes():
    parsed = parse_task_directives("/executive /brief Summarize Q3 results")
    assert parsed.mode == "chat"
    assert parsed.styles == ["executive", "brief"]
    assert parsed.clean_prompt == "Summarize Q3 results"

    expert = parse_task_directives("/expert sanctions reviewer: Check vendor X")
    assert expert.mode == "expert"
    assert expert.expert_role == "sanctions reviewer"
    assert expert.clean_prompt == "Check vendor X"

    goal = parse_task_directives("/goal Build report\nDone when:\n- PDF exists\n- Summary added")
    assert goal.mode == "goal"
    assert goal.done_when == ["PDF exists", "Summary added"]
    assert len(list_directives()) >= 15


def test_artifact_store_versioning_diff_and_restore(tmp_path: Path):
    store = ArtifactStore(tmp_path / "ws")
    store.write_text("outputs/notes.md", "line 1\n")
    store.write_text("outputs/notes.md", "line 1\nline 2\n")

    versions = store.list_versions("outputs/notes.md")
    assert len(versions) == 2

    diff = store.diff_versions("outputs/notes.md", v1=1)
    assert "+line 2" in diff["diff"]

    store.restore_version("outputs/notes.md", 1)
    assert store.read_text("outputs/notes.md") == "line 1\n"


def test_budget_and_tool_call_guardrails():
    tracker = BudgetTracker(BudgetsConfig(max_agents=2, max_depth=2, max_tokens_per_run=100))
    tracker.check_spawn(1)
    tracker.check_spawn(2)
    with pytest.raises(BudgetExceededError):
        tracker.check_spawn(1)

    with pytest.raises(BudgetExceededError):
        tracker.record_usage("gemini-2.5-flash", 80, 30)

    tb = ToolCallBudget(limit=2)
    assert tb.increment_and_check()[0] is False
    assert tb.increment_and_check()[0] is False
    assert tb.increment_and_check()[0] is True
    tb.grant_more(2)
    assert tb.increment_and_check()[0] is False


def test_ui_and_health_routes(client):
    for path in ["/", "/chat", "/sessions", "/artifacts", "/workflows", "/schedules", "/agents", "/skills", "/mcp", "/config"]:
        res = client.get(path)
        assert res.status_code == 200, f"UI page {path} failed"

    health = client.get("/api/health").get_json()
    assert health["status"] == "ok"
    assert health["provider"] == "gemini_api"


def test_agent_skill_mcp_config_routes(client):
    # Agents
    agents = client.get("/api/agents").get_json()["agents"]
    assert len(agents) == 2

    res = client.post("/api/agent/coder/toggle", json={"enabled": False})
    assert res.status_code == 200
    assert res.get_json()["enabled"] is False

    res = client.post("/api/agent/coder/model", json={"model": "gemini-2.5-pro"})
    assert res.status_code == 200
    assert res.get_json()["model"] == "gemini-2.5-pro"

    # Skills
    skills = client.get("/api/skills").get_json()["skills"]
    assert len(skills) == 1
    assert client.get("/api/skill/sample_skill").status_code == 200
    assert client.post("/api/skill/sample_skill/toggle", json={"enabled": False}).get_json()["enabled"] is False

    # MCP servers
    res = client.post(
        "/api/mcp/servers",
        json={"name": "test-mcp", "transport": "stdio", "command": "echo", "enabled": True},
    )
    assert res.status_code == 201
    assert client.post("/api/agent/coder/mcp", json={"servers": ["test-mcp"]}).get_json()["mcp_servers"] == ["test-mcp"]
    assert client.post("/api/mcp/servers/test-mcp/toggle").status_code == 200
    assert client.delete("/api/mcp/servers/test-mcp").status_code == 200

    # Config endpoints
    assert client.post("/api/config/model", json={"model": "gemini-2.5-pro"}).status_code == 200
    assert client.post("/api/config/swarm", json={"enabled": False, "max_parallel_agents": 8}).status_code == 200
    assert client.post("/api/config/goal", json={"max_rounds": 3, "require_approval": False}).status_code == 200
    assert client.post(
        "/api/config/compaction",
        json={"summarize_every_n_turns": 7, "overlap_turns": 2, "token_threshold": 150000, "recent_events_verbatim": 15},
    ).status_code == 200
    cfg = client.get("/api/config").get_json()
    assert cfg["llm"]["model"] == "gemini-2.5-pro"
    assert cfg["features"]["swarm"]["max_parallel_agents"] == 8
    assert cfg["features"]["goal"]["max_rounds"] == 3
    assert cfg["features"]["compaction"]["summarize_every_n_turns"] == 7
    assert cfg["features"]["compaction"]["recent_events_verbatim"] == 15


def test_workflow_schedule_artifact_upload_routes(client):
    # Inline HTML artifact + preview + versions
    res = client.post(
        "/api/artifacts/inline-html",
        json={"title": "KPI Card", "html": "<div>$284,500</div>", "path": "outputs/kpi.html"},
    )
    assert res.status_code == 201
    assert client.get("/api/artifacts").get_json()["artifacts"]
    preview = client.get("/api/artifacts/preview/outputs/kpi.html").get_json()
    assert preview["kind"] == "html"
    assert client.get("/api/files/outputs/kpi.html").status_code == 200

    # Workflow template CRUD + run prompt
    wf = client.post(
        "/api/workflow-templates",
        json={
            "name": "market_brief",
            "mode": "workflow",
            "prompt_template": "/workflow Analyze {{company}} for {{quarter}}",
        },
    )
    assert wf.status_code == 201
    assert wf.get_json()["template"]["inputs"] == ["company", "quarter"]
    rendered = client.post(
        "/api/workflow-templates/market_brief/run-prompt",
        json={"inputs": {"company": "ACME", "quarter": "Q4"}},
    ).get_json()
    assert "ACME" in rendered["prompt"] and "Q4" in rendered["prompt"]

    # Schedule CRUD
    sc = client.post(
        "/api/schedules",
        json={"name": "Daily Digest", "prompt": "Summarize outputs", "cadence": "daily"},
    )
    assert sc.status_code == 201
    sid = sc.get_json()["schedule"]["id"]
    assert client.post(f"/api/schedules/{sid}/enabled", json={"enabled": False}).get_json()["schedule"]["enabled"] is False
    assert client.delete(f"/api/schedules/{sid}").status_code == 200


def test_task_stream_and_session_lifecycle(client, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)

    # Without API key, /api/task/stream cleanly emits SSE error + done and records session
    resp = client.post(
        "/api/task/stream",
        json={"task": "Hello fleet", "session_id": "test_sess_1"},
    )
    assert resp.status_code == 200
    body = resp.get_data(as_text=True)
    assert "event: done" in body

    conv = client.get("/api/session/test_sess_1/conversation").get_json()
    assert len(conv["messages"]) == 2
    assert client.delete("/api/session/test_sess_1").status_code == 200


def test_execute_python_workspace_and_artifact_serving(client, tmp_config: AppConfig):
    from app.tools.document_extract import extract_text
    from app.tools.python_runner import build_python_tools
    from app.tools.shell_tool import build_shell_tools

    orch = client.application.extensions["orchestrator"]
    emitted: list[dict] = []
    py_tools = build_python_tools(
        orch.artifact_store,
        emit_artifact=lambda m: emitted.append(m),
    )
    res = py_tools["execute_python"](
        "Create a workspace report file",
        "from pathlib import Path\n"
        "Path('outputs/report.txt').write_text('hello from world', encoding='utf-8')\n"
        "print('generated ok')\n",
    )
    assert res["status"] == "ok"
    assert res["script_id"].startswith("py_")
    assert "generated ok" in res["stdout"]
    assert "outputs/report.txt" in res["artifacts_written"]
    assert len(emitted) == 1
    assert emitted[0]["serve_url"] == "/api/files/outputs/report.txt"

    # Test fix_python patching via script_id
    fix_res = py_tools["fix_python"](
        "Update greeting in workspace report",
        res["script_id"],
        [{"old": "hello from world", "new": "hello from workspace"}],
    )
    assert fix_res["status"] == "ok"
    assert extract_text("outputs/report.txt", orch.workspace_path) == "hello from workspace"

    served = client.get("/api/files/outputs/report.txt")
    assert served.status_code == 200
    assert served.get_data(as_text=True) == "hello from workspace"

    # Test run_shell inside workspace
    sh_tools = build_shell_tools(orch.artifact_store)
    sh_res = sh_tools["run_shell"]("Check workspace files", "echo shell_ok")
    assert sh_res["status"] == "ok"
    assert "shell_ok" in sh_res["stdout"]


def test_coordinator_exposes_create_and_run_agent_and_execute_python(client):
    from app.agents.coordinator import _filter_out_agent_attached_toolsets
    from app.agents.dynamic import (
        create_and_run_agent_tool,
        readable_agent_name,
        run_swarm_tool,
        worker_model_choice,
    )
    from app.agents.template_loader import resolve_tools_for_template
    from app.agents.workflow import run_workflow_tool

    orch = client.application.extensions["orchestrator"]
    session = orch.get_or_create_session("tool_check_sess")
    session._ensure_coordinator()
    tool_names = [
        getattr(t, "name", getattr(t, "__name__", str(t)))
        for t in session._coordinator.tools
    ]
    assert "run_coder_agent" in tool_names
    assert "run_researcher_agent" in tool_names
    assert "create_and_run_agent" in tool_names
    assert "run_swarm" in tool_names
    assert "run_workflow" in tool_names
    assert "execute_python" in tool_names
    assert "fix_python" in tool_names
    assert "run_shell" in tool_names
    assert "render_inline_html" in tool_names
    assert getattr(create_and_run_agent_tool, "_is_delegation", False) is True
    assert getattr(run_swarm_tool, "_is_delegation", False) is True
    assert getattr(run_workflow_tool, "_is_delegation", False) is True

    # Verify MCP toolset isolation for sub-agent-attached MCP servers
    class _DummyToolset:
        def __init__(self, name: str):
            self.name = name

    orch.mcp_manager.add_or_update_server({"name": "sub_only_mcp", "transport": "stdio", "command": "echo"})
    orch.mcp_manager.add_or_update_server({"name": "shared_mcp", "transport": "stdio", "command": "echo"})
    orch.mcp_manager.set_agent_mcp("coder", ["sub_only_mcp"])
    filtered = _filter_out_agent_attached_toolsets(
        [_DummyToolset("sub_only_mcp"), _DummyToolset("shared_mcp")],
        mcp_manager=orch.mcp_manager,
        template_names=["coder", "researcher"],
    )
    assert [t.name for t in filtered] == ["shared_mcp"]

    # Verify readable_agent_name deduplication & identifier safety
    taken: set[str] = set()
    assert readable_agent_name("123 Risk Analyst!", taken) == "agent_123_risk_analyst"
    assert readable_agent_name("Risk Analyst", taken) == "risk_analyst"
    assert readable_agent_name("Risk Analyst", taken) == "risk_analyst_2"

    # Verify worker_model_choice tiers and allowed_models constraint
    assert worker_model_choice(session, "simple").model == "gemini-2.5-flash-lite"
    assert worker_model_choice(session, "complex").model == "gemini-2.5-pro"
    assert worker_model_choice(session, "").model == "gemini-2.5-flash"

    # Verify template-style tool resolution (None -> no tools, categories -> expanded tools)
    assert resolve_tools_for_template(None, session.tool_registry) == []
    resolved = resolve_tools_for_template(["file_ops", "code_execution", "shell"], session.tool_registry)
    resolved_names = {fn.__name__ for fn in resolved}
    assert {"read_file", "write_file", "append_file", "execute_python", "fix_python", "run_shell"}.issubset(resolved_names)

