"""Style variants of the kickoff dataset, for the generalization fuzz test.

Each variant rewrites the December dataset in a different surface style
(column naming, delimiters, quoting, units, boolean/status/operator words, cap
wording, IDs, metric names, file formats) and adjusts ONLY the config to
match. Running the agent on a variant must produce output that means the same
as the original: :func:`common_form` decodes both through their own output
contract, maps renamed tokens back, and the caller compares field by field.
"""
from __future__ import annotations

import copy
import csv
import hashlib
import json
import re
import shutil
import sqlite3
import tomllib
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any, Callable

from agent.cli import run_agent
from agent.config import load_config
from agent.emit import Codec, decode_cells, decode_row, plan_to_cells, read_records, request_records
from agent.ingest import read_source
from agent.metrics import primary_unit
from tools import tomlw

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = ROOT / "config" / "default.toml"
TABLE_ENTITIES = ("request", "ad", "scope", "delivery", "outcome", "secondary", "ad_limit", "comparison", "segment")
EXT = {"csv": "csv", "sqlite": "sqlite", "json": "json", "ndjson": "ndjson", "parquet": "parquet"}


@dataclass
class Dataset:
    """Raw rows (physical column names) per entity plus the raw config dict that describes them."""

    rows: dict[str, list[dict[str, Any]]]
    cfg: dict[str, Any]
    briefs_dir: Path
    reverse: dict[str, str] = field(default_factory=dict)  # new token -> original token, for output comparison
    csv_style: dict[str, Any] = field(default_factory=lambda: {"quoting": csv.QUOTE_MINIMAL, "lineterminator": "\n"})
    post: list[Callable[[Path, dict[str, Any], "Dataset"], None]] = field(default_factory=list)  # file rewriters
    ignore: set[str] = field(default_factory=set)  # output roles not compared (e.g. rationale when omitted)
    only_funded: bool = False                      # output lists funded requests only


def load_base(limit: int | None = None) -> Dataset:
    """Read the kickoff dataset exactly as the default config binds it."""
    cfg = load_config(DEFAULT_CONFIG)
    with open(DEFAULT_CONFIG, "rb") as fh:
        raw = tomllib.load(fh)
    rows = {}
    for e in TABLE_ENTITIES:
        src = cfg.entities[e]
        rows[e] = read_source(src.kind, src.location, src.table, src.options)
    if limit:
        rows["request"] = rows["request"][:limit]
    return Dataset(rows, raw, Path(cfg.entities["brief"].location))


def write(ds: Dataset, out: Path) -> Path:
    """Write the dataset files and its config into ``out``; return the config path."""
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    cfg = copy.deepcopy(ds.cfg)
    cfg["data_root"] = "."
    cfg["run"] |= {"output_path": "out/output.csv", "traces_dir": "out/traces", "evaluation_dir": "out/eval",
                   "cache_dir": "out/cache", "log_path": ""}
    cfg["narration"]["enabled"] = False
    cfg["vision"]["enabled"] = False  # variants test the data contract; media files are not copied
    shutil.copytree(ds.briefs_dir, out / cfg["entities"]["brief"]["path"])
    for e in TABLE_ENTITIES:
        ent = cfg["entities"][e]
        rows = ds.rows[e]
        cols = list(dict.fromkeys(k for r in rows for k in r)) if rows else []
        kind = ent["kind"]
        path = out / ent["path"]
        if kind == "csv":
            opts = {"delimiter": ent["delimiter"], "quotechar": ent["quotechar"]}
            with open(path, "w", encoding=ent["encoding"], newline="") as fh:
                w = csv.DictWriter(fh, fieldnames=cols, **opts, **ds.csv_style)
                w.writeheader()
                for r in rows:
                    w.writerow({k: "" if r.get(k) is None else r.get(k) for k in cols})
        elif kind == "sqlite":
            con = sqlite3.connect(path)
            q = ", ".join('"' + c + '"' for c in cols)
            con.execute(f'create table "{ent["table"]}" ({q})')
            con.executemany(f'insert into "{ent["table"]}" values ({",".join("?" * len(cols))})',
                            [[r.get(c) for c in cols] for r in rows])
            con.commit()
            con.close()
        elif kind == "json":
            path.write_text(json.dumps({ent["table"]: rows}, default=str), encoding="utf-8")
        elif kind == "ndjson":
            path.write_text("".join(json.dumps(r, default=str) + "\n" for r in rows), encoding="utf-8")
        elif kind == "parquet":
            import pyarrow as pa
            import pyarrow.parquet as pq
            pq.write_table(pa.Table.from_pylist(rows), path)
        else:
            raise ValueError(kind)
    for hook in ds.post:
        hook(out, cfg, ds)
    p = out / "config.toml"
    p.write_text(tomlw.dumps(cfg), encoding="utf-8")
    return p


