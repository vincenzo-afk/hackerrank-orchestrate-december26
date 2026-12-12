"""Startup contract check and store construction.

Reads every configured source once, reshapes it as declared (``prepare``),
checks it against ``config/schema.json`` and the config, normalizes every bound
field and builds the :class:`Store`.

Every problem found anywhere is collected — never stopping at the first — and
raised together in ONE :class:`ContractError`, ordered by file, then row, then
column. Each data problem names file, entity, row, column, field, the value,
what was expected, and where relevant the config key that fixes it.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

from . import schema
from .config import Config, EntitySource
from .ingest import SourceError
from .model import (Ad, AdLimit, Brief, ComparisonArm, Delivery, OutcomeSnapshot, Request, Scope,
                    SecondarySnapshot, Segment, Store)
from .prepare import ORIGIN, near_miss, prepare, read_entity, sum_check_problems
from .vocab import (Cap, CapKind, MetricKind, NumberFormat, Op, ParseError, build_word_map, clean, convert,
                    has_offset, map_word, parse_cap, parse_count, parse_date, parse_iso_duration_seconds,
                    parse_number)

MAX_LISTED = 200
CITABLE = ("request", "brief", "ad", "scope", "delivery", "outcome", "secondary", "ad_limit", "segment")
EXPECT = {
    "money": "a number in unit '{unit}'", "rate": "a number in unit '{unit}'", "count": "a whole number >= 0",
    "number": "a number", "duration_ms": "a duration in unit '{unit}'", "duration_days": "a duration in unit '{unit}'",
    "date": "a date in formats {formats}", "bool": "a word listed in [vocab.boolean]",
    "operator": "a word listed in [vocab.operators]", "vocab": "a word listed in [vocab.{vocab}]",
    "metric": "a metric name listed in [metrics]", "cap": "a number or text matching [caps.text_patterns]",
}


class ContractError(ValueError):
    """The input data does not satisfy the config contract. Lists every problem."""

    def __init__(self, problems: list[str]):
        self.problems = problems
        shown = problems[:MAX_LISTED]
        more = f"\n  ... and {len(problems) - MAX_LISTED} more" if len(problems) > MAX_LISTED else ""
        super().__init__(f"{len(problems)} contract problem(s):\n  - " + "\n  - ".join(shown) + more)


class Problems:
    """Problem list: de-duplicated, then sorted by (file, row, column); general problems first."""

    def __init__(self) -> None:
        self._items: dict[str, tuple[Any, ...]] = {}
        self.unreadable: set[str] = set()  # entities whose source could not be read (no knock-on reports)

    def add(self, msg: str, key: tuple[Any, ...] = ("", 0, "")) -> None:
        """Record a problem once, with its sort key (file, row, column)."""
        self._items.setdefault(msg, key)

    @property
    def items(self) -> list[str]:
        """Messages in report order."""
        return [m for m, _ in sorted(self._items.items(), key=lambda kv: (str(kv[1][0]), kv[1][1], str(kv[1][2])))]

    def __bool__(self) -> bool:
        return bool(self._items)


@dataclass
class Normalizer:
    """Turns raw cells into internal values for one config."""

    cfg: Config
    word_maps: dict[str, dict[str, str]]

    @classmethod
    def from_config(cls, cfg: Config, problems: Problems) -> "Normalizer":
        """Build word maps from config vocab tables; clashes are problems."""
        maps: dict[str, dict[str, str]] = {}
        members = {"boolean": ["true", "false"], "operators": schema.enum_values("operator"),
                   "ad_source": schema.enum_values("ad_source"), "stage": schema.enum_values("stage"),
                   "status": schema.enum_values("status"),
                   "comparison_input_status": schema.enum_values("comparison_input_status")}
        for name, table in cfg.vocab.items():
            try:
                maps[name] = build_word_map(table, members.get(name, list(table)), name)
            except ParseError as exc:
                problems.add(str(exc))
        return cls(cfg, maps)

    def words(self, name: str) -> dict[str, str]:
        """Word map for a vocabulary; missing table is a config problem."""
        if name not in self.word_maps:
            raise ParseError(f"missing config: vocab.{name}")
        return self.word_maps[name]

    def number_format(self, src: EntitySource) -> NumberFormat:
        """Entity override of [numbers], else the global format."""
        o = src.options.get("numbers")
        if not o:
            return self.cfg.number_format
        g = self.cfg.number_format
        return NumberFormat(str(o.get("decimal_separator", g.decimal_separator)),
                            str(o.get("thousands_separator", g.thousands_separator)),
                            tuple(o.get("strip_symbols", g.strip_symbols)), str(o.get("grouping", g.grouping)),
                            str(o.get("digits", g.digits)))

    def missing_words(self, src: EntitySource, field: str) -> set[str]:
        """Words that mean 'missing' for a field (cached per entity and field)."""
        cache = self.__dict__.setdefault("_missing_cache", {})
        key = (src.entity, field)
        if key not in cache:
            per = src.options.get("missing", {}).get(field, [])
            cache[key] = {clean(w).lower() for w in (*self.cfg.missing, *per)}
        return cache[key]

    def unit_factor(self, family: str, unit: str) -> float:
        """Factor from ``unit`` into the family's internal unit (money may use a declared FX rate)."""
        f = schema.unit_factors(family)
        if unit in f:
            return float(f[unit])
        if family == "money" and f"{unit}_USD" in self.cfg.fx:
            return self.cfg.fx[f"{unit}_USD"]
        raise ParseError(f"unknown {family} unit {unit!r} (known: {sorted(f)}"
                         + ("; non-USD currencies need [fx].<UNIT>_USD" if family == "money" else "") + ")")

    def parse(self, f: schema.FieldDef, src: EntitySource, raw: Any, unit: str | None = None) -> Any:
        """Normalize one cell for field ``f``. Raises ParseError with a precise message."""
        cfg = self.cfg
        fmt = self.number_format(src)
        unit = unit or src.units.get(f.name)
        if raw is not None and f.type != "text" and not isinstance(raw, bool) and self.missing_words(src, f.name):
            key = str(int(raw)) if isinstance(raw, float) and raw.is_integer() else str(raw)
            if clean(key).lower() in self.missing_words(src, f.name):
                raw = None
        empty = raw is None or (isinstance(raw, str) and not clean(raw))
        if f.type == "cap":
            factors = schema.unit_factors("money")
            if unit and unit not in factors:
                factors = {unit: self.unit_factor("money", unit)}
            return parse_cap(None if empty else raw, fmt, str(unit), factors,
                             str(cfg.caps["null_policy"][src.entity]), cfg.caps["text_patterns"])
        if f.type == "bool" and f.name in src.options.get("boolean_presence", []):
            return not empty
        if empty:
            if not f.nullable:
                raise ParseError("empty value in a non-nullable field")
            return None
        t = f.type
        if t == "id":
            if isinstance(raw, float) and raw.is_integer():
                raw = int(raw)
            s = str(raw)
            return s.strip() if src.options.get("id_strip") else s
        if t == "str":
            return clean(raw)
        if t == "text":
            return str(raw)
        if t == "date":
            formats = src.options.get("date_formats", {}).get(f.name, cfg.date_formats)
            return parse_date(raw, formats, cfg.default_tz, cfg.fiscal_start)
        if t in ("money", "rate"):
            v = round(parse_number(raw, fmt) * self.unit_factor(t, str(unit)), 9)
        elif t == "number":
            v = parse_number(raw, fmt)
        elif t == "count":
            v = parse_count(raw, fmt)
        elif t in ("duration_ms", "duration_days"):
            if unit == "iso8601_duration":
                v = convert(parse_iso_duration_seconds(raw), "iso8601_duration", schema.unit_factors(t), t)
            else:
                v = convert(parse_number(raw, fmt), str(unit), schema.unit_factors(t), t)
            if t == "duration_ms":
                v = int(round(v))
        elif t == "bool":
            return map_word(raw, self.words("boolean"), "boolean") == "true"
        elif t == "operator":
            return Op(map_word(raw, self.words("operators"), "operators"))
        elif t == "vocab":
            return map_word(raw, self.words(str(f.vocab)), str(f.vocab))
        elif t == "metric":
            name = clean(raw)
            if name not in cfg.metrics:
                raise ParseError(f"unclassified metric: {name} — add it to config under metrics")
            if f.kinds and cfg.metrics[name] not in f.kinds:
                raise ParseError(f"metric {name} is classified '{cfg.metrics[name]}' but "
                                 f"{f.entity}.{f.name} needs one of {list(f.kinds)}")
            return name
        else:
            raise ParseError(f"schema type '{t}' has no normalizer")
        if f.min is not None and v < f.min:
            raise ParseError(f"value {v:g} is below the minimum {f.min:g}")
        if f.max is not None and v > f.max:
            raise ParseError(f"value {v:g} is above the maximum {f.max:g}")
        return v


