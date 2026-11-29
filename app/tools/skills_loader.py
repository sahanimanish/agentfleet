"""Dynamic skills manager for discovering, reading, toggling, and uploading skills."""

from __future__ import annotations

import io
import shutil
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml


@dataclass
class SkillInfo:
    """Metadata and instructions for one skill folder containing SKILL.md."""

    name: str
    description: str
    enabled: bool
    path: Path
    instructions: str
    files: list[str] = field(default_factory=list)

    def to_dict(self, include_instructions: bool = False) -> dict[str, Any]:
        data: dict[str, Any] = {
            "name": self.name,
            "description": self.description,
            "enabled": self.enabled,
            "path": str(self.path),
            "files": self.files,
        }
        if include_instructions:
            data["instructions"] = self.instructions
        return data


def _parse_frontmatter(text: str) -> tuple[dict[str, Any], str]:
    if text.startswith("---"):
        parts = text.split("---", 2)
        if len(parts) == 3:
            try:
                meta = yaml.safe_load(parts[1]) or {}
                if isinstance(meta, dict):
                    return meta, parts[2].strip()
            except Exception:
                pass
    return {}, text.strip()


class SkillManager:
    """Manages skills/<skill_name>/SKILL.md folders and runtime toggles."""

    def __init__(self, skills_dir: str | Path) -> None:
        self.skills_dir = Path(skills_dir)
        self.skills_dir.mkdir(parents=True, exist_ok=True)
        self._overrides: dict[str, bool] = {}

    def list_skills(self) -> list[SkillInfo]:
        skills: list[SkillInfo] = []
        if not self.skills_dir.exists():
            return skills
        for folder in sorted(self.skills_dir.iterdir()):
            if not folder.is_dir():
                continue
            skill_md = folder / "SKILL.md"
            if not skill_md.exists():
                continue
            meta, body = _parse_frontmatter(skill_md.read_text(encoding="utf-8"))
            name = str(meta.get("name") or folder.name)
            enabled = self._overrides.get(name, bool(meta.get("enabled", True)))
            rel_files = [
                p.relative_to(folder).as_posix()
                for p in sorted(folder.rglob("*"))
                if p.is_file()
            ]
            skills.append(
                SkillInfo(
                    name=name,
                    description=str(meta.get("description") or ""),
                    enabled=enabled,
                    path=folder,
                    instructions=body,
                    files=rel_files,
                )
            )
        return skills

    def get_skill(self, name: str) -> SkillInfo | None:
        for skill in self.list_skills():
            if skill.name == name or skill.path.name == name:
                return skill
        return None

    def set_enabled(self, name: str, enabled: bool) -> SkillInfo | None:
        skill = self.get_skill(name)
        if skill is None:
            return None
        self._overrides[skill.name] = enabled
        skill_md = skill.path / "SKILL.md"
        if skill_md.exists():
            raw = skill_md.read_text(encoding="utf-8")
            meta, body = _parse_frontmatter(raw)
            meta["name"] = skill.name
            meta["description"] = skill.description
            meta["enabled"] = enabled
            rendered = f"---\n{yaml.safe_dump(meta, sort_keys=False).strip()}\n---\n\n{body}\n"
            skill_md.write_text(rendered, encoding="utf-8")
        return self.get_skill(name)

    def upload_skill(self, filename: str, data: bytes) -> SkillInfo:
        """Install a skill from an uploaded .zip, .md, or .py file."""
        lower = filename.lower()
        stem = Path(filename).stem.replace(" ", "_").lower()
        if lower.endswith(".zip"):
            target_dir = self.skills_dir / stem
            target_dir.mkdir(parents=True, exist_ok=True)
            with zipfile.ZipFile(io.BytesIO(data)) as zf:
                for member in zf.infolist():
                    if member.is_dir():
                        continue
                    safe_parts = [p for p in Path(member.filename).parts if p not in {"..", ".", ""}]
                    if not safe_parts:
                        continue
                    # Flatten single top-level folder if zip wrapped it
                    dest = (target_dir / Path(*safe_parts)).resolve()
                    if target_dir.resolve() not in dest.parents:
                        continue
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    dest.write_bytes(zf.read(member))
            if not (target_dir / "SKILL.md").exists():
                # Check if nested inside one folder
                nested = list(target_dir.glob("*/SKILL.md"))
                if nested:
                    parent = nested[0].parent
                    for item in parent.iterdir():
                        shutil.move(str(item), str(target_dir / item.name))
                    parent.rmdir()
                else:
                    (target_dir / "SKILL.md").write_text(
                        f"---\nname: {stem}\ndescription: Uploaded skill {stem}\nenabled: true\n---\n\n# {stem}\n",
                        encoding="utf-8",
                    )
            return self.get_skill(stem) or self.list_skills()[-1]

        if lower.endswith(".md"):
            target_dir = self.skills_dir / stem
            target_dir.mkdir(parents=True, exist_ok=True)
            text = data.decode("utf-8", errors="replace")
            meta, _ = _parse_frontmatter(text)
            if not meta:
                text = f"---\nname: {stem}\ndescription: Uploaded markdown skill\nenabled: true\n---\n\n{text}"
            (target_dir / "SKILL.md").write_text(text, encoding="utf-8")
            return self.get_skill(stem) or self.list_skills()[-1]

        if lower.endswith(".py"):
            target_dir = self.skills_dir / stem
            scripts_dir = target_dir / "scripts"
            scripts_dir.mkdir(parents=True, exist_ok=True)
            (scripts_dir / Path(filename).name).write_bytes(data)
            (target_dir / "SKILL.md").write_text(
                f"---\nname: {stem}\ndescription: Python script skill ({filename})\nenabled: true\n---\n\n# {stem}\n\nExecute `scripts/{Path(filename).name}` via `run_python` when needed.\n",
                encoding="utf-8",
            )
            return self.get_skill(stem) or self.list_skills()[-1]

        raise ValueError("Supported skill upload formats: .zip, .md, .py")

    def build_prompt_summary(self) -> str:
        enabled = [s for s in self.list_skills() if s.enabled]
        if not enabled:
            return "No dynamic skills enabled."
        lines = [f"- `{s.name}`: {s.description}" for s in enabled]
        return "\n".join(lines)
