"""Vision (T1), creative briefs (T2), segment ranking (T3), peer benchmarks and language (T4), hardening (T7)."""
from __future__ import annotations

import json
from dataclasses import replace
from datetime import date
from pathlib import Path

import pytest

from agent import schema
from agent.benchmark import language_matches, peer_benchmarks
from agent.compare import find_segment_idea, isolation, segment_idea_text
from agent.creative import validate_brief
from agent.model import Ad, Delivery, OutcomeSnapshot, Request, Scope, SecondarySnapshot, Segment, Store
from agent.narrate import GroqNarrator, new_claims
from agent.retrieve import Evidence
from agent.vision import VisionClient, VisionError, validate_result
from agent.vocab import Cap, CapKind, MetricKind, Op

D = date(2026, 6, 1)
FIELDS = schema.vision_fields()
GOOD = {"headline_text": "Order ahead", "product": "coffee cup", "person": None, "background": "cafe counter",
        "offer": None, "cta": None, "other_visible_text": ["Starbucks"], "confidence": "high"}


def _req(**kw):
    base = dict(id="case_x", campaign="c1", question="q", cutoff=D, deadline=None, budget=100.0, objective="cpo",
                objective_kind=MetricKind.COST, success_event="order", outcome_value=None, incentive_cost=None,
                secondary_metric="uninstall", secondary_op=Op.LE, secondary_limit=10.0)
    return Request(**(base | kw))


def _scope(sid, req, attrs, order):
    return Scope(sid, req, True if req else None, Cap(CapKind.UNCAPPED, None), (), order, tuple(attrs.items()))


ATTRS = {"country": "US", "audience": "shoppers", "platform": "Facebook", "channel": "feed", "language": "en-US",
         "age_band": "18+"}


def _store(peer_attrs=None, peer_window=7.0, peer_event="order", segments=()):
    req = _req()
    scopes = {"s1": _scope("s1", "case_x", ATTRS, 1), "sp": _scope("sp", None, peer_attrs or ATTRS, 2)}
    ads = {"a1": Ad("a1", "c1", "Hello there", "Shop now", "media/x.jpg", "client", "B"),
           "p1": Ad("p1", "c9", "Peer copy", "Buy", None, "peer", "P")}
    dels = {"d1": Delivery("d1", "s1", "a1", D, 50.0, 1), "dp": Delivery("dp", "sp", "p1", D, 40.0, 2)}
    outs = {"o1": OutcomeSnapshot("o1", "d1", "order", True, 5, None, D, None, None, 1),
            "op": OutcomeSnapshot("op", "dp", peer_event, True, 4, None, D, None, None, 2)}
    secs = {"x1": SecondarySnapshot("x1", "d1", "uninstall", 1, 20, 7.0, None, D, None, 1),
            "xp": SecondarySnapshot("xp", "dp", "uninstall", 1, 10, peer_window, None, D, None, 2)}
    segs = {s.id: s for s in segments}
    st = Store({"case_x": req}, {}, ads, scopes, dels, outs, secs, {}, [], segs)
    return st, Evidence(req, None, [scopes["s1"]], {"s1": [dels["d1"]]}, st)


# ---------------------------------------------------------------- T4 peer benchmarks
@pytest.fixture()
def bctx(ctx):
    return replace(ctx, benchmarks={"enabled": True, "match_attributes": list(ATTRS)})


def test_matching_peer_is_used_as_benchmark_only(bctx):
    ctx = bctx
    st, ev = _store()
    used, _ = peer_benchmarks(ev, ctx)
    assert [b.delivery_id for b in used] == ["dp"] and set(used[0].report_ids) == {"op", "xp"}


def test_peer_with_different_window_is_rejected(bctx):
    ctx = bctx
    st, ev = _store(peer_window=3.0)
    used, rej = peer_benchmarks(ev, ctx)
    assert used == [] and rej[0]["reason"] == "measurement window differs"


def test_peer_with_different_audience_is_rejected(bctx):
    ctx = bctx
    st, ev = _store(peer_attrs=ATTRS | {"audience": "students"})
    used, rej = peer_benchmarks(ev, ctx)
    assert used == [] and rej[0]["reason"].startswith("audience: audience")


def test_peer_with_different_goal_is_rejected(bctx):
    ctx = bctx
    st, ev = _store(peer_event="click")
    used, rej = peer_benchmarks(ev, ctx)
    assert used == [] and rej[0]["reason"].startswith("goal")


SCRIPTS = {"en": ["LATIN"], "mr": ["DEVANAGARI"], "hi": ["DEVANAGARI"]}


