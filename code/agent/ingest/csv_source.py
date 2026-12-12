"""Delimited / fixed-width text adapter.

Options (declared per entity; nothing is sniffed):
  delimiter, quotechar, encoding   required for delimited text
  escapechar                       optional escape character
  quoting = "none"                 no quote handling at all
  header_rows = 0|1|2              header lines (default 1); 2 joins them with header_join
  header = [...]                   column names when header_rows = 0
  widths = [...]                   fixed-width columns (then delimiter/quotechar are not used)
  compression, member              see base.read_bytes
Duplicate header names are kept only by position ('#<n>', 1-based); the
contract check refuses a name binding to a duplicated header.
"""
from __future__ import annotations

import csv
import io
from typing import Any

from .base import Rows, SourceError, read_text, register, require_option


def _delimiter_hint(header: list[str], declared: str | None) -> str:
    """Suggest a delimiter when the header looks like it was split with the wrong one (message only)."""
    text = declared.join(header) if declared else "".join(header)
    counts = {d: text.count(d) for d in (";", "\t", "|", ",", "\x1f") if d != declared}
    best = max(counts, key=lambda d: counts[d])
    if counts[best] and counts[best] >= len(header):
        return f"; did you mean delimiter {best!r} (it appears {counts[best]} times in the header)?"
    return ""


def _split_fixed(line: str, widths: list[int]) -> list[str]:
    out, pos = [], 0
    for w in widths:
        out.append(line[pos:pos + w].strip())
        pos += w
    return out


def _records(text: str, opts: dict[str, Any], name: str) -> list[tuple[int, list[str]]]:
    """(physical line number, cells) for every record."""
    if "widths" in opts:
        widths = [int(w) for w in opts["widths"]]
        return [(i, _split_fixed(line, widths)) for i, line in enumerate(text.splitlines(), start=1) if line.strip()]
    delim = str(require_option(opts, "delimiter", "csv"))
    kw: dict[str, Any] = {"delimiter": delim}
    if opts.get("quoting") == "none":
        kw["quoting"] = csv.QUOTE_NONE
    else:
        kw["quotechar"] = str(require_option(opts, "quotechar", "csv"))
    if opts.get("escapechar"):
        kw["escapechar"] = str(opts["escapechar"])
    reader = csv.reader(io.StringIO(text, newline=""), strict=True, **kw)
    out = []
    try:
        for cells in reader:
            if cells:
                out.append((reader.line_num, cells))
    except csv.Error as exc:
        raise SourceError(f"{name}: line {reader.line_num}: {exc}") from exc
    return out


@register("csv")
def read_csv(location: str, table: str | None = None,
             options: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """Read a delimited or fixed-width text file into dict rows; empty cells become None."""
    opts = options or {}
    name = location.replace("\\", "/").rsplit("/", 1)[-1]
    require_option(opts, "encoding", "csv")
    text = read_text(location, opts)
    if text and "\r" in text and "\n" not in text:
        text = text.replace("\r", "\n")  # classic-Mac CR line endings
    recs = _records(text, opts, name)
    hrows = int(opts.get("header_rows", 1))
    if hrows == 0:
        header = [str(h) for h in require_option(opts, "header", "csv (header_rows = 0)")]
    elif hrows == 1:
        if not recs:
            raise SourceError(f"{name}: CSV has no header")
        header = recs[0][1]
    elif hrows == 2:
        if len(recs) < 2:
            raise SourceError(f"{name}: header_rows = 2 but the file has fewer than 2 lines")
        top, sub = recs[0][1], recs[1][1]
        if len(top) != len(sub):
            raise SourceError(f"{name}: header_rows = 2 but row 2 has {len(sub)} cells and row 1 has {len(top)}")
        join = str(opts.get("header_join", "."))
        group, header = "", []
        for t, s in zip(top, sub):
            group = t or group
            header.append(f"{group}{join}{s}" if group else s)
    else:
        raise SourceError(f"{name}: header_rows must be 0, 1 or 2 (got {hrows})")
    seen: dict[str, list[int]] = {}
    for i, h in enumerate(header, start=1):
        seen.setdefault(h, []).append(i)
    dups = {h: pos for h, pos in seen.items() if len(pos) > 1}
    rows = Rows(meta={"duplicates": dups, "header": header})
    lines = []
    for line, cells in recs[hrows:]:
        if len(cells) > len(header):
            raise SourceError(f"{name}: line {line}: {len(cells)} cells but the header has {len(header)}"
                              + _delimiter_hint(header, opts.get("delimiter")))
        if len(cells) < len(header) and "widths" not in opts:
            if len(cells) == 1 and len(header) > 1:
                raise SourceError(f"{name}: line {line}: 1 cell but the header has {len(header)}; "
                                  f"check entities.<entity>.delimiter")
            raise SourceError(f"{name}: line {line}: {len(cells)} cells but the header has {len(header)}"
                              + _delimiter_hint(header, opts.get("delimiter")))
        r: dict[str, Any] = {}
        for i, (h, v) in enumerate(zip(header, cells), start=1):
            v = v if v != "" else None
            if dups:
                r[f"#{i}"] = v
            if h not in dups:
                r[h] = v
        rows.append(r)
        lines.append(line)
    rows.meta["lines"] = lines
    return rows

