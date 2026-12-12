"""Phase 9: offline discovery/suggestion tool; drafts can never run without human approval."""
from __future__ import annotations

import tomllib

import pytest

from agent import schema
from agent.config import ConfigError, load_config
from tools import suggest_config as sc
from tools import tomlw


def fld(entity, name):
    return next(f for f in schema.fields(entity) if f.name == name)


def test_infer_type_and_profile():
    assert sc.infer_type(["1", "2", ""]) == ("int", 1.0)
    assert sc.infer_type(["1.5", "2"])[0] == "number"
    assert sc.infer_type(["2026-01-02", "2026-01-03T10:00:00Z"])[0] == "date"
    assert sc.infer_type(["abc", "1"])[0] == "text"
    p = sc.profile_columns([{"id": "a", "x": ""}, {"id": "b", "x": "3"}])
    assert p["id"]["unique"] and not p["x"]["unique"] and p["x"]["null_share"] == 0.5


def test_confidence_combines_name_and_type():
    good = {"spend_usd": {"type": "number", "fit": 1.0}}
    bad = {"spend_usd": {"type": "text", "fit": 1.0}}
    hi = sc.score_column(fld("delivery", "spend"), ["spend_usd"], set(), good)
    lo = sc.score_column(fld("delivery", "spend"), ["spend_usd"], set(), bad)
    assert hi[2] == "high" and lo[1] < hi[1] and lo[2] != "high"
    assert sc.score_column(fld("delivery", "spend"), ["colour"], set(), {}) is None


def test_relationships_and_unit_hints():
    tables = {"a": {"rows": [{"id": "1"}, {"id": "2"}], "profile": sc.profile_columns([{"id": "1"}, {"id": "2"}])},
              "b": {"rows": [{"a_ref": "1", "n": "9"}, {"a_ref": "2", "n": "8"}],
                    "profile": sc.profile_columns([{"a_ref": "1", "n": "9"}, {"a_ref": "2", "n": "8"}])}}
    rels = sc.relationships(tables)
    assert ("b", "a_ref", "a", "id", 1.0) in rels
    assert sc.unit_hint("spend_cents") == "money: cents" and sc.unit_hint("label") is None


def test_unbound_field_gets_a_scored_suggestion(synth_cfg_path):
    raw = tomllib.loads(synth_cfg_path.read_text(encoding="utf-8"))
    col = raw["entities"]["delivery"]["columns"].pop("spend")
    lines = sc.suggest(raw, synth_cfg_path.parent)
    hit = [ln for ln in lines if ln.startswith("spend = ")]
    assert hit and f'"{col}"' in hit[0] and "confidence" in hit[0]
    assert any("candidate relationships" in ln for ln in lines)


def test_draft_is_refused_until_reviewed(synth_cfg_path, tmp_path):
    out = tmp_path / "draft.toml"
    assert sc.main(["--config", str(synth_cfg_path), "--out", str(out)]) == 0
    assert out.read_text(encoding="utf-8").startswith("draft_unapproved = true")
    raw = tomllib.loads(synth_cfg_path.read_text(encoding="utf-8"))
    raw["draft_unapproved"] = True
    p = synth_cfg_path.parent / "draft_check.toml"
    p.write_text(tomlw.dumps(raw), encoding="utf-8")
    with pytest.raises(ConfigError, match="unreviewed draft"):
        load_config(p)
    assert sc.main(["--config", str(synth_cfg_path), "--out", str(synth_cfg_path)]) == 2  # never overwrites
