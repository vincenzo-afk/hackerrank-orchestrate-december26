"""Issue 2: additional secondary limits as [[constraints]] kind secondary_limit (backward compatible)."""
from __future__ import annotations

import dataclasses

import pytest

from agent.reason import Blocker, TemplateNarrator, build_candidates, extra_limit, plan_request
from agent.question import extract_terms
from agent.retrieve import evidence_for, visible_limit_texts
from evaluate.checks import _extra_rate


def _with(ctx, *cons):
    return dataclasses.replace(ctx, constraints=tuple(ctx.constraints) + tuple(cons))


def _funded_request(store, ctx):
    for rid in store.request_ids():
        plan = plan_request(evidence_for(store, store.requests[rid]), ctx, TemplateNarrator())
        if plan.allocations:
            return store.requests[rid], plan
    pytest.skip("no funded request in the synthetic data")


def _cands(store, req, ctx):
    ev = evidence_for(store, req)
    terms = extract_terms(req.question, req.id, visible_limit_texts(store, [s.id for s in ev.scopes], req.cutoff),
                          ctx.patterns, [d.ad for ds in ev.deliveries.values() for d in ds], req.cutoff)
    return build_candidates(ev, terms, ctx)


def test_always_true_limit_changes_no_decision(store, ctx):
    req, plan = _funded_request(store, ctx)
    loose = _with(ctx, {"kind": "secondary_limit", "metric": req.secondary_metric, "op": "le", "limit": 100})
    plan2 = plan_request(evidence_for(store, req), loose, TemplateNarrator())
    assert plan2.allocations == plan.allocations


def test_impossible_limit_blocks_every_candidate_and_is_traced(store, ctx):
    req, _ = _funded_request(store, ctx)
    strict = _with(ctx, {"kind": "secondary_limit", "metric": req.secondary_metric, "op": "lt", "limit": 0,
                         "request": req.id})
    cands = _cands(store, req, strict)
    assert cands and all(Blocker.EXTRA_SECONDARY in c.blockers for c in cands)
    plan = plan_request(evidence_for(store, req), strict, TemplateNarrator())
    assert not plan.allocations
    blocked = [d for d in plan.trace["decisions"] if d.get("decision") == "block"]
    assert blocked and all("extra_secondary_limits" in d for d in blocked)
    # other requests are untouched (the constraint names this request only)
    other = next(r for r in store.request_ids() if r != req.id)
    assert plan_request(evidence_for(store, store.requests[other]), strict, TemplateNarrator()).allocations == \
        plan_request(evidence_for(store, store.requests[other]), ctx, TemplateNarrator()).allocations


def test_missing_metric_never_passes(store, ctx):
    req, _ = _funded_request(store, ctx)
    c = _cands(store, req, ctx)[0]
    res = extra_limit(store, req, [d for d in evidence_for(store, req).deliveries[c.scope.id] if d.ad == c.ad.id],
                      {"metric": "metric_nobody_reports", "op": "le", "limit": 100}, ctx)
    assert res["rate"] is None and res["meets"] is False


def test_independent_evaluator_rate_agrees(store, ctx):
    req, _ = _funded_request(store, ctx)
    for c in _cands(store, req, ctx):
        dels = [d for d in evidence_for(store, req).deliveries[c.scope.id] if d.ad == c.ad.id]
        res = extra_limit(store, req, dels, {"metric": req.secondary_metric, "op": "le", "limit": 100}, ctx)
        ind = _extra_rate(store, req, c.scope.id, c.ad.id, req.secondary_metric, ctx.grains[1])
        assert (res["rate"] is None) == (ind is None)
        if ind is not None:
            assert res["rate"] == pytest.approx(ind, abs=1e-3)