# ------------------------------------------------------------------ helpers used by variants

def rename_columns(ds: Dataset, fn: Callable[[str], str]) -> None:
    """Rename every physical column (rows and config bindings)."""
    for e in TABLE_ENTITIES:
        ds.rows[e] = [{fn(k): v for k, v in r.items()} for r in ds.rows[e]]
        ent = ds.cfg["entities"][e]
        ent["columns"] = {f: fn(c) for f, c in ent["columns"].items()}
        if "label_columns" in ent:
            ent["label_columns"] = [fn(c) for c in ent["label_columns"]]
        if "attribute_columns" in ent:
            ent["attribute_columns"] = [fn(c) for c in ent["attribute_columns"]]
    # settings that name scope attribute columns follow the rename
    bm, lang = ds.cfg.get("benchmarks", {}), ds.cfg.get("language", {})
    if "match_attributes" in bm:
        bm["match_attributes"] = [fn(c) for c in bm["match_attributes"]]
    if "scope_attribute" in lang:
        lang["scope_attribute"] = fn(lang["scope_attribute"])


def col(ds: Dataset, entity: str, fld: str) -> str:
    """Physical column bound to a logical field."""
    return ds.cfg["entities"][entity]["columns"][fld]


def map_field(ds: Dataset, entity: str, fld: str, fn: Callable[[Any], Any]) -> None:
    """Apply ``fn`` to every value of a bound field."""
    c = col(ds, entity, fld)
    for r in ds.rows[entity]:
        r[c] = fn(r.get(c))


def fields_of_type(entity: str, types: set[str]) -> list[str]:
    """Logical fields of an entity whose schema type is in ``types``."""
    from agent import schema
    return [f.name for f in schema.fields(entity) if f.type in types]


def rename_tokens(ds: Dataset, mapping: dict[str, str], text_fields: list[tuple[str, str]]) -> None:
    """Replace whole tokens in free-text fields and remember the reverse mapping."""
    if not mapping:
        return
    rx = re.compile(r"(?<![\w-])(" + "|".join(re.escape(k) for k in sorted(mapping, key=len, reverse=True)) + r")(?![\w-])")
    for entity, fld in text_fields:
        map_field(ds, entity, fld, lambda v: None if v is None else rx.sub(lambda m: mapping[m.group(1)], str(v)))
    ds.reverse |= {v: k for k, v in mapping.items()}


def opaque(prefix: str, value: str) -> str:
    """Deterministic opaque token with no ordering relation to ``value``."""
    return prefix + hashlib.sha256(value.encode()).hexdigest()[:10]


def all_to(ds: Dataset, kind: str, entities: tuple[str, ...] = TABLE_ENTITIES) -> None:
    """Move entities to another adapter kind with plain file names."""
    for e in entities:
        ent = ds.cfg["entities"][e]
        for k in ("table", "delimiter", "quotechar", "encoding"):
            ent.pop(k, None)
        ent["kind"] = kind
        ent["path"] = f"{e}.{EXT[kind]}"
        if kind in ("sqlite", "json"):
            ent["table"] = "records"
        if kind == "csv":
            ent |= {"delimiter": ",", "quotechar": '"', "encoding": "utf-8"}


def reformat_dates(ds: Dataset, fmt: Callable[[date], str], formats: list[str]) -> None:
    """Rewrite every date field with ``fmt`` and declare the formats in config."""
    for e in TABLE_ENTITIES:
        for f in fields_of_type(e, {"date"}):
            if f in ds.cfg["entities"][e]["columns"]:
                map_field(ds, e, f, lambda v: None if v in (None, "") else fmt(date.fromisoformat(str(v)[:10])))
    ds.cfg["dates"]["formats"] = formats


# ------------------------------------------------------------------ the variants

def v_lowercased(ds: Dataset) -> None:
    rename_columns(ds, lambda c: c.replace("_", "").lower())


def v_upper_snake(ds: Dataset) -> None:
    rename_columns(ds, lambda c: c.upper())


def v_camel_case(ds: Dataset) -> None:
    rename_columns(ds, lambda c: re.sub(r"_([a-z0-9])", lambda m: m.group(1).upper(), c))


def v_semicolon(ds: Dataset) -> None:
    ds.cfg["entities"]["request"]["delimiter"] = ";"


