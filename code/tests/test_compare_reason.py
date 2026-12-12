from agent.compare import (analyze_comparisons, find_segment_idea, ms_to_clock, parse_design, propose_test,
                           split_list)
from agent.question import Terms
from agent.reason import TemplateNarrator, allocate, build_candidates, metric_entry, plan_request
from agent.retrieve import evidence_for


def _req_with(store, pred):
    for r in sorted(store.requests.values(), key=lambda r: int(r.id.split("_")[1])):
        if pred(r):
            return r
    raise AssertionError("no request")


def test_ms_to_clock():
    assert ms_to_clock(63000) == "01:03"


def test_split_list():
    assert split_list("audience, placement, and offer.") == ["audience", "placement", "offer"]


def test_parse_design():
    v, h = parse_design(["The headline changed from A to B."], ["Both arms shared audience and spend."],
                        {"changed_from": [r"(?i)the ([a-z][^.]*? changed from [^.]+)"],
                         "held_fixed_list": [r"(?i)shared ([^.]+)"]})
    assert v == ["headline changed from A to B"] and h == ["audience", "spend"]


def test_analyze_comparisons(store, cfg):
    arm = store.arms[0]
    req = store.requests[store.scopes[store.deliveries[arm.delivery].scope].request]
    comps, refs = analyze_comparisons(evidence_for(store, req), cfg.patterns)
    assert comps[0]["status"] == "analyzed" and comps[0]["isolates_element"] is True
    assert refs[0]["source_id"] == arm.comparison


def test_find_segment_idea(store):
    seg = next(iter(store.segments.values()))
    d = store.deliveries[seg.delivery]
    req = store.requests[store.scopes[d.scope].request]
    idea = find_segment_idea(evidence_for(store, req), [d.ad])
    assert idea is not None and idea.reference == "00:03–00:06"


def test_propose_test_feasibility(store, request0):
    t = Terms(per_arm_cost=20, setup_fee=5)
    p = propose_test(evidence_for(store, request0), t, "ad_1", None, request0.budget - 30, None, "X")
    assert p["status"] == "proposed" and p["comparison_id"] is None
    assert p["estimated_cost_usd"] == 45 and p["available_for_test_usd"] == 30 and p["fits_budget"] is False


def test_template_narrator():
    assert TemplateNarrator().narrate("r", "f", "draft") == "draft"


def test_build_candidates_blockers(store, cfg):
    req = store.requests["request_1"]
    cands = build_candidates(evidence_for(store, req), Terms(), cfg.patterns)
    inel = [c for c in cands if not c.scope.eligible]
    assert inel and all("scope not eligible" in c.blockers for c in inel)
    assert all(c.fundable == (not c.blockers) for c in cands)


def test_allocate_respects_caps(store, cfg):
    for req in store.requests.values():
        cands = build_candidates(evidence_for(store, req), Terms(), cfg.patterns)
        picks = allocate(cands, req.budget)
        assert sum(a for _, a in picks) <= req.budget
        used = {}
        for c, a in picks:
            used[c.scope.id] = used.get(c.scope.id, 0) + a
            assert c.cap is None or a <= c.cap
        for sid, amt in used.items():
            cap = store.scopes[sid].max_spend
            assert cap is None or amt <= cap


def test_metric_entry(store, cfg, request0):
    ev = evidence_for(store, request0)
    c = build_candidates(ev, Terms(), cfg.patterns)[0]
    m = metric_entry(c, ev)
    assert m["secondary"]["operator"] == request0.secondary_operator and m["primary"]["unit"] in ("USD", "count")


def test_plan_request(store, cfg):
    req = _req_with(store, lambda r: "test" in r.question)
    plan = plan_request(evidence_for(store, req), cfg.patterns)
    assert any(c["status"] == "proposed" for c in plan.comparisons)
    assert plan.evidence_refs[0]["source_id"] == req.id
    assert plan.unallocated == round(req.budget - sum(a["allocation_usd"] for a in plan.allocations), 2)
