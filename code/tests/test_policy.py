"""Phase 7: policy catalog, version, declared priority and constraint lint."""
from __future__ import annotations

import tomllib

import pytest

from agent import policy
from agent.config import ConfigError, load_config
from tools import tomlw

ORDER = policy.ENGINE_ORDER
GOOD = {"version": "v1", "priority": ORDER, "tie_break": "file_order"}


def test_catalog_lists_every_rule_in_engine_order_with_source():
    cat = policy.catalog(GOOD)
    assert [c["rule"] for c in cat[:-1]] == ORDER and cat[-1]["effect"] == "v1"
    assert all(c["source"] for c in cat)


def test_version_and_priority_are_checked():
    assert policy.check_config(GOOD, []) == []
    assert any("policy.version" in e for e in policy.check_config({"priority": ORDER, "tie_break": "id_order"}, []))
    assert any("tie_break" in e for e in policy.check_config({"version": "v", "priority": ORDER, "tie_break": "coin"}, []))
    swapped = ORDER[:]
    swapped[0], swapped[1] = swapped[1], swapped[0]
    assert any("reordering is not supported" in e for e in policy.check_config({"version": "v", "priority": swapped, "tie_break": "id_order"}, []))


@pytest.mark.parametrize("cons,msg", [
    ([{"kind": "min_spend", "amount": 0}], "amount must be > 0"),
    ([{"kind": "min_outcomes", "n": -1}], "n must be >= 0"),
    ([{"kind": "exclusive", "members": ["a", "a"]}], "at least 2 distinct members"),
    ([{"kind": "exclusive", "members": ["a", "b"]}, {"kind": "exclusive", "members": ["a", "b"]}], "duplicates"),
    ([{"kind": "requires", "ad": "a", "needs": ["b"]}, {"kind": "exclusive", "members": ["a", "b"]}],
     "can never be funded"),
    ([{"kind": "min_outcomes", "n": 2, "ad": "a"}, {"kind": "min_outcomes", "n": 3, "ad": "a"}], "different n"),
])
def test_lint_finds_invalid_and_conflicting_constraints(cons, msg):
    assert any(msg in e for e in policy.lint(cons))


def test_lint_accepts_consistent_constraints():
    cons = [{"kind": "requires", "ad": "a", "needs": ["b"]}, {"kind": "exclusive", "members": ["a", "c"]},
            {"kind": "requires", "ad": "x", "needs": ["y"], "request": "r1"},
            {"kind": "exclusive", "members": ["x", "y"], "request": "r2"},  # other request: no conflict
            {"kind": "min_spend", "amount": 50}, {"kind": "min_outcomes", "n": 2},
            {"kind": "requires", "ad": "z", "needs": ["z"]}, {"kind": "exclusive", "members": ["z", "q"]},
            {"kind": "min_outcomes", "n": 0, "request": "r9"}]  # vacuous constraints are valid no-ops
    assert policy.lint(cons) == []


def test_constraints_naming_unknown_ids_are_reported(store):
    ad = next(iter(store.ads))
    assert policy.lint_against_store([{"kind": "requires", "ad": ad, "needs": [ad]}], store) == []
    errs = policy.lint_against_store([{"kind": "min_outcomes", "n": 1, "request": "nope", "ad": "ghost"}], store)
    assert len(errs) == 2 and "'nope'" in errs[0] and "'ghost'" in errs[1]


def test_config_load_rejects_policy_problems(synth_cfg_path, tmp_path):
    raw = tomllib.loads(synth_cfg_path.read_text(encoding="utf-8"))
    raw["policy"]["priority"] = list(reversed(ORDER))
    p = tmp_path / "c.toml"
    p.write_text(tomlw.dumps(raw).replace('data_root = "."', f'data_root = "{synth_cfg_path.parent.as_posix()}"'),
                 encoding="utf-8")
    with pytest.raises(ConfigError, match="reordering is not supported"):
        load_config(p)


def test_trace_carries_policy_version(store, ctx, request0):
    from agent.reason import TemplateNarrator, plan_request
    from agent.retrieve import evidence_for
    plan = plan_request(evidence_for(store, request0), ctx, TemplateNarrator())
    assert plan.trace["policy_version"] == ctx.policy["version"]


def test_unknown_constraint_ids_are_data_quality_warnings(store, cfg):
    import dataclasses
    from agent import integrity
    c2 = dataclasses.replace(cfg, constraints=({"kind": "exclusive", "members": ["ghost-ad", "other-ghost"]},))
    f = [x for x in integrity.profile(store, c2).findings if x.code == "constraint_unknown_id"]
    assert len(f) == 2 and all(x.severity == "warning" for x in f)


def test_id_order_tie_break_is_independent_of_file_order(store, ctx):
    import copy
    import dataclasses
    from agent.model import Store
    from agent.reason import TemplateNarrator, plan_request
    from agent.retrieve import evidence_for
    idc = dataclasses.replace(ctx, policy=ctx.policy | {"tie_break": "id_order"})
    n = len(store.ads)
    flipped = {k: dataclasses.replace(a, order=n - a.order) for k, a in store.ads.items()}
    f = {k.name: copy.copy(getattr(store, k.name)) for k in dataclasses.fields(store) if k.init}
    st2 = Store(**(f | {"ads": flipped}))
    for rid in store.request_ids():
        a = plan_request(evidence_for(store, store.requests[rid]), idc, TemplateNarrator())
        b = plan_request(evidence_for(st2, st2.requests[rid]), idc, TemplateNarrator())
        assert a.allocations == b.allocations, rid


def test_ties_are_traced_with_rule_and_winner(store, ctx):
    import dataclasses
    from agent.reason import TemplateNarrator, plan_request
    from agent.retrieve import evidence_for
    for rid in store.request_ids():
        t = plan_request(evidence_for(store, store.requests[rid]), ctx, TemplateNarrator()).trace
        for d in t["decisions"]:
            if d["decision"] == "tie":
                assert len(d["members"]) > 1 and "policy.tie_break = file_order" in d["rule"]
                return
    pytest.skip("synthetic data has no exact tie")


def test_tie_break_must_be_declared_explicitly():
    from agent.policy import check_config
    missing = {k: v for k, v in GOOD.items() if k != "tie_break"}
    assert any("declared explicitly" in e for e in check_config(missing, []))
    assert any("renamed 'file_order'" in e for e in check_config(GOOD | {"tie_break": "source_order"}, []))
    assert any("declared explicitly" in e for e in check_config(GOOD | {"tie_break": "random"}, []))
    assert not check_config(GOOD | {"tie_break": "id_order"}, [])
