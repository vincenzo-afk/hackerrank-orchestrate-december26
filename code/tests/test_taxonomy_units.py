"""Unit tests for taxonomy behaviour that the same-output fuzz cannot show: constraints that bind,
untraceable plans that stop, problem ordering, cell/row reshaping and value parsers."""
from __future__ import annotations

from dataclasses import replace

import pytest

from agent.context import RunContext
from agent.contract import Problems
from agent.ingest import Rows
from agent.prepare import ORIGIN, apply_cells, apply_hierarchy, apply_revisions, apply_unpivot, near_miss
from agent.reason import Blocker, allocate_explained, build_candidates, plan_request
from agent.question import extract_terms
from agent.retrieve import evidence_for, visible_limit_texts
from agent.validate import trace_problems
from agent.vocab import NumberFormat, ParseError, parse_date, parse_iso_duration_seconds, parse_number


def _rows(*dicts):
    return Rows([dict(d, **{ORIGIN: ("f.csv", i)}) for i, d in enumerate(dicts, start=1)], {"file": "f.csv"})


def _cands(store, ctx, rid):
    ev = evidence_for(store, store.requests[rid])
    terms = extract_terms(ev.request.question, rid, visible_limit_texts(store, [s.id for s in ev.scopes],
                          ev.request.cutoff), ctx.patterns, [], ev.request.cutoff)
    return ev, build_candidates(ev, terms, ctx)


def _funded_request(store, ctx):
    for rid in store.request_ids():
        ev, cands = _cands(store, ctx, rid)
        if sum(c.fundable for c in cands) >= 2:
            return rid, ev, cands
    pytest.skip("no request with two fundable candidates")


def test_min_spend_floor_binds(store, ctx):
    rid, ev, cands = _funded_request(store, ctx)
    base = allocate_explained(cands, ev.request.budget, 1.0, ctx, rid)
    floor = max(a for _, a, _ in base) + 1
    c2 = replace(ctx, constraints=({"kind": "min_spend", "amount": float(floor)},))
    notes: dict = {}
    assert allocate_explained(cands, ev.request.budget, 1.0, c2, rid, notes) == []
    assert any("min_spend" in v for v in notes.values())


def test_exclusive_and_requires_bind(store, ctx):
    rid, ev, cands = _funded_request(store, ctx)
    ads = list(dict.fromkeys(c.ad.id for c in cands if c.fundable))
    if len(ads) < 2:
        pytest.skip("needs two fundable ads")
    base = {c.ad.id for c, _, _ in allocate_explained(cands, ev.request.budget * 10, 1.0, ctx, rid)}
    ex = replace(ctx, constraints=({"kind": "exclusive", "members": ads[:2]},))
    got = {c.ad.id for c, _, _ in allocate_explained(cands, ev.request.budget * 10, 1.0, ex, rid)}
    assert len(got & set(ads[:2])) <= 1
    rq = replace(ctx, constraints=({"kind": "requires", "ad": ads[0], "needs": ["no-such-ad"]},))
    got = {c.ad.id for c, _, _ in allocate_explained(cands, ev.request.budget * 10, 1.0, rq, rid)}
    assert ads[0] in base and ads[0] not in got


def test_min_outcomes_blocks(store, ctx):
    rid, ev, cands = _funded_request(store, ctx)
    c2 = replace(ctx, constraints=({"kind": "min_outcomes", "n": 10 ** 9},))
    _, cands2 = _cands(store, c2, rid)
    assert all(Blocker.TOO_FEW_OUTCOMES in c.blockers for c in cands2 if c.pooled.outcome_status == "confirmed")


def test_every_plan_is_traceable_and_tampering_is_caught(store, ctx):
    known = store.known_ids()
    plans = [plan_request(evidence_for(store, store.requests[r]), ctx) for r in store.request_ids()]
    assert all(trace_problems(p, known) == [] for p in plans)
    p = next(p for p in plans if p.allocations)
    stripped = replace(p, trace={**p.trace, "decisions": [d for d in p.trace["decisions"] if d["decision"] != "fund"]})
    assert any("untraceable" in e for e in trace_problems(stripped, known))
    assert trace_problems(replace(p, trace={}), known) == [f"{p.request_id}: trace has no structured decisions"]


def test_problems_sorted_by_file_row_column():
    pr = Problems()
    pr.add("b row 2", ("b.csv", 2, "x"))
    pr.add("a row 9", ("a.csv", 9, "x"))
    pr.add("general")
    pr.add("a row 1", ("a.csv", 1, "z"))
    pr.add("a row 1", ("a.csv", 1, "z"))
    assert pr.items == ["general", "a row 1", "a row 9", "b row 2"]


def test_near_miss_hints():
    assert "header_strip" in near_miss("budget", [" budget "])
    assert "utf-8-sig" in near_miss("id", ["﻿id"])
    assert "header_case" in near_miss("id", ["ID"])
    assert "delimiter ';'" in near_miss("a", ["a;b;c"])


def test_cells_explode_and_errors():
    rows = _rows({"k": "1", "d": "a|b"}, {"k": "2", "d": "c"})
    out, probs = apply_cells("e", rows, {"cell_formats": {"d": {"format": "pipe_list"}}, "explode": ["d"]})
    assert [r["d"] for r in out] == ["a", "b", "c"] and not probs
    _, probs = apply_cells("e", _rows({"d": "a||b"}), {"cell_formats": {"d": {"format": "pipe_list"}}, "explode": ["d"]})
    assert "empty item at position 2" in probs[0][1] and "row 1" in probs[0][1]
    out, _ = apply_cells("e", _rows({"c": "x=1; y="}), {"cell_formats": {"c": {"format": "kv_list", "pair_sep": ";",
                                                                                   "kv_sep": "="}}})
    assert out[0]["c.x"] == "1" and out[0]["c.y"] == ""


def test_hierarchy_unpivot_revisions():
    rows = _rows({"lvl": "P", "s": "s1"}, {"lvl": "c", "s": None, "v": 1}, {"lvl": "c", "s": None, "v": 2})
    out, _, probs = apply_hierarchy("e", rows, {"hierarchy": {"parent_marker": {"column": "lvl", "value": "P"},
                                                              "inherit": ["s"]}})
    assert [r["s"] for r in out] == ["s1", "s1"] and not probs
    out, probs = apply_unpivot("e", _rows({"k": 1, "m_1": "a", "m_2": None}),
                               {"unpivot": {"columns": {"m": "m_{i}"}, "to": 2}})
    assert [r["m"] for r in out] == ["a"] and not probs
    out, probs = apply_revisions("e", _rows({"id": "x", "v": "1", "a": 1}, {"id": "x", "v": "2", "a": 2}),
                                 {"version_column": "v"}, "id")
    assert len(out) == 1 and out[0]["a"] == 2 and out[0][ORIGIN] == ("f.csv", 1)


def test_value_parsers():
    us = NumberFormat(".", ",", ("$",))
    with pytest.raises(ParseError, match=r"did you mean 12.34 \(decimal ','\) or 1234"):
        parse_number("12,34", us)
    assert parse_number(" $1,234.5​", us) == 1234.5
    assert parse_iso_duration_seconds("PT1M30S") == 90
    with pytest.raises(ParseError, match="years and months"):
        parse_iso_duration_seconds("P1M")
    assert str(parse_date("FY27 Q1", ["fiscal_quarter"], fiscal_start=7)) == "2026-09-30"
    assert str(parse_date("2026-12", ["year_month"])) == "2026-12-31"
    assert str(parse_date("2026-12-15T23:30", ["iso8601"], "-05:00")) == "2026-12-16"