def expected(f: schema.FieldDef, src: EntitySource, cfg: Config, unit: str | None = None) -> str:
    """Human description of what a field's cell must contain."""
    tmpl = EXPECT.get(f.type)
    if not tmpl:
        return f"a {f.type} value"
    formats = src.options.get("date_formats", {}).get(f.name, cfg.date_formats)
    return tmpl.format(unit=unit or src.units.get(f.name), formats=list(formats), vocab=f.vocab)


def fix_hint(f: schema.FieldDef, src: EntitySource, msg: str) -> str:
    """Config key that would fix a parse failure."""
    e = src.entity
    if "non-nullable" in msg:
        return f" Fix: supply the value; {e}.{f.name} has no default."
    if f.type in ("money", "rate", "count", "number", "duration_ms", "duration_days"):
        if "minimum" in msg or "maximum" in msg:
            return f" Fix: correct the data, or check entities.{e}.units.{f.name}."
        return f" Fix: [numbers] (or entities.{e}.numbers), or [missing] if the value means missing."
    if f.type == "date":
        return f" Fix: [dates].formats or entities.{e}.date_formats.{f.name}."
    if f.type == "cap":
        return " Fix: [[caps.text_patterns]]."
    return ""


def _origin(r: dict[str, Any], entity: str) -> tuple[str, int]:
    o = r.get(ORIGIN)
    return (str(o[0]), int(o[1])) if o else (entity, 0)


