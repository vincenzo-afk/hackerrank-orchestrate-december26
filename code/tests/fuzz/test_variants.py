"""Generalization fuzz over docs/VARIATION_TAXONOMY.md: every variant has exactly one allowed outcome.

* VARIANTS (same meaning): the output, decoded through the variant's own output contract with renamed
  tokens mapped back, equals the original run field by field.
* NEGATIVES (actionable stop): config load or the startup check raises before any request is
  processed, and the message contains the expected text (row, column, value, expected format, fix).

Each variant rewrites the data (column names, delimiters, quoting, line endings,
units, boolean/status/operator words, cap wording, IDs, metric names, dates,
file formats) and changes ONLY the config. The agent's output for every request
is decoded through the variant's own output contract, renamed tokens are mapped
back, and the result is compared field by field with the original run.

Set FUZZ_LIMIT=N to use only the first N requests (default: all).
"""
from __future__ import annotations

import copy
import os
from pathlib import Path

import pytest

from agent.config import ConfigError, load_config
from agent.contract import ContractError, build_store
from agent.ingest import SourceError
from agent import integrity
from tools.variants import (NEGATIVES, TAXONOMY_ID, VARIANTS, Dataset, common_form, differences, load_base,
                            run_variant, write)
from tools.variants_more import INTEGRITY_NEGATIVES  # noqa: E402  (after tools.variants: import order)

LIMIT = int(os.environ["FUZZ_LIMIT"]) if os.environ.get("FUZZ_LIMIT") else None


@pytest.fixture(scope="module")
def base(tmp_path_factory):
    ds = load_base(LIMIT)
    out = tmp_path_factory.mktemp("fuzz")
    return ds, out, common_form(write(ds, out / "_base"))


def test_variant_counts():
    assert len(VARIANTS) + len(NEGATIVES) >= 118
    assert set(VARIANTS) <= set(TAXONOMY_ID)
    axes = {TAXONOMY_ID[v].split(".")[0] for v in VARIANTS} | {t.split(".")[0] for t, *_ in NEGATIVES.values()}
    assert {str(a) for a in range(1, 16) if a != 13} <= axes  # axis 13 (scale) is covered by tests/test_perf.py


@pytest.mark.parametrize("name", list(VARIANTS))
def test_variant_means_the_same(base, name):
    ds, out, expected = base
    cfg_path, vds = run_variant(name, ds, out)
    got = common_form(cfg_path, vds.reverse, vds.ignore)
    assert differences(expected, got, vds.ignore, vds.only_funded) == []


@pytest.mark.parametrize("name", list(NEGATIVES))
def test_variant_stops_with_actionable_message(base, name):
    ds, out, _ = base
    _, _, mutate, expect = NEGATIVES[name]
    d = Dataset(copy.deepcopy(ds.rows), copy.deepcopy(ds.cfg), ds.briefs_dir)
    mutate(d)
    with pytest.raises((ConfigError, ContractError, SourceError)) as e:
        build_store(load_config(write(d, out / name)))
    assert expect in str(e.value)


def _broken(ds: Dataset, out: Path, name: str, mutate) -> str:
    d = Dataset(copy.deepcopy(ds.rows), copy.deepcopy(ds.cfg), ds.briefs_dir)
    mutate(d)
    with pytest.raises(ContractError) as e:
        build_store(load_config(write(d, out / name)))
    return str(e.value)


def test_unconfigured_words_stop_with_the_word(base):
    ds, out, _ = base

    def mutate(d):
        op = d.cfg["entities"]["request"]["columns"]["secondary_operator"]
        d.rows["request"][0][op] = "roughly"
        el = d.cfg["entities"]["scope"]["columns"]["eligible"]
        d.rows["scope"][0][el] = "maybe"
        m = d.cfg["entities"]["secondary"]["columns"]["metric"]
        d.rows["secondary"][0][m] = "brand_new_rate"
    msg = _broken(ds, out, "neg_words", mutate)
    assert "unmapped operators word 'roughly'" in msg
    assert "unmapped boolean word 'maybe'" in msg
    assert "unclassified metric: brand_new_rate — add it to config under metrics" in msg


def test_unparseable_values_name_row_and_column(base):
    ds, out, _ = base

    def mutate(d):
        b = d.cfg["entities"]["request"]["columns"]["budget"]
        d.rows["request"][2][b] = "about 100"
        c = d.cfg["entities"]["scope"]["columns"]["max_spend"]
        d.rows["scope"][4][c] = "whatever finance says"
        dt = d.cfg["entities"]["delivery"]["columns"]["date"]
        d.rows["delivery"][1][dt] = "last Tuesday"
    msg = _broken(ds, out, "neg_values", mutate)
    assert "request row 3 column 'budget_usd' (field budget): 'about 100'" in msg and "expected a number" in msg
    assert "unrecognized cap format 'whatever finance says'" in msg
    assert "delivery row 2 column 'delivery_date'" in msg and "is not a date in formats" in msg


def test_base_has_no_integrity_errors(base):
    ds, out, _ = base
    cfg = load_config(out / "_base" / "config.toml")
    integrity.enforce(integrity.profile(build_store(cfg), cfg))


@pytest.mark.parametrize("name", list(INTEGRITY_NEGATIVES))
def test_integrity_negative_stops_before_decisions(base, name):
    """Data that passes the contract check but would make decisions wrong: the profile stops the run."""
    ds, out, _ = base
    _, mutate, expect = INTEGRITY_NEGATIVES[name]
    d = Dataset(copy.deepcopy(ds.rows), copy.deepcopy(ds.cfg), ds.briefs_dir)
    mutate(d)
    cfg = load_config(write(d, out / name))
    store = build_store(cfg)  # the contract alone accepts this data
    with pytest.raises(integrity.IntegrityError) as e:
        integrity.enforce(integrity.profile(store, cfg))
    assert f"[{expect}]" in str(e.value)


def test_declared_precedence_is_reported_with_both_values(base):
    """Issue 4: a declared on_conflict precedence resolves the conflict, and the profile reports both values."""
    from tools.variants_more import v_parts_conflict_prefer_main
    ds, out, _ = base
    d = Dataset(copy.deepcopy(ds.rows), copy.deepcopy(ds.cfg), ds.briefs_dir)
    v_parts_conflict_prefer_main(d)
    cfg = load_config(write(d, out / "precedence_report"))
    store = build_store(cfg)
    found = [f for f in integrity.profile(store, cfg).findings if f.code == "source_conflict_resolved"]
    assert len(found) == 1 and found[0].severity == "warning"
    assert "(edited)" in found[0].message and "prefer_main" in found[0].message  # discarded value is shown
    rid = found[0].ids[0]
    assert "(edited)" not in store.requests[rid].question  # main source kept
