"""Offline-only HTTP client stub.

Locations look like ``offline://<name>`` and are served from a fixtures
directory given in ``options['fixtures_dir']`` as ``<name>.json``. Any real
``http(s)://`` location raises: the agent never touches the network for data.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .base import SourceError
from .json_source import rows_from_json


class OfflineError(SourceError):
    """Raised when a live network fetch is attempted."""


def read_http(location: str, table: str | None = None,
              options: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """Serve an ``offline://`` URL from local fixtures; refuse real URLs."""
    if location.startswith(("http://", "https://")):
        raise OfflineError(f"network access disabled; cannot fetch {location}")
    if not location.startswith("offline://"):
        raise SourceError(f"http source must use offline://<name>, got {location}")
    fixtures = (options or {}).get("fixtures_dir")
    if not fixtures:
        raise SourceError("http source needs options.fixtures_dir")
    path = Path(str(fixtures)) / f"{location[len('offline://'):]}.json"
    if not path.is_file():
        raise SourceError(f"offline fixture not found: {path}")
    with path.open(encoding="utf-8") as fh:
        return rows_from_json(json.load(fh), table, location)