def v_quote_all(ds: Dataset) -> None:
    all_to(ds, "csv")
    ds.csv_style = {"quoting": csv.QUOTE_ALL, "lineterminator": "\n"}


def v_single_quote_unquoted(ds: Dataset) -> None:
    ds.cfg["entities"]["request"] |= {"quotechar": "'", "delimiter": "\t"}
    ds.csv_style = {"quoting": csv.QUOTE_MINIMAL, "lineterminator": "\n"}


def v_crlf(ds: Dataset) -> None:
    all_to(ds, "csv")
    ds.csv_style = {"quoting": csv.QUOTE_MINIMAL, "lineterminator": "\r\n"}


def v_reordered_columns(ds: Dataset) -> None:
    for e in TABLE_ENTITIES:
        ds.rows[e] = [dict(reversed(list(r.items()))) for r in ds.rows[e]]


def v_extra_columns(ds: Dataset) -> None:
    for e in TABLE_ENTITIES:
        for i, r in enumerate(ds.rows[e]):
            r["ingest_batch"] = f"b{i % 7}"
            r["notes_internal"] = "ignore me"


def v_missing_optional(ds: Dataset) -> None:
    for e, f in (("ad", "brand"), ("ad", "media"), ("request", "deadline"), ("secondary", "window"),
                 ("ad_limit", "capacity"), ("comparison", "assignment")):
        c = ds.cfg["entities"][e]["columns"].pop(f)
        ds.cfg["entities"][e].setdefault("absent", []).append(f)
        for r in ds.rows[e]:
            r.pop(c, None)
        ds.cfg["entities"][e].get("units", {}).pop(f, None)


def v_cents(ds: Dataset) -> None:
    for e in TABLE_ENTITIES:
        for f in fields_of_type(e, {"money", "cap"}):
            if f in ds.cfg["entities"][e]["columns"]:
                map_field(ds, e, f, lambda v: None if v in (None, "") else int(round(float(v) * 100)))
                ds.cfg["entities"][e]["units"][f] = "USD_cents"


def v_basis_points(ds: Dataset) -> None:
    map_field(ds, "request", "secondary_limit", lambda v: int(round(float(v) * 100)))
    ds.cfg["entities"]["request"]["units"]["secondary_limit"] = "basis_points"


def v_fraction_and_thousands(ds: Dataset) -> None:
    map_field(ds, "request", "secondary_limit", lambda v: float(v) / 100)
    ds.cfg["entities"]["request"]["units"]["secondary_limit"] = "fraction"
    map_field(ds, "request", "budget", lambda v: f"${float(v):,.2f}")


def v_yes_no_booleans(ds: Dataset) -> None:
    map_field(ds, "scope", "eligible", lambda v: None if v is None else ("Y" if int(v) else "N"))


def v_eligible_words(ds: Dataset) -> None:
    map_field(ds, "scope", "eligible", lambda v: None if v is None else ("Eligible" if int(v) else "ineligible"))


def v_status_words(ds: Dataset) -> None:
    for e, value_field in (("outcome", "count"), ("secondary", "numerator")):
        c = col(ds, e, value_field)
        for r in ds.rows[e]:
            r["report_status"] = "settled" if r.get(c) is not None else "provisional"
        ds.cfg["entities"][e]["columns"]["status"] = "report_status"
        ds.cfg["entities"][e]["absent"].remove("status")


def v_operator_words(ds: Dataset) -> None:
    map_field(ds, "request", "secondary_operator", lambda v: {"<=": "at most", ">=": "no less than"}[v])


def v_cap_wording(ds: Dataset) -> None:
    def scope_cap(v: Any) -> str:
        if v is None:
            return "no cap"
        return "capped at $0" if float(v) == 0 else f"cap=${float(v):g}"
    map_field(ds, "scope", "max_spend", scope_cap)
    map_field(ds, "ad_limit", "max_spend", lambda v: f"up to ${float(v):,.2f}")


def v_renamed_metrics(ds: Dataset) -> None:
    rename = {m: opaque("gm_", m) for m, k in ds.cfg["metrics"].items() if k == "rate"}
    rename |= {"cost_per_outcome": "CPA", "max_confirmed_outcomes": "Volume", "net_value": "Margin"}
    for f in ("objective", "secondary_metric"):
        map_field(ds, "request", f, lambda v: rename.get(v, v))
    map_field(ds, "secondary", "metric", lambda v: rename.get(v, v))
    ds.cfg["metrics"] = {rename.get(k, k): v for k, v in ds.cfg["metrics"].items()}
    ds.reverse |= {v: k for k, v in rename.items()}