def _rows_for(cfg: Config, problems: Problems, reconciled: list[dict[str, Any]] | None = None
              ) -> tuple[dict[str, list[dict[str, Any]]], dict[str, Any]]:
    out: dict[str, list[dict[str, Any]]] = {}
    aggs: dict[str, Any] = {}
    max_bytes = int(cfg.run_opts.get("max_cell_bytes", 1_000_000))
    for name, src in cfg.entities.items():
        try:
            rows, probs = read_entity(name, src.kind, src.location, src.table, src.options)
        except SourceError as exc:
            problems.add(f"{name}: {exc}", (src.location.replace("\\", "/").rsplit("/", 1)[-1], 0, ""))
            problems.unreadable.add(name)
            continue
        for key, msg in probs:
            problems.add(msg, key)
        if reconciled is not None:
            reconciled.extend(getattr(rows, "meta", {}).get("reconciled", []))
        if name != "brief":
            rows, agg_rows, probs = prepare(name, rows, src.options, dict(src.columns))
            for key, msg in probs:
                problems.add(msg, key)
            aggs[name] = agg_rows
            for r in rows:
                for c, v in r.items():
                    if isinstance(v, str) and len(v) > max_bytes // 4 and len(v.encode("utf-8")) > max_bytes:
                        f, n = _origin(r, name)
                        problems.add(f"{f}: {name} row {n} column '{c}': cell is {len(v.encode('utf-8')):,} bytes, "
                                     f"above run.max_cell_bytes = {max_bytes:,}", (f, n, c))
                        r[c] = None
        spec = schema.entity_spec(name)
        if not rows and not spec.get("allow_empty", False):
            problems.add(f"{name}: source is empty ({src.location})")
        out[name] = rows
    return out, aggs


