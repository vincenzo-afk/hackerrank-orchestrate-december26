"""Unseen datasets from three unrelated domains: config-only, evaluator PASS, agent source untouched."""
from __future__ import annotations

from tools import domains
from tools.generalize import run


def test_three_unrelated_domains_pass_without_code_changes(tmp_path):
    before = domains.agent_hash()
    rows = run(tmp_path, domains.specs())
    assert domains.agent_hash() == before
    assert len(rows) == 3 and len({tuple(r["formats"]) for r in rows}) == 3
    for r in rows:
        assert r["agent_exit"] == 0, r
        assert r["pass"] == r["requests"] > 0, r
        assert r["header_ok"] and r["coverage_ok"] and r["deterministic"] is True, r
