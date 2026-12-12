"""SQLite adapter (read-only)."""
from __future__ import annotations

import sqlite3
from typing import Any

from .base import SourceError, quote_ident, register, require_file


@register("sqlite")
def read_sqlite(location: str, table: str | None = None,
                options: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """Read every row of ``table``; if no table is named the DB must hold exactly one."""
    path = require_file(location)
    con = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
    try:
        kinds = dict(con.execute(
            "select name, type from sqlite_master where type in ('table','view') order by name").fetchall())
        names = sorted(kinds)
        if table is None:
            if len(names) != 1:
                raise SourceError(f"{location}: set entities.<entity>.table; found tables {names}")
            table = names[0]
        if table not in names:
            raise SourceError(f"{location}: table '{table}' not found (have {names})")
        order_by = (options or {}).get("order_by")
        if order_by is None:
            if kinds[table] == "view":
                raise SourceError(f"{location}: '{table}' is a view, which has no stable row order; "
                                  f"set entities.<entity>.order_by to a column")
            without_rowid = con.execute("select sql from sqlite_master where name = ?", (table,)).fetchone()[0] or ""
            if "WITHOUT ROWID" in without_rowid.upper():
                raise SourceError(f"{location}: table '{table}' is WITHOUT ROWID; set entities.<entity>.order_by")
            cur = con.execute(f"select * from {quote_ident(table)} order by rowid")
        else:
            cols = [r[1] for r in con.execute(f"pragma table_info({quote_ident(table)})")]
            if order_by not in cols:
                raise SourceError(f"{location}: order_by column '{order_by}' not in table '{table}' (have {cols})")
            cur = con.execute(f"select * from {quote_ident(table)} order by {quote_ident(order_by)}")
        cols = [d[0] for d in cur.description]
        return [dict(zip(cols, row)) for row in cur.fetchall()]
    finally:
        con.close()
