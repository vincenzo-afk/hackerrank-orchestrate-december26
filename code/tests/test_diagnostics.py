"""Structured diagnostics: stable codes and source references for every refusal kind."""
from __future__ import annotations

import json
import re
import shutil

from agent import diagnostics
from agent.cli import main
from agent.contract import ContractError
from agent.ingest.base import SourceError


def _copy(synth_cfg_path, tmp_path):
    d = tmp_path / "ds"
    shutil.copytree(synth_cfg_path.parent, d)
    return d / synth_cfg_path.name


def _run(cfg_file, tmp_path):
    out = tmp_path / "diag.json"
    rc = main(["check", "--config", str(cfg_file), "--diagnostics-json", str(out), "--no-log"])
    return rc, json.loads(out.read_text(encoding="utf-8"))


def test_config_problems_get_codes_and_config_keys(synth_cfg_path, tmp_path):
    f = _copy(synth_cfg_path, tmp_path)
    t = f.read_text(encoding="utf-8")
    t = re.sub(r'tie_break = "[^"]*"', 'tie_break = "random"', t)
    t = re.sub(r"(\[entities\.ad\][^\[]*?\npath\s*=\s*)\"[^\"]*\"", r'\1"../../escape.csv"', t, count=1, flags=re.S)
    f.write_text(t, encoding="utf-8")
    rc, d = _run(f, tmp_path)
    assert rc == 2
    codes = {x["code"]: x for x in d["diagnostics"]}
    assert codes["CFG_TIE_BREAK"]["config_key"] == "policy.tie_break"
    assert codes["CFG_PATH_ESCAPE"]["config_key"] == "entities.ad.path"
    assert d["codes"] == sorted(d["codes"])


def test_missing_config_file_and_toml(tmp_path):
    rc, d = _run(tmp_path / "nope.toml", tmp_path)
    assert rc == 2 and d["codes"] == ["CFG_NOT_FOUND"]
    bad = tmp_path / "bad.toml"
    bad.write_text("x = [", encoding="utf-8")
    rc, d = _run(bad, tmp_path)
    assert d["codes"] == ["CFG_TOML"]


def test_contract_and_source_classification():
    e = ContractError(["ads.csv: ad: configured column 'ad_idx' (field id) not found",
                       "deliveries.csv row 7 column 'spend': cannot parse '12,3' as a number",
                       "something odd"])
    ds = diagnostics.from_exception(e)
    assert [x.code for x in ds] == ["CONTRACT_COLUMN", "CONTRACT_VALUE", "CONTRACT_OTHER"]
    assert ds[1].file == "deliveries.csv" and ds[1].row == 7 and ds[1].column == "spend"
    assert diagnostics.from_exception(SourceError("source file not found: x.csv"))[0].code == "SRC_NOT_FOUND"
    assert diagnostics.from_exception(SourceError("a.zip: zip member '../x' is absolute or climbs with '..'; refused"))[0].code == "SRC_UNSAFE"


def test_every_code_is_documented():
    import inspect
    src = inspect.getsource(diagnostics)
    for code in set(re.findall(r'"((?:CFG|SRC|CONTRACT)_[A-Z_]+)"', src)):
        assert code in diagnostics.CODES, code


def test_dumps_is_deterministic():
    e = ContractError(["b", "a"])
    assert diagnostics.dumps(diagnostics.from_exception(e)) == diagnostics.dumps(diagnostics.from_exception(e))
