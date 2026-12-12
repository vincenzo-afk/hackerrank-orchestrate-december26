"""More fuzz variants, one or more per taxonomy row (docs/VARIATION_TAXONOMY.md).

``MORE``      name -> (taxonomy id, description, mutate): must produce output that means the same.
``NEGATIVES`` name -> (taxonomy id, description, mutate, expected message substring): must stop
              before any request is processed, with a message containing the substring.

There is no third outcome: every variant here is checked for exactly one of the two.
"""
from __future__ import annotations

import csv
import gzip
import hashlib
import io
import json
import sqlite3
import unicodedata
import zipfile
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any, Callable

from tools.variants import (TABLE_ENTITIES, Dataset, all_to, col, fields_of_type, map_field, opaque, rename_tokens,
                            reformat_dates)

Mut = Callable[[Dataset], None]


# ------------------------------------------------------------------ helpers

def ent(ds: Dataset, e: str) -> dict[str, Any]:
    """Config table of an entity."""
    return ds.cfg["entities"][e]


def rename_physical(ds: Dataset, e: str, fn: Callable[[str], str]) -> None:
    """Rename columns in the data only (config keeps its names)."""
    ds.rows[e] = [{fn(k): v for k, v in r.items()} for r in ds.rows[e]]


def csv_text(header: list[str], rows: list[list[Any]], delimiter: str = ",", quotechar: str = '"',
             newline: str = "\n", **kw: Any) -> str:
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=delimiter, quotechar=quotechar, lineterminator=newline, **kw)
    if header:
        w.writerow(header)
    for r in rows:
        w.writerow(["" if v is None else v for v in r])
    return buf.getvalue()


def raw_rewrite(e: str, fn: Callable[[Dataset, list[str], list[dict[str, Any]]], bytes]) -> Callable:
    """Post hook: replace an entity's written file with ``fn(ds, columns, rows)`` bytes."""
    def hook(out: Path, cfg: dict[str, Any], ds: Dataset) -> None:
        rows = ds.rows[e]
        cols = list(dict.fromkeys(k for r in rows for k in r))
        (out / cfg["entities"][e]["path"]).write_bytes(fn(ds, cols, rows))
    return hook


def bytes_rewrite(e: str, fn: Callable[[bytes], bytes]) -> Callable:
    """Post hook: transform the bytes of an entity's written file."""
    def hook(out: Path, cfg: dict[str, Any], ds: Dataset) -> None:
        p = out / cfg["entities"][e]["path"]
        p.write_bytes(fn(p.read_bytes()))
    return hook


def to_csv(ds: Dataset, *entities: str) -> None:
    all_to(ds, "csv", tuple(entities))


def money_fields(ds: Dataset, e: str) -> list[str]:
    return [f for f in fields_of_type(e, {"money"}) if f in ent(ds, e)["columns"]]


def runs(rows: list[dict[str, Any]], key: Callable[[dict[str, Any]], Any]) -> list[list[dict[str, Any]]]:
    """Consecutive runs of rows sharing ``key`` (source order is preserved)."""
    out: list[list[dict[str, Any]]] = []
    for r in rows:
        if out and key(out[-1][0]) == key(r):
            out[-1].append(r)
        else:
            out.append([r])
    return out


def iso(d: Any) -> date | None:
    return None if d in (None, "") else date.fromisoformat(str(d)[:10])


# ------------------------------------------------------------------ Axis 1: column naming and structure

def v_header_strip(ds: Dataset) -> None:
    rename_physical(ds, "request", lambda c: f"  {c} ")
    ent(ds, "request")["header_strip"] = True


def v_header_case_insensitive(ds: Dataset) -> None:
    rename_physical(ds, "request", str.upper)
    ent(ds, "request")["header_case"] = "insensitive"


def v_nfd_headers(ds: Dataset) -> None:
    c = col(ds, "request", "budget")
    rename_physical(ds, "request", lambda k: unicodedata.normalize("NFD", k + "_é") if k == c else k)
    ent(ds, "request")["columns"]["budget"] = unicodedata.normalize("NFC", c + "_é")


def v_two_header_rows(ds: Dataset) -> None:
    cols = list(ds.rows["request"][0])
    groups = ["case" if i < 3 else ("money" if "usd" in c else "spec") for i, c in enumerate(cols)]

    def fn(ds2: Dataset, cs: list[str], rows: list[dict[str, Any]]) -> bytes:
        top = [g if i == 0 or groups[i - 1] != g else "" for i, g in enumerate(groups)]
        return csv_text([], [top, cols] + [[r.get(c) for c in cols] for r in rows]).encode()
    ds.post.append(raw_rewrite("request", fn))
    e = ent(ds, "request")
    e["header_rows"] = 2
    gm = dict(zip(cols, groups))
    e["columns"] = {f: f"{gm[c]}.{c}" for f, c in e["columns"].items()}


def v_no_header_row(ds: Dataset) -> None:
    cols = list(ds.rows["request"][0])
    ds.post.append(raw_rewrite("request", lambda d, cs, rows: csv_text(
        [], [[r.get(c) for c in cols] for r in rows]).encode()))
    ent(ds, "request").update({"header_rows": 0, "header": cols})


def v_duplicate_header_positional(ds: Dataset) -> None:
    cols = list(ds.rows["request"][0])
    cut = col(ds, "request", "cutoff")
    ds.post.append(raw_rewrite("request", lambda d, cs, rows: csv_text(
        cols + [cut], [[r.get(c) for c in cols] + [r.get(cut)] for r in rows]).encode()))
    ent(ds, "request")["columns"]["cutoff"] = f"#{len(cols) + 1}"


def v_unpivot_secondary(ds: Dataset) -> None:
    rows = ds.rows["secondary"]
    dcol = col(ds, "secondary", "delivery")
    by_d: dict[Any, list[dict[str, Any]]] = {}
    for r in rows:
        by_d.setdefault(r[dcol], []).append(r)
    width = max(len(v) for v in by_d.values())
    other = [c for c in rows[0] if c != dcol]
    new = []
    for d, rs in by_d.items():
        wide: dict[str, Any] = {dcol: d}
        for i in range(1, width + 1):
            for c in other:
                wide[f"{c}_{i}"] = rs[i - 1].get(c) if i <= len(rs) else None
        new.append(wide)
    ds.rows["secondary"] = new
    ent(ds, "secondary")["unpivot"] = {"columns": {c: f"{c}_{{i}}" for c in other}, "from": 1, "to": width,
                                       "required": [col(ds, "secondary", "id"), col(ds, "secondary", "metric")]}


# ------------------------------------------------------------------ Axis 2: values collapsed into cells

def v_json_cap_cell(ds: Dataset) -> None:
    c = col(ds, "ad_limit", "max_spend")
    map_field(ds, "ad_limit", "max_spend", lambda v: None if v is None else json.dumps({"amount": v, "unit": "USD"}))
    ent(ds, "ad_limit")["cell_formats"] = {c: {"format": "json", "path": "amount"}}


def _list_deliveries(ds: Dataset, fmt: dict[str, Any], join: Callable[[list[str]], str]) -> None:
    rows = ds.rows["comparison"]
    dcol = col(ds, "comparison", "delivery")
    new = []
    for run in runs(rows, lambda r: tuple((k, v) for k, v in r.items() if k != dcol)):
        r = dict(run[0])
        r[dcol] = join([x[dcol] for x in run])
        new.append(r)
    ds.rows["comparison"] = new
    ent(ds, "comparison").update({"cell_formats": {dcol: fmt}, "explode": [dcol]})


def v_pipe_list(ds: Dataset) -> None:
    _list_deliveries(ds, {"format": "pipe_list"}, "|".join)


def v_semicolon_list(ds: Dataset) -> None:
    _list_deliveries(ds, {"format": "list", "separator": ";"}, " ; ".join)


def v_quoted_csv_list(ds: Dataset) -> None:
    _list_deliveries(ds, {"format": "csv_list"}, lambda xs: ",".join(f'"{x}"' for x in xs))


