"""Newline-delimited JSON adapter: one object per non-empty line."""
from __future__ import annotations

import json
from typing import Any

from .base import SourceError, read_text, register


@register("ndjson")
def read_ndjson(location: str, table: str | None = None,
                options: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """Read one JSON object per line; blank lines are skipped, anything else must be an object."""
    rows = []
    if True:
        for i, line in enumerate(read_text(location, options or {}, "utf-8").splitlines(), start=1):
            if not line.strip():
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError as exc:
                raise SourceError(f"{location}:{i}: invalid JSON ({exc})") from exc
            if not isinstance(obj, dict):
                raise SourceError(f"{location}:{i}: expected an object")
            rows.append(obj)
    return rows
