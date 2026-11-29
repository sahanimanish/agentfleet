"""Context compaction helper for keeping ADK session histories bounded."""

from __future__ import annotations

from typing import Any


def compact_conversation_log(
    messages: list[dict[str, Any]],
    *,
    enabled: bool = True,
    max_events: int = 40,
    keep_recent: int = 12,
) -> list[dict[str, Any]]:
    """Compact older turns into a single summary entry when history grows large."""
    if not enabled or len(messages) <= max_events or keep_recent >= len(messages):
        return messages

    older = messages[:-keep_recent]
    recent = messages[-keep_recent:]
    summary_lines: list[str] = []
    for item in older:
        role = item.get("role", "user")
        content = str(item.get("content", "")).strip().replace("\n", " ")
        if content:
            summary_lines.append(f"- [{role}] {content[:160]}")

    compacted_entry = {
        "role": "system",
        "kind": "compaction_summary",
        "content": (
            f"Compacted summary of {len(older)} earlier messages:\n"
            + "\n".join(summary_lines[-20:])
        ),
    }
    return [compacted_entry, *recent]
