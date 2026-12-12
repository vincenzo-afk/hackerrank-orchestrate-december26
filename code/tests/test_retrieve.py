from datetime import date

from agent.retrieve import (active_limits, evidence_for, is_visible, matches_any, outcome_state,
                            secondary_state, visible_arms, visible_limit_texts, visible_segments)


def _own_deliveries(store, req):
    return [d for s in store.scopes_by_request[req.id] for d in store.deliveries_by_scope.get(s.id, [])]


def test_is_visible():
    assert is_visible(date(2026, 1, 1), date(2026, 1, 1))
    assert not is_visible(date(2026, 1, 2), date(2026, 1, 1))
    assert not is_visible(None, date(2026, 1, 1))


def test_matches_any():
    assert matches_any(["(?i)place"], "Dashboard PLACEHOLDER")
    assert not matches_any(["x"], None)


def test_outcome_state_ignores_post_cutoff_and_excluded(store, rules):
    for req in store.requests.values():
        for d in _own_deliveries(store, req):
            st = outcome_state(store, d.id, req.success_event, req.cutoff, rules, ["(?i)placeholder"])
            if st.report_id:
                o = store.outcomes[st.report_id]
                assert o.reported_on <= req.cutoff
                assert st.status == "pending" or "placeholder" not in (o.definition or "").lower()


def test_secondary_state(store, request0, rules):
    d = _own_deliveries(store, request0)[0]
    st = secondary_state(store, d.id, request0.secondary_metric, request0.cutoff, rules)
    assert st.status in ("confirmed", "pending", "unavailable")
    assert secondary_state(store, d.id, "nope", request0.cutoff, rules).status == "unavailable"


def test_active_limits_excludes_future(store):
    for lim in store.limits.values():
        req = store.requests[store.scopes[lim.scope].request]
        act = active_limits(store, lim.scope, lim.ad, req.cutoff)
        assert all(a.effective_on is None or a.effective_on <= req.cutoff for a in act)


def test_visible_limit_texts(store):
    lim = next(iter(store.limits.values()))
    req = store.requests[store.scopes[lim.scope].request]
    assert any(t[0] == lim.id for t in visible_limit_texts(store, [lim.scope], req.cutoff))


def test_visible_arms(store):
    arm = store.arms[0]
    d = store.deliveries[arm.delivery]
    req = store.requests[store.scopes[d.scope].request]
    assert arm.comparison in visible_arms(store, [d.id], req.cutoff)
    assert visible_arms(store, [d.id], date(2000, 1, 1)) == {}


def test_visible_segments_sorted(store):
    seg = next(iter(store.segments.values()))
    segs = visible_segments(store, seg.delivery, date(2100, 1, 1))
    assert [s.start_ms for s in segs] == sorted(s.start_ms for s in segs)


def test_evidence_for(store, request0):
    ev = evidence_for(store, request0)
    assert ev.request is request0 and ev.brief is not None and len(ev.scopes) == 3
