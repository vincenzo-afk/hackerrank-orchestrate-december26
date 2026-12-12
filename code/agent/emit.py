"""Output contract: internal plan -> configured CSV (and back, for the evaluator).

Plans are built with internal keys, enum words and units (USD, percent). This
module is the only place that turns them into the configured output: key
names (``output.keys``), status/operator/unit words, money and rate units, and
decimals. :func:`decode_row` is the exact inverse used by the evaluator.
"""
from __future__ import annotations

import csv
import io
import json
import os
import sqlite3
import tempfile
from pathlib import Path
from typing import Any, Callable, Sequence

from . import schema
from .config import Config, OutputContract
from .reason import Plan

INTERNAL_ONLY = {"fundable", "blockers", "secondary_counts"}
JSON_ROLES = ("allocations", "decision_metrics", "creative_recommendations", "comparisons", "evidence_refs")
STATUS_KEYS = {"status", "primary_status", "secondary_status"}
OBJECT_KEYS = ("scope", "primary", "secondary")  # internal keys whose values are nested objects
FORMULA_START = ("=", "+", "-", "@")
ALLOCATION_ROLES = ("request_id", "ad_variant_id", "scope_id", "allocation", "unallocated", "rationale")


class OutputContractError(RuntimeError):
    """A plan holds a key or word the output contract cannot express."""


def to_json(value: Any) -> str:
    """Compact, stable JSON (no whitespace, UTF-8 kept)."""
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def clean_number(x: Any, decimals: int) -> Any:
    """Round floats to ``decimals``; integral floats become ints. Recurses into containers."""
    if isinstance(x, bool) or x is None:
        return x
    if isinstance(x, float):
        r = round(x, decimals)
        return int(r) if r.is_integer() else r
    if isinstance(x, dict):
        return {k: clean_number(v, decimals) for k, v in x.items()}
    if isinstance(x, list):
        return [clean_number(v, decimals) for v in x]
    return x


class Codec:
    """Bidirectional mapping between internal and output representation."""

    def __init__(self, out: OutputContract, decimals: int):
        self.out = out
        self.decimals = decimals
        self.money_keys, self.rate_keys = schema.money_keys(), schema.rate_keys()
        self.money_f = schema.unit_factors("money")[out.money_unit]
        self.rate_f = schema.unit_factors("rate")[out.rate_unit]
        self.key_back = {v: k for k, v in out.keys.items()}
        self.status_back = {v: k for k, v in out.status_words.items()}
        self.op_back = {v: k for k, v in out.operator_words.items()}
        self.unit_back = {v: k for k, v in out.unit_words.items()}

    def _factor(self, family: str | None) -> float:
        return {"money": self.money_f, "rate": self.rate_f}.get(family or "", 1.0)

    def _family(self, key: str, parent: dict[str, Any], primary_unit: str) -> str | None:
        if key in self.money_keys:
            return "money"
        if key in self.rate_keys:
            return "rate"
        if key == "primary_value":
            return primary_unit
        if key == "value" and "unit" in parent:
            return str(parent["unit"])
        return None

    def encode(self, obj: Any, primary_unit: str) -> Any:
        """Internal -> output form."""
        if isinstance(obj, list):
            return [self.encode(v, primary_unit) for v in obj]
        if not isinstance(obj, dict):
            return obj
        out: dict[str, Any] = {}
        for k, v in obj.items():
            if k in INTERNAL_ONLY:
                continue
            if k not in self.out.keys:
                raise OutputContractError(f"internal key '{k}' has no mapping in config [output.keys]")
            fam = self._family(k, obj, primary_unit)
            if fam and isinstance(v, (int, float)) and not isinstance(v, bool):
                v = v / self._factor(fam)
            elif k in STATUS_KEYS and v is not None:
                v = self.out.status_words[v]
            elif k == "operator":
                v = self.out.operator_words[v]
            elif k == "unit":
                v = self.out.unit_words[v]
            else:
                v = self.encode(v, primary_unit)
            out[self.out.keys[k]] = v
        return out

    def decode(self, obj: Any, primary_unit: str) -> Any:
        """Output -> internal form (inverse of :meth:`encode`)."""
        if isinstance(obj, list):
            return [self.decode(v, primary_unit) for v in obj]
        if not isinstance(obj, dict):
            return obj
        inner = {self.key_back.get(k, k): v for k, v in obj.items()}
        if "unit" in inner and isinstance(inner["unit"], str):
            inner["unit"] = self.unit_back.get(inner["unit"], inner["unit"])
        out: dict[str, Any] = {}
        for k, v in inner.items():
            fam = self._family(k, inner, primary_unit)
            if fam and isinstance(v, (int, float)) and not isinstance(v, bool):
                v = v * self._factor(fam)
            elif k in STATUS_KEYS and isinstance(v, str):
                v = self.status_back.get(v, v)
            elif k == "operator" and isinstance(v, str):
                v = self.op_back.get(v, v)
            elif k != "unit":
                v = self.decode(v, primary_unit)
            out[k] = v
        return out


