"""Strict configuration loading.

The config (TOML) is the contract between a dataset and the agent. Every key
the schema marks as required must be present; nothing falls back to a default.
All problems found are reported together in one :class:`ConfigError`.
"""
from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass, field
import glob as globmod
import os
from pathlib import Path
from typing import Any

from . import schema
from .vocab import NumberFormat, ParseError, ambiguous_formats, clean, parse_offset

OUTPUT_FORMATS = ("csv", "json", "jsonl", "sqlite")
RATIO_SOURCES = ("spend", "outcomes", "value")


class ConfigError(ValueError):
    """The config is missing keys or contains invalid values."""


@dataclass(frozen=True)
class EntitySource:
    """Where an entity is read from, and how its columns and units bind."""

    entity: str
    kind: str
    location: str
    table: str | None
    columns: dict[str, str]
    absent: tuple[str, ...]
    units: dict[str, str]
    options: dict[str, Any]


@dataclass(frozen=True)
class OutputContract:
    """How internal plan values are written out."""

    columns: list[tuple[str, str]]
    keys: dict[str, str]
    status_words: dict[str, str]
    operator_words: dict[str, str]
    unit_words: dict[str, str]
    money_unit: str
    rate_unit: str


@dataclass(frozen=True)
class Config:
    """Fully validated runtime configuration."""

    path: Path
    entities: dict[str, EntitySource]
    output_path: Path
    traces_dir: Path
    evaluation_dir: Path
    cache_dir: Path
    log_path: Path | None
    allocation_step: float
    decimals: int
    date_formats: tuple[str, ...]
    number_format: NumberFormat
    vocab: dict[str, dict[str, list[str]]]
    status_rule: dict[str, str]
    metrics: dict[str, str]
    caps: dict[str, Any]
    patterns: dict[str, Any]
    narration: dict[str, Any]
    output: OutputContract
    raw: dict[str, Any] = field(default_factory=dict, compare=False)
    metric_specs: dict[str, dict[str, Any]] = field(default_factory=dict)
    missing: tuple[str, ...] = ()
    default_tz: str | None = None
    fiscal_start: int = 1
    fx: dict[str, float] = field(default_factory=dict)
    constraints: tuple[dict[str, Any], ...] = ()
    comparisons: dict[str, Any] = field(default_factory=dict)
    run_opts: dict[str, Any] = field(default_factory=dict)
    output_opts: dict[str, Any] = field(default_factory=dict)
    vision: dict[str, Any] = field(default_factory=dict)
    brief: dict[str, Any] = field(default_factory=dict)
    policy: dict[str, Any] = field(default_factory=dict)
    benchmarks: dict[str, Any] = field(default_factory=dict)
    language: dict[str, Any] = field(default_factory=dict)

    @property
    def header(self) -> list[str]:
        """Output CSV header in configured order."""
        return [name for _, name in self.output.columns]

    @property
    def output_columns(self) -> list[tuple[str, str]]:
        """(role, column name) pairs in output order."""
        return self.output.columns


def _get(raw: dict[str, Any], dotted: str) -> Any:
    cur: Any = raw
    for part in dotted.split("."):
        if not isinstance(cur, dict) or part not in cur:
            raise KeyError(dotted)
        cur = cur[part]
    return cur


def _resolve(base: Path, value: str) -> str:
    if "://" in value:
        return value
    return str((base / value).resolve())


def _contained(root: Path, location: str, label: str, errs: list[str]) -> str:
    """Refuse a data location whose real path (symlinks followed, globs expanded) leaves ``data_root``."""
    if "://" in location:
        return location
    real_root = Path(os.path.realpath(root))
    paths = [location]
    if any(c in location for c in "*?["):
        paths += sorted(globmod.glob(location))
    for p in paths:
        real = Path(os.path.realpath(p))
        if real != real_root and real_root not in real.parents:
            errs.append(f"{label}: '{p}' resolves to '{real}', outside data_root '{real_root}' "
                        f"(path traversal or symlink escape refused)")
            break
    return location


