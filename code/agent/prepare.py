"""Raw-layer reshaping: turns what an adapter returned into one flat row per record.

Everything here is declared per entity in config (see ``schema.json`` →
``entity_options``); nothing is inferred from values. Steps, in order:

1. sources   — glob shards (``path`` with ``*``) and multi-part entities (``parts``)
2. headers   — ``header_strip``, ``header_case``, NFC; duplicate-header detection
3. hierarchy — ``hierarchy`` (parent marker or depth column) and ``aggregate`` rows
4. cells     — ``cell_formats`` (json / list / kv_list / csv_list) and ``explode``
5. unpivot   — numbered column groups to long rows
6. revisions — ``dedupe``, ``version_column``, ``correction``

Every row keeps its physical origin in ``ORIGIN`` = (file name, data row number)
so every later problem can name file and row. Problems are returned, never raised.
"""
from __future__ import annotations

import csv
import glob as globmod
import io
import json
import unicodedata
from pathlib import Path
from typing import Any, Callable

from .ingest import Rows, SourceError, read_source

ORIGIN = "\x00origin"  # (file, row) of the physical record a row came from


def nfc(s: str) -> str:
    """NFC-normalize a string."""
    return unicodedata.normalize("NFC", s)


Problem = tuple[tuple[Any, ...], str]  # (sort key, message)


def _p(file: str, row: int, msg: str, col: str = "") -> Problem:
    return ((file, row, col), msg)


# ---------------------------------------------------------------- 1. sources

def _read_one(kind: str, location: str, table: str | None, opts: dict[str, Any]) -> Rows:
    rows = read_source(kind, location, table, opts)
    if not isinstance(rows, Rows):
        rows = Rows(rows)
    name = Path(location).name if "://" not in location else location
    lines = rows.meta.get("lines")
    for i, r in enumerate(rows, start=1):
        r[ORIGIN] = (name, i if lines is None else i)
    rows.meta["file"] = name
    return rows


def read_entity(entity: str, kind: str, location: str, table: str | None, opts: dict[str, Any]
                ) -> tuple[Rows, list[Problem]]:
    """Read an entity from one file, a glob of shards, or several parts joined on a key."""
    probs: list[Problem] = []
    if "*" in location or "?" in location:
        files = sorted(globmod.glob(location))
        if not files:
            raise SourceError(f"glob '{Path(location).name}' matched no files")
        out = Rows()
        header0: list[str] | None = None
        for f in files:
            part = _read_one(kind, f, table, opts)
            hdr = list(part.meta.get("header") or (list(part[0]) if part else []))
            hdr = [h for h in hdr if h != ORIGIN]
            if header0 is None:
                header0 = hdr
            elif hdr != header0:
                probs.append(_p(Path(f).name, 0, f"{entity}: shard header {hdr} differs from the first shard "
                                                  f"{header0} ({Path(files[0]).name})"))
            out.extend(part)
            for k, v in part.meta.items():
                if k == "duplicates" and v:
                    out.meta.setdefault("duplicates", {}).update(v)
        out.meta.setdefault("duplicates", {})
        out.meta["file"] = Path(location).name
        rows = out
    else:
        rows = _read_one(kind, location, table, opts)
    parts = opts.get("parts")
    if parts:
        rows, more = _join_parts(entity, rows, opts, parts)
        probs += more
    return rows, probs


