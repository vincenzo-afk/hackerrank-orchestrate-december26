"""SQLite reader (read-only)."""
from __future__ import annotations

import sqlite3
from typing import Any

from .base import SourceError, require_file


def read_sqlite(location: str, table: str | None = None,
                options: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """Read every row of ``table``; if no table is named the DB must hold exactly one."""
    path = require_file(location)
    con = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
    try:
        names = [r[0] for r in con.execute(
            "select name from sqlite_master where type in ('table','view') order by name")]
        if table is None:
            if len(names) != 1:
                raise SourceError(f"{location}: name a table, found {names}")
            table = names[0]
        if table not in names:
            raise SourceError(f"{location}: table '{table}' not found (have {names})")
        cur = con.execute(f'select * from "{table}" order by rowid')
        cols = [d[0] for d in cur.description]
        return [dict(zip(cols, row)) for row in cur.fetchall()]
    finally:
        con.close()
