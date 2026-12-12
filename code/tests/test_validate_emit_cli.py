import csv
import json
from dataclasses import replace

import pytest

from agent.cli import main, make_narrator, run_agent, write_outputs
from agent.emit import plan_to_cells, render_csv, to_json, write_atomic, write_traces
from agent.logtxt import append_entry, format_session_start, format_turn, now_iso
from agent.narrate import GroqNarrator, Usage, numbers_in
from agent.reason import plan_request
from agent.retrieve import evidence_for
from agent.validate import PlanViolation, check_plan, check_run, enforce


@pytest.fixture()
def plans(store, cfg):
    return [plan_request(evidence_for(store, r), cfg.patterns) for r in store.requests.values()]


def test_check_plan_valid(plans, store, cfg):
    assert all(check_plan(p, store, cfg.patterns) == [] for p in plans)


def test_check_plan_catches_violations(plans, store, cfg):
    p = next(p for p in plans if p.allocations)
    bad = replace(p, allocations=p.allocations + [{"ad_variant_id": "ad_999", "scope": {"scope_id": "scope_1"},
                                                    "allocation_usd": 10_000}])
    errs = check_plan(bad, store, cfg.patterns)
    assert any("exceed budget" in e for e in errs) and any("not a client ad" in e for e in errs)
    ghost = replace(p, evidence_refs=p.evidence_refs + [{"source_id": "nope_1", "detail": "x"}])
    assert any("does not exist" in e for e in check_plan(ghost, store, cfg.patterns))


def test_check_run(plans, store):
    assert check_run(plans, store, ["a"], ["a"]) == []
    assert check_run(plans[:-1], store, ["a"], ["b"])


def test_enforce_raises(plans, store, cfg):
    with pytest.raises(PlanViolation):
        enforce(plans[:-1], store, cfg.patterns, cfg.header)


def test_to_json_compact():
    assert to_json({"a": [1, None]}) == '{"a":[1,null]}'


def test_plan_to_cells_and_render(plans, cfg):
    cells = plan_to_cells(plans[0])
    assert all(isinstance(json.loads(cells[k]), list) for k in ("allocations", "evidence_refs"))
    text = render_csv(plans, cfg.output_columns)
    assert "\r" not in text and text.splitlines()[0] == ",".join(cfg.header)
    assert len(list(csv.reader(text.splitlines()))) == len(plans) + 1


def test_write_atomic_and_traces(tmp_path, plans):
    write_atomic(tmp_path / "a.txt", "x\n")
    assert (tmp_path / "a.txt").read_bytes() == b"x\n"
    write_traces(plans[:2], tmp_path / "tr")
    assert len(list((tmp_path / "tr").glob("*.json"))) == 2


def test_numbers_in():
    assert numbers_in("$3.50 and 10.0%") == {"3.5", "10"}


def test_usage_to_dict():
    assert Usage(calls=2).to_dict()["calls"] == 2


def test_groq_narrator_cache_and_guard(tmp_path):
    calls = []

    def fake(payload):
        calls.append(payload)
        return {"choices": [{"message": {"content": "Fund ad_1 at $5.00 each."}}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5}}
    n = GroqNarrator("m", tmp_path / "c.json", post=fake)
    out = n.narrate("r", "Fund ad_1 at $5.00.", "Fund ad_1 at $5.00.")
    assert out == "Fund ad_1 at $5.00 each." and n.usage.input_tokens == 10
    n.save()
    n2 = GroqNarrator("m", tmp_path / "c.json", post=fake)
    n2.narrate("r", "Fund ad_1 at $5.00.", "Fund ad_1 at $5.00.")
    assert len(calls) == 1 and n2.usage.cache_hits == 1
    bad = GroqNarrator("m", tmp_path / "d.json", post=lambda p: {"choices": [{"message": {"content": "Spend $99."}}]})
    assert bad.narrate("r", "f", "Spend $5.") == "Spend $5." and bad.usage.rejected == 1


def test_log_format(tmp_path):
    ts = now_iso()
    assert ts.endswith("Z")
    s = format_session_start(ts, "t", "m", "/r", "main", "main", "none")
    assert s.startswith(f"## [{ts}] SESSION START\n\ntool=t\nmodel=m\nRepo Root: /r\n")
    t = format_turn(ts, "Title", "ask", "did", ["a1"], "t", "m", ["ctx"])
    labels = [t.index(x) for x in ("User Prompt:\n", "Agent Response Summary:\n", "Actions:\n- a1", "Context:\ntool=t")]
    assert labels == sorted(labels)
    p = tmp_path / "log.txt"
    append_entry(p, s)
    append_entry(p, t)
    assert p.read_text(encoding="utf-8") == s + "\n" + t


def test_make_narrator(cfg):
    n, u = make_narrator(cfg, "template")
    assert u.calls == 0


def test_run_agent_deterministic(cfg):
    _, _, _, a = run_agent(cfg)
    _, _, _, b = run_agent(cfg)
    assert a == b


def test_write_outputs_and_main(tmp_path, synth_cfg_path, cfg):
    out = tmp_path / "o.csv"
    assert main(["--config", str(synth_cfg_path), "--output", str(out), "--traces-dir", str(tmp_path / "t"),
                 "--evaluation-dir", str(tmp_path / "e"), "--no-log"]) == 0
    assert out.is_file() and (tmp_path / "e" / "run_usage.json").is_file()
    plans, _, usage, text = run_agent(cfg)
    c2 = replace(cfg, output_path=tmp_path / "x.csv", traces_dir=tmp_path / "t2", evaluation_dir=tmp_path / "e2")
    write_outputs(c2, plans, usage, text)
    assert (tmp_path / "x.csv").read_text(encoding="utf-8") == text


def test_main_fails_loudly(tmp_path):
    assert main(["--config", str(tmp_path / "missing.toml"), "--no-log"]) == 2
