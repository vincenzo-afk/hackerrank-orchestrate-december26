"""CSV reader."""
from __future__ import annotations

import csv
from typing import Any

from .base import SourceError, require_file


def read_csv(location: str, table: str | None = None,
             options: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """Read a UTF-8 (BOM tolerated) CSV into dict rows; empty cells become None."""
    path = require_file(location)
    delim = (options or {}).get("delimiter", ",")
    with path.open(encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh, delimiter=delim)
        if not reader.fieldnames:
            raise SourceError(f"CSV has no header: {location}")
        rows = [{k: (v if v != "" else None) for k, v in r.items()} for r in reader]
    for i, r in enumerate(rows, start=2):
        if None in r:
            raise SourceError(f"{location}:{i}: row has more fields than the header")
    return rows
