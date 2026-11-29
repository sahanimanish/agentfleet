"""Document text extraction helper for PDF, DOCX, and plain-text workspace files."""

from __future__ import annotations

import os
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET


def extract_text(rel_path: str, workspace_root: str | Path | None = None) -> str:
    """Extract readable text from an uploaded PDF, DOCX, or text file inside workspace/."""
    root = Path(
        workspace_root
        or os.environ.get("FILEOPS_ROOT", "")
        or os.environ.get("WORKSPACE_DIR", "")
        or "workspace"
    ).resolve()
    cleaned = (rel_path or "").strip().lstrip("/\\")
    target = (root / cleaned).resolve()
    if target != root and root not in target.parents:
        raise ValueError(f"Access denied outside workspace: {rel_path}")
    if not target.exists() or not target.is_file():
        raise FileNotFoundError(f"File not found: {rel_path}")

    ext = target.suffix.lower()
    if ext == ".pdf":
        import fitz  # PyMuPDF

        parts: list[str] = []
        with fitz.open(str(target)) as doc:
            for idx, page in enumerate(doc, start=1):
                parts.append(f"--- Page {idx} ---\n{page.get_text()}")
        return "\n".join(parts).strip()

    if ext == ".docx":
        with zipfile.ZipFile(target) as zf:
            if "word/document.xml" not in zf.namelist():
                return ""
            xml_bytes = zf.read("word/document.xml")
        root_el = ET.fromstring(xml_bytes)
        texts = [el.text for el in root_el.iter() if el.tag.endswith("}t") and el.text]
        return " ".join(texts)

    return target.read_text(encoding="utf-8", errors="replace")