def _normalize_entity(name: str, src: EntitySource, rows: list[dict[str, Any]], n: Normalizer,
                      problems: Problems) -> list[dict[str, Any]]:
    cfg = n.cfg
    fields = [f for f in schema.fields(name) if f.name in src.columns]
    present: dict[str, None] = {}
    for r in rows:
        present.update(dict.fromkeys(r))
    present_list = [p for p in present if p != ORIGIN]
    missing = [f for f in fields if src.columns[f.name] not in present]
    file0 = _origin(rows[0], name)[0] if rows else name
    if rows and missing:
        for f in missing:
            col = src.columns[f.name]
            problems.add(f"{file0}: {name}: configured column {col!r} (field {f.name}) not found"
                         f"{near_miss(col, present_list)}; source columns: {sorted(present_list)[:30]}. "
                         f"Fix: entities.{name}.columns.{f.name}", (file0, 0, col))
        return []
    label_cols = [str(c) for c in src.options.get("label_columns", [])]
    attr_cols = [str(c) for c in src.options.get("attribute_columns", [])]
    for c in list(dict.fromkeys(label_cols + attr_cols)):
        if rows and c not in present:
            problems.add(f"{file0}: {name}: label column '{c}' not found{near_miss(c, present_list)}", (file0, 0, c))
    unit_cols: dict[str, str] = dict(src.options.get("unit_column", {}))
    for fld, ucol in unit_cols.items():
        if rows and ucol not in present:
            problems.add(f"{file0}: {name}: unit column '{ucol}' (for field {fld}) not found", (file0, 0, ucol))
            return []
    # vocabulary-type problems are reported once per distinct word, with the first row and a count
    first_seen: dict[tuple[str, str], list[Any]] = {}
    tz_seen: dict[str, dict[bool, tuple[str, int]]] = {}
    typed: list[dict[str, Any]] = []
    all_fields = schema.fields(name)
    for i, r in enumerate(rows, start=1):
        file, row = _origin(r, name)
        out: dict[str, Any] = {"_order": i, "_file": file, "_row": row}
        for f in fields:
            col = src.columns[f.name]
            raw = r.get(col)
            unit = None
            if f.name in unit_cols:
                unit = clean(r.get(unit_cols[f.name]) or "")
                fam = f.unit_type or "money"
                if unit not in schema.unit_factors(fam) and not (fam == "money" and f"{unit}_USD" in cfg.fx):
                    problems.add(f"{file}: {name} row {row} column '{unit_cols[f.name]}' (unit of {f.name}): "
                                 f"{r.get(unit_cols[f.name])!r} is not a {fam} unit; expected one of "
                                 f"{sorted(schema.unit_factors(fam))}", (file, row, unit_cols[f.name]))
                    out[f.name] = None
                    continue
            if f.type == "date" and raw is not None and not cfg.default_tz:
                off = has_offset(raw)
                if off is not None:
                    tz_seen.setdefault(col, {}).setdefault(off, (file, row))
            try:
                out[f.name] = n.parse(f, src, raw, unit)
            except ParseError as exc:
                msg = str(exc)
                out[f.name] = None
                if msg.startswith(("unclassified metric", "unmapped", "missing config")):
                    k = (msg, col)
                    if k in first_seen:
                        first_seen[k][2] += 1
                    else:
                        first_seen[k] = [file, row, 0, f]
                    continue
                shown = raw if not isinstance(raw, str) else raw[:120]
                problems.add(f"{file}: {name} row {row} column '{col}' (field {f.name}): {shown!r}: {msg}; "
                             f"expected {expected(f, src, cfg, unit)}.{fix_hint(f, src, msg)}", (file, row, col))
        for f in all_fields:
            out.setdefault(f.name, None)
        out["_labels"] = tuple("" if r.get(c) is None else str(r.get(c)) for c in label_cols)
        out["_attrs"] = tuple((c, None if r.get(c) is None else clean(str(r.get(c)))) for c in attr_cols)
        out["_raw"] = r
        typed.append(out)
    for (msg, col), (file, row, more, f) in first_seen.items():
        extra = f" (and {more} more row{'s' if more != 1 else ''})" if more else ""
        problems.add(f"{file}: {name} row {row} column '{col}' (field {f.name}): {msg}{extra}", (file, row, col))
    for col, seen in tz_seen.items():
        if len(seen) == 2:
            (fa, ra), (_, rb) = seen[True], seen[False]
            problems.add(f"{fa}: {name} column '{col}' mixes datetimes with a UTC offset (row {ra}) and without one "
                         f"(row {rb}). Fix: set dates.default_tz", (fa, min(ra, rb), col))
    for chk in src.options.get("consistency", []):
        a, b, tol = chk["a"], chk["b"], float(chk.get("tolerance", 0.0))
        fa = schema.unit_factors("money")[chk["a_unit"]]
        fb = schema.unit_factors("money")[chk["b_unit"]]
        fmt = n.number_format(src)
        for t in typed:
            r = t["_raw"]
            if r.get(a) is None or r.get(b) is None:
                continue
            try:
                va, vb = parse_number(r[a], fmt) * fa, parse_number(r[b], fmt) * fb
            except ParseError:
                continue
            if abs(va - vb) > tol + 1e-9:
                problems.add(f"{t['_file']}: {name} row {t['_row']}: {a} = {r[a]!r} ({va:g} USD) but {b} = {r[b]!r} "
                             f"({vb:g} USD); the two columns disagree (tolerance {tol})", (t["_file"], t["_row"], a))
    return typed


