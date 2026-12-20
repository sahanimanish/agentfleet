"""Structured models for execution plans, goals, workflows, and schedules."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, Field


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class TaskStep(BaseModel):
    """Represents a single tracked step in the live Task Activity timeline."""

    id: str
    title: str
    kind: Literal["tool", "thought", "agent", "error"] = "tool"
    author: str = "coordinator"
    parent_agent: str = ""
    status: Literal["pending", "running", "done", "error", "paused"] = "running"
    duration_sec: float | None = None
    thought: str = ""
    tool_name: str = ""
    detail: str = ""
    model: str = ""
    args: dict[str, Any] = Field(default_factory=dict)
    output: str = ""
    started_at: str = Field(default_factory=utc_now_iso)


class GoalCriterion(BaseModel):
    """A verifiable success criterion for /goal mode."""

    criterion: str
    met: bool = False
    reason: str = ""


class GoalPlan(BaseModel):
    """Structured plan created before or during /goal execution."""

    goal_id: str
    objective: str
    steps: list[str] = Field(default_factory=list)
    success_criteria: list[str] = Field(default_factory=list)
    constraints: list[str] = Field(default_factory=list)
    status: Literal[
        "awaiting_approval", "running", "reviewing", "completed", "cancelled", "failed"
    ] = "awaiting_approval"
    rounds_completed: int = 0
    evaluations: list[GoalCriterion] = Field(default_factory=list)
    original_prompt: str = ""


class WorkflowStep(BaseModel):
    """One step inside a workflow stage."""

    id: str
    role: str = "researcher"
    prompt: str
    agent_name: str | None = None


class WorkflowStage(BaseModel):
    """An ordered stage; all steps within a stage execute in parallel."""

    name: str
    steps: list[WorkflowStep] = Field(default_factory=list)


class WorkflowTemplate(BaseModel):
    """Reusable saved /workflow or /swarm template stored as JSON."""

    name: str
    description: str = ""
    mode: Literal["workflow", "swarm"] = "workflow"
    goal: str = ""
    inputs: list[str] = Field(default_factory=list)
    stages: list[WorkflowStage] = Field(default_factory=list)
    prompt_template: str = ""
    created_at: str = Field(default_factory=utc_now_iso)
    updated_at: str = Field(default_factory=utc_now_iso)


class ScheduleConfig(BaseModel):
    """Scheduled prompt task stored in <workspace>/schedules.json."""

    id: str
    name: str
    prompt: str
    cadence: Literal["interval", "daily", "weekly"] = "daily"
    interval_minutes: int = 60
    time_of_day: str = "09:00"
    day_of_week: int = 0  # 0=Monday .. 6=Sunday
    recipient_email: str = ""
    enabled: bool = True
    last_run_at: str | None = None
    last_status: str = ""
    last_session_id: str = ""
    created_at: str = Field(default_factory=utc_now_iso)
    metadata: dict[str, Any] = Field(default_factory=dict)