def v_json_array_explode(ds: Dataset) -> None:
    rows = ds.rows["comparison"]
    dcol = col(ds, "comparison", "delivery")
    new = []
    for run in runs(rows, lambda r: tuple((k, v) for k, v in r.items() if k != dcol)):
        r = {k: v for k, v in run[0].items() if k != dcol}
        r["deliveries_json"] = json.dumps([{"d": x[dcol]} for x in run])
        new.append(r)
    ds.rows["comparison"] = new
    ent(ds, "comparison").update({"cell_formats": {"deliveries_json": {"format": "json", "fields": {dcol: "d"}}},
                              "explode": ["deliveries_json"]})


def v_parallel_explode(ds: Dataset) -> None:
    rows = ds.rows["comparison"]
    ccol = col(ds, "comparison", "comparison")
    varying = [c for c in rows[0] if c != ccol]
    new = []
    for run in runs(rows, lambda r: r[ccol]):
        r = {ccol: run[0][ccol]}
        for c in varying:
            r[c] = json.dumps([x.get(c) for x in run], ensure_ascii=False)
        new.append(r)
    ds.rows["comparison"] = new
    ent(ds, "comparison").update({"cell_formats": {c: {"format": "json"} for c in varying}, "explode": varying})


def v_kv_counts(ds: Dataset) -> None:
    n, d = col(ds, "secondary", "numerator"), col(ds, "secondary", "denominator")
    for r in ds.rows["secondary"]:
        r["counts"] = f"num={'' if r[n] is None else r[n]}; den={'' if r[d] is None else r[d]}"
        del r[n], r[d]
    e = ent(ds, "secondary")
    e["cell_formats"] = {"counts": {"format": "kv_list", "pair_sep": ";", "kv_sep": "="}}
    e["columns"] |= {"numerator": "counts.num", "denominator": "counts.den"}


# ------------------------------------------------------------------ Axis 3: values spread across files

def v_parts_request(ds: Dataset) -> None:
    idc, qc = col(ds, "request", "id"), col(ds, "request", "question")
    qrows = [{"ticket": r[idc], qc: r[qc]} for r in ds.rows["request"]]
    for r in ds.rows["request"]:
        del r[qc]

    def hook(out: Path, cfg: dict[str, Any], ds2: Dataset) -> None:
        (out / "request_questions.json").write_text(json.dumps({"records": qrows}), encoding="utf-8")
    ds.post.append(hook)
    ent(ds, "request").update({"key": idc, "parts": [{"kind": "json", "path": "request_questions.json",
                                                  "table": "records", "key": "ticket"}]})


def v_glob_shards(ds: Dataset) -> None:
    to_csv(ds, "delivery")
    rows = ds.rows["delivery"]
    cols = list(rows[0])
    k = len(rows) // 3 + 1

    def hook(out: Path, cfg: dict[str, Any], ds2: Dataset) -> None:
        (out / cfg["entities"]["delivery"]["path"]).unlink()
        for i in range(3):
            part = rows[i * k:(i + 1) * k]
            (out / f"delivery_part{i + 1}.csv").write_text(
                csv_text(cols, [[r.get(c) for c in cols] for r in part]), encoding="utf-8")
        cfg["entities"]["delivery"]["path"] = "delivery_part*.csv"
    ds.post.append(hook)


def v_gzip(ds: Dataset) -> None:
    ent(ds, "request").update({"compression": "gzip"})
    ds.post.append(bytes_rewrite("request", lambda b: gzip.compress(b, mtime=0)))


def v_zip_member(ds: Dataset) -> None:
    def hook(out: Path, cfg: dict[str, Any], ds2: Dataset) -> None:
        p = out / cfg["entities"]["request"]["path"]
        data = p.read_bytes()
        p.unlink()
        with zipfile.ZipFile(out / "requests.zip", "w") as zf:
            zf.writestr("export/requests.csv", data)
        cfg["entities"]["request"] |= {"path": "requests.zip", "compression": "zip", "member": "export/requests.csv"}
    ds.post.append(hook)


# ------------------------------------------------------------------ Axis 4: units and scales

def _scale_money(ds: Dataset, entities: tuple[str, ...], unit: str, factor: float, cast: Callable = float) -> None:
    for e in entities:
        for f in money_fields(ds, e):
            map_field(ds, e, f, lambda v: None if v in (None, "") else cast(Decimal(str(v)) * Decimal(str(factor))))
            ent(ds, e)["units"][f] = unit


def v_money_thousands(ds: Dataset) -> None:
    _scale_money(ds, ("request", "delivery"), "USD_thousands", 0.001, float)


def v_money_micros(ds: Dataset) -> None:
    _scale_money(ds, ("request", "delivery"), "USD_micros", 1_000_000, int)


def v_limit_per_mille(ds: Dataset) -> None:
    map_field(ds, "request", "secondary_limit", lambda v: float(Decimal(str(v)) * 10))
    ent(ds, "request")["units"]["secondary_limit"] = "per_mille"


def _eu(v: Any) -> str | None:
    if v in (None, ""):
        return None
    d = Decimal(str(v)).normalize()
    s = format(d, "f")
    ip, _, fp = s.partition(".")
    neg = ip.startswith("-")
    ip = ip.lstrip("-")
    groups = []
    while len(ip) > 3:
        groups.insert(0, ip[-3:])
        ip = ip[:-3]
    groups.insert(0, ip)
    return ("-" if neg else "") + ".".join(groups) + ("," + fp if fp else "")


def v_european_numbers(ds: Dataset) -> None:
    for f in money_fields(ds, "request") + ["secondary_limit"]:
        map_field(ds, "request", f, _eu)
    ent(ds, "request")["numbers"] = {"decimal_separator": ",", "thousands_separator": ".", "strip_symbols": ["€"]}


def v_iso_durations(ds: Dataset) -> None:
    map_field(ds, "secondary", "window", lambda v: None if v is None else f"P{int(v)}D")
    ent(ds, "secondary")["units"]["window"] = "iso8601_duration"
    for f in ("start_ms", "end_ms"):
        map_field(ds, "segment", f, lambda v: f"PT{Decimal(int(v)) / 1000}S")
        ent(ds, "segment")["units"][f] = "iso8601_duration"


def v_seconds_and_weeks(ds: Dataset) -> None:
    for f in ("start_ms", "end_ms"):
        map_field(ds, "segment", f, lambda v: float(Decimal(int(v)) / 1000))
        ent(ds, "segment")["units"][f] = "s"


def v_fx_eur(ds: Dataset) -> None:
    for f in money_fields(ds, "request"):
        map_field(ds, "request", f, lambda v: None if v in (None, "") else float(Decimal(str(v)) * 2))
        ent(ds, "request")["units"][f] = "EUR"
    ds.cfg["fx"] = {"EUR_USD": 0.5, "source": "fuzz fixture", "as_of": "2026-12-01"}


def v_unit_column(ds: Dataset) -> None:
    c = col(ds, "delivery", "spend")
    for i, r in enumerate(ds.rows["delivery"]):
        if i % 2:
            r[c], r["spend_unit"] = int(Decimal(str(r[c])) * 100), "USD_cents"
        else:
            r["spend_unit"] = "USD"
    e = ent(ds, "delivery")
    e["units"].pop("spend")
    e["unit_column"] = {"spend": "spend_unit"}


