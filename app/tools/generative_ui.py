"""Generative UI inline HTML widget tool for rich dashboards and cards in chat."""

from __future__ import annotations

import uuid
from typing import Any, Callable

from app.tools.file_ops import ArtifactStore


def build_generative_ui_tools(
    store: ArtifactStore,
    emit_inline_html: Callable[[dict[str, Any]], None] | None = None,
    guard_fn: Callable[[str, dict[str, Any]], None] | None = None,
) -> dict[str, Callable[..., Any]]:
    """Build `render_inline_html` tool for Generative UI chat cards."""

    def render_inline_html(
        html: str,
        title: str = "Interactive View",
        save_filename: str = "",
    ) -> dict[str, Any]:
        """Render an interactive HTML/CSS/SVG dashboard or visual widget inline in the chat UI.

        Args:
            html: Self-contained HTML snippet (may include <style> and inline <svg> or <script>).
            title: Short display title for the card.
            save_filename: Optional relative filename under outputs/ (e.g., 'outputs/dashboard.html').
        """
        if guard_fn:
            guard_fn("render_inline_html", {"title": title, "length": len(html)})

        widget_id = uuid.uuid4().hex[:12]
        saved_path = save_filename.strip() or f"outputs/ui_{widget_id}.html"
        if not saved_path.endswith((".html", ".htm")):
            saved_path += ".html"
        meta = store.write_text(saved_path, html)

        payload = {
            "widget_id": widget_id,
            "title": title,
            "html": html,
            "path": meta["path"],
        }
        if emit_inline_html is not None:
            emit_inline_html(payload)

        return {
            "status": "ok",
            "widget_id": widget_id,
            "title": title,
            "artifact_path": meta["path"],
        }

    return {"render_inline_html": render_inline_html}
