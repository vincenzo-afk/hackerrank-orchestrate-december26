import csv
import json
from datetime import date

import pytest

from agent.cli import run_agent, write_outputs
from agent.vocab import Cap, CapKind, Op
from evaluate.checks import CaseResult, cap_breach, check_case, latest, passes, primary, recompute, record_date
from evaluate.main import evaluate, load_traces, main, sha
from evaluate.report import evaluation_markdown, usage_markdown


@pytest.fixture(scope="module")
def produced(cfg, tmp_path_factory):
    from dataclasses import replace
    d = tmp_path_factory.mktemp("ev")
    c = replace(cfg, output_path=d / "o.csv", traces_dir=d / "t", evaluation_dir=d / "e")
    plans, _, usage, text = run_agent(c)
    write_outputs(c, plans, usage, text)
    rows = list(csv.DictReader(text.splitlines()))
    return c, rows, {r: n for r, n in c.output_columns}


def _trace(c, rid):
    return load_traces(c.traces_dir)[rid]


def test_case_result_verdict():
    r = CaseResult("x")
    assert r.verdict == "PASS"
    r.decision.append("bad")
    assert r.verdict == "FAIL"


def test_latest():
    class S:
        def __init__(self, i, d, o=0):
            self.id, self.reported_on, self.order = i, d, o
    assert latest([S("a", date(2026, 1, 1)), S("b", date(2026, 1, 5))], date(2026, 1, 3)).id == "a"
    assert latest([S("z", date(2026, 1, 1), 1), S("a", date(2026, 1, 1), 2)], date(2026, 1, 3)).id == "a"
    assert latest([S("b", date(2026, 1, 5))], date(2026, 1, 3)) is None


def test_passes():
    assert passes(10.0, Op.LE, 10) and passes(92.0, Op.GE, 92) and passes(None, Op.LE, 1) is None


def test_cap_breach():
    assert cap_breach(Cap(CapKind.ZERO, 0), 1) and cap_breach(Cap(CapKind.ZERO, 0), 0) is None
    assert cap_breach(Cap(CapKind.INDIVISIBLE, 131), 100) and cap_breach(Cap(CapKind.INDIVISIBLE, 131), 131) is None
    assert cap_breach(Cap(CapKind.AMOUNT, 65), 66) and cap_breach(Cap(CapKind.UNCAPPED), 10**6) is None


def test_recompute_and_primary(store, request0):
    s = store.scopes_by_request[request0.id][0]
    ad = store.deliveries_by_scope[s.id][0].ad
    m = recompute(store, request0, s.id, ad, ["(?i)placeholder"])
    assert m["spend"] > 0
    if m["outcomes"]:
        assert primary(request0, m, 12.0) is not None


def test_record_date(store):
    oid = next(iter(store.outcomes))
    assert record_date(store, oid) == store.outcomes[oid].reported_on
    assert record_date(store, next(iter(store.requests))) is None


def test_check_case_pass(produced, store):
    c, rows, roles = produced
    for r in rows:
        res = check_case(r, c, store, _trace(c, r[roles["request_id"]]))
        assert res.verdict == "PASS", (res.evidence, res.reasoning, res.decision)


def test_check_case_detects_overspend_and_ghost(produced, store):
    c, rows, roles = produced
    r = dict(next(x for x in rows if x[roles["allocations"]] != "[]"))
    al = json.loads(r[roles["allocations"]])
    al[0]["allocation_usd"] += 10_000
    r[roles["allocations"]] = json.dumps(al)
    refs = json.loads(r[roles["evidence_refs"]]) + [{"source_id": "ghost_1", "detail": "x"}]
    r[roles["evidence_refs"]] = json.dumps(refs)
    res = check_case(r, c, store, _trace(c, r[roles["request_id"]]))
    assert any("exceed budget" in m for m in res.decision) and any("ghost_1" in m for m in res.evidence)


def test_check_case_missing_trace(produced, store):
    c, rows, roles = produced
    assert "no agent trace" in check_case(rows[0], c, store, None).evidence[0]


def test_load_traces_indexes_by_request_id(produced):
    c, rows, roles = produced
    assert set(load_traces(c.traces_dir)) == {r[roles["request_id"]] for r in rows}


def test_evaluation_markdown_one_row_per_case():
    rs = [CaseResult("a"), CaseResult("b")]
    md = evaluation_markdown(rs, {"requests_file": "r", "header_ok": True, "coverage_ok": True,
                                  "deterministic": True, "sha256": "0" * 64, "narrator": "template"})
    assert md.count("| a |") == 1 and "2 PASS / 0 FAIL" in md


def test_usage_markdown():
    md = usage_markdown({"provider": "groq", "model": "m", "calls": 2, "input_tokens": 1000, "output_tokens": 500,
                         "requests": 2}, {"input_usd_per_mtok": 1.0, "output_usd_per_mtok": 2.0})
    assert "| groq | m | rationale rewrite + new-creative brief text | 2 | 0 |" in md and "0.0020" in md
    assert "750.0 tokens" in md
    md2 = usage_markdown({"calls": 1, "input_tokens": 0, "output_tokens": 0, "requests": 1},
                         {"input_usd_per_mtok": 1.0, "output_usd_per_mtok": 1.0},
                         [{"label": "old", "provider": "p", "model": "m", "calls": 3, "input_tokens": 10**6,
                           "output_tokens": 0}])
    assert "## Cumulative history" in md2 and "| old | p | m | 3 | 1000000 | 0 | 1.0000 |" in md2
    md3 = usage_markdown({"provider": "groq", "model": "g", "requests": 1, "vision": {
        "provider": "claude_code", "model": "h", "calls": 0, "cache_hits": 5}}, {}, (), {},
        [{"label": "offline", "provider": "claude_code", "model": "h", "descriptions": 5, "tokens": 100}])
    assert "| claude_code | h | media descriptions (images, video frames) | 0 | 5 |" in md3
    assert "## Offline vision work" in md3


def test_sha():
    assert sha("a") == "ca978112ca1bbdcafac231b39a23dc4da786eff8147c4e72b9807785afee48bb"


def test_evaluate_and_main(produced):
    c, _, _ = produced
    ov = {"run.output_path": str(c.output_path), "run.traces_dir": str(c.traces_dir),
          "run.evaluation_dir": str(c.evaluation_dir)}
    results, facts = evaluate(str(c.path), str(c.output_path), overrides=ov)
    assert facts["header_ok"] and facts["coverage_ok"] and facts["deterministic"] is True
    assert all(r.verdict == "PASS" for r in results)
    assert main(["--config", str(c.path), "--output", str(c.output_path), "--traces-dir", str(c.traces_dir),
                 "--evaluation-dir", str(c.evaluation_dir)]) == 0
    assert (c.evaluation_dir / "evaluation.md").is_file() and (c.evaluation_dir / "usage_report.md").is_file()
