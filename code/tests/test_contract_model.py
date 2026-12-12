import csv
import shutil
import tomllib
from dataclasses import replace

import pytest

from agent.config import load_config
from agent.context import RunContext
from agent.contract import ContractError, Problems, build_store, check
from agent.model import by_order
from agent.vocab import CapKind, MetricKind, Op
from tools import tomlw


def _copy(tmp_path, synth_cfg_path):
    d = tmp_path / "ds"
    shutil.copytree(synth_cfg_path.parent, d, ignore=shutil.ignore_patterns("out"))
    return d / "config.toml"


def _edit_csv(path, fn):
    rows = list(csv.DictReader(open(path, encoding="utf-8")))
    fields = list(rows[0])
    rows = fn(rows)
    with open(path, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def test_store_records_are_typed(store):
    r = next(iter(store.requests.values()))
    assert isinstance(r.secondary_op, Op) and isinstance(r.objective_kind, MetricKind)
    assert {s.cap.kind for s in store.scopes.values()} <= set(CapKind)
    assert all(a.is_client == (a.source == "client") for a in store.ads.values())


def test_source_order_and_by_order(store):
    ids = store.request_ids()
    assert ids == [r.id for r in sorted(store.requests.values(), key=lambda r: r.order)]
    assert [r.order for r in by_order(store.requests.values())] == sorted(r.order for r in store.requests.values())


def test_scope_label(store):
    s = next(iter(store.scopes.values()))
    assert s.label().startswith(s.id + " (")
    assert replace(s, label_values=()).label() == s.id


def test_known_ids(store):
    k = store.known_ids()
    assert set(store.outcomes) <= k and {a.comparison for a in store.arms} <= k


def test_problems_dedupe():
    p = Problems()
    p.add("x")
    p.add("x")
    assert p.items == ["x"]


def test_check_ok(cfg):
    assert check(cfg) == []


def test_unclassified_metric_and_unmapped_words_listed_together(tmp_path, synth_cfg_path):
    cp = _copy(tmp_path, synth_cfg_path)

    def bad(rows):
        rows[0]["secondary_metric"] = "mystery_rate"
        rows[1]["secondary_operator"] = "roughly"
        rows[2]["budget"] = "lots"
        return rows
    _edit_csv(cp.parent / "request.csv", bad)
    with pytest.raises(ContractError) as e:
        build_store(load_config(cp))
    msg = str(e.value)
    assert "unclassified metric: mystery_rate — add it to config under metrics" in msg
    assert "unmapped operators word 'roughly'" in msg
    assert "request row 3 column 'budget'" in msg and "3 contract problem(s)" in msg


def test_missing_column_and_duplicate_id(tmp_path, synth_cfg_path):
    cp = _copy(tmp_path, synth_cfg_path)
    raw = tomllib.loads(cp.read_text(encoding="utf-8"))
    raw["entities"]["ad"]["columns"]["brand"] = "brand_name"
    cp.write_text(tomlw.dumps(raw), encoding="utf-8")

    def dup(rows):
        rows[1]["id"] = rows[0]["id"]
        return rows
    _edit_csv(cp.parent / "request.csv", dup)
    with pytest.raises(ContractError) as e:
        build_store(load_config(cp))
    assert "configured column 'brand_name' (field brand) not found" in str(e.value) and "duplicate id" in str(e.value)


def test_unparseable_cap_stops(tmp_path, synth_cfg_path):
    cp = _copy(tmp_path, synth_cfg_path)

    def bad(rows):
        rows[0]["max_spend"] = "ask finance"
        return rows
    _edit_csv(cp.parent / "scope.csv", bad)
    with pytest.raises(ContractError, match="unrecognized cap format 'ask finance'"):
        build_store(load_config(cp))


def test_run_context(cfg):
    ctx = RunContext.from_config(cfg)
    assert ctx.op(Op.LE) == cfg.output.operator_words["le"] and ctx.exclude == cfg.patterns["exclude_definition"]