def _join_parts(entity: str, main: Rows, opts: dict[str, Any], parts: list[dict[str, Any]]
                ) -> tuple[Rows, list[Problem]]:
    probs: list[Problem] = []
    key = opts.get("key")
    if not key:
        raise SourceError(f"missing config: entities.{entity}.key (the main source's join column for parts)")
    index = {}
    for r in main:
        index.setdefault(r.get(key), r)
    for part in parts:
        loc, pkey = part.get("_location"), part.get("key")
        if not loc or not pkey or "kind" not in part:
            raise SourceError(f"entities.{entity}.parts: each part needs kind, path and key")
        prows = _read_one(part["kind"], loc, part.get("table"), part)
        pname = prows.meta["file"]
        seen = set()
        for r in prows:
            k = r.get(pkey)
            f, n = r[ORIGIN]
            if k in seen:
                probs.append(_p(f, n, f"{entity} part {pname}: duplicate key '{k}'"))
                continue
            seen.add(k)
            target = index.get(k)
            if target is None:
                probs.append(_p(f, n, f"{entity} part {pname}: key '{k}' has no row in "
                                      f"{main.meta.get('file')}"))
                continue
            policy = part.get("on_conflict", "error")
            for c, v in r.items():
                if c in (ORIGIN, pkey):
                    continue
                if c in target and target[c] is not None and v is not None and target[c] != v:
                    tf, tn = target[ORIGIN]
                    if policy == "error":
                        probs.append(_p(f, n, f"{entity} '{k}' column '{c}': {tf} row {tn} has {target[c]!r} but "
                                              f"{pname} row {n} has {v!r} (each record needs one source of truth; "
                                              f"or declare on_conflict = prefer_main | prefer_part for this part)"))
                        continue
                    keep_part = policy == "prefer_part"
                    main.meta.setdefault("reconciled", []).append({
                        "entity": entity, "key": k, "column": c, "policy": policy,
                        "kept": {"file": pname if keep_part else tf, "row": n if keep_part else tn,
                                 "value": v if keep_part else target[c]},
                        "discarded": {"file": tf if keep_part else pname, "row": tn if keep_part else n,
                                      "value": target[c] if keep_part else v}})
                    if keep_part:
                        target[c] = v
                elif v is not None or c not in target:
                    target[c] = v
        for k, r in index.items():
            if k not in seen:
                f, n = r[ORIGIN]
                probs.append(_p(f, n, f"{entity}: key '{k}' has no row in part {pname}"))
    return main, probs


# ---------------------------------------------------------------- 2. headers

def fix_headers(rows: Rows, opts: dict[str, Any], bound: list[str]) -> Rows:
    """Apply NFC, ``header_strip`` and ``header_case`` to column names (values untouched)."""
    strip = bool(opts.get("header_strip", False))
    insensitive = opts.get("header_case", "exact") == "insensitive"
    want = {nfc(b).casefold() if insensitive else nfc(b): b for b in bound}

    def fix(h: str) -> str:
        if h == ORIGIN or h.startswith("#"):
            return h
        h2 = nfc(h)
        if strip:
            h2 = h2.strip()
        if insensitive:
            return want.get(h2.casefold(), h2)
        return h2

    if not rows:
        return rows
    mapping = {h: fix(h) for h in rows[0]}
    if all(k == v for k, v in mapping.items()):
        return rows
    out = Rows(({mapping.get(k, fix(k)): v for k, v in r.items()} for r in rows), rows.meta)
    dups = rows.meta.get("duplicates") or {}
    out.meta["duplicates"] = {fix(k): v for k, v in dups.items()}
    return out


def header_problems(entity: str, rows: Rows, bound: dict[str, str]) -> list[Problem]:
    """Refuse name bindings to duplicated headers; hint near-miss header names."""
    probs: list[Problem] = []
    file = rows.meta.get("file", entity)
    dups = rows.meta.get("duplicates") or {}
    for fld, col in bound.items():
        if col in dups:
            pos = dups[col]
            probs.append(_p(file, 0, f"{file}: {entity} header '{col}' appears {len(pos)} times (columns "
                                     f"{', '.join(map(str, pos))}); bind field {fld} by position: "
                                     + " or ".join(f"'#{p}'" for p in pos), col))
    return probs


def near_miss(col: str, present: list[str]) -> str:
    """Explain why a configured column was not found, if a near-identical one exists."""
    for p in present:
        if p == ORIGIN:
            continue
        if p.strip() == col and p != col:
            return f"; source has {p!r} (surrounding whitespace: set header_strip = true)"
        if p.lstrip("﻿") == col and p != col:
            return f"; source has {p!r} (file has a byte-order mark: set encoding = \"utf-8-sig\")"
        if p.casefold() == col.casefold() and p != col:
            return f"; source has {p!r} (differs only in case: bind '{p}' or set header_case = \"insensitive\")"
        if nfc(p) == nfc(col) and p != col:
            return f"; source has a differently-normalized form of {col!r}"
    if len(present) - (ORIGIN in present) == 1:
        only = next(p for p in present if p != ORIGIN)
        for d in (";", "\t", "|", ","):
            if d in only:
                return f"; the whole header is one column {only[:60]!r} — did you mean delimiter {d!r}?"
    return ""


# ---------------------------------------------------------------- 3. hierarchy and aggregates