def _briefs(src: EntitySource, rows: list[dict[str, Any]], problems: Problems) -> dict[str, Brief]:
    rx = re.compile(str(src.options["id_pattern"]))
    if "id" not in rx.groupindex:
        problems.add("entities.brief.id_pattern needs a named group 'id'")
        return {}
    out: dict[str, Brief] = {}
    for i, r in enumerate(rows, start=1):
        m = rx.search(r["text"])
        if not m:
            problems.add(f"{r['file']}: brief: id_pattern did not match", (r["file"], 0, ""))
            continue
        bid = m.group("id").strip()
        if bid in out:
            problems.add(f"brief: duplicate id '{bid}' ({out[bid].file}, {r['file']})", (r["file"], 0, ""))
        out[bid] = Brief(bid, r["text"], r["file"], i)
    return out


def _where(r: dict[str, Any], name: str) -> tuple[str, tuple[Any, ...]]:
    return f"{r['_file']}: {name} row {r['_row']}", (r["_file"], r["_row"], "")


def _ref_hint(value: str, pool: set[str]) -> str:
    if value.strip() in pool and value.strip() != value:
        return f" (note surrounding whitespace in {value!r}; set id_strip = true on the entity)"
    low = {p.casefold(): p for p in pool}
    if value.casefold() in low:
        return f" (differs only in case from {low[value.casefold()]!r}; ids are compared exactly)"
    return ""


def _cross_field(rows: dict[str, list[dict[str, Any]]], problems: Problems) -> None:
    for r in rows.get("secondary", []):
        if r["numerator"] is not None and r["denominator"] is not None and r["numerator"] > r["denominator"]:
            w, k = _where(r, "secondary")
            problems.add(f"{w}: numerator {r['numerator']:g} > denominator {r['denominator']:g} for rate metric "
                         f"{r['metric']!r} (a rate is a share of its denominator)", k)
    for r in rows.get("segment", []):
        w, k = _where(r, "segment")
        if r["start_ms"] is not None and r["end_ms"] is not None and r["end_ms"] < r["start_ms"]:
            problems.add(f"{w}: end_ms {r['end_ms']} < start_ms {r['start_ms']}", k)
    for r in rows.get("request", []):
        w, k = _where(r, "request")
        if r["cutoff"] and r["deadline"] and r["deadline"] < r["cutoff"]:
            problems.add(f"{w}: decision deadline {r['deadline']} is before the evidence cutoff {r['cutoff']}", k)
    # metric names used by requests must match report names exactly
    reported = {r["metric"] for r in rows.get("secondary", []) if r["metric"]}
    folded: dict[str, str] = {}
    for m in sorted(reported):
        folded.setdefault(" ".join(m.casefold().replace("-", "_").split()), m)
    for r in rows.get("request", []):
        m = r["secondary_metric"]
        if m and m not in reported:
            near = folded.get(" ".join(m.casefold().replace("-", "_").split()))
            if near:
                w, k = _where(r, "request")
                problems.add(f"{w}: secondary_metric {m!r} has no reports; reports use {near!r} (names must match "
                             f"exactly; rename one of them)", k)
    # comparisons need two arms
    arms: dict[str, list[dict[str, Any]]] = {}
    for r in rows.get("comparison", []):
        if r["comparison"] is not None and r.get("status") != "proposed":
            arms.setdefault(r["comparison"], []).append(r)
    for cid, rs in arms.items():
        n_arms = len({x["arm"] for x in rs})
        if n_arms < 2:
            w, k = _where(rs[0], "comparison")
            problems.add(f"{w}: comparison {cid!r} has {n_arms} arm; a comparison needs at least 2 arms (mark it "
                         f"proposed via comparison.status, or fix the data)", k)


