"""T7: indivisible caps make allocation a 0/1 knapsack; the exhaustive search must beat a worse greedy fill."""
from types import SimpleNamespace as NS

from agent.reason import allocate_explained
from agent.vocab import Cap, CapKind


def cand(ad, rank, indivisible, order, primary=None):
    scope = NS(id="s1", order=1, cap=Cap(CapKind.UNCAPPED, None), eligible=True)
    return NS(scope=scope, ad=NS(id=ad, order=order), rank=rank, primary=primary, cap=indivisible,
              indivisible=indivisible, fundable=True)


class Ctx:
    policy = {"exhaustive_max_candidates": 6}

    def constraints_for(self, rid, kind):
        return []


def test_case_54_shape_prefers_the_combination_with_more_outcomes():
    # count objective, budget 160: ad_42 has the better rate but its $71 block crowds out ad_41's $150 block
    a41, a42 = cand("ad_41", 0.0743, 150, 1), cand("ad_42", 0.1074, 71, 2)
    out = allocate_explained([a41, a42], 160, 1, Ctx(), "case_54")
    assert [(c.ad.id, a) for c, a, _ in out] == [("ad_41", 150)]


def test_greedy_kept_when_it_is_already_optimal():
    a, b = cand("a", 0.2, 50, 1), cand("b", 0.1, 50, 2)
    out = allocate_explained([a, b], 100, 1, Ctx(), "r")
    assert [(c.ad.id, x) for c, x, _ in out] == [("a", 50), ("b", 50)]


def test_cost_kind_yield_is_outcomes_bought():
    # cost per outcome: $10 block at $2/outcome (5 outcomes) vs $100 block at $5/outcome (20 outcomes), budget 100
    cheap, big = cand("cheap", -2.0, 10, 1, primary=2.0), cand("big", -5.0, 100, 2, primary=5.0)
    out = allocate_explained([cheap, big], 100, 1, Ctx(), "r", None, True)
    assert [(c.ad.id, x) for c, x, _ in out] == [("big", 100)]


def test_case_470_negative_net_value_is_blocked():
    from pathlib import Path

    from agent.config import load_config
    from agent.context import RunContext
    from agent.contract import build_store
    from agent.question import extract_terms
    from agent.reason import Blocker, build_candidates
    from agent.retrieve import evidence_for, visible_limit_texts
    cfg = load_config(Path(__file__).resolve().parents[1] / "config" / "default.toml")
    st, ctx = build_store(cfg), RunContext.from_config(cfg)
    ev = evidence_for(st, st.requests["case_470"])
    r = ev.request
    t = extract_terms(r.question, r.id, visible_limit_texts(st, [s.id for s in ev.scopes], r.cutoff), ctx.patterns,
                      [d.ad for ds in ev.deliveries.values() for d in ds], r.cutoff)
    neg = [c for c in build_candidates(ev, t, ctx) if c.rank is not None and c.rank < 0]
    assert neg and all(Blocker.VALUE_NOT_POSITIVE in c.blockers for c in neg)
