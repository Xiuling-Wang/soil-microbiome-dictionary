#!/usr/bin/env python3
"""Build single-file dictionary pages for offline use and GitHub Pages."""

from __future__ import annotations

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    html = (ROOT / "index.html").read_text(encoding="utf-8")
    css = (ROOT / "styles.css").read_text(encoding="utf-8")
    js = (ROOT / "app.js").read_text(encoding="utf-8")
    terms = json.loads((ROOT / "data/terms.json").read_text(encoding="utf-8"))
    summary = json.loads((ROOT / "data/source_summary.json").read_text(encoding="utf-8"))

    html = html.replace('    <link rel="manifest" href="manifest.webmanifest" />\n', "")
    html = html.replace('    <link rel="stylesheet" href="styles.css" />', f"    <style>\n{css}\n    </style>")
    embedded = (
        "    <script>\n"
        f"window.__TERMS_DATA__ = {json.dumps(terms, ensure_ascii=False)};\n"
        f"window.__SOURCE_SUMMARY__ = {json.dumps(summary, ensure_ascii=False)};\n"
        "    </script>\n"
        f"    <script>\n{js}\n    </script>"
    )
    html = html.replace('    <script src="app.js"></script>', embedded)

    outputs = [
        ROOT / "dist" / "index.html",
        ROOT / "docs" / "index.html",
    ]
    for out in outputs:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(html, encoding="utf-8")
        print(out)

    (ROOT / "docs" / ".nojekyll").write_text("", encoding="utf-8")


if __name__ == "__main__":
    main()
