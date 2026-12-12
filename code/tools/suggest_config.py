"""Offline config drafting helper. NEVER used by the agent at runtime.

``python -m tools.suggest_config --config draft.toml``

Reads the sources a (partial) config points at and PRINTS suggestions for a
person to review:

- a profile of every source column (inferred type, null share, distinct values, candidate key);
- a column for every unbound schema field, with a confidence (name similarity plus the share of
  sample values that parse as the field's type);
- candidate relationships (a column whose values are contained in another entity's unique column);
- unit hints read from column names;
- the distinct raw words seen in vocabulary fields, and metric names that still need a kind.

With ``--out FILE`` the draft is also written to FILE, starting with ``draft_unapproved = true``.
``agent.config.load_config`` refuses any config that contains that key, so a draft cannot run
until a person has reviewed it and deleted the line. The agent never consults these guesses:
the config remains the contract.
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


TYPE_CHECKS = {"int": "int", "count": "int", "money": "number", "number": "number", "percent": "number",
               "date": "date", "datetime": "date", "bool": "word", "vocab": "word", "operator": "word"}
UNIT_HINTS = (("cents", "money", "cents"), ("micros", "money", "micros"), ("usd", "money", "USD"),
              ("eur", "money", "EUR"), ("pct", "percent", "percent"), ("percent", "percent", "percent"),
              ("bps", "percent", "basis_points"), ("ms", "duration", "ms"), ("seconds", "duration", "s"),
              ("days", "duration", "days"))


def infer_type(values: list[Any]) -> tuple[str, float]:
    """(type, share of non-empty values that fit it): int, number, date (ISO-like), or text."""
    vals = [str(v).strip() for v in values if v not in (None, "")]
    if not vals:
        return "empty", 1.0
    for t, rx in (("int", r"^-?\d+$"), ("number", r"^-?[\d,]*\.?\d+$"),
                  ("date", r"^\d{4}-\d{2}-\d{2}([T ][\d:.]+(Z|[+-]\d{2}:?\d{2})?)?$")):
        share = sum(bool(re.match(rx, v)) for v in vals) / len(vals)
        if share >= 0.95:
            return t, share
    return "text", 1.0


def profile_columns(rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Per column: inferred type and fit, null share, distinct count, unique (candidate key), 3 samples."""
    cols = list(dict.fromkeys(k for r in rows for k in r))
    out: dict[str, dict[str, Any]] = {}
    for c in cols:
        vals = [r.get(c) for r in rows]
        present = [v for v in vals if v not in (None, "")]
        t, fit = infer_type(vals)
        out[c] = {"type": t, "fit": round(fit, 3), "null_share": round(1 - len(present) / max(len(vals), 1), 3),
                  "distinct": len({str(v) for v in present}),
                  "unique": bool(present) and len({str(v) for v in present}) == len(present) == len(vals),
                  "samples": [str(v)[:30] for v in present[:3]]}
    return out


def type_fit(field: schema.FieldDef, prof: dict[str, Any]) -> float:
    """Share of the column's values that fit the field's type family (1.0 for text-like fields)."""
    want = TYPE_CHECKS.get(field.type)
    if want is None or want == "word":
        return 1.0
    have = prof["type"]
    if want == "number":
        return prof["fit"] if have in ("int", "number") else 0.0
    return prof["fit"] if have == want else 0.0


def score_column(field: schema.FieldDef, columns: list[str], used: set[str],
                 profiles: dict[str, dict[str, Any]]) -> tuple[str, float, str] | None:
    """(column, score 0-1, confidence word) for the best unused column, or None."""
    hints = HINTS.get(field.name, ()) + (norm(field.name),)
    best: tuple[float, str] | None = None
    for c in columns:
        if c in used:
            continue
        n = norm(c)
        name = max([1.0 - 0.02 * i for i, h in enumerate(hints) if n == h] +
                   [0.6 - 0.02 * i for i, h in enumerate(hints) if len(h) >= 5 and h in n] + [0.0])
        if not name:
            continue
        sc = round(name * (0.5 + 0.5 * type_fit(field, profiles.get(c, {"type": "text", "fit": 1.0}))), 3)
        if best is None or sc > best[0]:
            best = (sc, c)
    if best is None:
        return None
    word = "high" if best[0] >= 0.9 else "medium" if best[0] >= 0.5 else "low"
    return best[1], best[0], word