def apply_hierarchy(entity: str, rows: Rows, opts: dict[str, Any]) -> tuple[Rows, Rows, list[Problem]]:
    """Return (detail rows, aggregate rows, problems)."""
    probs: list[Problem] = []
    h = opts.get("hierarchy")
    if h:
        inherit = list(h.get("inherit", []))
        out = Rows(meta=rows.meta)
        if "depth_column" in h:
            dc, leaf = h["depth_column"], int(h["leaf_depth"])
            stack: dict[int, dict[str, Any]] = {}
            prev = 0
            for r in rows:
                f, n = r[ORIGIN]
                try:
                    d = int(str(r.get(dc)).strip())
                except ValueError:
                    probs.append(_p(f, n, f"{f}: {entity} row {n} column '{dc}': {r.get(dc)!r} is not an integer "
                                          f"depth", dc))
                    continue
                if d > prev + 1:
                    probs.append(_p(f, n, f"{f}: {entity} row {n}: depth jumps from {prev} to {d}", dc))
                prev = d
                for c in inherit:
                    if r.get(c) is None:
                        for lvl in range(d - 1, 0, -1):
                            if lvl in stack and stack[lvl].get(c) is not None:
                                r[c] = stack[lvl][c]
                                break
                stack[d] = r
                for k in [k for k in stack if k > d]:
                    del stack[k]
                if d == leaf:
                    out.append(r)
        else:
            col, val = h["parent_marker"]["column"], str(h["parent_marker"]["value"])
            parent: dict[str, Any] | None = None
            for r in rows:
                f, n = r[ORIGIN]
                if str(r.get(col)) == val:
                    parent = r
                    continue
                if parent is None:
                    probs.append(_p(f, n, f"{f}: {entity} row {n} is a child row but no parent row "
                                          f"({col} = {val!r}) precedes it", col))
                    continue
                for c in inherit:
                    if r.get(c) is None:
                        r[c] = parent.get(c)
                out.append(r)
        rows = out
    agg = opts.get("aggregate")
    aggs = Rows(meta=rows.meta)
    if agg:
        col, val = agg["marker"]["column"], str(agg["marker"]["value"])
        detail = Rows(meta=rows.meta)
        for r in rows:
            (aggs if str(r.get(col)) == val else detail).append(r)
        rows = detail
    return rows, aggs, probs


def sum_check_problems(entity: str, detail: list[dict[str, Any]], aggs: Rows, opts: dict[str, Any],
                       parse: Callable[[Any], float]) -> list[Problem]:
    """Aggregate rows must equal the sum of their detail rows (``aggregate.sum_check``)."""
    probs: list[Problem] = []
    agg = opts.get("aggregate") or {}
    chk = agg.get("sum_check")
    if not chk or not aggs:
        return probs
    key, fld, tol = chk["key"], chk["column"], float(chk.get("tolerance", 0.0))
    sums: dict[Any, float] = {}
    for r in detail:
        try:
            sums[r.get(key)] = sums.get(r.get(key), 0.0) + parse(r.get(fld))
        except Exception:  # noqa: BLE001 - detail parse errors are reported by the normalizer
            continue
    for a in aggs:
        f, n = a[ORIGIN]
        try:
            total = parse(a.get(fld))
        except Exception as exc:  # noqa: BLE001
            probs.append(_p(f, n, f"{f}: {entity} aggregate row {n} column '{fld}': {a.get(fld)!r}: {exc}", fld))
            continue
        got = round(sums.get(a.get(key), 0.0), 9)
        if abs(got - total) > tol + 1e-9:
            probs.append(_p(f, n, f"{f}: {entity} aggregate row {n} ({key} = {a.get(key)!r}): {fld} total "
                                  f"{total:,.2f} ≠ sum of detail rows {got:,.2f} (tolerance {tol})", fld))
    return probs


# ---------------------------------------------------------------- 4. collapsed cells

