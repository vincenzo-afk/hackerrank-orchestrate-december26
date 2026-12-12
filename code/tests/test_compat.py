"""Schema evolution and metric-definition versioning (agent/compat.py)."""
from __future__ import annotations

import shutil

import pytest

from agent import compat
from agent.config import ConfigError, load_config


def _copy(synth_cfg_path, tmp_path):
    d = tmp_path / "ds"
    shutil.copytree(synth_cfg_path.parent, d)
    return d / synth_cfg_path.name


def _kinds(diffs):
    return {(d["kind"], d["where"]) for d in diffs}


def test_unchanged_dataset_has_no_differences(synth_cfg_path, tmp_path):
    cfg = load_config(_copy(synth_cfg_path, tmp_path))
    assert compat.compare(compat.snapshot(cfg), compat.snapshot(cfg)) == []


def test_added_column_is_compatible_and_renamed_bound_column_is_breaking(synth_cfg_path, tmp_path):
    f = _copy(synth_cfg_path, tmp_path)
    base = compat.snapshot(load_config(f))
    ad = f.parent / "ad.csv"
    lines = ad.read_text(encoding="utf-8").splitlines()
    hdr = lines[0].split(",")
    hdr[hdr.index("campaign")] = "campaign_code"
    lines = [",".join(hdr) + ",extra"] + [ln + ",x" for ln in lines[1:]]
    ad.write_text("\n".join(lines) + "\n", encoding="utf-8")
    now = compat.snapshot(load_config(f))
    diffs = compat.compare(base, now)
    assert ("compatible", "ad.extra") in _kinds(diffs)
    br = [d for d in diffs if d["where"] == "ad.campaign"]
    assert br and br[0]["kind"] == "breaking" and "campaign_code" in br[0]["message"]


def test_type_change_of_bound_column_is_breaking():
    old = {"entities": {"d": {"columns": ["a"], "bound": ["a"], "rows": 2, "types": {"a": "number"}}}, "metrics": {}}
    new = {"entities": {"d": {"columns": ["a"], "bound": ["a"], "rows": 2, "types": {"a": "date"}}}, "metrics": {}}
    assert ("breaking", "d.a") in _kinds(compat.compare(old, new))
    new["entities"]["d"]["types"]["a"] = "int"  # int <-> number is not a break
    assert compat.compare(old, new) == []


def _set_metric(f, line_old, line_new):
    t = f.read_text(encoding="utf-8")
    assert line_old in t
    f.write_text(t.replace(line_old, line_new, 1), encoding="utf-8")


def test_metric_definition_change_needs_version_bump(synth_cfg_path, tmp_path):
    f = _copy(synth_cfg_path, tmp_path)
    base = compat.snapshot(load_config(f))
    _set_metric(f, 'error_rate = "rate"', 'error_rate = { kind = "rate" }')  # same definition, table form
    assert compat.compare(base, compat.snapshot(load_config(f))) == []
    _set_metric(f, 'error_rate = { kind = "rate" }', 'error_rate = { kind = "count" }')
    diffs = compat.compare(base, compat.snapshot(load_config(f)))
    assert [d["kind"] for d in diffs if d["where"] == "metrics.error_rate"] == ["breaking"]
    _set_metric(f, 'error_rate = { kind = "count" }', 'error_rate = { kind = "count", version = "2" }')
    diffs = compat.compare(base, compat.snapshot(load_config(f)))
    assert [d["kind"] for d in diffs if d["where"] == "metrics.error_rate"] == ["compatible"]


def test_metric_definition_keys_are_validated(synth_cfg_path, tmp_path):
    f = _copy(synth_cfg_path, tmp_path)
    _set_metric(f, 'volume = "count"', 'volume = { kind = "count", versoin = "2" }')
    with pytest.raises(ConfigError, match="unknown metric key"):
        load_config(f)


def test_verify_reports_breaking_schema_change(synth_cfg_path, tmp_path):
    from agent import manifest
    f = _copy(synth_cfg_path, tmp_path)
    cfg = load_config(f)
    m = manifest.build(cfg, b"x", tmp_path / "none")
    m["schema_snapshot"]["metrics"]["cpa"]["sha256"] = "0" * 16
    assert any(d.startswith("schema breaking: metrics.cpa") for d in manifest.verify(cfg, m, None))
