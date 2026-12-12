"""JSON adapter: a top-level list of objects, or an object holding one under ``table``."""
from __future__ import annotations

import json
from typing import Any

from .base import SourceError, read_text, register


def rows_from_json(data: Any, table: str | None, origin: str) -> list[dict[str, Any]]:
    """Extract a list of row objects; an object-shaped document requires ``table``."""
    if isinstance(data, dict):
        if table is None:
            raise SourceError(f"{origin}: document is an object; set entities.<entity>.table to one of {sorted(data)}")
        if table not in data:
            raise SourceError(f"{origin}: key '{table}' not found (have {sorted(data)})")
        data = data[table]
    if not isinstance(data, list) or not all(isinstance(r, dict) for r in data):
        raise SourceError(f"{origin}: expected a list of objects")
    return [dict(r) for r in data]


@register("json")
def read_json(location: str, table: str | None = None,
              options: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """Read a JSON file into dict rows."""
    text = read_text(location, options or {}, "utf-8")
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise SourceError(f"{location}: invalid JSON at line {exc.lineno} column {exc.colno}: {exc.msg}") from exc
    return rows_from_json(data, table, location)