def _split_cell(raw: Any, spec: dict[str, Any]) -> list[Any]:
    """Split one cell by its declared format into a list of items (raises ValueError with the reason)."""
    fmt = spec["format"]
    if raw is None:
        return []
    if fmt == "json":
        if isinstance(raw, (list, dict)):
            data = raw
        else:
            try:
                data = json.loads(str(raw))
            except json.JSONDecodeError as exc:
                raise ValueError(f"is not valid JSON ({exc.msg}); declared format json") from None
        for part in [p for p in str(spec.get("path", "")).split(".") if p]:
            if not isinstance(data, dict) or part not in data:
                raise ValueError(f"has no key '{part}' (declared path {spec.get('path')!r})")
            data = data[part]
        return data if isinstance(data, list) else [data]
    if fmt in ("list", "pipe_list"):
        sep = "|" if fmt == "pipe_list" else str(spec["separator"])
        items = [s.strip() for s in str(raw).split(sep)]
        for i, it in enumerate(items, start=1):
            if not it:
                raise ValueError(f"has an empty item at position {i} (separator {sep!r})")
        return items
    if fmt == "csv_list":
        try:
            rows = list(csv.reader(io.StringIO(str(raw)), strict=True,
                                   delimiter=str(spec.get("separator", ",")), quotechar=str(spec.get("quotechar", '"'))))
        except csv.Error as exc:
            raise ValueError(f"is not a valid quoted list ({exc})") from None
        return [s.strip() for s in (rows[0] if rows else [])]
    if fmt == "kv_list":
        out = []
        for pair in [s for s in str(raw).split(str(spec["pair_sep"])) if s.strip()]:
            if str(spec["kv_sep"]) not in pair:
                raise ValueError(f"item {pair.strip()!r} is not a key{spec['kv_sep']}value pair "
                                 f"(pairs separated by {spec['pair_sep']!r})")
            k, v = pair.split(str(spec["kv_sep"]), 1)
            out.append((k.strip(), v.strip()))
        return out
    raise ValueError(f"unknown cell format {fmt!r} (json, list, pipe_list, csv_list, kv_list)")


def apply_cells(entity: str, rows: Rows, opts: dict[str, Any]) -> tuple[Rows, list[Problem]]:
    """Apply ``cell_formats`` (keyed by physical column) and ``explode``."""
    formats: dict[str, dict[str, Any]] = opts.get("cell_formats") or {}
    if not formats:
        return rows, []
    probs: list[Problem] = []
    explode = list(opts.get("explode", []))
    out = Rows(meta=rows.meta)
    for r in rows:
        f, n = r[ORIGIN]
        split: dict[str, list[Any]] = {}
        bad = False
        for col, spec in formats.items():
            try:
                split[col] = _split_cell(r.get(col), spec)
            except ValueError as exc:
                probs.append(_p(f, n, f"{f}: {entity} row {n} column '{col}': {str(r.get(col))[:80]!r} {exc}", col))
                bad = True
        if bad:
            continue
        scalar = {c for c in formats if c not in explode}
        base = dict(r)
        for c in scalar:
            items = split[c]
            spec = formats[c]
            if spec["format"] == "kv_list":
                for k, v in items:
                    base[f"{c}.{k}"] = v
                base.pop(c, None)
            elif len(items) > 1:
                probs.append(_p(f, n, f"{f}: {entity} row {n} column '{c}': {len(items)} items in a cell that is "
                                      f"not listed in explode", c))
                bad = True
            else:
                base[c] = items[0] if items else None
        if bad:
            continue
        if not explode:
            out.append(base)
            continue
        lens = {c: len(split[c]) for c in explode}
        if len(set(lens.values())) > 1:
            probs.append(_p(f, n, f"{f}: {entity} row {n}: exploded columns have different item counts "
                                  f"{lens}", explode[0]))
            continue
        for j in range(next(iter(lens.values()))):
            new = dict(base)
            for c in explode:
                item = split[c][j]
                spec = formats[c]
                if spec["format"] == "kv_list":
                    new[spec["name_to"]], new[spec["value_to"]] = item
                    new.pop(c, None)
                elif isinstance(item, dict):
                    new.pop(c, None)
                    fields = spec.get("fields") or {k: k for k in item}
                    for to, frm in fields.items():
                        if frm not in item:
                            probs.append(_p(f, n, f"{f}: {entity} row {n} column '{c}': element {j + 1} is missing "
                                                  f"key {frm!r}", c))
                        new[to] = item.get(frm)
                else:
                    new[c] = item
            out.append(new)
    return out, probs


# ---------------------------------------------------------------- 5. unpivot