def _lakh(v: Any) -> str | None:
    if v in (None, ""):
        return None
    s = format(Decimal(str(v)).normalize(), "f")
    ip, _, fp = s.partition(".")
    if len(ip) > 3:
        head, tail = ip[:-3], ip[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        ip = ",".join(parts + [tail])
    return ip + ("." + fp if fp else "")


def v_indian_grouping(ds: Dataset) -> None:
    map_field(ds, "request", "budget", lambda v: _lakh(Decimal(str(v)) * 1_000_000))
    ent(ds, "request")["units"]["budget"] = "USD_micros"
    ds.cfg["numbers"]["grouping"] = "any"


def v_unicode_digits(ds: Dataset) -> None:
    arabic = str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩")
    map_field(ds, "outcome", "count", lambda v: None if v is None else str(v).translate(arabic))
    ds.cfg["numbers"]["digits"] = "unicode"


# ------------------------------------------------------------------ Axis 5: booleans and enums

def v_on_off(ds: Dataset) -> None:
    map_field(ds, "scope", "eligible", lambda v: None if v is None else ("ON" if int(v) else "off"))
    ds.cfg["vocab"]["boolean"]["true"].append("on")
    ds.cfg["vocab"]["boolean"]["false"].append("off")


def v_presence_boolean(ds: Dataset) -> None:
    map_field(ds, "scope", "eligible", lambda v: "✓" if v is not None and int(v) else None)
    ent(ds, "scope")["boolean_presence"] = ["eligible"]


def v_excluded_status(ds: Dataset) -> None:
    import re
    pats = ds.cfg["patterns"].pop("exclude_definition")
    ds.cfg["patterns"]["exclude_definition"] = []
    dc = col(ds, "outcome", "definition")
    for r in ds.rows["outcome"]:
        r["state"] = "excluded" if any(re.search(p, r.get(dc) or "") for p in pats) else "settled"
    e = ent(ds, "outcome")
    e["columns"]["status"] = "state"
    e["absent"].remove("status")
    ds.cfg["vocab"]["status"]["excluded"] = ["excluded"]


def v_nbsp_enums(ds: Dataset) -> None:
    map_field(ds, "outcome", "stage", lambda v: f"​{v} ")
    map_field(ds, "ad", "source", lambda v: f" {v.upper()}")


def v_status_column_upper(ds: Dataset) -> None:
    for e, value_field in (("outcome", "count"), ("secondary", "numerator")):
        c = col(ds, e, value_field)
        for r in ds.rows[e]:
            r["Status"] = "FINAL" if r.get(c) is not None else "Open"
        ent(ds, e)["columns"]["status"] = "Status"
        ent(ds, e)["absent"].remove("status")


# ------------------------------------------------------------------ Axis 6: metric variety

def v_ratio_objective(ds: Dataset) -> None:
    ds.cfg["metrics"]["cost_per_outcome"] = {"kind": "ratio", "direction": "lower", "derived": "spend / outcomes"}
    ds.cfg["output"]["unit_words"]["ratio"] = "ratio"


def v_precomputed_rate(ds: Dataset) -> None:
    n, d = col(ds, "secondary", "numerator"), col(ds, "secondary", "denominator")
    for r in ds.rows["secondary"]:
        num, den = r.pop(n), r[d]
        r["rate_pct"] = None if num is None else (0 if not den else float(Decimal(num) * 100 / Decimal(den)))
    e = ent(ds, "secondary")
    del e["columns"]["numerator"]
    e["columns"]["value"] = "rate_pct"
    e["absent"] = [x for x in e["absent"] if x != "value"] + ["numerator"]
    e.setdefault("units", {})["value"] = "percent"


def v_metric_whitespace(ds: Dataset) -> None:
    map_field(ds, "secondary", "metric", lambda v: f" {v} ")


# ------------------------------------------------------------------ Axis 7: IDs and references

def v_integer_ids(ds: Dataset) -> None:
    ids = {r[col(ds, "ad", "id")]: 9_100_000 + i for i, r in enumerate(ds.rows["ad"])}
    for e, f in (("ad", "id"), ("delivery", "ad"), ("ad_limit", "ad")):
        map_field(ds, e, f, lambda v: ids.get(v, v))
    rename_tokens(ds, {k: str(v) for k, v in ids.items()}, [("request", "question"), ("ad_limit", "reason"),
                                                             ("comparison", "changed"), ("comparison", "held_fixed")])


def v_url_ids(ds: Dataset) -> None:
    ids = {r[col(ds, "scope", "id")]: "https://placements.example/s/" + opaque("", r[col(ds, "scope", "id")])
           for r in ds.rows["scope"]}
    for e, f in (("scope", "id"), ("delivery", "scope"), ("ad_limit", "scope")):
        map_field(ds, e, f, lambda v: ids.get(v, v))
    rename_tokens(ds, ids, [("request", "question"), ("ad_limit", "reason")])


def v_leading_zero_ids(ds: Dataset) -> None:
    ids = {r[col(ds, "delivery", "id")]: f"{i:07d}" for i, r in enumerate(ds.rows["delivery"], start=1)}
    for e, f in (("delivery", "id"), ("outcome", "delivery"), ("secondary", "delivery"), ("comparison", "delivery"),
                 ("segment", "delivery")):
        map_field(ds, e, f, lambda v: ids.get(v, v))
    ds.reverse |= {v: k for k, v in ids.items()}
    to_csv(ds, "delivery")


def v_id_strip(ds: Dataset) -> None:
    map_field(ds, "request", "id", lambda v: f"  {v}\t")
    ent(ds, "request")["id_strip"] = True


# ------------------------------------------------------------------ Axis 8: missing, null and sentinel values

def v_missing_words(ds: Dataset) -> None:
    for f in ("outcome_value", "incentive_cost", "deadline"):
        map_field(ds, "request", f, lambda v: "N/A" if v in (None, "") else v)
    map_field(ds, "outcome", "count", lambda v: "null" if v is None else v)
    map_field(ds, "outcome", "settles_on", lambda v: "—" if v is None else v)
    ds.cfg["missing"] = {"values": ["N/A", "null", "—"]}
    ds.cfg["vocab"]["status"]["unavailable"] = [w for w in ds.cfg["vocab"]["status"]["unavailable"] if w != "n/a"]


def v_numeric_sentinel(ds: Dataset) -> None:
    map_field(ds, "ad_limit", "capacity", lambda v: 999999 if v is None else v)
    ent(ds, "ad_limit")["missing"] = {"capacity": ["999999"]}


def v_spreadsheet_error_missing(ds: Dataset) -> None:
    map_field(ds, "request", "outcome_value", lambda v: "#N/A" if v in (None, "") else v)
    map_field(ds, "request", "incentive_cost", lambda v: "#VALUE!" if v in (None, "") else v)
    ent(ds, "request")["missing"] = {"outcome_value": ["#N/A"], "incentive_cost": ["#VALUE!"]}


# ------------------------------------------------------------------ Axis 9: time and windows

def v_relative_cutoff(ds: Dataset) -> None:
    cut, dl = col(ds, "request", "cutoff"), col(ds, "request", "deadline")
    for r in ds.rows["request"]:
        r[dl] = (iso(r.pop(cut)) + timedelta(days=21)).isoformat()
    e = ent(ds, "request")
    del e["columns"]["cutoff"]
    e["cutoff_relative"] = {"to": "deadline", "offset_days": -21}


def v_naive_local_datetimes(ds: Dataset) -> None:
    reformat_dates(ds, lambda d: datetime(d.year, d.month, d.day, 12, 0).isoformat(timespec="minutes"), ["iso8601"])
    ds.cfg["dates"]["default_tz"] = "+05:30"


def v_unix_seconds(ds: Dataset) -> None:
    reformat_dates(ds, lambda d: str(int(datetime(d.year, d.month, d.day, tzinfo=timezone.utc).timestamp())),
                   ["unix_s"])


def v_unix_millis(ds: Dataset) -> None:
    reformat_dates(ds, lambda d: str(int(datetime(d.year, d.month, d.day, 6, tzinfo=timezone.utc).timestamp()) * 1000),
                   ["unix_ms"])


def v_excel_serial(ds: Dataset) -> None:
    reformat_dates(ds, lambda d: str((d - date(1899, 12, 30)).days), ["excel_1900"])


def v_month_name_dates(ds: Dataset) -> None:
    reformat_dates(ds, lambda d: d.strftime("%d %b %Y"), ["%d %b %Y"])


# ------------------------------------------------------------------ Axis 10: comparisons

def v_opaque_arm_ids(ds: Dataset) -> None:
    ac, cc = col(ds, "comparison", "arm"), col(ds, "comparison", "comparison")
    mapping = {r[ac]: opaque("arm-", r[ac]) for r in ds.rows["comparison"]}
    mapping |= {r[cc]: opaque("exp:", r[cc]) for r in ds.rows["comparison"]}
    map_field(ds, "comparison", "arm", lambda v: mapping[v])
    map_field(ds, "comparison", "comparison", lambda v: mapping[v])
    ds.reverse |= {v: k for k, v in mapping.items()}


def v_comparison_status(ds: Dataset) -> None:
    for r in ds.rows["comparison"]:
        r["phase"] = "Done"
    e = ent(ds, "comparison")
    e["columns"]["status"] = "phase"
    e["absent"].remove("status")
    ds.cfg["vocab"]["comparison_input_status"] = {"completed": ["done", "complete"], "proposed": ["planned"]}


def v_significant_p_values(ds: Dataset) -> None:
    for r in ds.rows["comparison"]:
        r["p"], r["n"] = 0.01, 400
    e = ent(ds, "comparison")
    e["columns"] |= {"p_value": "p", "sample_size": "n"}
    e["absent"] = [x for x in e["absent"] if x not in ("p_value", "sample_size")]
    ds.cfg["comparisons"] = {"min_significance": 0.05}


# ------------------------------------------------------------------ Axis 11: constraints

def v_satisfied_constraints(ds: Dataset) -> None:
    some_ad = ds.rows["ad"][0][col(ds, "ad", "id")]
    ds.cfg["constraints"] = [
        {"kind": "min_spend", "amount": 1, "unit": "USD"},
        {"kind": "max_test_budget", "amount": 1_000_000_000, "unit": "USD"},
        {"kind": "exclusive", "members": [some_ad, "no-such-ad"]},
        {"kind": "requires", "ad": some_ad, "needs": [some_ad]},
        {"kind": "min_outcomes", "n": 0},
    ]


def v_constraint_in_cents(ds: Dataset) -> None:
    ds.cfg["constraints"] = [{"kind": "min_spend", "amount": 100, "unit": "USD_cents"}]


# ------------------------------------------------------------------ Axis 12: output shape

def _out(**kw: Any) -> Mut:
    def m(ds: Dataset) -> None:
        ds.cfg["output"] |= kw
    return m


def v_alloc_granularity(ds: Dataset) -> None:
    ds.cfg["output"]["granularity"] = "allocation"
    ds.cfg["output"]["columns"] = [{"role": r, "name": n} for r, n in (
        ("request_id", "case_id"), ("ad_variant_id", "ad"), ("scope_id", "placement"), ("allocation", "usd"),
        ("unallocated", "held_usd"), ("rationale", "why"))]


def v_include_funded(ds: Dataset) -> None:
    ds.cfg["output"]["include"] = "funded"
    ds.only_funded = True


def v_rationale_omitted(ds: Dataset) -> None:
    ds.cfg["output"]["rationale"] = "omit"
    ds.cfg["output"]["columns"] = [c for c in ds.cfg["output"]["columns"] if c["role"] != "rationale"]
    ds.ignore = {"rationale"}


# ------------------------------------------------------------------ Axis 14: encoding and text

def _encode(e: str, enc: str, prefix: bytes = b"") -> Callable[[Dataset], None]:
    def m(ds: Dataset) -> None:
        def hook(out: Path, cfg: dict[str, Any], ds2: Dataset) -> None:
            p = out / cfg["entities"][e]["path"]
            p.write_bytes(prefix + p.read_bytes().decode("utf-8").encode(enc.replace("-sig", "")))
            cfg["entities"][e]["encoding"] = enc
        ds.post.append(hook)
    return m


def v_cr_only(ds: Dataset) -> None:
    ds.post.append(bytes_rewrite("request", lambda b: b.replace(b"\r\n", b"\n").replace(b"\n", b"\r")))


def _delim(d: str) -> Mut:
    def m(ds: Dataset) -> None:
        ent(ds, "request")["delimiter"] = d
    return m


def v_fixed_width(ds: Dataset) -> None:
    to_csv(ds, "delivery")
    rows = ds.rows["delivery"]
    cols = list(rows[0])
    cells = [["" if r.get(c) is None else str(r.get(c)) for c in cols] for r in rows]
    widths = [max(len(c), *(len(x[i]) for x in cells)) + 2 for i, c in enumerate(cols)]

    def fn(ds2: Dataset, cs: list[str], rs: list[dict[str, Any]]) -> bytes:
        lines = ["".join(c.ljust(w) for c, w in zip(cols, widths))]
        lines += ["".join(v.ljust(w) for v, w in zip(row, widths)) for row in cells]
        return ("\n".join(lines) + "\n").encode()
    ds.post.append(raw_rewrite("delivery", fn))
    ent(ds, "delivery").update({"widths": widths})


def v_nbsp_numbers(ds: Dataset) -> None:
    map_field(ds, "request", "budget", lambda v: f" {v}​")
    map_field(ds, "delivery", "spend", lambda v: f"{v} ")


def v_escape_no_quote(ds: Dataset) -> None:
    ent(ds, "request").update({"quoting": "none", "escapechar": "\\"})
    ds.csv_style = {"quoting": csv.QUOTE_NONE, "escapechar": "\\", "lineterminator": "\n"}


# ------------------------------------------------------------------ Axis 15: hierarchy and aggregates

def _parent_rows(ds: Dataset, depth: bool) -> None:
    to_csv(ds, "ad_limit")
    sc = col(ds, "ad_limit", "scope")
    new = []
    for run in runs(ds.rows["ad_limit"], lambda r: r[sc]):
        new.append({"level": 1 if depth else "SCOPE", sc: run[0][sc]})
        for r in run:
            new.append({**r, sc: None, "level": 2 if depth else "limit"})
    ds.rows["ad_limit"] = new
    ent(ds, "ad_limit")["hierarchy"] = ({"depth_column": "level", "leaf_depth": 2, "inherit": [sc]} if depth else
                                        {"parent_marker": {"column": "level", "value": "SCOPE"}, "inherit": [sc]})


def v_parent_marker(ds: Dataset) -> None:
    _parent_rows(ds, False)


def v_depth_column(ds: Dataset) -> None:
    _parent_rows(ds, True)


def v_aggregate_totals(ds: Dataset) -> None:
    sc, sp = col(ds, "delivery", "scope"), col(ds, "delivery", "spend")
    totals: dict[Any, Decimal] = {}
    for r in ds.rows["delivery"]:
        r["row_type"] = "detail"
        totals[r[sc]] = totals.get(r[sc], Decimal(0)) + Decimal(str(r[sp]))
    for s, t in totals.items():
        ds.rows["delivery"].append({sc: s, sp: float(t), "row_type": "TOTAL"})
    ent(ds, "delivery")["aggregate"] = {"marker": {"column": "row_type", "value": "TOTAL"},
                                        "sum_check": {"key": sc, "column": sp, "tolerance": 0.005}}


# ------------------------------------------------------------------ Axes 16-22: revisions, consistency, order

def v_dedupe_identical(ds: Dataset) -> None:
    new = []
    for i, r in enumerate(ds.rows["delivery"]):
        new.append(r)
        if i % 10 == 0:
            new.append(dict(r))
    ds.rows["delivery"] = new
    ent(ds, "delivery")["dedupe"] = "identical"


def v_version_column(ds: Dataset) -> None:
    cc = col(ds, "outcome", "count")
    new = []
    for i, r in enumerate(ds.rows["outcome"]):
        if i % 10 == 0:
            new.append({**r, cc: (r[cc] or 0) + 5, "rev": 1})
            new.append({**r, "rev": 2})
        else:
            new.append({**r, "rev": 1})
    ds.rows["outcome"] = new
    ent(ds, "outcome")["version_column"] = "rev"


def v_correction_rows(ds: Dataset) -> None:
    idc, sp = col(ds, "delivery", "id"), col(ds, "delivery", "spend")
    fixes = []
    for i, r in enumerate(ds.rows["delivery"]):
        r["is_fix"], r["fixes"] = "N", None
        if i % 10 == 0:
            fixes.append({"is_fix": "Y", "fixes": r[idc], sp: r[sp]})
            r[sp] = float(r[sp]) + 777
    ds.rows["delivery"].extend(fixes)
    ent(ds, "delivery")["correction"] = {"column": "is_fix", "value": "Y", "target": "fixes"}


def v_consistency_columns(ds: Dataset) -> None:
    b = col(ds, "request", "budget")
    for r in ds.rows["request"]:
        r["budget_cents"] = int(Decimal(str(r[b])) * 100)
    ent(ds, "request")["consistency"] = [{"a": b, "a_unit": "USD", "b": "budget_cents", "b_unit": "USD_cents",
                                         "tolerance": 0.005}]


def v_shuffled_requests(ds: Dataset) -> None:
    ds.rows["request"] = sorted(ds.rows["request"], key=lambda r: hashlib.sha256(
        str(r[col(ds, "request", "id")]).encode()).hexdigest())


def v_sqlite_view_order_by(ds: Dataset) -> None:
    for i, r in enumerate(ds.rows["delivery"], start=1):
        r["seq"] = i

    def hook(out: Path, cfg: dict[str, Any], ds2: Dataset) -> None:
        e = cfg["entities"]["delivery"]
        con = sqlite3.connect(out / e["path"])
        con.execute(f'create view v_delivery as select * from "{e["table"]}" order by seq desc')
        con.commit()
        con.close()
        e |= {"table": "v_delivery", "order_by": "seq"}
    ds.post.append(hook)


MORE: dict[str, tuple[str, str, Mut]] = {
    "header_strip": ("1.8", "request headers padded with spaces; header_strip", v_header_strip),
    "header_case_insensitive": ("1.4", "request headers UPPERCASE, bound lowercase; header_case", v_header_case_insensitive),
    "nfd_headers": ("1.7", "a header in NFD, bound in NFC", v_nfd_headers),
    "two_header_rows": ("1.10", "request file with a group header row; header_rows = 2", v_two_header_rows),
    "no_header_row": ("1.11", "request file without header; names in config", v_no_header_row),
    "duplicate_header_positional": ("1.16", "a duplicated header bound by position '#n'", v_duplicate_header_positional),
    "unpivot_secondary": ("1.6", "secondary reports as numbered column groups per delivery; unpivot", v_unpivot_secondary),
    "json_cap_cell": ("2.1", "ad-limit caps as JSON objects; cell_formats json path", v_json_cap_cell),
    "pipe_list_explode": ("2.2", "comparison deliveries as 'a|b' lists; explode", v_pipe_list),
    "semicolon_list_explode": ("2.3", "comparison deliveries as 'a ; b' lists", v_semicolon_list),
    "quoted_csv_list_explode": ("2.5", "comparison deliveries as quoted comma lists", v_quoted_csv_list),
    "json_array_explode": ("2.6", "comparison deliveries as JSON arrays of objects", v_json_array_explode),
    "parallel_json_explode": ("2.7", "one row per comparison with parallel JSON lists", v_parallel_explode),
    "kv_list_counts": ("2.4", "secondary counts as 'num=3; den=40'", v_kv_counts),
    "parts_request": ("3.1", "request question in a second JSON file joined on a differently named key", v_parts_request),
    "glob_shards": ("3.8", "deliveries split into three CSV shards (glob path)", v_glob_shards),
    "gzip_request": ("3.9", "request CSV gzip-compressed", v_gzip),
    "zip_member": ("3.9", "request CSV inside a zip archive", v_zip_member),
    "money_thousands": ("4.1", "request and delivery money in thousands of USD", v_money_thousands),
    "money_micros": ("4.1", "request and delivery money in integer micros", v_money_micros),
    "limit_per_mille": ("4.3", "secondary limit in per-mille", v_limit_per_mille),
    "european_numbers": ("4.2", "request numbers as '1.234,5' (entity numbers override)", v_european_numbers),
    "iso_durations": ("4.5", "windows as P7D and segment times as PT12.5S", v_iso_durations),
    "segment_seconds": ("4.5", "segment times in seconds", v_seconds_and_weeks),
    "fx_eur": ("4.9", "request money in EUR with a declared fixed FX table", v_fx_eur),
    "unit_column": ("4.10", "delivery spend unit read per row from a unit column", v_unit_column),
    "indian_grouping": ("4.11", "budgets with lakh digit grouping; numbers.grouping = any", v_indian_grouping),
    "unicode_digits": ("4.11", "outcome counts in Arabic-Indic digits; numbers.digits = unicode", v_unicode_digits),
    "on_off_booleans": ("5.1", "eligibility as ON/off with words added to the vocab", v_on_off),
    "presence_booleans": ("5.2", "eligibility as presence (✓ or empty); boolean_presence", v_presence_boolean),
    "excluded_status": ("5.6", "excluded snapshots marked by a status word, not a pattern", v_excluded_status),
    "nbsp_zero_width_enums": ("5.9", "enum cells with NBSP and zero-width characters", v_nbsp_enums),
    "status_words_case": ("5.3", "status column with FINAL/Open", v_status_column_upper),
    "ratio_objective": ("6.5", "cost objective declared as a ratio spend / outcomes, direction lower", v_ratio_objective),
    "precomputed_rate": ("6.8", "secondary as a pre-computed percent with its denominator as weight", v_precomputed_rate),
    "metric_name_whitespace": ("6.10", "metric names with NBSP/space padding", v_metric_whitespace),
    "integer_ids": ("7.1", "ad IDs as integers", v_integer_ids),
    "url_ids": ("7.3", "scope IDs as URLs", v_url_ids),
    "leading_zero_ids": ("7.1", "delivery IDs with leading zeros, in CSV", v_leading_zero_ids),
    "id_strip": ("7.7", "request IDs padded with whitespace; id_strip", v_id_strip),
    "missing_words": ("8.2", "N/A, null and — as declared missing words", v_missing_words),
    "numeric_sentinel": ("8.4", "999999 as a per-field missing sentinel", v_numeric_sentinel),
    "spreadsheet_error_missing": ("2.10", "#N/A and #VALUE! declared missing per field", v_spreadsheet_error_missing),
    "relative_cutoff": ("9.2", "no cutoff column; cutoff = deadline - 21 days", v_relative_cutoff),
    "naive_local_datetimes": ("9.6", "naive noon datetimes with default_tz +05:30", v_naive_local_datetimes),
    "unix_seconds": ("4.7", "dates as Unix seconds", v_unix_seconds),
    "unix_millis": ("4.7", "dates as Unix milliseconds (06:00 UTC)", v_unix_millis),
    "excel_serial_dates": ("4.8", "dates as Excel serial numbers", v_excel_serial),
    "month_name_dates": ("4.6", "dates as '15 Dec 2026'", v_month_name_dates),
    "opaque_arm_and_comparison_ids": ("10.1", "arm and comparison IDs replaced by opaque tokens", v_opaque_arm_ids),
    "comparison_status_column": ("10.6", "comparison status column with completed words", v_comparison_status),
    "significant_p_values": ("10.4", "p-values and sample sizes bound; min_significance 0.05", v_significant_p_values),
    "satisfied_constraints": ("11.1", "constraints that the December plan already satisfies", v_satisfied_constraints),
    "constraint_in_cents": ("11.1", "a min_spend floor declared in cents", v_constraint_in_cents),
    "output_json": ("12.2", "output as a JSON array", _out(format="json")),
    "output_jsonl": ("12.2", "output as JSON lines", _out(format="jsonl")),
    "output_sqlite": ("12.2", "output as a SQLite table", _out(format="sqlite")),
    "output_flattened": ("12.7", "nested output objects flattened", _out(flatten=True)),
    "output_crlf_semicolon_bom": ("12.6", "output CSV with ';', CRLF and a UTF-8 BOM",
                                  _out(delimiter=";", newline="\r\n", encoding="utf-8-sig")),
    "output_escape_formulas": ("14.11", "output cells starting with = + - @ escaped", _out(escape_formulas=True)),
    "output_allocation_rows": ("12.4", "one output record per allocation", v_alloc_granularity),
    "output_funded_only": ("12.4", "only funded requests in the output", v_include_funded),
    "output_rationale_omitted": ("12.3", "rationale column omitted", v_rationale_omitted),
    "utf8_bom": ("14.1", "request CSV with a UTF-8 BOM; encoding utf-8-sig", _encode("request", "utf-8-sig", b"\xef\xbb\xbf")),
    "utf16": ("14.2", "request CSV in UTF-16", _encode("request", "utf-16")),
    "cp1252": ("14.2", "request CSV in Windows-1252", _encode("request", "cp1252")),
    "cr_line_endings": ("14.3", "request CSV with classic-Mac CR line endings", v_cr_only),
    "pipe_delimiter": ("14.4", "request CSV delimited by '|'", _delim("|")),
    "unit_separator_delimiter": ("14.4", "request CSV delimited by \\x1f", _delim("\x1f")),
    "fixed_width": ("14.4", "deliveries as a fixed-width text file", v_fixed_width),
    "nbsp_in_numbers": ("14.6", "money cells padded with NBSP, thin space and zero-width", v_nbsp_numbers),
    "escape_no_quotes": ("14.5", "request CSV without quoting, backslash-escaped", v_escape_no_quote),
    "parent_marker_rows": ("15.1", "ad limits under scope parent rows; hierarchy parent_marker", v_parent_marker),
    "depth_column_rows": ("15.3", "ad limits as a depth-1/depth-2 tree", v_depth_column),
    "aggregate_total_rows": ("15.2", "per-scope TOTAL rows mixed into deliveries, separated and sum-checked",
                             v_aggregate_totals),
    "dedupe_identical": ("16.1", "exact duplicate delivery rows; dedupe identical", v_dedupe_identical),
    "version_column": ("16.2", "older outcome revisions with a version column", v_version_column),
    "correction_rows": ("16.3", "wrong delivery spend fixed by correction rows", v_correction_rows),
    "consistency_columns": ("1.17", "budget in USD and cents, declared consistent", v_consistency_columns),
    "shuffled_requests": ("22.1", "request rows shuffled (requests never tie with each other)", v_shuffled_requests),
    "sqlite_view_order_by": ("22.2", "deliveries read from a SQLite view with order_by", v_sqlite_view_order_by),
}


# ------------------------------------------------------------------ negatives: actionable stops

def n(fn: Callable[[Dataset], None], expect: str) -> tuple[Callable[[Dataset], None], str]:
    return fn, expect


def _set(e: str, f: str, value: Any, row: int = 0) -> Mut:
    def m(ds: Dataset) -> None:
        ds.rows[e][row][col(ds, e, f)] = value
    return m


def _cfg(fn: Callable[[dict[str, Any]], None]) -> Mut:
    def m(ds: Dataset) -> None:
        fn(ds.cfg)
    return m


def _then(*ms: Mut) -> Mut:
    def m(ds: Dataset) -> None:
        for x in ms:
            x(ds)
    return m


def neg_dup_header_by_name(ds: Dataset) -> None:
    cut = col(ds, "request", "cutoff")
    v_duplicate_header_positional(ds)
    ent(ds, "request")["columns"]["cutoff"] = cut


def neg_wrong_delimiter(ds: Dataset) -> None:
    ent(ds, "request")["delimiter"] = ","
    ds.post.append(raw_rewrite("request", lambda d, cols, rows: csv_text(
        cols, [[r.get(c) for c in cols] for r in rows], delimiter=";").encode()))


def neg_parts_missing(ds: Dataset) -> None:
    v_parts_request(ds)
    hook = ds.post[-1]

    def drop(out: Path, cfg: dict[str, Any], ds2: Dataset) -> None:
        hook(out, cfg, ds2)
        p = out / "request_questions.json"
        data = json.loads(p.read_text(encoding="utf-8"))
        data["records"] = data["records"][1:]
        p.write_text(json.dumps(data), encoding="utf-8")
    ds.post[-1] = drop


def neg_parts_conflict(ds: Dataset) -> None:
    idc, qc = col(ds, "request", "id"), col(ds, "request", "question")
    qrows = [{"ticket": r[idc], qc: r[qc] + (" (edited)" if i == 0 else "")} for i, r in enumerate(ds.rows["request"])]

    def hook(out: Path, cfg: dict[str, Any], ds2: Dataset) -> None:
        (out / "q.json").write_text(json.dumps({"records": qrows}), encoding="utf-8")
    ds.post.append(hook)
    ent(ds, "request").update({"key": idc, "parts": [{"kind": "json", "path": "q.json", "table": "records", "key": "ticket"}]})


def neg_shard_header(ds: Dataset) -> None:
    v_glob_shards(ds)
    hook = ds.post[-1]

    def bad(out: Path, cfg: dict[str, Any], ds2: Dataset) -> None:
        hook(out, cfg, ds2)
        p = out / "delivery_part3.csv"
        lines = p.read_text(encoding="utf-8").split("\n")
        lines[0] = lines[0].replace("spend_usd", "spend")
        p.write_text("\n".join(lines), encoding="utf-8")
    ds.post[-1] = bad


def neg_single_arm(ds: Dataset) -> None:
    cc = col(ds, "comparison", "comparison")
    first = ds.rows["comparison"][0][cc]
    ds.rows["comparison"] = [r for r in ds.rows["comparison"] if r[cc] != first] + [ds.rows["comparison"][0]]


def neg_aggregate_mismatch(ds: Dataset) -> None:
    v_aggregate_totals(ds)
    ds.rows["delivery"][-1][col(ds, "delivery", "spend")] += 10


def neg_child_before_parent(ds: Dataset) -> None:
    v_parent_marker(ds)
    ds.rows["ad_limit"] = ds.rows["ad_limit"][1:]


def neg_depth_jump(ds: Dataset) -> None:
    v_depth_column(ds)
    ds.rows["ad_limit"][1]["level"] = 3


def neg_duplicate_rows_differ(ds: Dataset) -> None:
    r = dict(ds.rows["delivery"][0])
    r[col(ds, "delivery", "spend")] = 1.0
    ds.rows["delivery"].append(r)


def neg_correction_unknown(ds: Dataset) -> None:
    v_correction_rows(ds)
    ds.rows["delivery"][-1]["fixes"] = "delivery_nope"


def neg_version_tie(ds: Dataset) -> None:
    v_version_column(ds)
    ds.rows["outcome"][0]["rev"] = 2


def neg_view_without_order_by(ds: Dataset) -> None:
    v_sqlite_view_order_by(ds)
    hook = ds.post[-1]

    def h(out: Path, cfg: dict[str, Any], ds2: Dataset) -> None:
        hook(out, cfg, ds2)
        del cfg["entities"]["delivery"]["order_by"]
    ds.post[-1] = h


def neg_mixed_offsets(ds: Dataset) -> None:
    c = col(ds, "delivery", "date")
    for i, r in enumerate(ds.rows["delivery"]):
        if r[c]:
            r[c] = f"{str(r[c])[:10]}T10:00" + ("+01:00" if i % 2 else "")


def neg_unpivot_nomatch(ds: Dataset) -> None:
    v_unpivot_secondary(ds)
    ent(ds, "secondary")["unpivot"]["columns"]["metric"] = "metric_name_{i}"


def neg_case_ref(ds: Dataset) -> None:
    c = col(ds, "delivery", "ad")
    ds.rows["delivery"][0][c] = str(ds.rows["delivery"][0][c]).upper()


NEGATIVES: dict[str, tuple[str, str, Mut, str]] = {
    "neg_header_whitespace": ("1.8", "padded headers without header_strip",
                              lambda ds: rename_physical(ds, "request", lambda c: c + " "), "surrounding whitespace"),
    "neg_header_case": ("1.4", "uppercase headers without header_case",
                        lambda ds: rename_physical(ds, "request", str.upper), "differs only in case"),
    "neg_duplicate_header_by_name": ("1.16", "a duplicated header bound by name", neg_dup_header_by_name, "appears 2 times"),
    "neg_wrong_delimiter": ("14.4", "';' file declared ','", neg_wrong_delimiter, "did you mean delimiter ';'"),
    "neg_bom_without_sig": ("14.1", "BOM file declared utf-8",
                            lambda ds: ds.post.append(bytes_rewrite("request", lambda b: b"\xef\xbb\xbf" + b)),
                            "byte-order mark"),
    "neg_undecodable": ("14.9", "Windows-1252 bytes declared utf-8",
                        lambda ds: ds.post.append(bytes_rewrite("request", lambda b: b.replace(b"a", b"\xe9", 1))),
                        "cannot decode as utf-8 at byte"),
    "neg_unterminated_quote": ("14.5", "an unterminated quote",
                               lambda ds: ds.post.append(bytes_rewrite("request", lambda b: b + b'x,"unterminated\n')),
                               "line"),
    "neg_invalid_json_cell": ("2.9", "a JSON cap cell that is not JSON",
                              _then(v_json_cap_cell, _set("ad_limit", "max_spend", "{amount: 5")), "is not valid JSON"),
    "neg_json_cell_missing_key": ("2.1", "a JSON cap cell without the declared key",
                                  _then(v_json_cap_cell, _set("ad_limit", "max_spend", '{"amt": 5}')), "has no key 'amount'"),
    "neg_empty_list_item": ("2.2", "a pipe list with an empty item",
                            _then(v_pipe_list, lambda ds: ds.rows["comparison"][0].update(
                                {col(ds, "comparison", "delivery"): "a||b"})), "empty item at position 2"),
    "neg_parallel_mismatch": ("2.7", "parallel lists of different lengths",
                              _then(v_parallel_explode, lambda ds: ds.rows["comparison"][0].update(
                                  {col(ds, "comparison", "arm"): "[\"x\"]"})), "different item counts"),
    "neg_kv_not_pair": ("2.4", "a kv cell item without '='",
                        _then(v_kv_counts, lambda ds: ds.rows["secondary"][0].update({"counts": "num 3; den=4"})),
                        "is not a key=value pair"),
    "neg_formula_cell": ("2.10", "a spreadsheet formula in a money cell",
                         _set("request", "budget", "=SUM(A1:A3)"), "spreadsheet formula"),
    "neg_parts_missing_key": ("3.1", "a request with no row in the second part", neg_parts_missing, "has no row in part"),
    "neg_parts_conflict": ("3.7", "two parts disagree on a cell", neg_parts_conflict, "one source of truth"),
    "neg_shard_header_mismatch": ("3.8", "a shard with a different header", neg_shard_header, "differs from the first shard"),
    "neg_broken_reference": ("3.6", "a delivery pointing to a missing scope",
                             _set("delivery", "scope", "scope_does_not_exist"), "does not exist in scope"),
    "neg_bad_gzip": ("3.9", "a gzip-declared file that is not gzip",
                     lambda ds: ent(ds, "request").update({"compression": "gzip"}), "cannot decompress as gzip"),
    "neg_comma_decimal": ("4.2", "'12,34' with '.' decimals", _set("request", "budget", "12,34"),
                          "did you mean 12.34 (decimal ',') or 1234 (thousands ',')"),
    "neg_irregular_grouping": ("4.11", "'1,00,000' with thousands grouping", _set("request", "budget", "1,00,000"),
                               "irregular digit grouping"),
    "neg_unknown_unit": ("4.1", "an unknown money unit",
                         lambda ds: ent(ds, "request")["units"].update({"budget": "USD_millis"}), "unknown unit 'USD_millis'"),
    "neg_currency_without_fx": ("4.9", "EUR without an FX table",
                                lambda ds: ent(ds, "request")["units"].update({"budget": "EUR"}), "unknown unit 'EUR'"),
    "neg_unix_without_format": ("4.7", "Unix timestamps with ISO formats declared",
                                _set("delivery", "date", "1765843200"), "Unix timestamps"),
    "neg_ambiguous_date_formats": ("4.6", "both %m/%d/%Y and %d/%m/%Y declared",
                                   _cfg(lambda c: c["dates"].update({"formats": ["%m/%d/%Y", "%d/%m/%Y"]})),
                                   "read the same text as different dates"),
    "neg_sentinel_vocab_clash": ("5.5", "'n/a' both missing word and status word",
                                 _cfg(lambda c: c.update({"missing": {"values": ["N/A"]}})), "both a [missing] value"),
    "neg_unmapped_boolean": ("5.1", "an unmapped boolean word", _set("scope", "eligible", "maybe"),
                             "unmapped boolean word 'maybe'"),
    "neg_unmapped_operator": ("5.8", "an unmapped operator word", _set("request", "secondary_operator", "roughly"),
                              "unmapped operators word 'roughly'"),
    "neg_vocab_word_clash": ("5.10", "a word mapped to two statuses",
                             _cfg(lambda c: c["vocab"]["status"]["confirmed"].append("open")), "maps to both"),
    "neg_rate_above_max": ("6.7", "a pre-computed rate of 150%",
                           _then(v_precomputed_rate, lambda ds: ds.rows["secondary"][0].update({"rate_pct": 150})),
                           "above the maximum 100"),
    "neg_numerator_above_denominator": ("6.7", "numerator > denominator",
                                        lambda ds: ds.rows["secondary"][0].update({
                                            col(ds, "secondary", "numerator"): 10 ** 6}), "> denominator"),
    "neg_metric_case_mismatch": ("6.10", "request metric differs in case from report names",
                                 lambda ds: (ds.rows["request"][0].update({col(ds, "request", "secondary_metric"):
                                             ds.rows["request"][0][col(ds, "request", "secondary_metric")].upper()}),
                                             ds.cfg["metrics"].update({ds.rows["request"][0][col(
                                                 ds, "request", "secondary_metric")]: "rate"})),
                                 "names must match exactly"),
    "neg_unclassified_metric": ("6.1", "an unclassified metric", _set("secondary", "metric", "brand_new_rate"),
                                "unclassified metric: brand_new_rate"),
    "neg_ratio_without_direction": ("6.5", "a ratio metric without direction",
                                    _cfg(lambda c: c["metrics"].update({"cost_per_outcome": {"kind": "ratio",
                                                                                            "derived": "spend / outcomes"}})),
                                    "needs direction"),
    "neg_negative_money": ("17.1", "a negative spend", _set("delivery", "spend", -5), "below the minimum 0"),
    "neg_id_whitespace": ("7.7", "a reference with a trailing space, no id_strip",
                          lambda ds: ds.rows["delivery"][0].update({col(ds, "delivery", "ad"):
                                                                    ds.rows["delivery"][0][col(ds, "delivery", "ad")] + " "}),
                          "note surrounding whitespace"),
    "neg_id_case": ("7.8", "a reference differing only in case", neg_case_ref, "differs only in case from"),
    "neg_unlisted_missing_word": ("8.2", "'N/A' in a money cell without [missing]",
                                  _set("request", "budget", "N/A"), "add it to [missing]"),
    "neg_required_empty": ("8.5", "an empty required cell", _set("request", "budget", None), "non-nullable"),
    "neg_mixed_offsets": ("9.6", "dates with and without UTC offsets, no default_tz", neg_mixed_offsets,
                          "mixes datetimes with a UTC offset"),
    "neg_deadline_before_cutoff": ("9.7", "a deadline before the cutoff",
                                   _set("request", "deadline", "2000-01-01"), "is before the evidence cutoff"),
    "neg_fiscal_without_start": ("9.3", "fiscal quarters without fiscal_year_start",
                                 _cfg(lambda c: c["dates"]["formats"].append("fiscal_quarter")), "fiscal_year_start"),
    "neg_bad_date": ("4.6", "an impossible date", _set("delivery", "date", "2026-02-30"), "is not a date in formats"),
    "neg_single_arm": ("10.7", "a comparison with one arm", neg_single_arm, "needs at least 2 arms"),
    "neg_p_value_out_of_range": ("10.4", "p-value 1.4",
                                 _then(v_significant_p_values, lambda ds: ds.rows["comparison"][0].update({"p": 1.4})),
                                 "above the maximum 1"),
    "neg_significance_without_p": ("10.4", "min_significance without p_value bound",
                                   _cfg(lambda c: c.update({"comparisons": {"min_significance": 0.05}})),
                                   "needs entities.comparison.columns.p_value"),
    "neg_unknown_constraint": ("11.9", "an unknown constraint kind",
                               _cfg(lambda c: c.update({"constraints": [{"kind": "min_spen", "amount": 5}]})),
                               "unknown constraint: 'min_spen'"),
    "neg_constraint_missing_amount": ("11.1", "min_spend without amount",
                                      _cfg(lambda c: c.update({"constraints": [{"kind": "min_spend"}]})),
                                      "constraints[0].amount"),
    "neg_unknown_output_format": ("12.2", "output format xml", _cfg(lambda c: c["output"].update({"format": "xml"})),
                                  "output.format"),
    "neg_allocation_roles": ("12.4", "allocation granularity with request roles",
                             _cfg(lambda c: c["output"].update({"granularity": "allocation"})), "must cover roles"),
    "neg_aggregate_mismatch": ("15.4", "a TOTAL row that does not add up", neg_aggregate_mismatch, "≠ sum of detail rows"),
    "neg_child_before_parent": ("15.1", "a child row before any parent", neg_child_before_parent, "no parent row"),
    "neg_depth_jump": ("15.3", "depth jumps from 1 to 3", neg_depth_jump, "depth jumps"),
    "neg_duplicate_rows_differ": ("16.1", "two different rows with one id", neg_duplicate_rows_differ, "duplicate id"),
    "neg_correction_unknown_target": ("16.3", "a correction for an unknown id", neg_correction_unknown, "targets unknown"),
    "neg_version_tie": ("16.2", "two rows with the same version", neg_version_tie, "two rows with version"),
    "neg_consistency_mismatch": ("1.17", "USD and cents columns disagree",
                                 _then(v_consistency_columns, lambda ds: ds.rows["request"][0].update({"budget_cents": 1})),
                                 "the two columns disagree"),
    "neg_schema_version": ("21.1", "config for another schema version",
                           _cfg(lambda c: c.update({"schema_version": 1})), "schema_version 1"),
    "neg_view_without_order_by": ("22.2", "a SQLite view without order_by", neg_view_without_order_by, "is a view"),
    "neg_cell_too_large": ("13.5", "a question cell above max_cell_bytes",
                           _then(_cfg(lambda c: c["run"].update({"max_cell_bytes": 1000})),
                                 _set("request", "question", "x" * 5000)), "max_cell_bytes"),
    "neg_unknown_entity_option": ("1.1", "a misspelled entity option",
                                  lambda ds: ent(ds, "request").update({"delimeter": ";"}), "unknown option"),
    "neg_unpivot_no_match": ("1.6", "an unpivot pattern that matches nothing", neg_unpivot_nomatch, "matched no columns"),
    "neg_bad_unit_column": ("4.10", "a unit column value that is not a unit",
                            _then(v_unit_column, lambda ds: ds.rows["delivery"][0].update({"spend_unit": "dollars"})),
                            "is not a money unit"),
}


# ------------------------------------------------------------------ generalization phase 8 (integrity, semantics, policy)

def v_reversed_report_rows(ds: Dataset) -> None:
    """Report rows in reverse order: selection uses report dates, never file order."""
    for e in ("outcome", "secondary", "segment"):
        ds.rows[e] = list(reversed(ds.rows[e]))


def _first_pool_secondaries(ds: Dataset) -> tuple[dict[str, Any], dict[str, Any]] | None:
    """Two secondary rows of different deliveries in one (scope, ad) pool, or None."""
    dsc, dad, did = col(ds, "delivery", "scope"), col(ds, "delivery", "ad"), col(ds, "delivery", "id")
    sdel = col(ds, "secondary", "delivery")
    pool: dict[tuple[Any, Any], list[Any]] = {}
    for r in ds.rows["delivery"]:
        pool.setdefault((r[dsc], r[dad]), []).append(r[did])
    by_del = {r[sdel]: r for r in ds.rows["secondary"]}
    for ids in pool.values():
        with_sec = [i for i in ids if i in by_del]
        if len(with_sec) >= 2:
            return by_del[with_sec[0]], by_del[with_sec[1]]
    return None


def ineg_snapshot_tie(ds: Dataset) -> None:
    r = dict(ds.rows["outcome"][0])
    idc, cc = col(ds, "outcome", "id"), col(ds, "outcome", "count")
    r[idc] = str(r[idc]) + "_conflict"
    r[cc] = (int(r[cc]) if r[cc] not in (None, "") else 0) + 3
    ds.rows["outcome"].append(r)


def ineg_duplicate_delivery(ds: Dataset) -> None:
    r = dict(ds.rows["delivery"][0])
    r[col(ds, "delivery", "id")] = str(r[col(ds, "delivery", "id")]) + "_again"
    ds.rows["delivery"].append(r)


def ineg_mixed_windows(ds: Dataset) -> None:
    pair = _first_pool_secondaries(ds)
    if pair is None:
        raise RuntimeError("base data has no (scope, ad) pool with two secondary reports")
    wc = col(ds, "secondary", "window")
    pair[1][wc] = float(pair[0][wc] or 0) + 7


# name -> (description, mutation, expected text of the IntegrityError)
INTEGRITY_NEGATIVES: dict[str, tuple[str, Mut, str]] = {
    "ineg_snapshot_tie": ("a second outcome snapshot of the same key and date with another count", ineg_snapshot_tie,
                          "snapshot_tie"),
    "ineg_duplicate_delivery": ("a delivery repeated under a new id", ineg_duplicate_delivery,
                                "duplicate_delivery_content"),
    "ineg_mixed_windows": ("two deliveries of one pool measured over different windows", ineg_mixed_windows,
                           "mixed_windows"),
}

MORE["reversed_report_rows"] = ("22.2", "outcome, secondary and segment rows in reverse order", v_reversed_report_rows)
NEGATIVES["neg_semantics_mismatch"] = ("24.1", "outcomes declared as pre-aggregated totals (not supported)",
                                       _cfg(lambda c: c["semantics"]["outcome"].update(
                                           grain="aggregate", aggregation={"count": "sum"})),
                                       "only implements snapshot / latest_then_sum or cumulative")
NEGATIVES["neg_constraint_conflict"] = ("24.2", "an ad that requires a partner it is mutually exclusive with",
                                        _cfg(lambda c: c.setdefault("constraints", []).extend([
                                            {"kind": "requires", "ad": "A1", "needs": ["A2"]},
                                            {"kind": "exclusive", "members": ["A1", "A2"]}])),
                                        "can never be funded")
NEGATIVES["neg_quality_severity"] = ("24.3", "a data-quality check without a severity",
                                     _cfg(lambda c: c["quality"]["severity"].pop("mixed_windows")),
                                     "quality.severity.mixed_windows: missing")


def v_parts_conflict_prefer_main(ds: Dataset) -> None:
    """A part file disagrees on one question; on_conflict = prefer_main keeps the main source (same meaning)."""
    neg_parts_conflict(ds)
    ent(ds, "request")["parts"][0]["on_conflict"] = "prefer_main"


MORE["parts_conflict_prefer_main"] = ("3.6", "a conflicting part with declared precedence prefer_main",
                                      v_parts_conflict_prefer_main)


def v_satisfied_secondary_limit(ds: Dataset) -> None:
    """An additional guardrail every rate meets (<= 100%): decisions are unchanged."""
    idc, mc = col(ds, "request", "id"), col(ds, "request", "secondary_metric")
    for r in ds.rows["request"]:  # each request's own guardrail metric, restated as an always-met extra limit
        ds.cfg.setdefault("constraints", []).append({"kind": "secondary_limit", "request": r[idc], "metric": r[mc],
                                                     "op": "le", "limit": 100})
    # candidates already blocked by a pending own secondary now also name the extra guardrail in the
    # rationale; allocations, metrics, comparisons and evidence must still match exactly
    ds.ignore = {"rationale"}


MORE["satisfied_secondary_limit"] = ("24.4", "an extra secondary_limit every candidate meets", v_satisfied_secondary_limit)
NEGATIVES["neg_secondary_limit_op"] = ("24.5", "a secondary_limit with an unknown operator",
                                       _cfg(lambda c: c.setdefault("constraints", []).append(
                                           {"kind": "secondary_limit", "metric": "x", "op": "about", "limit": 5})),
                                       "must be le, ge, lt or gt")
