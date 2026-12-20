"""Python execution tool scoped to workspace/ with automatic artifact registration."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Callable

from app.tools.file_ops import ArtifactStore


def build_python_tools(
    store: ArtifactStore,
    emit_artifact: Callable[[dict[str, Any]], None] | None = None,
    guard_fn: Callable[[str, dict[str, Any]], None] | None = None,
) -> dict[str, Callable[..., Any]]:
    """Build `execute_python` (and `run_python` alias) bound to the workspace."""

    def execute_python(code: str, timeout_sec: int = 30) -> dict[str, Any]:
        """Execute Python code inside the `workspace/` directory and capture output.

        Any files created or modified inside `workspace/` (such as `outputs/*.pdf`,
        `*.png`, `*.csv`, `*.html`) are automatically registered as versioned artifacts
        and served via `/api/files/<path>`.
        """
        if guard_fn:
            guard_fn("execute_python", {"code_preview": code[:200]})
        if len(code.encode("utf-8", errors="ignore")) > 200_000:
            return {"status": "error", "error": "Python script exceeds 200 KB limit."}

        before_files = {
            p.relative_to(store.root).as_posix(): p.stat().st_mtime_ns
            for p in store.root.rglob("*")
            if p.is_file() and ".artifact_meta" not in p.parts
        }

        with tempfile.NamedTemporaryFile(
            mode="w",
            suffix=".py",
            encoding="utf-8",
            delete=False,
            dir=str(store.root),
        ) as tmp:
            tmp.write(code)
            script_path = Path(tmp.name)

        env = os.environ.copy()
        # Strip host credentials so generated scripts cannot accidentally leak secrets
        for secret_key in (
            "GEMINI_API_KEY",
            "GOOGLE_API_KEY",
            "GOOGLE_APPLICATION_CREDENTIALS",
        ):
            env.pop(secret_key, None)
        env["FILEOPS_ROOT"] = str(store.root)
        env["WORKSPACE_DIR"] = str(store.root)

        try:
            proc = subprocess.run(
                [sys.executable, str(script_path)],
                cwd=str(store.root),
                env=env,
                capture_output=True,
                text=True,
                timeout=max(5, min(timeout_sec, 120)),
            )
            created_or_updated: list[dict[str, Any]] = []
            for p in store.root.rglob("*"):
                if not p.is_file() or ".artifact_meta" in p.parts or p == script_path:
                    continue
                rel = p.relative_to(store.root).as_posix()
                mtime = p.stat().st_mtime_ns
                if rel not in before_files or mtime > before_files[rel]:
                    try:
                        meta = store.register_external_write(rel)
                        meta["serve_url"] = f"/api/files/{rel}"
                        created_or_updated.append(meta)
                        if emit_artifact is not None:
                            emit_artifact(meta)
                    except Exception:
                        pass

            return {
                "status": "ok" if proc.returncode == 0 else "error",
                "returncode": proc.returncode,
                "workspace": str(store.root),
                "stdout": proc.stdout[-8000:],
                "stderr": proc.stderr[-4000:],
                "artifacts_written": [a["path"] for a in created_or_updated],
                "artifacts": created_or_updated,
            }
        except subprocess.TimeoutExpired:
            return {
                "status": "error",
                "error": f"Python execution timed out after {timeout_sec}s.",
            }
        finally:
            try:
                script_path.unlink(missing_ok=True)
            except Exception:
                pass

    return {"execute_python": execute_python}
