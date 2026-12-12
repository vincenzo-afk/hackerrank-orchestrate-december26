"""Offline config drafting helper. NEVER used by the agent at runtime.

``python -m tools.suggest_config --config draft.toml``

Reads the sources a (partial) config points at and PRINTS suggestions for a
person to review: a column for every unbound schema field (name similarity
plus a sample type check), the distinct raw words seen in vocabulary fields,
and metric names that still need a kind under [metrics]. Nothing is written,
and the agent never consults these guesses: the config remains the contract.
"""
from __future__ import annotations

import argparse
import re
import sys
import tomllib
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agent import schema  # noqa: E402
from agent.ingest import SourceError, read_source  # noqa: E402

# Name hints for drafting only (lowercase alphanumerics).
HINTS: dict[str, tuple[str, ...]] = {
    "id": ("id", "caseid", "requestid", "adid", "scopeid", "deliveryid", "reportid", "limitid", "segmentreportid"),
    "campaign": ("campaignid", "campaign", "programid"), "question": ("question", "prompt", "ask"),
    "cutoff": ("asof", "cutoff", "asofdate"), "deadline": ("decisiondeadline", "deadline", "dueby"),
    "budget": ("budgetusd", "budget"), "objective": ("objective", "goal"),
    "success_event": ("successevent", "qualifyingevent"), "outcome_value": ("outcomevalueusd", "outcomevalue"),
    "incentive_cost": ("incentivecostusd", "incentivecost"), "secondary_metric": ("secondarymetric", "guardrail"),
    "secondary_operator": ("secondaryoperator", "operator"), "secondary_limit": ("secondarylimitpct", "limit"),
    "copy": ("adcopy", "copy", "body"), "cta": ("cta", "calltoaction"), "media": ("mediapath", "media", "asset"),
    "source": ("adsource", "source", "owner"), "brand": ("brand", "advertiser"), "request": ("caseid", "requestid"),
    "eligible": ("eligible", "iseligible", "bookable"), "max_spend": ("maxspendusd", "maxspend", "cap", "spendcap"),
    "scope": ("scopeid", "placementid"), "ad": ("adid", "variantid", "creativeid"),
    "date": ("deliverydate", "date"), "spend": ("spendusd", "spend", "cost"), "delivery": ("deliveryid", "flightid"),
    "event": ("event", "eventname"), "stage": ("stage", "funnelstage"), "count": ("count", "eventcount"),
    "status": ("status", "reportstatus"), "reported_on": ("reportedon", "reportdate"),
    "settles_on": ("settleson", "settledate"), "definition": ("measurementdefinition", "definition"),
    "metric": ("metric", "metricname"), "numerator": ("numerator",), "denominator": ("denominator",),
    "window": ("windowdays", "window"), "capacity": ("remainingcapacity", "capacity"),
    "effective_on": ("effectiveon", "effectivedate"), "reason": ("reason", "notes", "terms"),
    "comparison": ("comparisonid", "testid"), "arm": ("armid", "arm"), "assignment": ("assignmentmethod",),
    "changed": ("changedelement", "changed"), "held_fixed": ("heldfixed", "controls"),
    "start_ms": ("segmentstartms", "startms"), "end_ms": ("segmentendms", "endms"),
    "start_count": ("playbacksatstart", "startcount"), "end_count": ("playbacksatend", "endcount"),
    "cta_clicks": ("ctaclicks",),
}


def norm(name: str) -> str:
    """Lowercase alphanumerics only."""
    return re.sub(r"[^a-z0-9]", "", str(name).lower())


def guess_column(field: schema.FieldDef, columns: list[str], used: set[str]) -> str | None:
    """Best-scoring unused column for a field by name similarity (draft only)."""
    hints = HINTS.get(field.name, ()) + (norm(field.name),)
    best: tuple[int, str] | None = None
    for c in columns:
        if c in used:
            continue
        n = norm(c)
        score = max([100 - i for i, h in enumerate(hints) if n == h] +
                    [50 - i for i, h in enumerate(hints) if len(h) >= 5 and h in n] + [0])
        if score and (best is None or score > best[0]):
            best = (score, c)
    return best[1] if best else None


def suggest(raw: dict[str, Any], base: Path) -> list[str]:
    """Build the suggestion lines for a raw config dict."""
    data_root = base / str(raw.get("data_root", "."))
    lines = ["# DRAFT ONLY - review every line before copying it into the config."]
    metric_names: set[str] = set()
    for name in schema.entity_names():
        e = raw.get("entities", {}).get(name)
        if not e or name == "brief":
            continue
        loc = str(e["path"]) if "://" in str(e["path"]) else str((data_root / str(e["path"])).resolve())
        opts = {k: v for k, v in e.items() if k not in ("kind", "path", "table", "columns", "absent", "units")}
        try:
            rows = read_source(str(e["kind"]), loc, e.get("table"), opts)
        except SourceError as exc:
            lines.append(f"# {name}: cannot read source ({exc})")
            continue
        columns = list(dict.fromkeys(k for r in rows for k in r))
        bound = dict(e.get("columns", {}))
        used = set(bound.values())
        lines.append(f"\n[entities.{name}.columns]   # source columns: {columns}")
        for f in schema.fields(name):
            if f.name in bound or f.name in e.get("absent", []):
                continue
            g = guess_column(f, columns, used)
            if g:
                used.add(g)
                lines.append(f'{f.name} = "{g}"   # REVIEW: guessed by name')
            else:
                lines.append(f"# {f.name}: no candidate; bind it or add to absent")
        for f in schema.fields(name):
            colname = bound.get(f.name)
            if colname is None:
                continue
            if f.type in ("vocab", "bool", "operator"):
                words = sorted({str(r.get(colname)) for r in rows if r.get(colname) not in (None, "")})[:20]
                lines.append(f"# {name}.{f.name} raw words: {words}  -> map them under [vocab]")
            if f.type == "metric":
                metric_names |= {str(r.get(colname)) for r in rows if r.get(colname) not in (None, "")}
    missing = sorted(metric_names - set(raw.get("metrics", {})))
    if missing:
        lines.append("\n[metrics]   # REVIEW: choose cost | count | value | rate for each")
        lines += [f'{m} = "?"' for m in missing]
    return lines


def main(argv: list[str] | None = None) -> int:
    """Print suggestions for the given (partial) config."""
    ap = argparse.ArgumentParser(prog="suggest-config")
    ap.add_argument("--config", required=True)
    a = ap.parse_args(argv)
    path = Path(a.config).resolve()
    with open(path, "rb") as fh:
        raw = tomllib.load(fh)
    print("\n".join(suggest(raw, path.parent)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
