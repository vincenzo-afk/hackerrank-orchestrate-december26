"""Parquet adapter. Requires the optional, pinned ``pyarrow`` dependency."""
from __future__ import annotations

from typing import Any

from .base import SourceError, register, require_file


@register("parquet")
def read_parquet(location: str, table: str | None = None,
                 options: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """Read a Parquet file into dict rows (dates/timestamps arrive as Python objects)."""
    path = require_file(location)
    try:
        import pyarrow.parquet as pq
    except ImportError as exc:
        raise SourceError("the 'parquet' adapter needs pyarrow: pip install -r requirements-parquet.txt") from exc
    return pq.read_table(path).to_pylist()
