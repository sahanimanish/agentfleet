"""Loads and manages Markdown agent role templates (`agents/*.md`)."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml


@dataclass
class AgentTemplate:
    """Parsed specialist agent template."""

    name: str
    description: str
    model: str = ""
    enabled: bool = True
    tools: list[str] = field(default_factory=list)
    instruction: str = ""
    file_path: Path | None = None

    def to_dict(self, include_instruction: bool = False) -> dict[str, Any]:
        data: dict[str, Any] = {
            "name": self.name,
            "description": self.description,
            "model": self.model,
            "enabled": self.enabled,
            "tools": self.tools,
            "file": self.file_path.name if self.file_path else f"{self.name}.md",
        }
        if include_instruction:
            data["instruction"] = self.instruction
        return data


def _parse_markdown_template(text: str, fallback_name: str) -> tuple[dict[str, Any], str]:
    if text.startswith("---"):
        parts = text.split("---", 2)
        if len(parts) == 3:
            try:
                meta = yaml.safe_load(parts[1]) or {}
                if isinstance(meta, dict):
                    return meta, parts[2].strip()
            except Exception:
                pass
    return {"name": fallback_name, "description": f"{fallback_name} agent"}, text.strip()


class AgentTemplateLoader:
    """Discovers, updates, uploads, and deletes Markdown agent definitions."""

    def __init__(self, agents_dir: str | Path) -> None:
        self.agents_dir = Path(agents_dir)
        self.agents_dir.mkdir(parents=True, exist_ok=True)

    def list_templates(self) -> list[AgentTemplate]:
        templates: list[AgentTemplate] = []
        if not self.agents_dir.exists():
            return templates
        for md_file in sorted(self.agents_dir.glob("*.md")):
            raw = md_file.read_text(encoding="utf-8")
            meta, body = _parse_markdown_template(raw, md_file.stem)
            name = str(meta.get("name") or md_file.stem).strip()
            templates.append(
                AgentTemplate(
                    name=name,
                    description=str(meta.get("description") or f"Specialist {name} agent"),
                    model=str(meta.get("model") or ""),
                    enabled=bool(meta.get("enabled", True)),
                    tools=[str(t) for t in (meta.get("tools") or [])],
                    instruction=body,
                    file_path=md_file,
                )
            )
        return templates

    def get_template(self, name: str) -> AgentTemplate | None:
        for tpl in self.list_templates():
            if tpl.name == name or (tpl.file_path and tpl.file_path.stem == name):
                return tpl
        return None

    def save_template(
        self,
        name: str,
        *,
        description: str,
        instruction: str,
        model: str = "",
        enabled: bool = True,
        tools: list[str] | None = None,
    ) -> AgentTemplate:
        slug = "".join(c if c.isalnum() or c in {"_", "-"} else "_" for c in name.lower()).strip("_")
        if not slug:
            raise ValueError("Agent name cannot be empty.")
        meta = {
            "name": slug,
            "description": description,
            "model": model,
            "enabled": enabled,
            "tools": tools or ["read_file", "write_file", "list_files"],
        }
        rendered = f"---\n{yaml.safe_dump(meta, sort_keys=False).strip()}\n---\n\n{instruction.strip()}\n"
        path = self.agents_dir / f"{slug}.md"
        path.write_text(rendered, encoding="utf-8")
        return self.get_template(slug)  # type: ignore[return-value]

    def upload_markdown(self, filename: str, raw_bytes: bytes) -> AgentTemplate:
        stem = Path(filename).stem
        text = raw_bytes.decode("utf-8", errors="replace")
        meta, body = _parse_markdown_template(text, stem)
        name = str(meta.get("name") or stem).strip()
        return self.save_template(
            name,
            description=str(meta.get("description") or f"Uploaded {name} specialist"),
            instruction=body,
            model=str(meta.get("model") or ""),
            enabled=bool(meta.get("enabled", True)),
            tools=[str(t) for t in (meta.get("tools") or ["read_file", "write_file", "list_files"])],
        )

    def update_frontmatter(self, name: str, **updates: Any) -> AgentTemplate | None:
        tpl = self.get_template(name)
        if tpl is None:
            return None
        return self.save_template(
            tpl.name,
            description=str(updates.get("description", tpl.description)),
            instruction=str(updates.get("instruction", tpl.instruction)),
            model=str(updates.get("model", tpl.model)),
            enabled=bool(updates.get("enabled", tpl.enabled)),
            tools=list(updates.get("tools", tpl.tools)),
        )

    def delete_template(self, name: str) -> bool:
        tpl = self.get_template(name)
        if tpl is None or tpl.file_path is None:
            return False
        tpl.file_path.unlink(missing_ok=True)
        return True


TOOL_CATEGORY_MAP: dict[str, list[str]] = {
    "file_ops": [
        "read_file",
        "write_file",
        "append_file",
        "list_files",
        "search_files",
        "delete_file",
    ],
    "shell": ["run_shell"],
    "code_execution": ["execute_python", "fix_python"],
    "python": ["execute_python", "fix_python"],
    "generative_ui": ["render_inline_html"],
    "visual": ["render_inline_html"],
}


def resolve_tools_for_template(
    tool_names: list[str] | None,
    registry: Any,
    mcp_toolsets: Any = None,
) -> list[Any]:
    """Resolve template-style tool category names or individual tool names from ToolRegistry.

    If `tool_names` is None, returns an empty list (least-privilege default for dynamic agents).
    """
    if not tool_names:
        return []
    resolved: list[Any] = []
    seen: set[str] = set()
    for entry in tool_names:
        key = str(entry).strip()
        if not key:
            continue
        if key == "mcp":
            if mcp_toolsets:
                resolved.extend(mcp_toolsets)
            continue
        names = TOOL_CATEGORY_MAP.get(key, [key])
        for name in names:
            if name in seen:
                continue
            fn = registry.get(name) if registry is not None else None
            if fn is not None:
                resolved.append(fn)
                seen.add(name)
    return resolved
