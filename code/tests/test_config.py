from pathlib import Path

import pytest

from agent.config import ConfigError, load_config


def test_load_config_resolves_paths(cfg, synth_cfg_path):
    assert cfg.entities["request"].location.endswith("request.csv")
    assert Path(cfg.entities["request"].location).is_absolute()
    assert cfg.objectives["cpa"] == "minimize_cost_per_outcome"


def test_header_order(cfg):
    assert cfg.header[0] == "request_key" and cfg.header[-1] == "rationale" and len(cfg.header) == 8


def test_load_config_overrides(synth_cfg_path):
    c = load_config(synth_cfg_path, {"request.path": "other.csv", "output.path": "x.csv"})
    assert c.entities["request"].location.endswith("other.csv")
    assert str(c.output_path) == "x.csv"


def test_load_config_missing(tmp_path):
    with pytest.raises(ConfigError):
        load_config(tmp_path / "nope.toml")


def test_load_config_requires_entities(tmp_path):
    p = tmp_path / "c.toml"
    p.write_text('[entities.request]\nkind="csv"\npath="r.csv"\n', encoding="utf-8")
    with pytest.raises(ConfigError, match="missing required"):
        load_config(p)
