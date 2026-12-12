"""Shared ingest errors and helpers."""
from __future__ import annotations

from pathlib import Path


class SourceError(RuntimeError):
    """Raised when a source cannot be read or is empty."""


def require_file(location: str) -> Path:
    """Return ``location`` as a Path, raising SourceError if it is not a file."""
    path = Path(location)
    if not path.is_file():
        raise SourceError(f"source file not found: {location}")
    return path
