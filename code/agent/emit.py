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
from pathlib import Path
from typing import Any, Sequence

from . import schema
from .config import Config, OutputContract
from .reason import Plan

INTERNAL_ONLY = {"fundable", "blockers", "secondary_counts"}
JSON_ROLES = ("allocations", "decision_metrics", "creative_recommendations", "comparisons", "evidence_refs")
STATUS_KEYS = {"status", "primary_status", "secondary_status"}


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


def plan_to_cells(plan: Plan, cfg: Config) -> dict[str, str]:
    """Map a plan to output roles -> cell strings in the configured output form."""
    codec = Codec(cfg.output, cfg.decimals)
    d = cfg.decimals
    cells = {"request_id": plan.request_id,
             "unallocated": to_json(clean_number(plan.unallocated / codec.money_f, d)),
             "rationale": plan.rationale}
    for role in JSON_ROLES:
        cells[role] = to_json(clean_number(codec.encode(getattr(plan, role), plan.primary_unit), d))
    return cells


def decode_row(row: dict[str, str], cfg: Config, primary_unit: str) -> dict[str, Any]:
    """Parse one output CSV row back to internal form: {role: value}. Bad JSON raises ValueError."""
    codec = Codec(cfg.output, cfg.decimals)
    names = dict(cfg.output_columns)
    out: dict[str, Any] = {"request_id": row[names["request_id"]], "rationale": row[names["rationale"]]}
    out["unallocated"] = float(row[names["unallocated"]]) * codec.money_f
    for role in JSON_ROLES:
        out[role] = codec.decode(json.loads(row[names[role]]), primary_unit)
    return out


def render_csv(plans: Sequence[Plan], cfg: Config) -> str:
    """Render plans to CSV text with LF line endings, in the given plan order."""
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n", quoting=csv.QUOTE_MINIMAL)
    w.writerow(cfg.header)
    for p in plans:
        cells = plan_to_cells(p, cfg)
        w.writerow([cells[role] for role, _ in cfg.output_columns])
    return buf.getvalue()


def write_atomic(path: Path, text: str) -> None:
    """Write UTF-8 text (no BOM, LF) via temp file + rename."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8", newline="") as fh:
        fh.write(text)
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
