"""Every pattern added by the T5 coverage audit, tested on the exact sentence that motivated it,
plus near-miss sentences it must not match (no false positives)."""
from datetime import date
from pathlib import Path

import pytest

from agent.config import load_config
from agent.question import extract_terms

CFG = load_config(Path(__file__).resolve().parents[1] / "config" / "default.toml")
P = CFG.patterns
REF = date(2026, 2, 1)


def terms(q):
    return extract_terms(q, "case_x", [], P, [], REF)


def test_deadline_by_the_readout_case_459():
    t = terms("Can the Postman team run a meaningful opening-copy test by the February 25 readout after funding "
              "the supported US general guide?")
    assert t.result_deadline == date(2026, 2, 25)


def test_clean_comparison_asks_for_a_test_case_52():
    assert terms("Reconcile the assignment audit, paid receipts and rejected codes, state what can be credited to "
                 "the new opening line, and give a clean comparison if needed.").wants_test


def test_visual_cue_asks_for_creative_case_75():
    assert terms("Say what visual cue must survive a refresh.").wants_creative


def test_product_crop_asks_for_creative_case_122():
    assert terms("CHAGEE wants to know whether a larger product crop helps people place and collect an oolong "
                 "tiramisu drink order.").wants_creative


@pytest.mark.parametrize("q", ["Review the completed comparison and fund the rollout.",
                               "The readout is due February 25.", "Crop yields were reported."])
def test_new_patterns_do_not_fire_on_near_misses(q):
    t = terms(q)
    assert not t.wants_test and t.result_deadline is None and not t.wants_creative
