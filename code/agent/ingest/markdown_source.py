"""Markdown directory reader (one row per ``.md`` file)."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from .base import SourceError


def read_markdown_dir(location: str, table: str | None = None,
                      options: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """Return ``{"file": name, "text": content}`` for each markdown file, sorted by name."""
    path = Path(location)
    if not path.is_dir():
        raise SourceError(f"markdown directory not found: {location}")
    files = sorted(path.glob("*.md"))
    if not files:
        raise SourceError(f"no markdown files in {location}")
    return [{"file": f.name, "text": f.read_text(encoding="utf-8")} for f in files]