def build_store(cfg: Config) -> Store:
    """Run the startup contract check and build the Store, or raise ContractError listing every problem."""
    problems = Problems()
    n = Normalizer.from_config(cfg, problems)
    reconciled: list[dict[str, Any]] = []
    raw, aggs = _rows_for(cfg, problems, reconciled)
    typed: dict[str, list[dict[str, Any]]] = {}
    for name, src in cfg.entities.items():
        if name != "brief" and name in raw:
            typed[name] = _normalize_entity(name, src, raw[name], n, problems)
            if aggs.get(name):
                def num(v: Any, src: EntitySource = src) -> float:
                    return parse_number(v, n.number_format(src))
                for key, msg in sum_check_problems(name, raw[name], aggs[name], src.options, num):
                    problems.add(msg, key)
    briefs = _briefs(cfg.entities["brief"], raw.get("brief", []), problems) if "brief" in cfg.entities else {}

    def rows(e: str) -> list[dict[str, Any]]:
        return typed.get(e, [])

    rel = cfg.entities["request"].options.get("cutoff_relative") if "request" in cfg.entities else None
    if rel:
        for r in rows("request"):
            if r["cutoff"] is None and r["deadline"] is not None:
                r["cutoff"] = r["deadline"] + timedelta(days=int(rel["offset_days"]))
            elif r["cutoff"] is None:
                w, k = _where(r, "request")
                problems.add(f"{w}: cutoff_relative needs a deadline, but deadline is empty", k)

    # pre-computed secondary rates: numerator = value x denominator / 100
    if "secondary" in cfg.entities and "value" in cfg.entities["secondary"].columns:
        if "numerator" in cfg.entities["secondary"].columns:
            problems.add("entities.secondary: bind either numerator or value, not both")
        for r in rows("secondary"):
            if r["value"] is not None and r["denominator"] is not None:
                x = round(r["value"] * r["denominator"] / 100, 6)
                r["numerator"] = int(x) if float(x).is_integer() else x

    # uniqueness and nullable rules
    for name in typed:
        for f in schema.fields(name):
            if f.unique and f.name in cfg.entities[name].columns:
                seen: dict[Any, dict[str, Any]] = {}
                for r in rows(name):
                    k = r[f.name]
                    if k is None:
                        continue
                    if k in seen:
                        problems.add(f"{r['_file']}: {name}: duplicate {f.name} '{k}' (rows {seen[k]['_row']} and "
                                     f"{r['_row']}); set entities.{name}.dedupe = \"identical\" for exact copies, or "
                                     f"version_column for revisions", (r["_file"], r["_row"], ""))
                    seen.setdefault(k, r)
    for r in rows("scope"):
        if r["request"] is not None and r["eligible"] is None and r["id"] is not None:
            w, k = _where(r, "scope")
            problems.add(f"{w} ({r['id']}): eligible is empty but the scope belongs to request {r['request']}", k)

    _cross_field(typed, problems)

    reason_patterns = list(cfg.caps.get("reason_patterns", []))
    requests = {r["id"]: Request(r["id"], r["campaign"], r["question"] or "", r["cutoff"], r["deadline"],
                                 r["budget"], r["objective"], MetricKind(cfg.metrics[r["objective"]]),
                                 r["success_event"], r["outcome_value"], r["incentive_cost"],
                                 r["secondary_metric"], r["secondary_operator"], r["secondary_limit"], r["_order"])
                for r in rows("request") if None not in (r["id"], r["objective"], r["secondary_operator"],
                                                          r["cutoff"], r["budget"], r["secondary_limit"])}
    ads = {r["id"]: Ad(r["id"], r["campaign"], r["copy"], r["cta"], r["media"], r["source"], r["brand"], r["_order"])
           for r in rows("ad") if r["id"] is not None}
    scopes = {r["id"]: Scope(r["id"], r["request"], r["eligible"], r["max_spend"] or Cap(CapKind.UNCAPPED),
                             r["_labels"], r["_order"], r.get("_attrs", ())) for r in rows("scope") if r["id"] is not None}
    deliveries = {r["id"]: Delivery(r["id"], r["scope"], r["ad"], r["date"], r["spend"], r["_order"])
                  for r in rows("delivery") if r["id"] is not None}
    outcomes = {r["id"]: OutcomeSnapshot(r["id"], r["delivery"], r["event"], r["stage"] == "outcome", r["count"],
                                         r["status"], r["reported_on"], r["settles_on"], r["definition"], r["_order"])
                for r in rows("outcome") if r["id"] is not None}
    secondaries = {r["id"]: SecondarySnapshot(r["id"], r["delivery"], r["metric"], r["numerator"], r["denominator"],
                                              r["window"], r["status"], r["reported_on"], r["settles_on"], r["_order"])
                   for r in rows("secondary") if r["id"] is not None}
    limits: dict[str, AdLimit] = {}
    for r in rows("ad_limit"):
        if r["id"] is None or r["max_spend"] is None:
            continue
        try:
            cap = _apply_reason(r["max_spend"], r["reason"], reason_patterns, n)
        except (ParseError, IndexError) as exc:
            w, k = _where(r, "ad_limit")
            problems.add(f"{w} ({r['id']}): reason pattern amount unparseable: {exc}", k)
            continue
        limits[r["id"]] = AdLimit(r["id"], r["scope"], r["ad"], cap, r["capacity"], r["effective_on"],
                                  r["reported_on"], r["reason"], r["_order"])
    arms = [ComparisonArm(r["comparison"], r["arm"], r["delivery"], r["assignment"], r["changed"],
                          r["held_fixed"], r["reported_on"], r["_order"], r.get("status") or "completed",
                          r.get("p_value"), r.get("sample_size"), r.get("finding"))
            for r in rows("comparison")]
    segments = {r["id"]: Segment(r["id"], r["delivery"], r["start_ms"], r["end_ms"], r["start_count"],
                                 r["end_count"], r["cta_clicks"], r["reported_on"], r["_order"], r.get("outcomes"))
                for r in rows("segment") if r["id"] is not None}

    # references declared in the schema
    ids: dict[str, set[str]] = {"request": set(requests), "brief": set(briefs), "ad": set(ads), "scope": set(scopes),
                                "delivery": set(deliveries), "outcome": set(outcomes), "secondary": set(secondaries),
                                "ad_limit": set(limits), "segment": set(segments)}
    for name in typed:
        for f in schema.fields(name):
            if not f.references or f.references not in cfg.entities or f.name not in cfg.entities[name].columns \
                    or f.references in problems.unreadable \
                    or (f.references != "brief" and raw.get(f.references) and not typed.get(f.references)):
                continue
            col = cfg.entities[name].columns[f.name]
            for r in rows(name):
                v = r[f.name]
                if v is not None and v not in ids[f.references]:
                    problems.add(f"{r['_file']}: {name} row {r['_row']} column '{col}' (field {f.name}): {v!r} does "
                                 f"not exist in {f.references}{_ref_hint(v, ids[f.references])}",
                                 (r["_file"], r["_row"], col))

    # opaque IDs must be unambiguous when cited as bare evidence references
    owner: dict[str, str] = {}
    comp_ids = {a.comparison for a in arms}
    for ent, idset in [(e, ids[e]) for e in CITABLE] + [("comparison", comp_ids)]:
        for i in sorted(idset, key=str):
            if i in owner and owner[i] != ent:
                problems.add(f"id collision: '{i}' is used by both {owner[i]} and {ent}; "
                             f"evidence citations would be ambiguous")
            owner.setdefault(i, ent)

    if problems:
        raise ContractError(problems.items)
    return Store(requests, briefs, ads, scopes, deliveries, outcomes, secondaries, limits, arms, segments,
                 {"reconciliations": reconciled})


def _apply_reason(cap: Cap, reason: str | None, patterns: list[dict[str, str]], n: Normalizer) -> Cap:
    """Let configured reason patterns re-type an ad-limit cap (inactive, indivisible, ...).

    Amounts found in reason prose use the pattern's own declared ``unit``, not the cap column's unit.
    """
    for p in patterns:
        m = re.search(p["pattern"], reason or "")
        if not m:
            continue
        kind = CapKind(p["kind"])
        if kind in (CapKind.AMOUNT, CapKind.INDIVISIBLE):
            amt = convert(parse_number(m.group("amount"), n.cfg.number_format), p["unit"],
                          schema.unit_factors("money"), "money")
            return Cap(kind, amt)
        return Cap(kind, cap.amount)
    return cap


def check(cfg: Config) -> list[str]:
    """Run the contract check only; return the problem list (empty = OK)."""
    try:
        build_store(cfg)
    except ContractError as exc:
        return exc.problems
    return []


__all__ = ["ContractError", "build_store", "check", "Normalizer"]