def v_renamed_ids(ds: Dataset) -> None:
    ads = {r[col(ds, "ad", "id")]: opaque("cr-", r[col(ds, "ad", "id")]) for r in ds.rows["ad"]}
    scopes = {r[col(ds, "scope", "id")]: opaque("pl.", r[col(ds, "scope", "id")]) for r in ds.rows["scope"]}
    events = {e: opaque("ev_", e) for e in {r[col(ds, "request", "success_event")] for r in ds.rows["request"]}}
    mapping = ads | scopes | events
    for e, f in (("ad", "id"), ("scope", "id"), ("delivery", "ad"), ("delivery", "scope"), ("ad_limit", "ad"),
                 ("ad_limit", "scope"), ("request", "success_event"), ("outcome", "event")):
        map_field(ds, e, f, lambda v: mapping.get(v, v))
    rename_tokens(ds, mapping, [("request", "question"), ("ad_limit", "reason"), ("comparison", "changed"),
                                ("comparison", "held_fixed")])


def v_dmy_dates(ds: Dataset) -> None:
    reformat_dates(ds, lambda d: d.strftime("%d/%m/%Y"), ["%d/%m/%Y"])


def v_utc_offset_datetimes(ds: Dataset) -> None:
    reformat_dates(ds, lambda d: datetime(d.year, d.month, d.day, 21, 30).isoformat() + "-02:00", ["iso8601"])


def v_json(ds: Dataset) -> None:
    all_to(ds, "json")


def v_sqlite(ds: Dataset) -> None:
    all_to(ds, "sqlite")


def v_parquet(ds: Dataset) -> None:
    all_to(ds, "parquet")


def v_ndjson(ds: Dataset) -> None:
    all_to(ds, "ndjson")


VARIANTS: dict[str, tuple[str, Callable[[Dataset], None]]] = {
    "lowercased_columns": ("columns lowercased with separators removed (caseid, budgetusd)", v_lowercased),
    "upper_snake_columns": ("columns in UPPER_SNAKE", v_upper_snake),
    "camel_case_columns": ("columns in camelCase", v_camel_case),
    "semicolon_delimiter": ("request CSV uses ';' as delimiter", v_semicolon),
    "quote_all_csv": ("every table as CSV with every field quoted", v_quote_all),
    "tab_single_quote": ("request file tab-delimited with ' as quote char, minimal quoting", v_single_quote_unquoted),
    "crlf_line_endings": ("every table as CSV with CRLF line endings", v_crlf),
    "reordered_columns": ("column order reversed in every table", v_reordered_columns),
    "extra_columns": ("two unbound extra columns in every table", v_extra_columns),
    "missing_optional_columns": ("optional columns removed and declared absent", v_missing_optional),
    "money_in_cents": ("every money and cap value in integer cents", v_cents),
    "limit_in_basis_points": ("secondary limit in basis points", v_basis_points),
    "fraction_and_formatted_money": ("limit as a fraction; budget as '$1,234.00' text", v_fraction_and_thousands),
    "yes_no_booleans": ("eligibility as Y/N", v_yes_no_booleans),
    "eligible_words": ("eligibility as Eligible/ineligible", v_eligible_words),
    "status_words": ("explicit report status column with settled/provisional words", v_status_words),
    "operator_words": ("operators written as 'at most' / 'no less than'", v_operator_words),
    "cap_wording": ("caps as 'cap=$65', 'capped at $0', 'no cap', 'up to $1,234.00'", v_cap_wording),
    "renamed_metrics": ("metric and objective names replaced by opaque names", v_renamed_metrics),
    "renamed_ids_and_events": ("ad, scope and event IDs replaced by opaque hashes", v_renamed_ids),
    "dmy_dates": ("dates as DD/MM/YYYY", v_dmy_dates),
    "utc_offset_datetimes": ("dates as local datetimes with -02:00 offset (compared in UTC)", v_utc_offset_datetimes),
    "json_format": ("every table as JSON", v_json),
    "sqlite_format": ("every table (including requests) as SQLite", v_sqlite),
    "parquet_format": ("every table as Parquet", v_parquet),
    "ndjson_format": ("every table as NDJSON", v_ndjson),
}


# ------------------------------------------------------------------ comparison

def _norm(x: Any, rx: re.Pattern[str] | None, reverse: dict[str, str]) -> Any:
    if isinstance(x, bool) or x is None:
        return x
    if isinstance(x, (int, float)):
        return round(float(x), 6)
    if isinstance(x, str):
        return rx.sub(lambda m: reverse[m.group(1)], x) if rx else x
    if isinstance(x, list):
        return [_norm(v, rx, reverse) for v in x]
    if isinstance(x, dict):
        return {k: _norm(v, rx, reverse) for k, v in x.items()}
    return x


