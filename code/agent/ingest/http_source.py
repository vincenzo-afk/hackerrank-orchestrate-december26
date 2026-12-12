"""Offline-only HTTP adapter.

Locations look like ``offline://<name>`` and are served from
``options.fixtures_dir/<name>.json``. Any real ``http(s)://`` location raises.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .base import SourceError, register, require_option
from .json_source import rows_from_json


class OfflineError(SourceError):
    """A live network fetch was attempted."""


@register("http")
def read_http(location: str, table: str | None = None,
              options: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """Serve an ``offline://`` URL from local fixtures; refuse real URLs."""
    if location.startswith(("http://", "https://")):
        raise OfflineError(f"network access disabled; cannot fetch {location}")
    if not location.startswith("offline://"):
        raise SourceError(f"http source must use offline://<name>, got {location}")
    fixtures = require_option(options or {}, "fixtures_dir", "http")
    path = Path(str(fixtures)) / f"{location[len('offline://'):]}.json"
    if not path.is_file():
        raise SourceError(f"offline fixture not found: {path}")
    with path.open(encoding="utf-8") as fh:
        return rows_from_json(json.load(fh), table, location)