def load_config(path: str | Path, overrides: dict[str, str] | None = None) -> Config:
    """Load and validate a config; raise ConfigError listing every problem."""
    cfg_path = Path(path).resolve()
    if not cfg_path.is_file():
        raise ConfigError(f"config not found: {cfg_path}")
    try:
        with cfg_path.open("rb") as fh:
            raw = tomllib.load(fh)
    except tomllib.TOMLDecodeError as exc:
        raise ConfigError(f"{cfg_path}: invalid TOML: {exc}") from exc
    overrides = overrides or {}
    if raw.get("draft_unapproved") is not None:
        raise ConfigError(f"{cfg_path}: this is an unreviewed draft from tools/suggest_config.py "
                          f"(draft_unapproved); review every suggestion, then delete that line")
    errs: list[str] = []

    for key in schema.required_config_paths():
        try:
            _get(raw, key)
        except KeyError:
            errs.append(f"missing config: {key}")
    if "schema_version" in raw and raw["schema_version"] != schema.schema_version():
        errs.append(f"config targets schema_version {raw['schema_version']}; this agent implements "
                    f"{schema.schema_version()} (see docs/SCHEMA.md)")
    base = cfg_path.parent
    data_root = base / str(raw.get("data_root", ""))
    allowed_opts = schema.option_names() | {"kind", "path", "table", "columns", "absent", "units", "key"}

    # ---- entities
    ents_raw = raw.get("entities", {})
    entities: dict[str, EntitySource] = {}
    for name in schema.entity_names():
        spec = schema.entity_spec(name)
        if name not in ents_raw:
            if spec["required"]:
                errs.append(f"missing config: entities.{name}")
            continue
        e = ents_raw[name]
        for k in ("kind", "path"):
            if k not in e:
                errs.append(f"missing config: entities.{name}.{k}")
        cols = {str(k): str(v) for k, v in e.get("columns", {}).items()}
        absent = tuple(str(x) for x in e.get("absent", []))
        units = {str(k): str(v) for k, v in e.get("units", {}).items()}
        for f in schema.fields(name):
            if name == "brief":
                continue
            if f.name in cols and f.name in absent:
                errs.append(f"entities.{name}: field '{f.name}' is both bound and listed absent")
            elif f.name not in cols:
                if name == "request" and f.name == "cutoff" and "cutoff_relative" in e:
                    pass
                elif f.required:
                    errs.append(f"missing config: entities.{name}.columns.{f.name}")
                elif f.name not in absent:
                    errs.append(f"missing config: entities.{name}.columns.{f.name} "
                                f"(bind it, or list it in entities.{name}.absent)")
            if f.name in cols and f.unit_type and f.name not in units and f.name not in e.get("unit_column", {}):
                errs.append(f"missing config: entities.{name}.units.{f.name} "
                            f"(one of {sorted(schema.unit_factors(f.unit_type))})")
            if f.name in units and f.unit_type and units[f.name] not in schema.unit_factors(f.unit_type) \
                    and not (f.unit_type == "money" and f"{units[f.name]}_USD" in raw.get("fx", {})):
                errs.append(f"entities.{name}.units.{f.name}: unknown unit '{units[f.name]}' "
                            f"(one of {sorted(schema.unit_factors(f.unit_type))})")
        known = {f.name for f in schema.fields(name)}
        for bad in sorted((set(cols) | set(absent) | set(units)) - known):
            errs.append(f"entities.{name}: '{bad}' is not a field in schema.json")
        if name == "brief" and "id_pattern" not in e:
            errs.append("missing config: entities.brief.id_pattern (regex with named group 'id')")
        for bad in sorted(set(e) - allowed_opts):
            errs.append(f"entities.{name}.{bad}: unknown option (documented options: docs/SCHEMA.md, entity options)")
        options = {k: (_contained(data_root, _resolve(data_root, str(v)), f"entities.{name}.{k}", errs)
                       if k.endswith("_dir") else v) for k, v in e.items()
                   if k not in {"kind", "path", "table", "columns", "absent", "units"}}
        if "parts" in options:
            parts = []
            for i, part in enumerate(options["parts"]):
                if not isinstance(part, dict) or not {"kind", "path", "key"} <= set(part):
                    errs.append(f"entities.{name}.parts[{i}]: needs kind, path and key")
                    continue
                if part.get("on_conflict", "error") not in ("error", "prefer_main", "prefer_part"):
                    errs.append(f"entities.{name}.parts[{i}].on_conflict: {part.get('on_conflict')!r} must be "
                                f"error, prefer_main or prefer_part")
                parts.append(dict(part) | {"_location": _contained(
                    data_root, _resolve(data_root, str(part["path"])), f"entities.{name}.parts[{i}].path", errs)})
            options["parts"] = parts
            if "key" not in e:
                errs.append(f"missing config: entities.{name}.key (main source column the parts join on)")
        if name == "request" and "cutoff_relative" in e:
            cr = e["cutoff_relative"]
            if not isinstance(cr, dict) or cr.get("to") != "deadline" or not isinstance(cr.get("offset_days"), int):
                errs.append("entities.request.cutoff_relative: needs to = \"deadline\" and integer offset_days")
            elif "deadline" not in cols:
                errs.append("entities.request.cutoff_relative needs columns.deadline bound")
        for fld, words in dict(e.get("missing", {})).items():
            if fld not in cols:
                errs.append(f"entities.{name}.missing.{fld}: field is not bound")
        for fld, ucol in dict(e.get("unit_column", {})).items():
            if fld not in cols or not schema.fields(name) or fld not in {f.name: f for f in schema.fields(name)} \
                    or not {f.name: f for f in schema.fields(name)}[fld].unit_type:
                errs.append(f"entities.{name}.unit_column.{fld}: needs a bound field with a unit family")
        for fld, fmts in dict(e.get("date_formats", {})).items():
            for a, b in ambiguous_formats(list(fmts)):
                errs.append(f"entities.{name}.date_formats.{fld}: formats {a!r} and {b!r} read the same text as "
                            f"different dates; list only one")
        loc = overrides.get(f"{name}.path", e.get("path", ""))
        entities[name] = EntitySource(name, str(e.get("kind", "")),
                                      _contained(data_root, _resolve(data_root, str(loc)), f"entities.{name}.path", errs),
                                      e.get("table"), cols, absent, units, options)
    sec = entities.get("secondary")
    if sec and "numerator" not in sec.columns and "value" not in sec.columns:
        errs.append("missing config: entities.secondary.columns.numerator (or bind value, a pre-computed rate)")
    for extra in sorted(set(ents_raw) - set(schema.entity_names())):
        errs.append(f"entities.{extra}: not an entity in schema.json")

    # ---- enumerated sections
    vocab = {str(k): {str(i): [str(w) for w in ws] for i, ws in v.items()} for k, v in raw.get("vocab", {}).items()}
    for vname, enum in (("operators", "operator"), ("ad_source", "ad_source"), ("stage", "stage"), ("status", "status")):
        for internal in vocab.get(vname, {}):
            if internal not in schema.enum_values(enum):
                errs.append(f"vocab.{vname}: '{internal}' is not one of {schema.enum_values(enum)}")
    if set(vocab.get("boolean", {})) - {"true", "false"}:
        errs.append("vocab.boolean: keys must be 'true' and 'false'")
    status_bound = any("status" in s.columns for s in entities.values())
    if status_bound and "status" not in vocab:
        errs.append("missing config: vocab.status (a status column is bound)")
    status_rule = {str(k): str(v) for k, v in raw.get("status_rule", {}).items()}
    for k, v in status_rule.items():
        if v not in schema.enum_values("status"):
            errs.append(f"status_rule.{k}: '{v}' is not one of {schema.enum_values('status')}")
    metrics: dict[str, str] = {}
    metric_specs: dict[str, dict[str, Any]] = {}
    for k, v in raw.get("metrics", {}).items():
        spec = dict(v) if isinstance(v, dict) else {"kind": str(v)}
        if "version" in spec and (not isinstance(spec["version"], (str, int)) or str(spec["version"]) == ""):
            errs.append(f"metrics.{k}.version must be a non-empty string or integer")
        for bad in sorted(set(spec) - {"kind", "direction", "derived", "version"}):
            errs.append(f"metrics.{k}.{bad}: unknown metric key (kind, direction, derived, version)")
        spec.pop("version", None)
        kind = str(spec.get("kind"))
        metrics[str(k)], metric_specs[str(k)] = kind, spec
        if kind not in schema.enum_values("metric_kind"):
            errs.append(f"metrics.{k}: kind '{kind}' is not one of {schema.enum_values('metric_kind')}")
        elif kind == "ratio":
            if spec.get("direction") not in ("higher", "lower"):
                errs.append(f"metrics.{k}: kind 'ratio' needs direction = \"higher\" or \"lower\"")
            parts = [x.strip() for x in str(spec.get("derived", "")).split("/")]
            if len(parts) != 2 or not all(x in RATIO_SOURCES for x in parts):
                errs.append(f"metrics.{k}.derived: {spec.get('derived')!r} must be '<a> / <b>' with a, b in "
                            f"{list(RATIO_SOURCES)}")
            else:
                spec["num"], spec["den"] = parts

    caps = dict(raw.get("caps", {}))
    for ent, pol in caps.get("null_policy", {}).items():
        if pol not in ("uncapped", "zero", "error"):
            errs.append(f"caps.null_policy.{ent}: '{pol}' must be uncapped, zero or error")
    for sect in ("text_patterns", "reason_patterns"):
        for i, p in enumerate(caps.get(sect, [])):
            if not isinstance(p, dict) or "kind" not in p or "pattern" not in p:
                errs.append(f"caps.{sect}[{i}]: needs kind and pattern")
                continue
            if p["kind"] not in schema.enum_values("cap_kind"):
                errs.append(f"caps.{sect}[{i}]: kind '{p['kind']}' is not one of {schema.enum_values('cap_kind')}")
            if sect == "reason_patterns" and p["kind"] in ("amount", "indivisible") \
                    and p.get("unit") not in schema.unit_factors("money"):
                errs.append(f"missing config: caps.{sect}[{i}].unit (money unit of the amount written in the "
                            f"reason text; one of {sorted(schema.unit_factors('money'))})")
            try:
                rx = re.compile(p["pattern"])
                if p["kind"] in ("amount", "indivisible") and "amount" not in rx.groupindex:
                    errs.append(f"caps.{sect}[{i}]: pattern for '{p['kind']}' needs a named group 'amount'")
            except re.error as exc:
                errs.append(f"caps.{sect}[{i}]: invalid regex: {exc}")
    for ent in caps.get("null_policy", {}):
        if ent not in ("scope", "ad_limit"):
            errs.append(f"caps.null_policy.{ent}: not an entity with a cap field")

    patterns = dict(raw.get("patterns", {}))
    iso = patterns.get("isolation_required")
    if isinstance(iso, dict) and not all(isinstance(v, list) and v and all(isinstance(w, str) for w in v)
                                         for v in iso.values()):
        errs.append("patterns.isolation_required: each dimension needs a non-empty list of words")
    for key, pats in patterns.items():
        for p in pats if isinstance(pats, list) else []:
            try:
                rx = re.compile(p.replace("{ad_id}", "x"))
                if key == "unit_value_question" and not {"value", "ad"} <= set(rx.groupindex):
                    errs.append(f"patterns.{key}: '{p}' needs named groups 'value' and 'ad'")
                if key == "unit_value_terms" and "value" not in rx.groupindex:
                    errs.append(f"patterns.{key}: '{p}' needs a named group 'value'")
            except re.error as exc:
                errs.append(f"patterns.{key}: invalid regex '{p}': {exc}")

    narration = dict(raw.get("narration", {}))
    if narration.get("provider") not in (None, "template", "groq"):
        errs.append("narration.provider must be 'template' or 'groq'")
    if narration.get("provider") == "groq" and not narration.get("model"):
        errs.append("missing config: narration.model (provider is groq)")

    errs.extend(_check_model_sections(raw, entities))

    out = raw.get("output", {})
    columns = [(str(c.get("role")), str(c.get("name"))) for c in out.get("columns", [])]

    keys = {str(k): str(v) for k, v in out.get("keys", {}).items()}
    missing_keys = [k for k in schema.output_keys() if k not in keys]
    if missing_keys:
        errs.append(f"missing config: output.keys.{{{', '.join(missing_keys)}}}")
    sw = {str(k): str(v) for k, v in out.get("status_words", {}).items()}
    for k in [x for x in schema.enum_values("status") if x != "excluded"] + schema.enum_values("comparison_status"):
        if k not in sw:
            errs.append(f"missing config: output.status_words.{k}")
    ow = {str(k): str(v) for k, v in out.get("operator_words", {}).items()}
    for k in schema.enum_values("operator"):
        if k not in ow:
            errs.append(f"missing config: output.operator_words.{k}")
    uw = {str(k): str(v) for k, v in out.get("unit_words", {}).items()}
    for k in ("money", "rate", "count"):
        if k not in uw:
            errs.append(f"missing config: output.unit_words.{k}")
    if out.get("money_unit") is not None and out["money_unit"] not in schema.unit_factors("money"):
        errs.append(f"output.money_unit: unknown unit '{out['money_unit']}'")
    if out.get("rate_unit") is not None and out["rate_unit"] not in schema.unit_factors("rate"):
        errs.append(f"output.rate_unit: unknown unit '{out['rate_unit']}'")

    # ---- missing words, dates, fx, constraints, comparisons, run/output extras
    missing = tuple(clean(w) for w in raw.get("missing", {}).get("values", []))
    for vname, table in vocab.items():
        words = {" ".join(clean(w).lower().split()) for ws in table.values() for w in ws}
        for m in missing:
            if " ".join(m.lower().split()) in words:
                errs.append(f"word {m!r} is both a [missing] value and a vocab.{vname} word; remove it from one")
    dates_raw = raw.get("dates", {})
    for a, b in ambiguous_formats(list(dates_raw.get("formats", []))):
        errs.append(f"dates.formats: {a!r} and {b!r} read the same text as different dates (e.g. 03/04); list only one")
    default_tz = dates_raw.get("default_tz")
    if default_tz is not None:
        try:
            parse_offset(str(default_tz))
        except ParseError as exc:
            errs.append(f"dates.default_tz: {exc}")
    fiscal_start = int(dates_raw.get("fiscal_year_start", 0) or 0)
    uses_fq = "fiscal_quarter" in dates_raw.get("formats", []) or any(
        "fiscal_quarter" in fm for e in ents_raw.values() for fm in dict(e.get("date_formats", {})).values())
    if uses_fq and not 1 <= fiscal_start <= 12:
        errs.append("missing config: dates.fiscal_year_start (month 1-12; 'fiscal_quarter' is a date format)")
    fx_raw = dict(raw.get("fx", {}))
    fx = {k: float(v) for k, v in fx_raw.items() if k.endswith("_USD")}
    if fx and not {"source", "as_of"} <= set(fx_raw):
        errs.append("fx: declare source and as_of next to the rates (rates are never fetched)")
    constraints = []
    known = schema.load_schema()["enums"]["constraint_kind"]
    need = {"min_spend": ("amount",), "exclusive": ("members",), "requires": ("ad", "needs"),
            "min_outcomes": ("n",), "max_test_budget": ("amount",), "test_deadline": (),
            "secondary_limit": ("metric", "op", "limit")}
    for i, c in enumerate(raw.get("constraints", [])):
        kind = c.get("kind")
        if kind not in known:
            errs.append(f"unknown constraint: {kind!r} in constraints[{i}] (known: {', '.join(known)})")
            continue
        for k in need[kind]:
            if k not in c:
                errs.append(f"missing config: constraints[{i}].{k} (kind {kind})")
        if kind == "secondary_limit" and all(k in c for k in need[kind]):
            if c["op"] not in ("le", "ge", "lt", "gt"):
                errs.append(f"constraints[{i}].op: {c['op']!r} must be le, ge, lt or gt")
            if not isinstance(c["limit"], (int, float)) or not 0 <= c["limit"] <= 100:
                errs.append(f"constraints[{i}].limit: a percent between 0 and 100")
            if c["metric"] not in raw.get("metrics", {}):
                errs.append(f"constraints[{i}].metric: {c['metric']!r} is not declared under [metrics]")
        if "unit" in c and c["unit"] not in schema.unit_factors("money"):
            errs.append(f"constraints[{i}].unit: unknown money unit {c['unit']!r}")
        constraints.append(dict(c))
    if isinstance(raw.get("policy"), dict):
        from .policy import check_config  # local import: policy -> reason -> context -> config
        errs += check_config(raw["policy"], constraints)
    comparisons = dict(raw.get("comparisons", {}))
    if "min_significance" in comparisons:
        ms = comparisons["min_significance"]
        if not isinstance(ms, (int, float)) or not 0 < ms <= 1:
            errs.append("comparisons.min_significance must be a number in (0, 1]")
        if "p_value" not in entities.get("comparison", EntitySource("", "", "", None, {}, (), {}, {})).columns:
            errs.append("comparisons.min_significance needs entities.comparison.columns.p_value bound")
    cmp_src = entities.get("comparison")
    if cmp_src and "status" in cmp_src.columns and "comparison_input_status" not in vocab:
        errs.append("missing config: vocab.comparison_input_status (comparison.status is bound)")
    run_raw = dict(raw.get("run", {}))
    run_opts = {"max_cell_bytes": int(run_raw.get("max_cell_bytes", 1_000_000)),
                "max_memory_mb": int(run_raw.get("max_memory_mb", 0)),
                "progress_every": int(run_raw.get("progress_every", 0))}
    out_raw = dict(raw.get("output", {}))
    output_opts = {"format": out_raw.get("format", "csv"), "rationale": out_raw.get("rationale", "required"),
                   "granularity": out_raw.get("granularity", "request"), "include": out_raw.get("include", "all"),
                   "encoding": out_raw.get("encoding", "utf-8"), "delimiter": out_raw.get("delimiter", ","),
                   "newline": out_raw.get("newline", "\n"), "escape_formulas": bool(out_raw.get("escape_formulas", False)),
                   "flatten": bool(out_raw.get("flatten", False))}
    for k, allowed in (("format", OUTPUT_FORMATS), ("rationale", ("required", "optional", "omit")),
                       ("granularity", ("request", "allocation")), ("include", ("all", "funded")),
                       ("newline", ("\n", "\r\n"))):
        if output_opts[k] not in allowed:
            errs.append(f"output.{k}: {output_opts[k]!r} is not one of {list(allowed)}")
    roles_needed = list(schema.load_schema()["output"]["allocation_roles"] if output_opts["granularity"] == "allocation"
                        else schema.output_roles())
    if output_opts["rationale"] == "omit":
        roles_needed.remove("rationale")
    have = [r for r, _ in columns]
    if output_opts["rationale"] == "optional" and "rationale" not in have:
        roles_needed.remove("rationale")
    if sorted(have) != sorted(roles_needed):
        errs.append(f"output.columns must cover roles {roles_needed} exactly (granularity "
                    f"{output_opts['granularity']}, rationale {output_opts['rationale']})")
    if any(k == "ratio" for k in metrics.values()) and "ratio" not in dict(out_raw.get("unit_words", {})):
        errs.append("missing config: output.unit_words.ratio (a ratio metric is configured)")

    if errs:
        err = ConfigError(f"{cfg_path.name}: {len(errs)} config problem(s):\n  - " + "\n  - ".join(errs))
        err.problems = list(errs)
        raise err

    run = raw["run"]
    numbers = raw["numbers"]
    log_raw = str(overrides.get("run.log_path", run["log_path"]))

    def p(key: str) -> Path:
        return Path(overrides.get(f"run.{key}") or _resolve(base, str(run[key])))

    return Config(
        path=cfg_path, entities=entities,
        output_path=p("output_path"), traces_dir=p("traces_dir"), evaluation_dir=p("evaluation_dir"),
        cache_dir=p("cache_dir"), log_path=Path(_resolve(base, log_raw)) if log_raw else None,
        allocation_step=float(run["allocation_step"]), decimals=int(run["decimals"]),
        date_formats=tuple(raw["dates"]["formats"]),
        number_format=NumberFormat(str(numbers["decimal_separator"]), str(numbers["thousands_separator"]),
                                   tuple(str(s) for s in numbers["strip_symbols"]),
                                   str(numbers.get("grouping", "thousands")), str(numbers.get("digits", "ascii"))),
        vocab=vocab, status_rule=status_rule, metrics=metrics, caps=caps, patterns=patterns,
        narration=narration,
        output=OutputContract(columns, keys, sw, ow, uw, str(out["money_unit"]), str(out["rate_unit"])),
        raw=raw, metric_specs=metric_specs, missing=missing, default_tz=default_tz, fiscal_start=fiscal_start or 1,
        fx=fx, constraints=tuple(constraints), comparisons=comparisons, run_opts=run_opts, output_opts=output_opts,
        vision=dict(raw["vision"]), brief=dict(raw["brief"]), policy=dict(raw["policy"]),
        benchmarks=dict(raw["benchmarks"]), language=dict(raw["language"]),
    )