def apply_unpivot(entity: str, rows: Rows, opts: dict[str, Any]) -> tuple[Rows, list[Problem]]:
    """Numbered column groups (``metric_1``, ``value_1``, ...) to one row per group index.

    A group with every cell empty is absent; a present group must have its ``required`` columns.
    """
    spec = opts.get("unpivot")
    if not spec:
        return rows, []
    probs: list[Problem] = []
    groups: dict[str, str] = dict(spec["columns"])  # output column -> pattern with {i}
    first, last = int(spec.get("from", 1)), int(spec["to"])
    present = set(rows[0]) if rows else set()
    for out_col, pat in groups.items():
        if not any(pat.format(i=i) in present for i in range(first, last + 1)):
            probs.append(_p(rows.meta.get("file", entity), 0, f"{entity}: unpivot pattern {pat!r} matched no "
                                                              f"columns", pat))
    if probs:
        return Rows(meta=rows.meta), probs
    all_cols = {pat.format(i=i) for pat in groups.values() for i in range(first, last + 1)}
    out = Rows(meta=rows.meta)
    for r in rows:
        f, n = r[ORIGIN]
        keep = {k: v for k, v in r.items() if k not in all_cols}
        for i in range(first, last + 1):
            vals = {oc: r.get(pat.format(i=i)) for oc, pat in groups.items()}
            if all(v is None for v in vals.values()):
                continue
            missing = [groups[oc].format(i=i) for oc in spec.get("required", []) if vals.get(oc) is None]
            if missing:
                probs.append(_p(f, n, f"{f}: {entity} row {n}: group {i} has "
                                      f"{', '.join(groups[oc].format(i=i) for oc, v in vals.items() if v is not None)}"
                                      f" but {', '.join(missing)} is empty", missing[0]))
                continue
            new = dict(keep)
            new.update(vals)
            new[ORIGIN] = (f, n)
            out.append(new)
    return out, probs


# ---------------------------------------------------------------- 6. revisions

def apply_revisions(entity: str, rows: Rows, opts: dict[str, Any], id_col: str | None) -> tuple[Rows, list[Problem]]:
    """``dedupe = "identical"``, ``version_column`` (highest wins) and ``correction`` rows."""
    probs: list[Problem] = []
    if not id_col:
        return rows, probs
    corr = opts.get("correction")
    if corr:
        col, val, target = corr["column"], str(corr["value"]), corr["target"]
        base = Rows(meta=rows.meta)
        fixes = []
        for r in rows:
            (fixes if str(r.get(col)) == val else base).append(r)
        pos = {r.get(id_col): i for i, r in enumerate(base)}
        for fx in fixes:
            f, n = fx[ORIGIN]
            t = fx.get(target)
            if t not in pos:
                probs.append(_p(f, n, f"{f}: {entity} correction row {n} targets unknown {id_col} {t!r}", target))
                continue
            orig = base[pos[t]]
            new = {k: (fx[k] if k in fx and fx[k] is not None and k not in (id_col, target, col) else v)
                   for k, v in orig.items()}
            base[pos[t]] = new
        rows = base
    vcol = opts.get("version_column")
    if vcol:
        best: dict[Any, tuple[float, dict[str, Any]]] = {}
        order: list[Any] = []
        for r in rows:
            f, n = r[ORIGIN]
            try:
                v = float(str(r.get(vcol)).strip())
            except ValueError:
                probs.append(_p(f, n, f"{f}: {entity} row {n} column '{vcol}': {r.get(vcol)!r} is not a version "
                                      f"number", vcol))
                continue
            k = r.get(id_col)
            if k not in best:
                order.append(k)
                best[k] = (v, r)
            elif v == best[k][0]:
                probs.append(_p(f, n, f"{f}: {entity} {id_col} {k!r} has two rows with version {v:g}", vcol))
            elif v > best[k][0]:
                best[k] = (v, {**r, ORIGIN: best[k][1][ORIGIN]})
        rows = Rows((best[k][1] for k in order), rows.meta)
    if opts.get("dedupe") == "identical":
        seen: dict[Any, dict[str, Any]] = {}
        out = Rows(meta=rows.meta)
        for r in rows:
            k = r.get(id_col)
            if k in seen:
                a = {c: v for c, v in seen[k].items() if c != ORIGIN}
                b = {c: v for c, v in r.items() if c != ORIGIN}
                if a == b:
                    continue
            seen.setdefault(k, r)
            out.append(r)
        rows = out
    return rows, probs


def prepare(entity: str, rows: Rows, opts: dict[str, Any], bound: dict[str, str]
            ) -> tuple[Rows, Rows, list[Problem]]:
    """Run every reshaping step; return (rows, aggregate rows, problems)."""
    probs: list[Problem] = []
    rows = fix_headers(rows, opts, list(bound.values()) + list(opts.get("label_columns", [])) + list(opts.get("attribute_columns", [])))
    probs += header_problems(entity, rows, bound)
    rows, aggs, p = apply_hierarchy(entity, rows, opts)
    probs += p
    rows, p = apply_cells(entity, rows, opts)
    probs += p
    rows, p = apply_unpivot(entity, rows, opts)
    probs += p
    rows, p = apply_revisions(entity, rows, opts, bound.get("id"))
    probs += p
    return rows, aggs, probs
