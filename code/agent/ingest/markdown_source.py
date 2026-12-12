"""Markdown directory adapter: one row ``{"file", "text"}`` per file matching ``options.glob``."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from .base import SourceError, register, require_option


@register("markdown_dir")
def read_markdown_dir(location: str, table: str | None = None,
                      options: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """Return one row per matching file, in file-name order."""
    path = Path(location)
    if not path.is_dir():
        raise SourceError(f"markdown directory not found: {location}")
    pattern = str(require_option(options or {}, "glob", "markdown_dir"))
    files = sorted(path.glob(pattern))
    if not files:
        raise SourceError(f"no files matching {pattern} in {location}")
    return [{"file": f.name, "text": f.read_text(encoding="utf-8")} for f in files]