def test_language_credit_needs_copy_script_to_match_audience_language():
    assert language_matches("पंचवटी, नाशिकमध्ये आहात?", "mr-IN", SCRIPTS)[0] is True
    ok, why = language_matches("In Panchvati, Nashik?", "mr-IN", SCRIPTS)
    assert ok is False and "LATIN" in why
    assert language_matches("Hello", None, SCRIPTS)[0] is False      # missing setting => no credit
    assert language_matches("Hola", "xx-YY", SCRIPTS)[0] is False    # undeclared language => no credit


# ---------------------------------------------------------------- T3 segment ranking
def _seg(i, start, end, starts, clicks, outcomes=None):
    return Segment(f"seg_{i}", "d1", start, end, starts, starts // 2, clicks, D, i, outcomes)


def test_outcome_winner_differs_from_click_winner():
    segs = [_seg(1, 0, 3000, 1000, 10, 5), _seg(2, 3000, 6000, 800, 80, 2), _seg(3, 6000, 9000, 600, 6, 12)]
    st, ev = _store(segments=segs)
    idea = find_segment_idea(ev, ["a1"])
    assert idea.basis == "outcomes" and idea.segment_id == "seg_3"          # clicks would pick seg_2
    assert idea.reference == "01:06–01:09".replace("01:06", "00:06").replace("01:09", "00:09")
    assert idea.opening_reference == "00:00–00:03" and idea.opening_id == "seg_1"
    text = segment_idea_text(idea)
    assert "00:06–00:09" in text and "00:00–00:03" in text and "hint" not in text


def test_click_basis_is_labelled_hint_when_outcomes_missing():
    segs = [_seg(1, 0, 3000, 1000, 10), _seg(2, 3000, 6000, 800, 80), _seg(3, 6000, 9000, 600, 6)]
    st, ev = _store(segments=segs)
    idea = find_segment_idea(ev, ["a1"])
    assert idea.basis == "hint" and idea.segment_id == "seg_2"
    assert segment_idea_text(idea).startswith("hint (CTA clicks, not outcomes)")


# ---------------------------------------------------------------- T7 isolation wording
PATS = {"isolation_required": {"audience": ["audience", "targeting", "viewers"],
                               "placement": ["placement", "same feed", "inventory"],
                               "offer": ["offer", "promotion", "discount"]},
        "isolation_negations": [r"(?i)\b(?:differ|differed|different|changed|varied)\b"]}


@pytest.mark.parametrize("text", [
    "Both arms shared copy, CTA label, offer, audience, placement, and spend.",
    "The arms used identical targeting, ran in the same feed and carried the same promotion.",
    "Viewers, inventory and the discount were held constant across arms.",
])
def test_isolation_detects_differently_worded_held_fixed(text):
    assert isolation([], [text], PATS) == (True, [])


def test_isolation_ignores_sentences_that_say_a_dimension_differed():
    ok, missing = isolation([], ["The offer differed between arms. Audience and placement were shared."], PATS)
    assert ok is False and missing == ["offer"]


# ---------------------------------------------------------------- T7 narration claims
def test_rewrite_adding_causal_claim_is_rejected(tmp_path: Path):
    words = ["because of", "outperforms", "proves"]
    assert new_claims("ad_1 outperforms ad_2.", "Fund ad_1.", words) == ["outperforms"]
    assert new_claims("Fund ad_1 because of cost.", "Fund ad_1 because of cost.", words) == []
    n = GroqNarrator("m", tmp_path / "c.json", forbidden_new_claims=words,
                     post=lambda p: {"choices": [{"message": {"content": "This proves ad_1 wins."}}], "usage": {}})
    assert n.narrate("r", "f", "Fund ad_1.") == "Fund ad_1." and n.usage.rejected == 1


# ---------------------------------------------------------------- T1 vision
def _client(tmp_path: Path, answers, extract=None):
    calls = []

    def post(payload):
        calls.append(payload)
        return {"choices": [{"message": {"content": answers[min(len(calls), len(answers)) - 1]}}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5}}
    settings = {"provider": "mistral", "model": "m1", "prompt_version": "v1", "prompt": "p", "user_prompt": "u",
                "confidence_words": ["low", "medium", "high"], "frame_tool": "definitely-not-installed-tool",
                "video_suffixes": [".mp4"], "endpoint": "http://x", "api_key_env": "NOPE_KEY"}
    c = VisionClient(settings, FIELDS, tmp_path / "vision_cache.json", tmp_path, post=post, extract=extract)
    return c, calls


def test_vision_validates_keys_and_types():
    assert validate_result(GOOD, FIELDS, ["low", "medium", "high"]) == GOOD
    assert validate_result(GOOD | {"extra": 1}, FIELDS, ["low", "medium", "high"]) is None   # invented field
    assert validate_result(GOOD | {"confidence": "sure"}, FIELDS, ["low", "medium", "high"]) is None
    assert validate_result(GOOD | {"other_visible_text": "x"}, FIELDS, ["low", "medium", "high"]) is None


def test_vision_retries_once_then_unavailable(tmp_path: Path):
    (tmp_path / "a.jpg").write_bytes(b"img")
    c, calls = _client(tmp_path, ["not json", "{\"headline_text\": 1}"])
    assert c.inspect_image(tmp_path / "a.jpg") == {"status": "unavailable"} and len(calls) == 2


def test_vision_cache_makes_rerun_call_free_and_identical(tmp_path: Path):
    (tmp_path / "a.jpg").write_bytes(b"img")
    c, calls = _client(tmp_path, ["bad", json.dumps(GOOD)])
    first = c.inspect_image(tmp_path / "a.jpg")
    c.save()
    c2, calls2 = _client(tmp_path, [json.dumps(GOOD | {"product": "changed"})])
    assert c2.inspect_image(tmp_path / "a.jpg") == first == GOOD and calls2 == []
    c2.save()
    assert json.loads((tmp_path / "vision_cache.json").read_text(encoding="utf-8")) == \
        json.loads(json.dumps({next(iter(c2._used)): GOOD}))


def test_video_without_frame_tool_fails_loudly(tmp_path: Path):
    (tmp_path / "v.mp4").write_bytes(b"vid")
    c, _ = _client(tmp_path, [json.dumps(GOOD)])
    with pytest.raises(VisionError, match="definitely-not-installed-tool"):
        c.inspect_frame(tmp_path / "v.mp4", 1500)


def test_missing_key_without_cache_fails_loudly(tmp_path: Path):
    (tmp_path / "a.jpg").write_bytes(b"img")
    c, _ = _client(tmp_path, [])
    c.post = None
    with pytest.raises(VisionError, match="NOPE_KEY"):
        c.inspect_image(tmp_path / "a.jpg")


# ---------------------------------------------------------------- T2 brief validator
BRIEF = {"scene_type": "image", "scene": "A driver loads a van.", "headline": "Go electric",
         "copy": "Book a test drive.", "cta": "Book now", "evidence_ids": ["ad_1"]}


def test_brief_accepts_grounded_brief():
    assert validate_brief(BRIEF, {"ad_1", "case_x"}, "ad_1: copy", "image") == []


def test_brief_rejects_unknown_evidence_id():
    errs = validate_brief(BRIEF | {"evidence_ids": ["ad_99"]}, {"ad_1"}, "ad_1: copy", "image")
    assert errs and "ad_99" in errs[0]


def test_brief_rejects_number_not_in_evidence():
    errs = validate_brief(BRIEF | {"copy": "Save 40% today."}, {"ad_1"}, "ad_1: copy", "image")
    assert errs and "40" in errs[0]


def test_brief_rejects_wrong_keys_or_scene_type():
    assert validate_brief({k: v for k, v in BRIEF.items() if k != "cta"}, {"ad_1"}, "", "image")
    assert validate_brief(BRIEF, {"ad_1"}, "", "video")


# ---------------------------------------------------------------- T7 significance path
def _with_p(store, p):
    from agent.model import Store as S
    arms = [replace(a, p_value=p) for a in store.arms]
    return S(store.requests, store.briefs, store.ads, store.scopes, store.deliveries, store.outcomes,
             store.secondaries, store.limits, arms, store.segments)


def _first_finding(st, ctx):
    from agent.compare import analyze_comparisons
    from agent.retrieve import evidence_for
    arm = st.arms[0]
    req = st.requests[st.scopes[st.deliveries[arm.delivery].scope].request]
    comps, _ = analyze_comparisons(evidence_for(st, req), ctx)
    return comps[0]["finding"]


def test_significant_comparison_names_a_winner(store, ctx):
    f = _first_finding(_with_p(store, 0.01), replace(ctx, min_significance=0.05))
    assert "arm_2 wins on the primary metric" in f


def test_not_significant_comparison_names_no_winner(store, ctx):
    f = _first_finding(_with_p(store, 0.2), replace(ctx, min_significance=0.05))
    assert "wins on the primary metric" not in f
    assert "not significant at the configured level 0.05 (p = 0.2)" in f


def test_missing_p_value_with_threshold_names_no_winner(store, ctx):
    f = _first_finding(_with_p(store, None), replace(ctx, min_significance=0.05))
    assert "wins on the primary metric" not in f and "No p-value is reported" in f
