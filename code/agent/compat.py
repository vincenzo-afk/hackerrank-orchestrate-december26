"""Schema evolution and metric-definition versioning.

``snapshot(cfg)`` records, per entity, the source columns, which of them the config binds,
and a coarse inferred type of each bound column; and per metric, a fingerprint of its
definition (config spec + declared semantics) with the declared ``version`` if any.
The run manifest stores the snapshot; ``compare(old, new)`` classifies the drift:

* compatible -- a column added, an unbound column removed, row counts changed;
* breaking   -- a bound column removed (with a rename hint when a new column is close),
                a bound column's inferred type changed, an entity appeared or vanished;
* metric     -- a definition changed without a version bump (breaking), or a version bump
                (reported, compatible: the change was declared).
"""
from __future__ import annotations

import difflib
import hashlib
import json
import re
from typing import Any

from .config import Config
from .prepare import ORIGIN, read_entity

_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}")
_INT = re.compile(r"^[+-]?\d+$")
_NUM = re.compile(r"^[+-]?(\d+[.,]?\d*|\.\d+)([eE][+-]?\d+)?$")
SAMPLE = 200


def _type(values: list[Any]) -> str:
    vals = [str(v).strip() for v in values if v is not None and str(v).strip() != ""][:SAMPLE]
    if not vals:
        return "empty"
    for name, rx in (("int", _INT), ("number", _NUM), ("date", _DATE)):
        if all(rx.match(v) for v in vals):
            return name
    return "text"


def metric_definitions(cfg: Config) -> dict[str, dict[str, Any]]:
    """Fingerprint of each metric's definition; ``version`` is the declared one (None when undeclared)."""
    sem = cfg.raw.get("semantics", {})
    out = {}
    for name, raw in sorted(cfg.raw.get("metrics", {}).items()):
        spec = dict(raw) if isinstance(raw, dict) else {"kind": str(raw)}
        version = spec.pop("version", None)
        kind = spec.get("kind")
        basis = {"spec": spec, "semantics": sem.get("secondary") if kind == "rate" else sem.get("outcome")}
        out[str(name)] = {"version": None if version is None else str(version),
                          "sha256": hashlib.sha256(json.dumps(basis, sort_keys=True).encode()).hexdigest()[:16]}
    return out


def snapshot(cfg: Config) -> dict[str, Any]:
    """Source schemas and metric definitions as they are now."""
    ents: dict[str, Any] = {}
    for name, src in sorted(cfg.entities.items()):
        try:
            rows, _ = read_entity(name, src.kind, src.location, src.table, dict(src.options))
        except Exception as exc:  # noqa: BLE001 - an unreadable source is itself a schema fact
            ents[name] = {"error": type(exc).__name__}
            continue
        hdr = rows.meta.get("header") or (list(rows[0]) if rows else [])
        cols = sorted(str(c) for c in hdr if c != ORIGIN)
        bound = sorted(set(src.columns.values()) & set(cols))
        ents[name] = {"columns": cols, "bound": bound, "rows": len(rows),
                      "types": {c: _type([r.get(c) for r in rows[:SAMPLE]]) for c in bound}}
    return {"entities": ents, "metrics": metric_definitions(cfg)}


def compare(old: dict[str, Any], new: dict[str, Any]) -> list[dict[str, str]]:
    """Classified differences, deterministic order. kind is compatible | breaking."""
    out: list[dict[str, str]] = []

    def add(kind: str, where: str, msg: str) -> None:
        out.append({"kind": kind, "where": where, "message": msg})

    oe, ne = old.get("entities", {}), new.get("entities", {})
    for e in sorted(set(oe) | set(ne)):
        if e not in ne:
            add("breaking", e, "entity no longer configured")
            continue
        if e not in oe:
            add("breaking", e, "entity newly configured (no baseline)")
            continue
        a, b = oe[e], ne[e]
        if "error" in a or "error" in b:
            if a.get("error") != b.get("error"):
                add("breaking", e, f"readability changed: {a.get('error', 'ok')} -> {b.get('error', 'ok')}")
            continue
        added = sorted(set(b["columns"]) - set(a["columns"]))
        removed = sorted(set(a["columns"]) - set(b["columns"]))
        for c in added:
            add("compatible", f"{e}.{c}", "column added")
        for c in removed:
            if c in a["bound"]:
                near = difflib.get_close_matches(c, added, n=1, cutoff=0.6)
                hint = f"; renamed to '{near[0]}'? rebind entities.{e}.columns" if near else ""
                add("breaking", f"{e}.{c}", f"bound column removed{hint}")
            else:
                add("compatible", f"{e}.{c}", "unbound column removed")
        for c in sorted(set(a.get("types", {})) & set(b.get("types", {}))):
            ta, tb = a["types"][c], b["types"][c]
            if ta != tb and not {ta, tb} <= {"int", "number"} and "empty" not in (ta, tb):
                add("breaking", f"{e}.{c}", f"inferred type changed {ta} -> {tb}")
        if a.get("rows") != b.get("rows"):
            add("compatible", e, f"rows {a.get('rows')} -> {b.get('rows')}")
    om, nm = old.get("metrics", {}), new.get("metrics", {})
    for m in sorted(set(om) | set(nm)):
        if m not in nm:
            add("breaking", f"metrics.{m}", "metric removed")
        elif m not in om:
            add("compatible", f"metrics.{m}", "metric added")
        elif om[m]["sha256"] != nm[m]["sha256"]:
            if om[m]["version"] == nm[m]["version"]:
                add("breaking", f"metrics.{m}",
                    f"definition changed without a version bump (version {nm[m]['version']}); "
                    f"declare metrics.{m}.version so earlier results are not compared as equal")
            else:
                add("compatible", f"metrics.{m}", f"definition versioned {om[m]['version']} -> {nm[m]['version']}")
        elif om[m]["version"] != nm[m]["version"]:
            add("compatible", f"metrics.{m}", f"version {om[m]['version']} -> {nm[m]['version']} (definition unchanged)")
    return out
