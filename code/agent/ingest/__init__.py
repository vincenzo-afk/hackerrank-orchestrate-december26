"""Source adapters. Importing this package registers every adapter module in it."""
from __future__ import annotations

import importlib
import pkgutil
from typing import Any

from .base import REGISTRY, Rows, SourceError, register

for _m in sorted(pkgutil.iter_modules(__path__), key=lambda m: m.name):
    if _m.name != "base":
        importlib.import_module(f"{__name__}.{_m.name}")


def read_source(kind: str, location: str, table: str | None = None,
                options: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """Read rows with the adapter registered for ``kind``; unknown kinds fail loudly."""
    if kind not in REGISTRY:
        raise SourceError(f"unsupported source kind '{kind}' (registered adapters: {sorted(REGISTRY)})")
    return REGISTRY[kind](location, table=table, options=options or {})


__all__ = ["REGISTRY", "Rows", "SourceError", "read_source", "register"]
