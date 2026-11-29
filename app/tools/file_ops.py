"""Sandboxed workspace file operations and versioned artifact management."""

from __future__ import annotations

import difflib
import json
import mimetypes
import shutil
import threading
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable


def _utc_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class ArtifactStore:
    """Manages workspace files, automatic versioning, activity logs, and previews."""

    def __init__(self, workspace_root: str | Path) -> None:
        self.root = Path(workspace_root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        (self.root / "outputs").mkdir(parents=True, exist_ok=True)
        (self.root / "uploads").mkdir(parents=True, exist_ok=True)
        self._meta_root = self.root / ".artifact_meta"
        self._meta_root.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        # Tracks files created/updated during the active run
        self._run_registry: list[dict[str, Any]] = []

    def clear_run_registry(self) -> None:
        with self._lock:
            self._run_registry.clear()

    def get_run_registry(self) -> list[dict[str, Any]]:
        with self._lock:
            return list(self._run_registry)

    def _record_run_artifact(self, rel_path: str, action: str) -> None:
        info = self.get_metadata(rel_path)
        info["action"] = action
        with self._lock:
            # Deduplicate keeping latest entry for the path
            self._run_registry = [
                item for item in self._run_registry if item.get("path") != rel_path
            ]
            self._run_registry.append(info)

    def resolve_safe(self, rel_path: str) -> Path:
        """Resolve a relative path strictly inside the workspace root."""
        cleaned = (rel_path or "").strip().lstrip("/\\")
        if not cleaned:
            raise ValueError("Path cannot be empty.")
        candidate = (self.root / cleaned).resolve()
        if candidate != self.root and self.root not in candidate.parents:
            raise ValueError(f"Access denied outside workspace: {rel_path}")
        return candidate

    def normalize_rel(self, path: Path) -> str:
        return path.resolve().relative_to(self.root).as_posix()

    def _meta_dir_for(self, rel_path: str) -> Path:
        safe_key = rel_path.replace("/", "__")
        d = self._meta_root / safe_key
        d.mkdir(parents=True, exist_ok=True)
        return d

    def _versions_dir_for(self, rel_path: str) -> Path:
        d = self._meta_dir_for(rel_path) / "versions"
        d.mkdir(parents=True, exist_ok=True)
        return d

    def _append_activity(self, rel_path: str, action: str, detail: str = "") -> None:
        activity_file = self._meta_dir_for(rel_path) / "activity.json"
        entries: list[dict[str, Any]] = []
        if activity_file.exists():
            try:
                entries = json.loads(activity_file.read_text(encoding="utf-8"))
            except Exception:
                entries = []
        entries.insert(
            0,
            {
                "timestamp": _utc_iso(),
                "action": action,
                "detail": detail,
            },
        )
        activity_file.write_text(json.dumps(entries[:100], indent=2), encoding="utf-8")

    def _snapshot_version(self, target: Path, rel_path: str, reason: str) -> int:
        versions_dir = self._versions_dir_for(rel_path)
        existing = sorted(
            [p for p in versions_dir.iterdir() if p.is_file() and p.name.startswith("v")],
            key=lambda p: int(p.stem[1:].split("_")[0]) if p.stem[1:].split("_")[0].isdigit() else 0,
        )
        next_ver = len(existing) + 1
        snap_path = versions_dir / f"v{next_ver}_{target.name}"
        shutil.copy2(target, snap_path)
        self._append_activity(rel_path, reason, f"Saved version v{next_ver}")
        return next_ver

    def write_text(self, rel_path: str, content: str) -> dict[str, Any]:
        """Write UTF-8 text file inside workspace with version tracking."""
        target = self.resolve_safe(rel_path)
        norm = self.normalize_rel(target)
        target.parent.mkdir(parents=True, exist_ok=True)
        existed = target.exists()
        if existed and target.is_file():
            self._snapshot_version(target, norm, "updated")
        target.write_text(content, encoding="utf-8")
        if not existed:
            self._snapshot_version(target, norm, "created")
        self._record_run_artifact(norm, "updated" if existed else "created")
        return self.get_metadata(norm)

    def write_bytes(self, rel_path: str, data: bytes) -> dict[str, Any]:
        """Write binary file inside workspace with version tracking."""
        target = self.resolve_safe(rel_path)
        norm = self.normalize_rel(target)
        target.parent.mkdir(parents=True, exist_ok=True)
        existed = target.exists()
        if existed and target.is_file():
            self._snapshot_version(target, norm, "updated")
        target.write_bytes(data)
        if not existed:
            self._snapshot_version(target, norm, "created")
        self._record_run_artifact(norm, "updated" if existed else "created")
        return self.get_metadata(norm)

    def register_external_write(self, rel_path: str) -> dict[str, Any]:
        """Record a file created by a Python script (e.g. PDF/PNG in outputs/)."""
        target = self.resolve_safe(rel_path)
        norm = self.normalize_rel(target)
        if not target.exists():
            raise FileNotFoundError(norm)
        self._snapshot_version(target, norm, "generated")
        self._record_run_artifact(norm, "generated")
        return self.get_metadata(norm)

    def read_text(self, rel_path: str, max_chars: int = 30000) -> str:
        target = self.resolve_safe(rel_path)
        if not target.exists() or not target.is_file():
            raise FileNotFoundError(f"File not found: {rel_path}")
        text = target.read_text(encoding="utf-8", errors="replace")
        if len(text) > max_chars:
            return text[:max_chars] + f"\n... [truncated {len(text) - max_chars} chars]"
        return text

    def delete(self, rel_path: str) -> bool:
        target = self.resolve_safe(rel_path)
        norm = self.normalize_rel(target)
        if not target.exists():
            return False
        if target.is_file():
            self._snapshot_version(target, norm, "deleted")
            target.unlink()
            return True
        return False

    def list_artifacts(self, prefix: str = "") -> list[dict[str, Any]]:
        """List all user-visible artifacts in workspace (excluding internal metadata)."""
        results: list[dict[str, Any]] = []
        base = self.root if not prefix else self.resolve_safe(prefix)
        if not base.exists():
            return results
        for path in sorted(base.rglob("*")):
            if not path.is_file():
                continue
            rel = self.normalize_rel(path)
            if rel.startswith(".artifact_meta/") or rel.startswith("workflow_templates/"):
                continue
            if rel in {"schedules.json"}:
                continue
            results.append(self.get_metadata(rel))
        return results

    def get_metadata(self, rel_path: str) -> dict[str, Any]:
        target = self.resolve_safe(rel_path)
        norm = self.normalize_rel(target)
        exists = target.exists() and target.is_file()
        stat = target.stat() if exists else None
        mime, _ = mimetypes.guess_type(target.name)
        ext = target.suffix.lower().lstrip(".")
        versions = self.list_versions(norm)
        activity = self.get_activity(norm)
        return {
            "path": norm,
            "name": target.name,
            "extension": ext,
            "mime_type": mime or "application/octet-stream",
            "category": self._classify_file(ext, mime or ""),
            "size_bytes": stat.st_size if stat else 0,
            "modified_at": (
                datetime.fromtimestamp(stat.st_mtime, timezone.utc).isoformat()
                if stat
                else None
            ),
            "version_count": len(versions),
            "latest_version": versions[0]["version"] if versions else 1,
            "activity_count": len(activity),
        }

    @staticmethod
    def _classify_file(ext: str, mime: str) -> str:
        if ext == "pdf":
            return "PDF"
        if ext in {"png", "jpg", "jpeg", "gif", "webp", "svg"} or mime.startswith("image/"):
            return "Image"
        if ext in {"html", "htm"}:
            return "HTML"
        if ext in {"csv", "xlsx", "xls"}:
            return "Spreadsheet"
        if ext in {"md", "txt", "json", "yaml", "yml", "py", "js", "css"}:
            return "Document"
        return ext.upper() or "File"

    def list_versions(self, rel_path: str) -> list[dict[str, Any]]:
        versions_dir = self._versions_dir_for(rel_path)
        items: list[dict[str, Any]] = []
        for p in versions_dir.iterdir():
            if not p.is_file() or not p.name.startswith("v"):
                continue
            ver_part = p.stem[1:].split("_")[0]
            if not ver_part.isdigit():
                continue
            stat = p.stat()
            items.append(
                {
                    "version": int(ver_part),
                    "filename": p.name,
                    "size_bytes": stat.st_size,
                    "created_at": datetime.fromtimestamp(
                        stat.st_mtime, timezone.utc
                    ).isoformat(),
                }
            )
        items.sort(key=lambda x: x["version"], reverse=True)
        return items

    def get_version_path(self, rel_path: str, version: int) -> Path:
        versions_dir = self._versions_dir_for(rel_path)
        prefix = f"v{version}_"
        for p in versions_dir.iterdir():
            if p.is_file() and p.name.startswith(prefix):
                return p
        raise FileNotFoundError(f"Version v{version} not found for {rel_path}")

    def restore_version(self, rel_path: str, version: int) -> dict[str, Any]:
        snap = self.get_version_path(rel_path, version)
        target = self.resolve_safe(rel_path)
        norm = self.normalize_rel(target)
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            self._snapshot_version(target, norm, f"before_restore_v{version}")
        shutil.copy2(snap, target)
        self._append_activity(norm, "restored", f"Restored from version v{version}")
        return self.get_metadata(norm)

    def diff_versions(
        self, rel_path: str, v1: int | None = None, v2: int | None = None
    ) -> dict[str, Any]:
        versions = self.list_versions(rel_path)
        target = self.resolve_safe(rel_path)
        current_text = (
            target.read_text(encoding="utf-8", errors="replace")
            if target.exists()
            else ""
        )
        if v1 is None and len(versions) >= 2:
            v1 = versions[1]["version"]
        elif v1 is None and len(versions) == 1:
            v1 = versions[0]["version"]

        old_text = (
            self.get_version_path(rel_path, v1).read_text(
                encoding="utf-8", errors="replace"
            )
            if v1 is not None
            else ""
        )
        new_text = (
            self.get_version_path(rel_path, v2).read_text(
                encoding="utf-8", errors="replace"
            )
            if v2 is not None
            else current_text
        )
        diff = "".join(
            difflib.unified_diff(
                old_text.splitlines(keepends=True),
                new_text.splitlines(keepends=True),
                fromfile=f"{rel_path}@v{v1 or 0}",
                tofile=f"{rel_path}@{'current' if v2 is None else f'v{v2}'}",
            )
        )
        return {
            "path": rel_path,
            "v1": v1,
            "v2": v2,
            "diff": diff or "No differences.",
        }

    def get_activity(self, rel_path: str) -> list[dict[str, Any]]:
        activity_file = self._meta_dir_for(rel_path) / "activity.json"
        if not activity_file.exists():
            return []
        try:
            return json.loads(activity_file.read_text(encoding="utf-8"))
        except Exception:
            return []

    def create_zip_bundle(self, paths: list[str] | None = None) -> Path:
        zip_path = self._meta_root / "artifacts_bundle.zip"
        selected = paths or [item["path"] for item in self.list_artifacts()]
        with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
            for rel in selected:
                try:
                    full = self.resolve_safe(rel)
                    if full.exists() and full.is_file():
                        zf.write(full, arcname=rel)
                except Exception:
                    continue
        return zip_path

    def cleanup_old_artifacts(self, retention_days: int = 30) -> int:
        cutoff = datetime.now(timezone.utc) - timedelta(days=retention_days)
        removed = 0
        for item in self.list_artifacts():
            mod = item.get("modified_at")
            if not mod:
                continue
            try:
                dt = datetime.fromisoformat(mod)
                if dt < cutoff:
                    if self.delete(item["path"]):
                        removed += 1
            except Exception:
                continue
        return removed


def build_file_tools(
    store: ArtifactStore,
    guard_fn: Callable[[str, dict[str, Any]], None] | None = None,
) -> dict[str, Callable[..., Any]]:
    """Build ADK-friendly Python tool functions backed by ArtifactStore."""

    def read_file(path: str) -> dict[str, Any]:
        """Read a UTF-8 text file from the agent workspace."""
        if guard_fn:
            guard_fn("read_file", {"path": path})
        try:
            content = store.read_text(path)
            return {"status": "ok", "path": path, "content": content}
        except Exception as exc:
            return {"status": "error", "error": str(exc)}

    def write_file(path: str, content: str) -> dict[str, Any]:
        """Create or overwrite a text file inside the agent workspace."""
        if guard_fn:
            guard_fn("write_file", {"path": path, "bytes": len(content)})
        try:
            meta = store.write_text(path, content)
            return {
                "status": "ok",
                "artifact": meta,
                "Download": f"/api/files/{meta['path']}",
            }
        except Exception as exc:
            return {"status": "error", "error": str(exc)}

    def append_file(path: str, content: str) -> dict[str, Any]:
        """Append UTF-8 text to a file inside the agent workspace (creating it if missing)."""
        if guard_fn:
            guard_fn("append_file", {"path": path, "bytes": len(content)})
        try:
            existing = ""
            try:
                existing = store.read_text(path, max_chars=500_000)
            except FileNotFoundError:
                pass
            meta = store.write_text(path, existing + content)
            return {
                "status": "ok",
                "artifact": meta,
                "Download": f"/api/files/{meta['path']}",
            }
        except Exception as exc:
            return {"status": "error", "error": str(exc)}

    def list_files(prefix: str = "") -> dict[str, Any]:
        """List files currently stored in the agent workspace."""
        if guard_fn:
            guard_fn("list_files", {"prefix": prefix})
        try:
            items = store.list_artifacts(prefix)
            return {"status": "ok", "count": len(items), "files": items}
        except Exception as exc:
            return {"status": "error", "error": str(exc)}

    def search_files(query: str, prefix: str = "") -> dict[str, Any]:
        """Search for a substring across text files in the workspace."""
        if guard_fn:
            guard_fn("search_files", {"query": query, "prefix": prefix})
        matches: list[dict[str, Any]] = []
        q_lower = query.lower()
        for item in store.list_artifacts(prefix):
            if item["category"] not in {"Document", "HTML", "Spreadsheet"}:
                continue
            try:
                text = store.read_text(item["path"], max_chars=20000)
                for idx, line in enumerate(text.splitlines(), start=1):
                    if q_lower in line.lower():
                        matches.append(
                            {
                                "path": item["path"],
                                "line": idx,
                                "snippet": line.strip()[:200],
                            }
                        )
                        if len(matches) >= 50:
                            return {"status": "ok", "matches": matches}
            except Exception:
                continue
        return {"status": "ok", "matches": matches}

    def delete_file(path: str) -> dict[str, Any]:
        """Delete a file inside the workspace (protected by HITL when enabled)."""
        if guard_fn:
            guard_fn("delete_file", {"path": path})
        try:
            deleted = store.delete(path)
            return {"status": "ok" if deleted else "not_found", "path": path}
        except Exception as exc:
            return {"status": "error", "error": str(exc)}

    return {
        "read_file": read_file,
        "write_file": write_file,
        "append_file": append_file,
        "list_files": list_files,
        "search_files": search_files,
        "delete_file": delete_file,
    }
