"""HTML asset sanitization and iframe-ready packaging for Generative UI widgets."""

from __future__ import annotations


def wrap_inline_html_document(html_snippet: str, title: str = "Widget") -> str:
    """Wrap an HTML snippet into a standalone document if it lacks <html>."""
    lower = html_snippet.lower()
    if "<html" in lower:
        return html_snippet
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>{title}</title>
  <style>
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      padding: 16px;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      color: #111827;
      background: #ffffff;
    }}
  </style>
</head>
<body>
{html_snippet}
</body>
</html>"""
