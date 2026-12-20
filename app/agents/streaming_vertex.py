"""Safe SSE event normalization and Gemini model content config helpers."""

from __future__ import annotations

from typing import Any

from google.genai import types

from app.models.config import ModelChoice


def model_choice_content_config(choice: ModelChoice) -> types.GenerateContentConfig | None:
    """Build GenerateContentConfig with thinking settings from a ModelChoice."""
    tk_kwargs: dict[str, Any] = {}
    if choice.thinking_level:
        tk_kwargs["thinking_level"] = choice.thinking_level
    if choice.thinking_budget is not None:
        tk_kwargs["thinking_budget"] = choice.thinking_budget
    if not tk_kwargs:
        return None
    try:
        return types.GenerateContentConfig(
            thinking_config=types.ThinkingConfig(**tk_kwargs)
        )
    except Exception:
        return None


STREAMED_EVENT_TYPES = {
    "text_delta",
    "agent_text_delta",
    "thought_delta",
    "tool_call",
    "tool_result",
    "step_update",
    "agent",
    "agent_created",
    "limit",
    "inline_html",
    "clarify",
    "hitl",
    "goal_plan",
    "artifact",
    "done",
    "error",
}


def extract_adk_event_deltas(event: Any) -> list[dict[str, Any]]:
    """Convert a Google ADK Event into normalized UI progress payloads.

    Handles partial SSE streaming text/thought chunks and function calls/responses
    safely without breaking ADK tool-call boundaries.
    """
    items: list[dict[str, Any]] = []
    author = getattr(event, "author", "") or "coordinator"
    is_partial = bool(getattr(event, "partial", False))

    content = getattr(event, "content", None)
    parts = getattr(content, "parts", None) or []

    for part in parts:
        # Thought chunk
        if getattr(part, "thought", False) and getattr(part, "text", None):
            items.append(
                {
                    "type": "thought_delta",
                    "author": author,
                    "text": part.text,
                    "partial": is_partial,
                }
            )
            continue

        # Standard text delta
        if getattr(part, "text", None):
            items.append(
                {
                    "type": "text_delta",
                    "author": author,
                    "text": part.text,
                    "partial": is_partial,
                }
            )

        # Tool call
        fn_call = getattr(part, "function_call", None)
        if fn_call is not None:
            items.append(
                {
                    "type": "tool_call",
                    "author": author,
                    "tool_name": getattr(fn_call, "name", "tool"),
                    "args": dict(getattr(fn_call, "args", None) or {}),
                    "call_id": getattr(fn_call, "id", "") or "",
                }
            )

        # Tool response
        fn_resp = getattr(part, "function_response", None)
        if fn_resp is not None:
            items.append(
                {
                    "type": "tool_result",
                    "author": author,
                    "tool_name": getattr(fn_resp, "name", "tool"),
                    "response": getattr(fn_resp, "response", {}),
                    "call_id": getattr(fn_resp, "id", "") or "",
                }
            )

    return items