def flatten(obj: Any, keys: dict[str, str]) -> Any:
    """Flatten nested objects one level: {'scope': {'scope_id': x}} -> {'scope.scope_id': x} (output key names)."""
    if isinstance(obj, list):
        return [flatten(v, keys) for v in obj]
    if not isinstance(obj, dict):
        return obj
    nested = {keys[k] for k in OBJECT_KEYS if k in keys}
    out: dict[str, Any] = {}
    for k, v in obj.items():
        if k in nested and isinstance(v, dict):
            for sk, sv in v.items():
                out[f"{k}.{sk}"] = sv
        else:
            out[k] = flatten(v, keys)
    return out


def unflatten(obj: Any, keys: dict[str, str]) -> Any:
    """Inverse of :func:`flatten`."""
    if isinstance(obj, list):
        return [unflatten(v, keys) for v in obj]
    if not isinstance(obj, dict):
        return obj
    nested = sorted((keys[k] for k in OBJECT_KEYS if k in keys), key=len, reverse=True)
    out: dict[str, Any] = {}
    for k, v in obj.items():
        parent = next((n for n in nested if k.startswith(n + ".")), None)
        if parent is not None:
            out.setdefault(parent, {})[k[len(parent) + 1:]] = v
        else:
            out[k] = unflatten(v, keys)
    return out


def plan_values(plan: Plan, cfg: Config) -> dict[str, Any]:
    """Map a plan to output role -> value (JSON-able objects, not yet serialized)."""
    codec = Codec(cfg.output, cfg.decimals)
    d = cfg.decimals
    vals: dict[str, Any] = {"request_id": plan.request_id,
                            "unallocated": clean_number(plan.unallocated / codec.money_f, d),
                            "rationale": plan.rationale}
    for role in JSON_ROLES:
        v = clean_number(codec.encode(getattr(plan, role), plan.primary_unit), d)
        vals[role] = flatten(v, cfg.output.keys) if cfg.output_opts.get("flatten") else v
    return vals


def plan_to_cells(plan: Plan, cfg: Config) -> dict[str, str]:
    """Map a plan to output roles -> cell strings in the configured output form."""
    vals = plan_values(plan, cfg)
    cells = {"request_id": plan.request_id, "unallocated": to_json(vals["unallocated"]), "rationale": plan.rationale}
    for role in JSON_ROLES:
        cells[role] = to_json(vals[role])
    return cells


def _parse_cell(v: Any) -> Any:
    return json.loads(v) if isinstance(v, str) else v


def decode_row(row: dict[str, Any], cfg: Config, primary_unit: str) -> dict[str, Any]:
    """Parse one request-level output record back to internal form: {role: value}. Bad JSON raises ValueError.

    Cells may be JSON text (csv, sqlite) or already-parsed values (json, jsonl).
    """
    names = dict(cfg.output_columns)
    return decode_cells({role: row[name] for role, name in names.items()}, cfg, primary_unit)


