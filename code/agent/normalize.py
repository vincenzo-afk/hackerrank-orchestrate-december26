"""Schema discovery and typing.

Each logical entity declares its fields with a type, whether it is required,
and a synonym list. A field binds to a physical column either explicitly
(config ``columns``) or by heuristic: exact normalized-name match against the
synonyms beats a substring match, and a type check filters candidates. Zero
matches for a required field, or a tie, raise :class:`SchemaError`. Every row
must type-check; failures are aggregated into one :class:`DataError` so no row
is ever silently dropped.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from typing import Any, Callable

from .config import Config
from .ingest import read_source
from .model import (Ad, AdLimit, Brief, ComparisonArm, Delivery, OutcomeSnapshot, Request,
                    Scope, SecondarySnapshot, Segment, Store)


class SchemaError(ValueError):
    """Raised when a logical field cannot be bound to exactly one column."""


class DataError(ValueError):
    """Raised when rows fail typing or referential checks."""


@dataclass(frozen=True)
class FieldSpec:
    """A logical field of an entity."""

    name: str
    kind: str  # str | date | num | int | bool | text
    required: bool
    synonyms: tuple[str, ...]


def F(name: str, kind: str, required: bool, *syn: str) -> FieldSpec:
    """Shorthand constructor for :class:`FieldSpec`."""
    return FieldSpec(name, kind, required, tuple(syn))


ENTITY_FIELDS: dict[str, list[FieldSpec]] = {
    "request": [
        F("id", "str", True, "caseid", "requestid", "id", "ticketid"),
        F("campaign", "str", True, "campaignid", "campaign", "programid"),
        F("question", "text", False, "question", "prompt", "ask", "requesttext", "brieftext"),
        F("cutoff", "date", True, "asof", "cutoff", "cutoffdate", "evidencecutoff", "asofdate"),
        F("deadline", "date", False, "decisiondeadline", "deadline", "decisiondate", "dueby"),
        F("budget", "num", True, "budgetusd", "budget", "remainingbudget", "budgetamount"),
        F("objective", "str", True, "objective", "goal", "primaryobjective", "optimizefor"),
        F("success_event", "str", True, "successevent", "qualifyingevent", "outcomeevent", "conversionevent"),
        F("outcome_value", "num", False, "outcomevalueusd", "outcomevalue", "unitvalue", "valueperoutcome"),
        F("incentive_cost", "num", False, "incentivecostusd", "incentivecost", "incentiveperoutcome"),
        F("secondary_metric", "str", True, "secondarymetric", "guardrailmetric", "guardrail", "protectedmetric"),
        F("secondary_operator", "str", True, "secondaryoperator", "guardrailoperator", "operator", "limitoperator"),
        F("secondary_limit", "num", True, "secondarylimitpct", "secondarylimit", "guardraillimit", "limitpct", "guardraillimitpct"),
    ],
    "ad": [
        F("id", "str", True, "adid", "id", "variantid", "creativeid"),
        F("campaign", "str", True, "campaignid", "campaign", "programid"),
        F("copy", "text", False, "adcopy", "copy", "primarytext", "body", "bodytext"),
        F("cta", "str", False, "cta", "calltoaction", "ctalabel", "button"),
        F("media", "str", False, "mediapath", "media", "assetpath", "asset", "mediafile"),
        F("source", "str", True, "adsource", "source", "origin", "owner", "ownership"),
        F("brand", "str", False, "brand", "advertiser", "brandname"),
    ],
    "scope": [
        F("id", "str", True, "scopeid", "id", "placementid"),
        F("request", "str", False, "caseid", "requestid", "ticketid"),
        F("eligible", "bool", False, "eligible", "iseligible", "bookable"),
        F("max_spend", "num", False, "maxspendusd", "maxspend", "spendcap", "capusd", "spendcapusd"),
    ],
    "delivery": [
        F("id", "str", True, "deliveryid", "id", "flightid", "runid"),
        F("scope", "str", True, "scopeid", "placementid"),
        F("ad", "str", True, "adid", "variantid", "creativeid"),
        F("date", "date", False, "deliverydate", "date", "rundate", "flightdate"),
        F("spend", "num", True, "spendusd", "spend", "cost", "costusd", "mediaspend"),
    ],
    "outcome": [
        F("id", "str", True, "reportid", "outcomereportid", "id"),
        F("delivery", "str", True, "deliveryid", "flightid", "runid"),
        F("event", "str", True, "event", "eventname", "eventtype"),
        F("stage", "str", True, "stage", "funnelstage", "kind"),
        F("count", "int", False, "count", "eventcount", "value", "total"),
        F("reported_on", "date", True, "reportedon", "reportdate", "publishedon", "asof"),
        F("settles_on", "date", False, "settleson", "settledate", "expectedon", "duedate"),
        F("definition", "text", False, "measurementdefinition", "definition", "measurementnote"),
    ],
    "secondary": [
        F("id", "str", True, "reportid", "secondaryreportid", "id"),
        F("delivery", "str", True, "deliveryid", "flightid", "runid"),
        F("metric", "str", True, "metric", "metricname", "guardrail"),
        F("numerator", "int", False, "numerator", "num", "hits", "failures"),
        F("denominator", "int", False, "denominator", "den", "base", "reviewed", "cohortsize"),
        F("window", "int", False, "windowdays", "window", "reviewwindowdays"),
        F("reported_on", "date", True, "reportedon", "reportdate", "publishedon", "asof"),
        F("settles_on", "date", False, "settleson", "settledate", "expectedon", "duedate"),
    ],
    "ad_limit": [
        F("id", "str", True, "limitid", "adlimitid", "id", "capid"),
        F("scope", "str", True, "scopeid", "placementid"),
        F("ad", "str", True, "adid", "variantid", "creativeid"),
        F("max_spend", "num", False, "maxspendusd", "maxspend", "capusd", "spendcap"),
        F("capacity", "int", False, "remainingcapacity", "capacity", "unitsleft"),
        F("effective_on", "date", False, "effectiveon", "effectivedate", "startson"),
        F("reported_on", "date", True, "reportedon", "reportdate", "publishedon"),
        F("reason", "text", False, "reason", "note", "notes", "terms"),
    ],
    "comparison": [
        F("comparison", "str", True, "comparisonid", "testid", "abtestid", "experimentid"),
        F("arm", "str", True, "armid", "arm", "variantarm"),
        F("delivery", "str", True, "deliveryid", "flightid", "runid"),
        F("assignment", "text", False, "assignmentmethod", "assignment"),
        F("changed", "text", False, "changedelement", "changed", "change", "treatment"),
        F("held_fixed", "text", False, "heldfixed", "controls", "constants"),
        F("reported_on", "date", True, "reportedon", "reportdate", "publishedon"),
    ],
    "segment": [
        F("id", "str", True, "segmentreportid", "segmentid", "id"),
        F("delivery", "str", True, "deliveryid", "flightid", "runid"),
        F("start_ms", "int", True, "segmentstartms", "startms", "fromms"),
        F("end_ms", "int", True, "segmentendms", "endms", "toms"),
        F("start_count", "int", True, "playbacksatstart", "playsatstart", "viewsatstart", "startplays"),
        F("end_count", "int", True, "playbacksatend", "playsatend", "viewsatend", "endplays"),
        F("cta_clicks", "int", False, "ctaclicks", "buttonclicks", "ctataps"),
        F("reported_on", "date", True, "reportedon", "reportdate", "publishedon"),
    ],
}


def norm_name(name: str) -> str:
    """Normalize a column name: lowercase, alphanumerics only."""
    return re.sub(r"[^a-z0-9]", "", str(name).lower())


def _type_ok(kind: str, values: list[Any]) -> bool:
    """Heuristic: do most non-null sample values fit ``kind``?"""
    sample = [v for v in values if v not in (None, "")][:50]
    if not sample:
        return True
    ok = 0
    for v in sample:
        try:
            parse_value(kind, v)
            ok += 1
        except (ValueError, TypeError):
            pass
    return ok >= 0.9 * len(sample)


def discover_columns(entity: str, rows: list[dict[str, Any]],
                     explicit: dict[str, str]) -> dict[str, str]:
    """Bind each logical field of ``entity`` to a physical column.

    Explicit bindings win and must exist. Otherwise the best heuristic match is
    used; required fields with no match, or ties at the best tier, raise.
    """
    if entity not in ENTITY_FIELDS:
        raise SchemaError(f"unknown entity '{entity}'")
    columns = list(rows[0].keys()) if rows else []
    unknown = set(explicit) - {f.name for f in ENTITY_FIELDS[entity]}
    if unknown:
        raise SchemaError(f"{entity}: config binds unknown fields {sorted(unknown)}")
    binding: dict[str, str] = {}
    used: set[str] = set()
    for f in ENTITY_FIELDS[entity]:
        if f.name in explicit:
            col = explicit[f.name]
            if col not in columns:
                raise SchemaError(f"{entity}.{f.name}: configured column '{col}' not in {columns}")
            binding[f.name] = col
            used.add(col)
    for f in ENTITY_FIELDS[entity]:
        if f.name in binding:
            continue
        scored: list[tuple[int, str]] = []
        for col in columns:
            if col in used:
                continue
            n = norm_name(col)
            score = 0
            syns = f.synonyms + ((norm_name(f.name),) if norm_name(f.name) not in f.synonyms else ())
            for rank, syn in enumerate(syns):
                if n == syn:
                    score = max(score, 100 - rank)
                elif len(syn) >= 5 and (n.startswith(syn) or n.endswith(syn)):
                    score = max(score, 50 - rank)
            if score and _type_ok(f.kind, [r.get(col) for r in rows]):
                scored.append((score, col))
        if not scored:
            if f.required:
                raise SchemaError(
                    f"{entity}.{f.name}: no column matches {list(f.synonyms)}; columns are {columns}. "
                    f"Bind it in config [entities.{entity}.columns].")
            continue
        scored.sort(key=lambda t: (-t[0], t[1]))
        if len(scored) > 1 and scored[0][0] == scored[1][0]:
            raise SchemaError(f"{entity}.{f.name}: ambiguous columns {[c for _, c in scored[:2]]}; bind one in config")
        binding[f.name] = scored[0][1]
        used.add(scored[0][1])
    return binding


_TRUE = {"1", "true", "yes", "y", "t"}
_FALSE = {"0", "false", "no", "n", "f"}


def parse_value(kind: str, value: Any) -> Any:
    """Parse one cell to ``kind``; None/empty stays None; bad values raise ValueError."""
    if value is None or (isinstance(value, str) and value.strip() == ""):
        return None
    if kind in ("str", "text"):
        return str(value).strip() if kind == "str" else str(value)
    if kind == "num":
        if isinstance(value, bool):
            raise ValueError("bool is not numeric")
        return float(str(value).replace(",", "").replace("$", "").strip())
    if kind == "int":
        f = float(str(value).strip())
        if f != int(f):
            raise ValueError(f"not an integer: {value}")
        return int(f)
    if kind == "date":
        return date.fromisoformat(str(value).strip()[:10])
    if kind == "bool":
        s = str(value).strip().lower()
        if s in _TRUE:
            return True
        if s in _FALSE:
            return False
        raise ValueError(f"not a boolean: {value}")
    raise ValueError(f"unknown kind {kind}")


def type_rows(entity: str, rows: list[dict[str, Any]], binding: dict[str, str]
              ) -> tuple[list[dict[str, Any]], list[str]]:
    """Type every row; return (typed rows with ``_extra``, error messages)."""
    specs = {f.name: f for f in ENTITY_FIELDS[entity]}
    bound_cols = set(binding.values())
    typed: list[dict[str, Any]] = []
    errors: list[str] = []
    for i, r in enumerate(rows, start=1):
        out: dict[str, Any] = {}
        for fname, spec in specs.items():
            col = binding.get(fname)
            try:
                out[fname] = parse_value(spec.kind, r.get(col)) if col else None
            except (ValueError, TypeError) as exc:
                errors.append(f"{entity} row {i} field {fname} ({col}={r.get(col)!r}): {exc}")
                out[fname] = None
                continue
            if spec.required and out[fname] is None:
                errors.append(f"{entity} row {i}: required field {fname} ({col}) is empty")
        out["_extra"] = {k: v for k, v in r.items() if k not in bound_cols}
        typed.append(out)
    return typed, errors


def _unique(entity: str, rows: list[dict[str, Any]], key: Callable[[dict], Any], errors: list[str]) -> None:
    seen: set[Any] = set()
    for r in rows:
        k = key(r)
        if k in seen:
            errors.append(f"{entity}: duplicate key {k}")
        seen.add(k)


def _brief_rows(cfg: Config, rows: list[dict[str, Any]], errors: list[str]) -> dict[str, Brief]:
    src = cfg.entities["brief"]
    pattern = src.options.get("id_pattern")
    if not pattern:
        raise SchemaError("brief entity needs an id_pattern option (regex with one group)")
    out: dict[str, Brief] = {}
    for r in rows:
        m = re.search(str(pattern), r["text"])
        if not m:
            errors.append(f"brief {r['file']}: id_pattern did not match")
            continue
        bid = m.group(1)
        if bid in out:
            errors.append(f"brief: duplicate campaign id {bid}")
        out[bid] = Brief(id=bid, text=r["text"], file=r["file"])
    return out


def build_store(cfg: Config) -> Store:
    """Read every configured source, bind schemas, type rows and build a Store.

    Raises SchemaError / DataError with every problem found; never drops rows.
    """
    errors: list[str] = []
    typed: dict[str, list[dict[str, Any]]] = {}
    bindings: dict[str, dict[str, str]] = {}
    raw_briefs: list[dict[str, Any]] = []
    for name, src in sorted(cfg.entities.items()):
        rows = read_source(src.kind, src.location, src.table, src.options)
        if name == "brief":
            raw_briefs = rows
            continue
        if not rows and name in ("request",):
            raise DataError(f"{name}: source is empty ({src.location})")
        binding = discover_columns(name, rows, src.columns)
        bindings[name] = binding
        t, errs = type_rows(name, rows, binding)
        typed[name] = t
        errors.extend(errs)

    vals = cfg.values
    client_values = {v.lower() for v in vals.get("client_source", ["campaign", "client", "own"])}
    outcome_stage = {v.lower() for v in vals.get("outcome_stage", ["outcome"])}

    def rows(e: str) -> list[dict[str, Any]]:
        return typed.get(e, [])

    _unique("request", rows("request"), lambda r: r["id"], errors)
    requests: dict[str, Request] = {}
    for r in rows("request"):
        obj_raw = r["objective"]
        objective = cfg.objectives.get(obj_raw or "", obj_raw)
        if objective not in ("minimize_cost_per_outcome", "maximize_outcomes", "maximize_net_value"):
            errors.append(f"request {r['id']}: objective '{obj_raw}' not mapped in config [objectives]")
        op = (r["secondary_operator"] or "").strip()
        if op not in ("<=", ">=", "<", ">"):
            errors.append(f"request {r['id']}: unsupported operator '{op}'")
        if r["id"] is None:
            continue
        requests[r["id"]] = Request(
            id=r["id"], campaign=r["campaign"], question=r["question"] or "", cutoff=r["cutoff"],
            deadline=r["deadline"], budget=r["budget"] if r["budget"] is not None else 0.0,
            objective=objective or "", success_event=r["success_event"],
            outcome_value=r["outcome_value"], incentive_cost=r["incentive_cost"],
            secondary_metric=r["secondary_metric"], secondary_operator=op,
            secondary_limit=r["secondary_limit"] if r["secondary_limit"] is not None else 0.0,
            extra=r["_extra"], objective_label=obj_raw or "")
        if r["budget"] is not None and r["budget"] < 0:
            errors.append(f"request {r['id']}: negative budget")

    briefs = _brief_rows(cfg, raw_briefs, errors) if "brief" in cfg.entities else {}

    _unique("ad", rows("ad"), lambda r: r["id"], errors)
    ads = {r["id"]: Ad(r["id"], r["campaign"], r["copy"], r["cta"], r["media"],
                       str(r["source"]).lower() in client_values, r["brand"]) for r in rows("ad")}

    _unique("scope", rows("scope"), lambda r: r["id"], errors)
    label_fields = tuple(cfg.entities["scope"].options.get("label_fields", ()))
    scopes = {r["id"]: Scope(r["id"], r["request"], r["eligible"], r["max_spend"], r["_extra"], label_fields)
              for r in rows("scope")}
    _unique("delivery", rows("delivery"), lambda r: r["id"], errors)
    deliveries = {r["id"]: Delivery(r["id"], r["scope"], r["ad"], r["date"], r["spend"] or 0.0, r["_extra"])
                  for r in rows("delivery")}
    _unique("outcome", rows("outcome"), lambda r: r["id"], errors)
    outcomes = {r["id"]: OutcomeSnapshot(r["id"], r["delivery"], r["event"],
                                         str(r["stage"]).lower() in outcome_stage, r["count"],
                                         r["reported_on"], r["settles_on"], r["definition"])
                for r in rows("outcome")}
    _unique("secondary", rows("secondary"), lambda r: r["id"], errors)
    secondaries = {r["id"]: SecondarySnapshot(r["id"], r["delivery"], r["metric"], r["numerator"],
                                              r["denominator"], r["window"], r["reported_on"], r["settles_on"])
                   for r in rows("secondary")}
    limits = {r["id"]: AdLimit(r["id"], r["scope"], r["ad"], r["max_spend"], r["capacity"],
                               r["effective_on"], r["reported_on"], r["reason"]) for r in rows("ad_limit")}
    arms = [ComparisonArm(r["comparison"], r["arm"], r["delivery"], r["assignment"], r["changed"],
                          r["held_fixed"], r["reported_on"]) for r in rows("comparison")]
    segments = {r["id"]: Segment(r["id"], r["delivery"], r["start_ms"], r["end_ms"], r["start_count"],
                                 r["end_count"], r["cta_clicks"], r["reported_on"]) for r in rows("segment")}

    # referential integrity
    for s in scopes.values():
        if s.request is not None and s.request not in requests and requests:
            pass  # scopes may belong to requests outside this request file (e.g. samples)
    for d in deliveries.values():
        if d.scope not in scopes:
            errors.append(f"delivery {d.id}: unknown scope {d.scope}")
        if d.ad not in ads:
            errors.append(f"delivery {d.id}: unknown ad {d.ad}")
    for coll, label in ((outcomes, "outcome"), (secondaries, "secondary"), (segments, "segment")):
        for rec in coll.values():
            if rec.delivery not in deliveries:
                errors.append(f"{label} {rec.id}: unknown delivery {rec.delivery}")
    for a in arms:
        if a.delivery not in deliveries:
            errors.append(f"comparison {a.comparison}/{a.arm}: unknown delivery {a.delivery}")
    for req in requests.values():
        if briefs and req.campaign not in briefs:
            errors.append(f"request {req.id}: no brief for campaign {req.campaign}")

    if errors:
        head = "\n".join(errors[:50])
        more = f"\n... and {len(errors) - 50} more" if len(errors) > 50 else ""
        raise DataError(f"{len(errors)} data errors:\n{head}{more}")
    return Store(requests, briefs, ads, scopes, deliveries, outcomes, secondaries, limits, arms,
                 segments, bindings)
