"""Phase 6: experiment statistics (multi-arm, correction, intervals, power, MDE) and trace integration."""
from __future__ import annotations

import pytest

from agent import experiment_stats as es

S = {"alpha": 0.05, "confidence": 0.95, "power": 0.8, "min_practical_difference": 0.01, "min_trials": 100}


def arm(a, k, n, dels=(), scopes=()):
    return {"arm_id": a, "successes": k, "trials": n, "delivery_ids": list(dels), "scope_ids": list(scopes)}


def test_reference_values():
    lo, hi = es.wilson(10, 100, 0.95)
    assert (round(lo, 4), round(hi, 4)) == (0.0552, 0.1744)  # standard Wilson table value
    d, p = es.two_proportion(10, 100, 20, 100)
    assert d == pytest.approx(-0.1) and p == pytest.approx(0.0477, abs=5e-4)
    assert es.holm([0.01, 0.04, 0.03]) == pytest.approx([0.03, 0.06, 0.06])
    assert es.z_of(0.975) == pytest.approx(1.959964, abs=1e-6)


def test_power_and_mde_are_consistent():
    m_small, m_big = es.mde(0.1, 500, 500, 0.05, 0.8), es.mde(0.1, 5000, 5000, 0.05, 0.8)
    assert m_big < m_small
    assert es.power(0.1, m_small, 500, 500, 0.05) == pytest.approx(0.8, abs=1e-3)
    assert es.power(0.1, 0.0, 500, 500, 0.05) == pytest.approx(0.05, abs=1e-3)  # no effect -> alpha


def test_three_arms_pairwise_with_holm():
    r = es.analyze([arm("A", 100, 1000), arm("B", 150, 1000), arm("C", 102, 1000)], S)
    by = {tuple(p["arms"]): p for p in r["pairs"]}
    assert len(by) == 3 and r["correction"] == "holm"
    assert by[("A", "B")]["classification"] == "significant_and_practical"
    assert by[("A", "C")]["classification"] == "inconclusive"
    assert all(p["p_adjusted"] >= p["p_value"] for p in by.values())
    assert r["arms"][0]["ci"][0] < 0.1 < r["arms"][0]["ci"][1]


def test_significant_but_not_practical():
    r = es.analyze([arm("A", 50000, 1000000), arm("B", 51500, 1000000)], S | {"min_practical_difference": 0.02})
    assert r["pairs"][0]["classification"] == "significant_not_practical"


def test_incomplete_insufficient_unequal_and_contaminated():
    r = es.analyze([arm("A", None, None), arm("B", 5, 40), arm("C", 30, 3000, dels=["d1"]),
                    arm("D", 10, 200, dels=["d1"], scopes=["s"])], S)
    cls = {tuple(p["arms"]): p["classification"] for p in r["pairs"]}
    assert cls[("A", "B")] == "incomplete"
    assert cls[("B", "C")] == "insufficient_evidence"
    assert cls[("C", "D")] in ("inconclusive", "significant_and_practical", "significant_not_practical")
    assert r["problems"] == ["contamination: delivery d1 is in arms C and D"]


def test_shared_scope_is_reported_not_judged():
    r = es.analyze([arm("A", 10, 200, scopes=["s1"]), arm("B", 12, 200, scopes=["s1"])], S)
    assert r["problems"] == [] and r["shared_scopes"] == ["s1"]


def test_trace_gets_stats_and_csv_entry_is_unchanged(store, ctx, request0):
    from agent.compare import analyze_comparisons
    from agent.retrieve import evidence_for
    for rid in store.request_ids():
        ev = evidence_for(store, store.requests[rid])
        plain = analyze_comparisons(ev, ctx)
        out: list = []
        with_stats = analyze_comparisons(ev, ctx, out)
        assert plain == with_stats
        if plain[0]:
            assert [o["comparison_id"] for o in out] == [c["comparison_id"] for c in plain[0]]
            res = es.analyze(out[0]["arms"], ctx.experiments)
            assert {p["classification"] for p in res["pairs"]} <= {
                "incomplete", "insufficient_evidence", "inconclusive", "significant_and_practical",
                "significant_not_practical"}
            return
    pytest.skip("synthetic dataset has no comparison")