def decode_cells(cells: dict[str, Any], cfg: Config, primary_unit: str) -> dict[str, Any]:
    """Decode request-level cells keyed by role (as stored in trace files) to internal form."""
    codec = Codec(cfg.output, cfg.decimals)
    out: dict[str, Any] = {"request_id": cells["request_id"], "rationale": cells.get("rationale") or ""}
    out["unallocated"] = float(_parse_cell(cells["unallocated"])) * codec.money_f
    for role in JSON_ROLES:
        v = _parse_cell(cells[role])
        if cfg.output_opts.get("flatten"):
            v = unflatten(v, cfg.output.keys)
        out[role] = codec.decode(v, primary_unit)
    return out


def _escape(cell: Any, on: bool) -> Any:
    if on and isinstance(cell, str) and cell.startswith(FORMULA_START):
        return "'" + cell
    return cell


def _unescape(cell: Any, on: bool) -> Any:
    if on and isinstance(cell, str) and cell.startswith("'") and cell[1:2] in FORMULA_START:
        return cell[1:]
    return cell


def records(plans: Sequence[Plan], cfg: Config) -> list[dict[str, Any]]:
    """Output records (column name -> value) in plan order, honoring granularity, include and rationale mode."""
    o = cfg.output_opts
    names = dict(cfg.output_columns)
    out: list[dict[str, Any]] = []
    for p in plans:
        if o["include"] == "funded" and not p.allocations:
            continue
        vals = plan_values(p, cfg)
        if o["granularity"] == "allocation":
            codec = Codec(cfg.output, cfg.decimals)
            items = [(a["ad_variant_id"], a["scope"]["scope_id"], clean_number(a["allocation_usd"] / codec.money_f,
                                                                               cfg.decimals)) for a in p.allocations]
            for ad, scope, amt in items or [(None, None, 0)]:
                rec = {"request_id": p.request_id, "ad_variant_id": ad, "scope_id": scope, "allocation": amt,
                       "unallocated": vals["unallocated"], "rationale": p.rationale}
                out.append({names[r]: rec[r] for r, _ in cfg.output_columns})
            continue
        out.append({name: vals[role] for role, name in cfg.output_columns})
    return out


def _csv_writer(recs: list[dict[str, Any]], cfg: Config) -> bytes:
    o = cfg.output_opts
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator=o["newline"], quoting=csv.QUOTE_MINIMAL, delimiter=o["delimiter"])
    w.writerow(cfg.header)
    for r in recs:
        w.writerow([_escape(v if isinstance(v, str) or v is None else to_json(v), o["escape_formulas"])
                    if v is not None else "" for v in r.values()])
    return buf.getvalue().encode(o["encoding"])


def _json_writer(recs: list[dict[str, Any]], cfg: Config) -> bytes:
    nl = cfg.output_opts["newline"]
    return (json.dumps(recs, ensure_ascii=False, indent=1) + nl).replace("\n", nl).encode(cfg.output_opts["encoding"])


def _jsonl_writer(recs: list[dict[str, Any]], cfg: Config) -> bytes:
    nl = cfg.output_opts["newline"]
    return "".join(to_json(r) + nl for r in recs).encode(cfg.output_opts["encoding"])


def _sqlite_writer(recs: list[dict[str, Any]], cfg: Config) -> bytes:
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "out.sqlite"
        con = sqlite3.connect(path)
        cols = ", ".join('"' + c.replace('"', '""') + '" text' for c in cfg.header)
        con.execute(f"create table plans ({cols})")
        con.executemany(f"insert into plans values ({', '.join('?' * len(cfg.header))})",
                        [[v if isinstance(v, str) or v is None else to_json(v) for v in r.values()] for r in recs])
        con.commit()
        con.close()
        return path.read_bytes()


WRITERS: dict[str, Callable[[list[dict[str, Any]], Config], bytes]] = {
    "csv": _csv_writer, "json": _json_writer, "jsonl": _jsonl_writer, "sqlite": _sqlite_writer}


