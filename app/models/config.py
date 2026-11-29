"""Pydantic configuration models and YAML loader for Agent Fleet Foundry."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field


class AppSettings(BaseModel):
    """Top-level web app and workspace settings."""

    name: str = "AgentFleetFoundry"
    assistant_name: str = "AgentFleet Assistant"
    host: str = "127.0.0.1"
    port: int = 5000
    workspace_root: str = "./workspace"
    upload_dir: str = "./workspace/uploads"
    artifact_cleanup_interval_minutes: int = 60
    artifact_retention_days: int = 30


class ThinkingConfig(BaseModel):
    """Thinking / reasoning configuration for the coordinator model."""

    include_thoughts: bool = True
    level: str = ""  # minimal / low / medium / high
    budget: int | None = None


class WorkerConfig(BaseModel):
    """Model and thinking overrides for worker/sub-agent runs."""

    model: str = "gemini-2.5-flash"
    thinking_level: str = ""
    thinking_budget: int | None = None


class ModelChoice(BaseModel):
    """Resolved model and thinking settings for a runtime agent."""

    model: str = "gemini-2.5-flash"
    thinking_level: str = ""
    thinking_budget: int | None = None


class LlmConfig(BaseModel):
    """LLM provider and model selection (Gemini API key by default)."""

    provider: str = "gemini_api"
    model: str = "gemini-2.5-flash"
    available_models: list[str] = Field(
        default_factory=lambda: [
            "gemini-2.5-flash",
            "gemini-2.5-pro",
            "gemini-2.5-flash-lite",
            "gemini-2.0-flash",
        ]
    )
    thinking: ThinkingConfig = Field(default_factory=ThinkingConfig)
    worker: WorkerConfig = Field(default_factory=WorkerConfig)
    worker_tiers: dict[str, str] = Field(
        default_factory=lambda: {
            "simple": "gemini-2.5-flash-lite",
            "complex": "gemini-2.5-pro",
        }
    )

    @property
    def allowed_models(self) -> list[str]:
        return self.available_models


class BudgetsConfig(BaseModel):
    """Execution guardrails and cost/token/tool-call limits."""

    max_agents: int = 10
    max_depth: int = 3
    max_tokens_per_run: int = 500_000
    max_cost_per_run_usd: float = 5.0
    max_tool_calls_per_turn: int = 20


class ClarifyConfig(BaseModel):
    enabled: bool = True


class CompactionConfig(BaseModel):
    enabled: bool = True
    summarize_every_n_turns: int = 5
    overlap_turns: int = 1
    token_threshold: int = 200_000
    recent_events_verbatim: int = 20
    max_history_events: int = 40
    keep_recent_events: int = 20


class SwarmConfig(BaseModel):
    enabled: bool = True
    max_parallel_agents: int = 20


class WorkflowConfig(BaseModel):
    enabled: bool = True
    max_parallel_agents: int = 20


class ExpertConfig(BaseModel):
    enabled: bool = True


class GoalConfig(BaseModel):
    enabled: bool = True
    max_rounds: int = 2
    require_approval: bool = True


class HitlConfig(BaseModel):
    enabled: bool = True
    sensitive_tools: list[str] = Field(
        default_factory=lambda: ["delete_file", "send_email", "run_shell"]
    )


class SchedulerConfig(BaseModel):
    enabled: bool = True
    timezone: str = "UTC"
    min_interval_minutes: int = 15
    allowed_recipient_domains: list[str] = Field(default_factory=list)


class FeaturesConfig(BaseModel):
    """Feature flags and mode configurations (extensible by adding sub-models)."""

    clarify: ClarifyConfig = Field(default_factory=ClarifyConfig)
    compaction: CompactionConfig = Field(default_factory=CompactionConfig)
    swarm: SwarmConfig = Field(default_factory=SwarmConfig)
    workflow: WorkflowConfig = Field(default_factory=WorkflowConfig)
    expert: ExpertConfig = Field(default_factory=ExpertConfig)
    goal: GoalConfig = Field(default_factory=GoalConfig)
    hitl: HitlConfig = Field(default_factory=HitlConfig)
    scheduler: SchedulerConfig = Field(default_factory=SchedulerConfig)
    code_execution: bool = True
    mcp: bool = True
    rest: bool = False
    shell: bool = True


class PathsConfig(BaseModel):
    """Paths for agent templates, dynamic skills, and MCP servers."""

    agents_dir: str = "./agents"
    skills_dir: str = "./skills"
    mcp_servers_file: str = "./servers/mcp_servers.json"


class AppConfig(BaseModel):
    """Master validated configuration object."""

    app: AppSettings = Field(default_factory=AppSettings)
    llm: LlmConfig = Field(default_factory=LlmConfig)
    budgets: BudgetsConfig = Field(default_factory=BudgetsConfig)
    features: FeaturesConfig = Field(default_factory=FeaturesConfig)
    paths: PathsConfig = Field(default_factory=PathsConfig)
    config_version: int = 1

    @property
    def model(self) -> str:
        return self.llm.model

    @property
    def worker(self) -> WorkerConfig:
        return self.llm.worker

    @property
    def worker_tiers(self) -> dict[str, str]:
        return self.llm.worker_tiers

    @property
    def allowed_models(self) -> list[str]:
        return self.llm.available_models

    @property
    def swarm(self) -> SwarmConfig:
        return self.features.swarm

    @property
    def workflow(self) -> WorkflowConfig:
        return self.features.workflow

    @property
    def clarify(self) -> ClarifyConfig:
        return self.features.clarify

    @property
    def thinking(self) -> ThinkingConfig:
        return self.llm.thinking

    def bump_version(self) -> int:
        """Increment version so RunSessions detect coordinator-relevant changes."""
        self.config_version += 1
        return self.config_version

    def get_api_key(self) -> str:
        """Resolve the Gemini API key from environment variables."""
        return (
            os.environ.get("GEMINI_API_KEY", "").strip()
            or os.environ.get("GOOGLE_API_KEY", "").strip()
        )

    def has_api_key(self) -> bool:
        """Return True if a non-placeholder Gemini API key is configured."""
        key = self.get_api_key()
        return bool(key and key != "your_gemini_api_key_here")

    def to_public_dict(self) -> dict[str, Any]:
        """Serialize configuration safely for API/UI consumption."""
        data = self.model_dump()
        data["llm"]["api_key_configured"] = self.has_api_key()
        return data


def load_config(config_path: str | Path | None = None) -> AppConfig:
    """Load AppConfig from YAML file with environment overrides."""
    resolved = Path(
        config_path
        or os.environ.get("AGENTFLEET_CONFIG", "")
        or Path("config") / "agent_app.yaml"
    )
    raw: dict[str, Any] = {}
    if resolved.exists():
        with resolved.open("r", encoding="utf-8") as fh:
            loaded = yaml.safe_load(fh)
            if isinstance(loaded, dict):
                raw = loaded

    cfg = AppConfig.model_validate(raw)

    if env_host := os.environ.get("AGENTFLEET_HOST"):
        cfg.app.host = env_host
    if env_port := os.environ.get("AGENTFLEET_PORT"):
        try:
            cfg.app.port = int(env_port)
        except ValueError:
            pass
    if env_root := os.environ.get("FILEOPS_ROOT"):
        cfg.app.workspace_root = env_root
        cfg.app.upload_dir = str(Path(env_root) / "uploads")

    return cfg
