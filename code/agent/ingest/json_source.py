"""JSON reader: a list of objects, or an object holding such a list."""
from __future__ import annotations

import json
from typing import Any

from .base import SourceError, require_file


def rows_from_json(data: Any, table: str | None, origin: str) -> list[dict[str, Any]]:
    """Extract a list of row objects from parsed JSON, validating its shape."""
    if isinstance(data, dict):
        key = table or ("rows" if "rows" in data else None)
        if key is None:
            lists = [k for k, v in data.items() if isinstance(v, list)]
            if len(lists) != 1:
                raise SourceError(f"{origin}: name a table key, found lists {lists}")
            key = lists[0]
        if key not in data:
            raise SourceError(f"{origin}: key '{key}' not found")
        data = data[key]
    if not isinstance(data, list) or not all(isinstance(r, dict) for r in data):
        raise SourceError(f"{origin}: expected a list of objects")
    return [dict(r) for r in data]


def read_json(location: str, table: str | None = None,
              options: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """Read a JSON file into dict rows."""
    path = require_file(location)
    with path.open(encoding="utf-8") as fh:
        return rows_from_json(json.load(fh), table, location)