def relationships(tables: dict[str, dict[str, Any]]) -> list[tuple[str, str, str, str, float]]:
    """(entity, column, referenced entity, referenced unique column, coverage) where values are contained."""
    out = []
    keys = {(e, c): {str(r.get(c)) for r in t["rows"] if r.get(c) not in (None, "")}
            for e, t in tables.items() for c, p in t["profile"].items() if p["unique"]}
    for e, t in tables.items():
        for c, p in t["profile"].items():
            vals = {str(r.get(c)) for r in t["rows"] if r.get(c) not in (None, "")}
            if not vals or p["type"] == "empty":
                continue
            for (ke, kc), kv in keys.items():
                if ke == e or not kv:
                    continue
                cover = len(vals & kv) / len(vals)
                if cover >= 0.9:
                    out.append((e, c, ke, kc, round(cover, 3)))
    return sorted(out)


def unit_hint(column: str) -> str | None:
    n = norm(column)
    for token, family, unit in UNIT_HINTS:
        if n.endswith(token):
            return f"{family}: {unit}"
    return None


def suggest(raw: dict[str, Any], base: Path) -> list[str]:
    """Build the suggestion lines for a raw config dict."""
    data_root = base / str(raw.get("data_root", "."))
    lines = ["# DRAFT ONLY - review every line before copying it into the config."]
    metric_names: set[str] = set()
    tables: dict[str, dict[str, Any]] = {}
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
        profiles = profile_columns(rows)
        tables[name] = {"rows": rows, "profile": profiles}
        bound = dict(e.get("columns", {}))
        used = set(bound.values())
        lines.append(f"\n# ---- {name}: {len(rows)} rows; column profile (type fit, nulls, distinct, key?, unit hint)")
        for c, p in profiles.items():
            u = unit_hint(c)
            lines.append(f"#   {c}: {p['type']} ({p['fit']:.0%}), nulls {p['null_share']:.0%}, distinct {p['distinct']}"
                         + (", candidate key" if p["unique"] else "") + (f", unit? {u}" if u else "")
                         + f", e.g. {p['samples']}")
        lines.append(f"[entities.{name}.columns]   # source columns: {columns}")
        for f in schema.fields(name):
            if f.name in bound or f.name in e.get("absent", []):
                continue
            g = score_column(f, columns, used, profiles)
            if g:
                used.add(g[0])
                lines.append(f'{f.name} = "{g[0]}"   # REVIEW: confidence {g[2]} ({g[1]:.2f}: name match x type fit)')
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
    rels = relationships(tables)
    if rels:
        lines.append("\n# ---- candidate relationships (values contained in another entity's unique column)")
        lines += [f"#   {e}.{c} -> {ke}.{kc}  (coverage {cov:.0%}; REVIEW: containment is evidence, not proof)"
                  for e, c, ke, kc, cov in rels]
    missing = sorted(metric_names - set(raw.get("metrics", {})))
    if missing:
        lines.append("\n[metrics]   # REVIEW: choose cost | count | value | rate for each")
        lines += [f'{m} = "?"' for m in missing]
    return lines


def main(argv: list[str] | None = None) -> int:
    """Print suggestions for the given (partial) config."""
    ap = argparse.ArgumentParser(prog="suggest-config")
    ap.add_argument("--config", required=True)
    ap.add_argument("--out", help="also write the draft here (marked draft_unapproved; the agent refuses it)")
    a = ap.parse_args(argv)
    path = Path(a.config).resolve()
    with open(path, "rb") as fh:
        raw = tomllib.load(fh)
    lines = suggest(raw, path.parent)
    print("\n".join(lines))
    if a.out:
        out = Path(a.out).resolve()
        if out == path:
            print("refusing to overwrite the config itself; write the draft elsewhere", file=sys.stderr)
            return 2
        out.write_text("draft_unapproved = true   # delete this line only after reviewing every suggestion\n"
                       + "\n".join(lines) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
