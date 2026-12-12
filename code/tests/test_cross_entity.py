"""Cross-entity consistency checks: relations between files that each pass their own contract."""
from __future__ import annotations

import dataclasses
from datetime import timedelta

from agent import integrity
from agent.model import Store


def _store_with(store, **colls):
    f = {k.name: getattr(store, k.name) for k in dataclasses.fields(store) if k.init}
    return Store(**(f | colls))


def _codes(prof, code):
    return [f for f in prof.findings if f.code == code]


def test_reference_like_synthetic_has_no_cross_entity_findings(store, cfg):
    prof = integrity.profile(store, cfg)
    for c in ("report_before_delivery", "campaign_mismatch", "rate_over_one", "limit_without_delivery"):
        assert not _codes(prof, c), c


def test_report_before_delivery(store, cfg):
    o = next(o for o in store.outcomes.values() if store.deliveries[o.delivery].date)
    d = store.deliveries[o.delivery]
    bad = dataclasses.replace(o, reported_on=d.date - timedelta(days=3))
    prof = integrity.profile(_store_with(store, outcomes=store.outcomes | {o.id: bad}), cfg)
    assert [f.ids for f in _codes(prof, "report_before_delivery")] == [(o.id,)]


def test_campaign_mismatch(store, cfg):
    d = next(iter(store.deliveries.values()))
    ad = dataclasses.replace(store.ads[d.ad], campaign="some_other_campaign")
    prof = integrity.profile(_store_with(store, ads=store.ads | {ad.id: ad}), cfg)
    hits = _codes(prof, "campaign_mismatch")
    assert hits and d.id in hits[0].ids


def test_rate_over_one_is_error(store, cfg):
    s = next(s for s in store.secondaries.values() if s.denominator)
    bad = dataclasses.replace(s, numerator=s.denominator + 1)
    prof = integrity.profile(_store_with(store, secondaries=store.secondaries | {s.id: bad}), cfg)
    hits = _codes(prof, "rate_over_one")
    assert hits and hits[0].severity == "error" and s.id in hits[0].ids


def test_limit_without_delivery(store, cfg):
    if not store.limits:
        import pytest
        pytest.skip("synthetic data has no ad limits")
    lim = next(iter(store.limits.values()))
    bad = dataclasses.replace(lim, ad="never_delivered_ad")
    prof = integrity.profile(_store_with(store, limits=store.limits | {lim.id: bad}), cfg)
    assert any(lim.id in f.ids for f in _codes(prof, "limit_without_delivery"))
