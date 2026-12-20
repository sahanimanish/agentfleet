"""Artifact preview rendering helpers (Markdown, HTML, code/text, PDF, images)."""

from __future__ import annotations

import html
from pathlib import Path
from typing import Any


def _render_markdown(raw: str) -> str:
    try:
        import markdown  # type: ignore

        return markdown.markdown(raw, extensions=["tables", "fenced_code"])
    except ImportError:
        try:
            from markdown_it import MarkdownIt  # type: ignore

            return MarkdownIt("gfm-like").render(raw)
        except Exception:
            return f"<pre class='artifact-code-preview'><code>{html.escape(raw)}</code></pre>"


def build_artifact_preview(path: Path, rel_path: str) -> dict[str, Any]:
    """Generate preview descriptor used by the split-pane Artifact Preview drawer."""
    ext = path.suffix.lower()
    file_url = f"/api/files/{rel_path}"

    if ext == ".pdf":
        page_count = 1
        try:
            import fitz  # PyMuPDF

            with fitz.open(str(path)) as doc:
                page_count = len(doc)
        except Exception:
            pass
        return {
            "kind": "pdf",
            "path": rel_path,
            "url": file_url,
            "page_count": page_count,
        }

    if ext in {".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg"}:
        return {
            "kind": "image",
            "path": rel_path,
            "url": file_url,
        }

    if ext in {".html", ".htm"}:
        return {
            "kind": "html",
            "path": rel_path,
            "url": file_url,
            "html": path.read_text(encoding="utf-8", errors="replace"),
        }

    if ext == ".md":
        raw = path.read_text(encoding="utf-8", errors="replace")
        return {
            "kind": "markdown",
            "path": rel_path,
            "url": file_url,
            "html": _render_markdown(raw),
            "raw": raw,
        }

    raw = path.read_text(encoding="utf-8", errors="replace")[:50000]
    return {
        "kind": "text",
        "path": rel_path,
        "url": file_url,
        "html": f"<pre class='artifact-code-preview'><code>{html.escape(raw)}</code></pre>",
        "raw": raw,
    }