def common_form(cfg_path: Path, reverse: dict[str, str] | None = None,
                ignore: set[str] | None = None) -> dict[str, dict[str, Any]]:
    """Run the agent on a config and return {request_id: decoded internal plan} with renames undone.

    The output is read back through the configured output format; with allocation granularity
    the per-request JSON fields come from the trace files (as the evaluator reads them).
    """
    cfg = load_config(cfg_path)
    plans, store, usage, text = run_agent(cfg, narration=False)
    data = text if isinstance(text, bytes) else text.encode(cfg.output_opts["encoding"])
    _, recs = read_records(data, cfg)
    reverse = reverse or {}
    rx = (re.compile(r"(?<![\w.-])(" + "|".join(re.escape(k) for k in sorted(reverse, key=len, reverse=True))
                     + r")(?![\w-])") if reverse else None)
    by_plan = {p.request_id: p for p in plans}
    out: dict[str, dict[str, Any]] = {}
    names = dict(cfg.output_columns)
    for row in request_records(recs, cfg):
        alloc_mode = cfg.output_opts["granularity"] == "allocation"
        rid = row["request_id"] if alloc_mode else row[names["request_id"]]
        req = store.requests[rid]
        unit = primary_unit(req.objective_kind, cfg.metric_specs.get(req.objective))
        if alloc_mode:
            dec = decode_cells(plan_to_cells(by_plan[rid], cfg), cfg, unit)
            codec = Codec(cfg.output, cfg.decimals)
            dec["allocations"] = codec.decode(row["allocations"], unit)
            dec["unallocated"] = float(row["unallocated"] if not isinstance(row["unallocated"], str)
                                       else json.loads(row["unallocated"])) * codec.money_f
        else:
            dec = decode_row(row, cfg, unit)
        for k in ignore or ():
            dec.pop(k, None)
        out[rid] = _norm(dec, rx, reverse)
    return out


def differences(base: dict[str, dict[str, Any]], other: dict[str, dict[str, Any]],
                ignore: set[str] | None = None, only_funded: bool = False) -> list[str]:
    """Field-by-field differences between two common forms."""
    diffs = []
    if only_funded:
        base = {k: v for k, v in base.items() if v["allocations"]}
    if ignore:
        base = {k: {f: x for f, x in v.items() if f not in ignore} for k, v in base.items()}
    if set(base) != set(other):
        diffs.append(f"request sets differ: {sorted(set(base) ^ set(other))[:5]}")
    for rid in base:
        if rid not in other:
            continue
        for k in base[rid]:
            if base[rid][k] != other[rid].get(k):
                diffs.append(f"{rid}.{k}")
    return diffs


def run_variant(name: str, base_ds: Dataset, out_dir: Path) -> tuple[Path, Dataset]:
    """Apply one variant to a copy of the base dataset, write it, return (config path, variant dataset)."""
    ds = Dataset(copy.deepcopy(base_ds.rows), copy.deepcopy(base_ds.cfg), base_ds.briefs_dir)
    VARIANTS[name][1](ds)
    return write(ds, out_dir / name), ds


# ------------------------------------------------------------------ the taxonomy variants (tools/variants_more.py)
TAXONOMY_ID: dict[str, str] = {
    "lowercased_columns": "1.1", "upper_snake_columns": "1.4", "camel_case_columns": "1.5",
    "semicolon_delimiter": "14.4", "quote_all_csv": "14.5", "tab_single_quote": "14.4", "crlf_line_endings": "14.3",
    "reordered_columns": "1.12", "extra_columns": "1.13", "missing_optional_columns": "1.14", "money_in_cents": "4.1",
    "limit_in_basis_points": "4.3", "fraction_and_formatted_money": "4.2", "yes_no_booleans": "5.1",
    "eligible_words": "5.1", "status_words": "5.3", "operator_words": "5.8", "cap_wording": "2.x caps",
    "renamed_metrics": "6.1", "renamed_ids_and_events": "7.2", "dmy_dates": "4.6", "utc_offset_datetimes": "9.6",
    "json_format": "3.4", "sqlite_format": "3.4", "parquet_format": "3.4", "ndjson_format": "3.4",
}
from tools.variants_more import MORE, NEGATIVES  # noqa: E402

for _name, (_tid, _desc, _fn) in MORE.items():
    VARIANTS[_name] = (_desc, _fn)
    TAXONOMY_ID[_name] = _tid
