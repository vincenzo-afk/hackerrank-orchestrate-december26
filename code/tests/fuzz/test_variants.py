"""Generalization fuzz: the kickoff dataset in 26 surface styles must mean exactly the same.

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

from agent.config import load_config
from agent.contract import ContractError, build_store
from tools.variants import VARIANTS, Dataset, common_form, differences, load_base, run_variant, write

LIMIT = int(os.environ["FUZZ_LIMIT"]) if os.environ.get("FUZZ_LIMIT") else None


@pytest.fixture(scope="module")
def base(tmp_path_factory):
    ds = load_base(LIMIT)
    out = tmp_path_factory.mktemp("fuzz")
    return ds, out, common_form(write(ds, out / "_base"))


def test_at_least_ten_variants():
    assert len(VARIANTS) >= 10


@pytest.mark.parametrize("name", list(VARIANTS))
def test_variant_means_the_same(base, name):
    ds, out, expected = base
    cfg_path, reverse = run_variant(name, ds, out)
    got = common_form(cfg_path, reverse)
    assert differences(expected, got) == []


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
    assert "request row 3 column 'budget_usd' (field budget): not a number" in msg
    assert "unrecognized cap format 'whatever finance says'" in msg
    assert "delivery row 2 column 'delivery_date'" in msg and "unparseable date" in msg
