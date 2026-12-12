import tomllib
from pathlib import Path

import pytest

from agent.config import ConfigError, load_config
from tools import tomlw


def _raw(path: Path) -> dict:
    with open(path, "rb") as fh:
        return tomllib.load(fh)


def _write(tmp_path: Path, raw: dict) -> Path:
    p = tmp_path / "c.toml"
    p.write_text(tomlw.dumps(raw), encoding="utf-8")
    return p


def test_load_config_resolves_paths(cfg):
    assert cfg.entities["request"].location.endswith("request.csv")
    assert Path(cfg.entities["request"].location).is_absolute()
    assert cfg.metrics["cpa"] == "cost" and cfg.number_format.decimal_separator == "."


def test_header_order(cfg):
    assert cfg.header[0] == "request_key" and cfg.header[-1] == "rationale" and len(cfg.header) == 8
    assert cfg.output_columns[0] == ("request_id", "request_key")


def test_load_config_overrides(synth_cfg_path):
    c = load_config(synth_cfg_path, {"request.path": "other.csv", "run.output_path": "x.csv"})
    assert c.entities["request"].location.endswith("other.csv")
    assert str(c.output_path) == "x.csv"


def test_load_config_missing(tmp_path):
    with pytest.raises(ConfigError, match="not found"):
        load_config(tmp_path / "nope.toml")


def test_load_config_invalid_toml(tmp_path):
    p = tmp_path / "c.toml"
    p.write_text("a = = 1", encoding="utf-8")
    with pytest.raises(ConfigError, match="invalid TOML"):
        load_config(p)


def test_missing_key_is_named(tmp_path, synth_cfg_path):
    raw = _raw(synth_cfg_path)
    del raw["entities"]["request"]["columns"]["objective"]
    del raw["status_rule"]["null_value"]
    with pytest.raises(ConfigError) as e:
        load_config(_write(tmp_path, raw))
    msg = str(e.value)
    assert "missing config: entities.request.columns.objective" in msg
    assert "missing config: status_rule.null_value" in msg and "2 config problem(s)" in msg


def test_unit_required_for_money_field(tmp_path, synth_cfg_path):
    raw = _raw(synth_cfg_path)
    del raw["entities"]["delivery"]["units"]["spend"]
    raw["entities"]["request"]["units"]["budget"] = "EUR"
    with pytest.raises(ConfigError) as e:
        load_config(_write(tmp_path, raw))
    assert "entities.delivery.units.spend" in str(e.value) and "unknown unit 'EUR'" in str(e.value)


def test_optional_field_must_be_bound_or_absent(tmp_path, synth_cfg_path):
    raw = _raw(synth_cfg_path)
    raw["entities"]["outcome"]["absent"] = []
    with pytest.raises(ConfigError, match="list it in entities.outcome.absent"):
        load_config(_write(tmp_path, raw))


def test_bad_regex_and_kind(tmp_path, synth_cfg_path):
    raw = _raw(synth_cfg_path)
    raw["patterns"]["per_arm_cost"] = ["(unclosed"]
    raw["metrics"]["cpa"] = "speed"
    raw["caps"]["text_patterns"].append({"kind": "amount", "pattern": "cap (\\d+)"})
    with pytest.raises(ConfigError) as e:
        load_config(_write(tmp_path, raw))
    s = str(e.value)
    assert "invalid regex" in s and "kind 'speed'" in s and "named group 'amount'" in s