def render(plans: Sequence[Plan], cfg: Config) -> bytes:
    """Render plans in the configured output format (bytes, in plan order)."""
    return WRITERS[cfg.output_opts["format"]](records(plans, cfg), cfg)


def read_records(data: bytes, cfg: Config) -> tuple[list[str], list[dict[str, Any]]]:
    """Read rendered output back into (header, records); the evaluator's only reader."""
    o = cfg.output_opts
    fmt = o["format"]
    if fmt == "sqlite":
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "out.sqlite"
            path.write_bytes(data)
            con = sqlite3.connect(path)
            cur = con.execute("select * from plans order by rowid")
            header = [c[0] for c in cur.description]
            rows = [dict(zip(header, r)) for r in cur.fetchall()]
            con.close()
        return header, rows
    text = data.decode(o["encoding"])
    if fmt == "csv":
        reader = csv.reader(io.StringIO(text, newline=""), delimiter=o["delimiter"])
        rows_l = list(reader)
        header = rows_l[0] if rows_l else []
        return header, [{h: _unescape(v, o["escape_formulas"]) for h, v in zip(header, r)} for r in rows_l[1:]]
    if fmt == "json":
        recs = json.loads(text)
    else:
        recs = [json.loads(line) for line in text.splitlines() if line.strip()]
    return (list(recs[0]) if recs else list(cfg.header)), recs


def request_records(recs: list[dict[str, Any]], cfg: Config) -> list[dict[str, Any]]:
    """Group allocation-granularity records back into one request-level record each (other roles empty)."""
    if cfg.output_opts["granularity"] != "allocation":
        return recs
    names = dict(cfg.output_columns)
    k = cfg.output.keys
    out: dict[str, dict[str, Any]] = {}
    for r in recs:
        rid = r[names["request_id"]]
        cur = out.setdefault(rid, {"request_id": rid, "allocations": [], "unallocated": r[names["unallocated"]],
                                   "rationale": r.get(names.get("rationale", ""), "")})
        if r[names["ad_variant_id"]] not in (None, ""):
            cur["allocations"].append({k["ad_variant_id"]: r[names["ad_variant_id"]],
                                       k["scope"]: {k["scope_id"]: r[names["scope_id"]]},
                                       k["allocation_usd"]: float(_parse_cell(r[names["allocation"]]))})
    return list(out.values())


def render_csv(plans: Sequence[Plan], cfg: Config) -> str:
    """Render plans to CSV text (the default output format), in the given plan order."""
    return render(plans, cfg).decode(cfg.output_opts["encoding"])


def write_atomic(path: Path, text: str) -> None:
    """Write UTF-8 text (no BOM, LF) via temp file + rename."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8", newline="") as fh:
        fh.write(text)
    os.replace(tmp, path)


def write_bytes(path: Path, data: bytes) -> None:
    """Write bytes exactly via temp file + rename."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_bytes(data)
    os.replace(tmp, path)


def trace_name(index: int, request_id: str) -> str:
    """Trace file name: source position plus a filesystem-safe form of the opaque request ID."""
    safe = "".join(ch if ch.isalnum() or ch in "-_." else "_" for ch in request_id)
    return f"{index:04d}_{safe}.json"


def write_traces(plans: Sequence[Plan], traces_dir: Path, cfg: Config) -> None:
    """Write one JSON trace per plan (output cells + internal reasoning), replacing old traces."""
    traces_dir.mkdir(parents=True, exist_ok=True)
    for old in traces_dir.glob("*.json"):
        old.unlink()
    for i, p in enumerate(plans, start=1):
        body = {"request_id": p.request_id, "trace": p.trace,
                "plan": {**plan_to_cells(p, cfg), "decision_metrics_internal": p.decision_metrics}}
        write_atomic(traces_dir / trace_name(i, p.request_id),
                     json.dumps(clean_number(body, cfg.decimals), ensure_ascii=False, indent=1) + "\n")
