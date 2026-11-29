"""Workspace-scoped shell execution tool (`run_shell`)."""

from __future__ import annotations

import os
import subprocess
from typing import Any, Callable

from app.tools.file_ops import ArtifactStore


def build_shell_tools(
    store: ArtifactStore,
    emit_artifact: Callable[[dict[str, Any]], None] | None = None,
    guard_fn: Callable[[str, dict[str, Any]], None] | None = None,
) -> dict[str, Callable[..., Any]]:
    """Build `run_shell` bound to the workspace directory."""

    def run_shell(
        description: str,
        command: str,
        timeout_seconds: int = 30,
    ) -> dict[str, Any]:
        """Run a shell command inside the workspace directory.

        Args:
            description: Short plain-language summary (<12 words) of why this command runs.
            command: The shell command to run inside `workspace/`.
            timeout_seconds: Maximum execution time in seconds.
        """
        if guard_fn:
            guard_fn("run_shell", {"description": description, "command": command[:200]})

        before_files = {
            p.relative_to(store.root).as_posix(): p.stat().st_mtime_ns
            for p in store.root.rglob("*")
            if p.is_file() and ".artifact_meta" not in p.parts
        }
        env = os.environ.copy()
        env["FILEOPS_ROOT"] = str(store.root)
        env["WORKSPACE_DIR"] = str(store.root)

        try:
            proc = subprocess.run(
                command,
                shell=True,
                cwd=str(store.root),
                env=env,
                capture_output=True,
                text=True,
                timeout=max(5, min(timeout_seconds, 120)),
            )
            created: list[dict[str, Any]] = []
            for p in store.root.rglob("*"):
                if not p.is_file() or ".artifact_meta" in p.parts:
                    continue
                rel = p.relative_to(store.root).as_posix()
                if rel not in before_files or p.stat().st_mtime_ns > before_files[rel]:
                    try:
                        meta = store.register_external_write(rel)
                        meta["download_url"] = f"/api/files/{rel}"
                        created.append(meta)
                        if emit_artifact:
                            emit_artifact(meta)
                    except Exception:
                        pass

            return {
                "status": "ok" if proc.returncode == 0 else "error",
                "description": description,
                "returncode": proc.returncode,
                "stdout": proc.stdout[-8000:],
                "stderr": proc.stderr[-4000:],
                "artifacts": created,
            }
        except subprocess.TimeoutExpired:
            return {"status": "error", "error": f"Command timed out after {timeout_seconds}s."}

    return {"run_shell": run_shell}
