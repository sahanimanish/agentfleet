"""Structured data extraction for CSV, JSON, and tabular workspace artifacts."""

from __future__ import annotations

import csv
import io
import json
from pathlib import Path
from typing import Any


def read_artifact_data(path: Path, max_rows: int = 200) -> dict[str, Any]:
    """Return structured preview data (tables/JSON) for an artifact."""
    ext = path.suffix.lower()
    if ext == ".csv":
        text = path.read_text(encoding="utf-8", errors="replace")
        reader = csv.reader(io.StringIO(text))
        rows = []
        headers: list[str] = []
        for idx, row in enumerate(reader):
            if idx == 0:
                headers = row
            else:
                rows.append(row)
            if idx >= max_rows:
                break
        return {"kind": "table", "headers": headers, "rows": rows}

    if ext == ".json":
        text = path.read_text(encoding="utf-8", errors="replace")
        try:
            parsed = json.loads(text)
            return {"kind": "json", "data": parsed}
        except Exception:
            return {"kind": "text", "content": text[:20000]}

    return {
        "kind": "text",
        "content": path.read_text(encoding="utf-8", errors="replace")[:20000],
    }
