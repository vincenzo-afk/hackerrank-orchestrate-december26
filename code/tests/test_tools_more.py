import zipfile
from datetime import date
from pathlib import Path

from agent import schema
from agent.config import EntitySource
from agent.contract import Normalizer, Problems
from agent.emit import Codec
from agent.retrieve import snapshot_status
from agent.vocab import Op
from tools import package
from tools.generalize import specs
from tools.variants import (Dataset, all_to, col, fields_of_type, map_field, opaque, rename_columns, rename_tokens,
                            reformat_dates)

RULES = {"null_value": "pending", "future_settle": "pending", "no_snapshot": "unavailable",
         "zero_denominator": "unavailable", "excluded_only": "pending"}


def test_snapshot_status_rules():
    cut = date(2026, 1, 10)
    assert snapshot_status(5, None, None, cut, RULES) == "confirmed"
    assert snapshot_status(None, None, None, cut, RULES) == "pending"
    assert snapshot_status(5, None, date(2026, 1, 11), cut, RULES) == "pending"
    assert snapshot_status(5, "unavailable", None, cut, RULES) == "unavailable"
    assert snapshot_status(5, "confirmed", date(2026, 1, 11), cut, RULES) == "pending"


def test_normalizer_parse(cfg):
    n = Normalizer.from_config(cfg, Problems())
    src = EntitySource("request", "csv", "x", None, {}, (), {"budget": "USD_cents", "secondary_limit": "percent"}, {})
    f = {x.name: x for x in schema.fields("request")}
    assert n.parse(f["budget"], src, "12,345") == 123.45
    assert n.parse(f["secondary_operator"], src, "<=") is Op.LE
    assert n.parse(f["question"], src, "") is None


def test_codec_decode_inverts_encode(cfg):
    c = Codec(cfg.output, 2)
    internal = {"ad_variant_id": "a", "primary": {"name": "cpa", "value": 3.5, "unit": "money", "status": "pending"}}
    assert c.decode(c.encode(internal, "money"), "money") == internal


def test_generalize_specs_are_distinct():
    names = [s.name for s in specs()]
    assert len(names) == len(set(names)) == 3


def test_package_verify_and_scan(tmp_path, monkeypatch):
    monkeypatch.setattr(package, "STAGE", tmp_path)
    (tmp_path / "ok.txt").write_text("nothing here", encoding="utf-8")
    (tmp_path / "bad.txt").write_text("key gsk_" + "A" * 30, encoding="utf-8")
    assert package.scan_secrets([Path("ok.txt"), Path("bad.txt")]) == ["bad.txt"]
    z = tmp_path / "c.zip"
    with zipfile.ZipFile(z, "w") as zf:
        for r in package.REQUIRED:
            zf.writestr(r, "x")
        zf.writestr("traces/0001_a.json", "{}")
    assert package.verify(z, 1) == []
    assert any("expected 2 traces" in p for p in package.verify(z, 2))


def test_variant_helpers(tmp_path):
    cfg = {"entities": {"request": {"kind": "csv", "path": "r.csv", "delimiter": ",", "quotechar": '"',
                                    "encoding": "utf-8", "columns": {"id": "case_id", "cutoff": "as_of",
                                                                     "question": "question"}}},
           "dates": {"formats": ["iso8601"]}}
    for e in ("ad", "scope", "delivery", "outcome", "secondary", "ad_limit", "comparison", "segment"):
        cfg["entities"][e] = {"kind": "sqlite", "path": "x", "table": "t", "columns": {}}
    ds = Dataset({"request": [{"case_id": "c1", "as_of": "2026-01-05", "question": "fund ad_1 not ad_10"}]}
                 | {e: [] for e in cfg["entities"] if e != "request"}, cfg, tmp_path)
    rename_columns(ds, str.upper)
    assert col(ds, "request", "id") == "CASE_ID" and "CASE_ID" in ds.rows["request"][0]
    map_field(ds, "request", "id", lambda v: v + "x")
    assert ds.rows["request"][0]["CASE_ID"] == "c1x"
    assert "cutoff" in fields_of_type("request", {"date"})
    rename_tokens(ds, {"ad_1": "Z"}, [("request", "question")])
    assert ds.rows["request"][0]["QUESTION"] == "fund Z not ad_10" and ds.reverse == {"Z": "ad_1"}
    reformat_dates(ds, lambda d: d.strftime("%d/%m/%Y"), ["%d/%m/%Y"])
    assert ds.rows["request"][0]["AS_OF"] == "05/01/2026"
    all_to(ds, "json", ("request",))
    assert ds.cfg["entities"]["request"]["kind"] == "json" and "delimiter" not in ds.cfg["entities"]["request"]
    assert opaque("p", "a") == opaque("p", "a") != opaque("p", "b")
