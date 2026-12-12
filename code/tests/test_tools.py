import tomllib

from agent import schema
from tools import tomlw
from tools.gen_schema_doc import render
from tools.suggest_config import guess_column, norm, suggest
from tools.synth import SynthSpec, config_dict, default_files


def test_tomlw_round_trip():
    data = {"a": 1, "b": "x\"y", "t": {"k": [1, 2], "inner": {"z": True}}, "arr": [{"p": "q"}, {"p": "r"}],
            "patterns": {"number_words": {"one": 1}}, "weird key": 2.5}
    assert tomllib.loads(tomlw.dumps(data)) == data


def test_norm_and_guess_column():
    f = {x.name: x for x in schema.fields("delivery")}
    assert norm("Spend_USD") == "spendusd"
    assert guess_column(f["spend"], ["deliveryId", "spendUsd"], set()) == "spendUsd"
    assert guess_column(f["spend"], ["foo"], set()) is None


def test_suggest_lists_unbound_and_metrics(synth_cfg_path):
    raw = tomllib.loads(synth_cfg_path.read_text(encoding="utf-8"))
    raw["entities"]["ad"]["columns"].pop("brand")
    raw["metrics"] = {}
    lines = suggest(raw, synth_cfg_path.parent)
    assert any(line.startswith('brand = "brand"') for line in lines)
    assert any(line.endswith('= "?"') for line in lines)


def test_render_schema_doc_covers_every_entity():
    md = render()
    assert all(f"### `{e}`" in md for e in schema.entity_names()) and "## Config sections" in md


def test_synth_config_dict_is_strict_valid(tmp_path):
    from agent.config import load_config
    p = tmp_path / "c.toml"
    p.write_text(tomlw.dumps(config_dict(SynthSpec(name="x", files=default_files("sqlite")))), encoding="utf-8")
    cfg = load_config(p)
    assert cfg.entities["delivery"].kind == "sqlite" and cfg.metrics["cpa"] == "cost"


def test_schema_doc_is_up_to_date():
    from tools.gen_schema_doc import main
    assert main(["--check"]) == 0, "run: python -m tools.gen_schema_doc"
