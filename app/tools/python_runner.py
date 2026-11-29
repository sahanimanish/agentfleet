"""Python execution tools (`execute_python` and `fix_python`) scoped to workspace/."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import threading
import uuid
from pathlib import Path
from typing import Any, Callable

from app.tools.file_ops import ArtifactStore


def build_python_tools(
    store: ArtifactStore,
    emit_artifact: Callable[[dict[str, Any]], None] | None = None,
    guard_fn: Callable[[str, dict[str, Any]], None] | None = None,
) -> dict[str, Callable[..., Any]]:
    """Build `execute_python` and `fix_python` tools bound to the workspace."""
    scripts_lock = threading.Lock()
    script_registry: dict[str, str] = {}

    def _run_code(description: str, code: str, timeout_seconds: int) -> dict[str, Any]:
        script_id = f"py_{uuid.uuid4().hex[:8]}"
        with scripts_lock:
            script_registry[script_id] = code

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
        env["FILEOPS_ROOT"] = str(store.root)
        env["WORKSPACE_DIR"] = str(store.root)

        try:
            proc = subprocess.run(
                [sys.executable, str(script_path)],
                cwd=str(store.root),
                env=env,
                capture_output=True,
                text=True,
                timeout=max(5, min(timeout_seconds, 120)),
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
                        meta["download_url"] = f"/api/files/{rel}"
                        created_or_updated.append(meta)
                        if emit_artifact is not None:
                            emit_artifact(meta)
                    except Exception:
                        pass

            return {
                "status": "ok" if proc.returncode == 0 else "error",
                "script_id": script_id,
                "description": description,
                "returncode": proc.returncode,
                "workspace": str(store.root),
                "stdout": proc.stdout[-8000:],
                "stderr": proc.stderr[-4000:],
                "artifacts_written": [a["path"] for a in created_or_updated],
                "artifacts": created_or_updated,
                "download_links": [f"/api/files/{a['path']}" for a in created_or_updated],
            }
        except subprocess.TimeoutExpired:
            return {
                "status": "error",
                "script_id": script_id,
                "error": f"Python execution timed out after {timeout_seconds}s.",
            }
        finally:
            try:
                script_path.unlink(missing_ok=True)
            except Exception:
                pass

    def execute_python(
        description: str,
        code: str,
        timeout_seconds: int = 60,
    ) -> dict[str, Any]:
        """Run sandboxed Python code inside `workspace/` and return output plus a `script_id`.

        Args:
            description: Short plain-language sentence (<12 words) explaining why this runs.
            code: Complete Python source code to execute inside `workspace/`.
            timeout_seconds: Execution timeout in seconds (default 60).
        """
        if guard_fn:
            guard_fn(
                "execute_python",
                {"description": description, "code_preview": code[:200]},
            )
        return _run_code(description, code, timeout_seconds)

    def fix_python(
        description: str,
        script_id: str,
        edits: list[dict[str, str]],
        timeout_seconds: int = 60,
    ) -> dict[str, Any]:
        """Patch a previously run script by `script_id` using find-and-replace edits and re-run it.

        Args:
            description: Short plain-language sentence (<12 words) describing the fix.
            script_id: The `script_id` returned by the previous `execute_python` or `fix_python` call.
            edits: List of `{"old": "...", "new": "..."}` replacements; each `old` must match once.
            timeout_seconds: Execution timeout in seconds (default 60).
        """
        if guard_fn:
            guard_fn("fix_python", {"description": description, "script_id": script_id})

        with scripts_lock:
            source = script_registry.get(script_id)
        if source is None:
            return {
                "status": "error",
                "error": f"Script ID '{script_id}' not found. Run execute_python with full code.",
            }

        patched = source
        for idx, edit in enumerate(edits or []):
            old = edit.get("old", "")
            new = edit.get("new", "")
            if not old:
                return {"status": "error", "error": f"Edit #{idx} has empty 'old' string."}
            count = patched.count(old)
            if count == 0:
                return {
                    "status": "error",
                    "error": f"Edit #{idx} snippet not found in script '{script_id}'.",
                }
            if count > 1:
                return {
                    "status": "error",
                    "error": f"Edit #{idx} snippet matched {count} times; provide a unique snippet.",
                }
            patched = patched.replace(old, new, 1)

        return _run_code(description, patched, timeout_seconds)

    return {"execute_python": execute_python, "fix_python": fix_python}
