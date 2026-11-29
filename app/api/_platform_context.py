"""Internal platform context and extension hooks for Agent Fleet Foundry."""

from __future__ import annotations

from typing import Any

from app.models.config import AppConfig


def get_platform_context(config: AppConfig) -> dict[str, Any]:
    """Return runtime environment context exposed to health and UI endpoints."""
    return {
        "app_name": config.app.name,
        "assistant_name": config.app.assistant_name,
        "provider": config.llm.provider,
        "model": config.llm.model,
        "api_key_configured": config.has_api_key(),
    }
