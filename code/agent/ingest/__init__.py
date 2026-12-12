"""Source readers. Every reader returns ``list[dict[str, Any]]`` rows."""
from __future__ import annotations

from typing import Any, Callable

from .base import SourceError
from .csv_source import read_csv
from .http_source import read_http
from .json_source import read_json
from .markdown_source import read_markdown_dir
from .sqlite_source import read_sqlite

READERS: dict[str, Callable[..., list[dict[str, Any]]]] = {
    "csv": read_csv,
    "sqlite": read_sqlite,
    "json": read_json,
    "http": read_http,
    "markdown_dir": read_markdown_dir,
}


def read_source(kind: str, location: str, table: str | None = None,
                options: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """Dispatch to the reader registered for ``kind``; fail loudly if unknown."""
    if kind not in READERS:
        raise SourceError(f"unsupported source kind '{kind}' (known: {sorted(READERS)})")
    return READERS[kind](location, table=table, options=options or {})


__all__ = ["READERS", "SourceError", "read_source"]
