"""Issue 1: incremental outcome/secondary grain (sum of increments) next to the default snapshot grain."""
from __future__ import annotations

import copy
import dataclasses
from datetime import timedelta

import pytest

from agent import integrity
from agent.metrics import pool
from agent.model import Store
from agent.retrieve import evidence_for
from evaluate.checks import recompute

INC = ("incremental", "incremental")


def _rebuild(store: Store, **changes) -> Store:
    f = {k.name: copy.copy(getattr(store, k.name)) for k in dataclasses.fields(store) if k.init}
    f.update(changes)
    return Store(**f)


def _target(store):
    """A request and one of its deliveries that has a visible qualifying-outcome report and a secondary report."""
    for rid in store.request_ids():
        req = store.requests[rid]
        ev = evidence_for(store, req)
        for ds in ev.deliveries.values():
            for d in ds:
                outs = [o for o in store.outcomes_by_delivery.get(d.id, []) if o.event == req.success_event
                        and o.is_outcome and o.reported_on <= req.cutoff and o.count is not None]
                secs = [s for s in store.secondaries_by_delivery.get(d.id, [])
                        if s.metric == req.secondary_metric and s.reported_on <= req.cutoff and s.denominator]
                if outs and secs:
                    return req, d, outs[0], secs[0]
    pytest.skip("synthetic dataset lacks a suitable delivery")


def _as_increments(store, req, d, o, s, *, pending=False):
    """Replace the delivery's outcome/secondary reports with three increments each (two on the same day)."""
    day = req.cutoff - timedelta(days=5)
    incs = [dataclasses.replace(o, id=f"inc{i}", count=c, reported_on=day + timedelta(days=i // 2), settles_on=None,
                                status=None, definition=None, order=900000 + i) for i, c in enumerate((4, 5, 6))]
    if pending:
        incs[1] = dataclasses.replace(incs[1], settles_on=req.cutoff + timedelta(days=3))
    secs = [dataclasses.replace(s, id=f"sinc{i}", numerator=n, denominator=dn, reported_on=day, settles_on=None,
                                status=None, order=900000 + i) for i, (n, dn) in enumerate(((1, 10), (3, 30)))]
    outcomes = {k: v for k, v in store.outcomes.items() if v.delivery != d.id} | {x.id: x for x in incs}
    secondaries = {k: v for k, v in store.secondaries.items() if v.delivery != d.id} | {x.id: x for x in secs}
    return _rebuild(store, outcomes=outcomes, secondaries=secondaries)


def test_increments_are_summed_with_full_lineage(store, ctx):
    req, d, o, s = _target(store)
    st = _as_increments(store, req, d, o, s)
    inc = pool(st, req, [d], ctx.exclude, ctx.rules, INC)
    snap = pool(st, req, [d], ctx.exclude, ctx.rules)
    assert inc.outcomes == 15 and inc.outcome_ids == ["inc0", "inc1", "inc2"]
    assert snap.outcomes == 6  # snapshot grain would take only the latest report
    assert (inc.sec_num, inc.sec_den, inc.rate) == (4, 40, 10.0) and inc.sec_ids == ["sinc0", "sinc1"]


def test_a_pending_increment_makes_the_delivery_pending_never_a_partial_sum(store, ctx):
    req, d, o, s = _target(store)
    st = _as_increments(store, req, d, o, s, pending=True)
    p = pool(st, req, [d], ctx.exclude, ctx.rules, INC)
    assert p.outcomes is None and p.outcome_status == "pending"


def test_independent_evaluator_agrees_on_increments(store, ctx):
    req, d, o, s = _target(store)
    for pending in (False, True):
        st = _as_increments(store, req, d, o, s, pending=pending)
        p = pool(st, req, [x for x in st.deliveries_by_scope[d.scope] if x.ad == d.ad
                            and (x.date is None or x.date <= req.cutoff)], ctx.exclude, ctx.rules, INC)
        m = recompute(st, req, d.scope, d.ad, ctx.exclude, INC)
        assert m["outcomes"] == p.outcomes
        assert m["rate"] == pytest.approx(p.rate) if p.rate is not None else m["rate"] is None


def test_integrity_follows_the_declared_grain(store, cfg):
    req, d, o, s = _target(store)
    st = _as_increments(store, req, d, o, s)
    raw = copy.deepcopy(cfg.raw)
    raw["semantics"]["outcome"] = {"grain": "incremental", "aggregation": {"count": "incremental_sum"}}
    raw["semantics"]["secondary"] = {"grain": "incremental", "aggregation": {"rate": "ratio_of_sums"}}
    p = integrity.profile(st, dataclasses.replace(cfg, raw=raw))
    codes = {f.code for f in p.findings}
    assert "snapshot_tie" not in codes and "pooling_mismatch" not in codes  # same-day increments are fine
    # the same data read as snapshots: two different values on one day are a conflict
    p2 = integrity.profile(st, cfg)
    assert any(f.code == "snapshot_tie" and "inc0" in f.ids for f in p2.findings)