def _check_model_sections(raw: dict[str, Any], entities: dict[str, Any]) -> list[str]:
    """Type checks for [vision], [brief], [policy], [benchmarks], [language] and narration prompts."""
    errs: list[str] = []
    v, n = raw.get("vision", {}), raw.get("narration", {})
    if not all(k in v for k in ("provider", "prompt", "confidence_words", "usable_confidence")):
        return errs  # missing keys are already reported by the required-path check
    if v["provider"] not in ("mistral", "openai_compatible", "claude_code"):
        errs.append(f"vision.provider: {v['provider']!r} is not supported; expected 'mistral', 'openai_compatible' "
                    f"or 'claude_code'")
    missing = [k for k in schema.vision_fields() if k not in str(v["prompt"])]
    if missing:
        errs.append(f"vision.prompt must name every vision_fields key; missing {missing}")
    if not set(v["usable_confidence"]) <= set(v["confidence_words"]) or set(v["confidence_words"]) != {"low", "medium", "high"}:
        errs.append("vision.confidence_words must be [low, medium, high] and usable_confidence a subset of it")
    for sec, key in (("vision", "enabled"), ("brief", "enabled"), ("policy", "hold_requires_test"), ("benchmarks", "enabled")):
        if key in raw.get(sec, {}) and not isinstance(raw[sec][key], bool):
            errs.append(f"{sec}.{key} must be true or false")
    if not isinstance(n.get("forbidden_new_claims", []), list):
        errs.append("narration.forbidden_new_claims must be a list of strings")
    scope_src = entities.get("scope")
    attrs = set(getattr(scope_src, "options", {}).get("attribute_columns", [])) if scope_src else set()
    for a in raw.get("benchmarks", {}).get("match_attributes", []):
        if a not in attrs:
            errs.append(f"benchmarks.match_attributes: {a!r} is not in entities.scope.attribute_columns {sorted(attrs)}")
    lang = raw.get("language", {})
    if attrs and lang.get("scope_attribute") not in attrs:
        errs.append(f"language.scope_attribute {lang.get('scope_attribute')!r} is not in entities.scope.attribute_columns")
    for pat in lang.get("element_patterns", []):
        try:
            re.compile(pat)
        except re.error as exc:
            errs.append(f"language.element_patterns: invalid regex {pat!r}: {exc}")
    for tag, scripts in lang.get("scripts", {}).items():
        if not isinstance(scripts, list) or not all(isinstance(x, str) for x in scripts):
            errs.append(f"language.scripts.{tag} must be a list of Unicode script name prefixes")
    from .integrity import CHECKS, SEVERITIES  # local import: integrity imports Config
    from .metric_engine import check_semantics
    q = raw.get("quality", {})
    sev = q.get("severity", {})
    if isinstance(sev, dict) and "severity" in q:
        for code in CHECKS:
            if code not in sev:
                errs.append(f"quality.severity.{code}: missing (every data-quality check needs error, warning or info)")
            elif sev[code] not in SEVERITIES:
                errs.append(f"quality.severity.{code}: {sev[code]!r} is not one of {', '.join(SEVERITIES)}")
        errs += [f"quality.severity.{c}: unknown check (known: {', '.join(CHECKS)})" for c in sev if c not in CHECKS]
    for pat in q.get("restatement_patterns", []):
        try:
            re.compile(pat)
        except re.error as exc:
            errs.append(f"quality.restatement_patterns: invalid regex {pat!r}: {exc}")
    ident = q.get("delivery_identity")
    if ident is not None and (not isinstance(ident, list) or not ident
                              or not set(ident) <= {"id", "scope", "ad", "date", "spend"}):
        errs.append("quality.delivery_identity must be a non-empty list of delivery fields: id, scope, ad, date, spend")
    if "stale_after_days" in q and (not isinstance(q["stale_after_days"], int) or q["stale_after_days"] < 0):
        errs.append("quality.stale_after_days must be a non-negative integer")
    if isinstance(raw.get("semantics"), dict):
        errs += check_semantics(raw["semantics"])
    ex = raw.get("experiments", {})
    for k in ("alpha", "confidence", "power"):
        if k in ex and not (isinstance(ex[k], (int, float)) and 0 < ex[k] < 1):
            errs.append(f"experiments.{k} must be a number strictly between 0 and 1")
    if "min_practical_difference_pp" in ex and not (isinstance(ex["min_practical_difference_pp"], (int, float))
                                                     and ex["min_practical_difference_pp"] >= 0):
        errs.append("experiments.min_practical_difference_pp must be a number >= 0")
    if "min_trials" in ex and not (isinstance(ex["min_trials"], int) and ex["min_trials"] >= 1):
        errs.append("experiments.min_trials must be an integer >= 1")
    return errs
