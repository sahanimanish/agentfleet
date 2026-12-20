"""SPA UI serving routes for the built React frontend (with graceful fallback)."""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles

from app.orchestrator import Orchestrator

_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
_DIST_DIR = _PROJECT_ROOT / "frontend" / "dist"


def _dev_fallback_html(orchestrator: Orchestrator) -> str:
    app_name = orchestrator.config.app.name
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>{app_name}</title>
  <style>
    body {{
      margin: 0; font-family: Inter, system-ui, -apple-system, sans-serif;
      background: #0d0f12; color: #e5e7eb; display: grid; place-items: center;
      min-height: 100vh; padding: 24px;
    }}
    .card {{
      max-width: 520px; background: #14171d; border: 1px solid rgba(255,255,255,0.08);
      border-radius: 16px; padding: 28px; box-shadow: 0 24px 60px rgba(0,0,0,0.45);
    }}
    h1 {{ margin: 0 0 8px; font-size: 20px; }}
    p {{ color: #9ca3af; font-size: 14px; line-height: 1.6; }}
    code {{
      background: #1f242d; padding: 2px 6px; border-radius: 6px; font-size: 13px; color: #a5b4fc;
    }}
  </style>
</head>
<body>
  <div class="card">
    <h1>{app_name} API is running</h1>
    <p>Build the React frontend to serve it here:</p>
    <p><code>cd frontend &amp;&amp; npm install &amp;&amp; npm run build</code></p>
    <p>Interactive API docs are available at <a href="/docs" style="color:#818cf8">/docs</a>.</p>
  </div>
</body>
</html>"""


def register_ui_routes(app: FastAPI, orchestrator: Orchestrator) -> None:
    """Mount React static assets and register SPA fallback routes."""
    assets_dir = _DIST_DIR / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="frontend-assets")

    def _serve_spa():
        index_file = _DIST_DIR / "index.html"
        if index_file.exists():
            return FileResponse(path=index_file, media_type="text/html")
        return HTMLResponse(content=_dev_fallback_html(orchestrator))

    for route_path in (
        "/",
        "/chat",
        "/sessions",
        "/artifacts",
        "/workflows",
        "/schedules",
        "/agents",
        "/skills",
        "/mcp",
        "/config",
    ):
        app.get(route_path, include_in_schema=False)(_serve_spa)
