import csv
import json
from dataclasses import replace

import pytest

from agent.cli import main, make_narrator, narration_on, overrides_from, run_agent, write_outputs
from agent.emit import (Codec, OutputContractError, clean_number, decode_row, plan_to_cells, render_csv, to_json,
                        trace_name, write_atomic, write_traces)
from agent.logtxt import append_entry, format_session_start, format_turn, now_iso
from agent.narrate import GroqNarrator, Usage, numbers_in
from agent.reason import TemplateNarrator, plan_request
from agent.retrieve import evidence_for
from agent.validate import PlanViolation, cap_violation, check_plan, check_run, enforce
from agent.vocab import Cap, CapKind


@pytest.fixture()
def plans(store, ctx):
    return [plan_request(evidence_for(store, store.requests[r]), ctx) for r in store.request_ids()]


def test_check_plan_valid(plans, store, ctx):
    assert all(check_plan(p, store, ctx) == [] for p in plans)


def test_check_plan_catches_violations(plans, store, ctx):
    p = next(p for p in plans if p.allocations)
    scope = p.allocations[0]["scope"]["scope_id"]
    bad = replace(p, allocations=p.allocations + [{"ad_variant_id": "ghost_ad", "scope": {"scope_id": scope},
                                                    "allocation_usd": 10_000}])
    errs = check_plan(bad, store, ctx)
    assert any("exceed budget" in e for e in errs) and any("not a client ad" in e for e in errs)
    ghost = replace(p, evidence_refs=p.evidence_refs + [{"source_id": "nope_1", "detail": "x"}])
    assert any("does not exist" in e for e in check_plan(ghost, store, ctx))


def test_check_plan_enforces_zero_scope_cap(plans, store, ctx):
    p = next(p for p in plans if p.allocations)
    sid = p.allocations[0]["scope"]["scope_id"]
    zeroed = dict(store.scopes)
    zeroed[sid] = replace(store.scopes[sid], cap=Cap(CapKind.ZERO, 0.0))
    s2 = replace(store, scopes=zeroed)
    assert any("cap is zero" in e for e in check_plan(p, s2, ctx))


def test_cap_violation_kinds():
    assert cap_violation(Cap(CapKind.ZERO, 0), 5) and cap_violation(Cap(CapKind.ZERO, 0), 0) is None
    assert cap_violation(Cap(CapKind.INDIVISIBLE, 131), 100) and cap_violation(Cap(CapKind.INDIVISIBLE, 131), 131) is None
    assert cap_violation(Cap(CapKind.AMOUNT, 65), 66) and cap_violation(Cap(CapKind.AMOUNT, 65), 65) is None
    assert cap_violation(Cap(CapKind.UNCAPPED), 10**9) is None


def test_check_run(plans, store):
    assert check_run(plans, store, ["a"], ["a"]) == []
    assert check_run(plans[:-1], store, ["a"], ["b"])


def test_enforce_raises(plans, store, ctx, cfg):
    with pytest.raises(PlanViolation):
        enforce(plans[:-1], store, ctx, cfg.header)


def test_to_json_compact():
    assert to_json({"a": [1, None]}) == '{"a":[1,null]}'


def test_clean_number():
    assert clean_number({"a": [2.0, 1.23456, True, None]}, 2) == {"a": [2, 1.23, True, None]}


def test_plan_to_cells_and_render(plans, cfg):
    cells = plan_to_cells(plans[0], cfg)
    assert all(isinstance(json.loads(cells[k]), list) for k in ("allocations", "evidence_refs"))
    text = render_csv(plans, cfg)
    assert "\r" not in text and text.splitlines()[0] == ",".join(cfg.header)
    assert len(list(csv.reader(text.splitlines()))) == len(plans) + 1


def test_codec_round_trip_in_other_units(plans, cfg):
    out = replace(cfg.output, money_unit="USD_cents", rate_unit="basis_points",
                  keys=cfg.output.keys | {"allocation_usd": "amount_cents"},
                  operator_words={"le": "at most", "ge": "at least", "lt": "below", "gt": "above"},
                  status_words=cfg.output.status_words | {"confirmed": "settled"})
    c2 = replace(cfg, output=out)
    p = next(p for p in plans if p.allocations)
    cells = plan_to_cells(p, c2)
    al = json.loads(cells["allocations"])
    assert al[0]["amount_cents"] == round(p.allocations[0]["allocation_usd"] * 100)
    m = json.loads(cells["decision_metrics"])[0]
    assert m["secondary"]["operator"] in ("at most", "at least")
    assert abs(m["secondary"]["limit"] - p.decision_metrics[0]["secondary"]["limit"] * 100) < 1e-6
    row = {name: cells[role] for role, name in c2.output_columns}
    back = decode_row(row, c2, p.primary_unit)
    assert back["allocations"][0]["allocation_usd"] == pytest.approx(p.allocations[0]["allocation_usd"])
    assert back["decision_metrics"][0]["secondary"]["operator"] == p.decision_metrics[0]["secondary"]["operator"]
    assert back["unallocated"] == pytest.approx(p.unallocated)


def test_codec_rejects_unmapped_key(cfg):
    with pytest.raises(OutputContractError, match="no mapping"):
        Codec(cfg.output, 2).encode({"mystery": 1}, "money")


def test_write_atomic_and_traces(tmp_path, plans, cfg):
    write_atomic(tmp_path / "a.txt", "x\n")
    assert (tmp_path / "a.txt").read_bytes() == b"x\n"
    write_traces(plans[:2], tmp_path / "tr", cfg)
    files = sorted((tmp_path / "tr").glob("*.json"))
    assert len(files) == 2 and json.loads(files[0].read_text(encoding="utf-8"))["trace"]["brief_found"] is True


def test_trace_name_is_safe():
    assert trace_name(3, "a/b c") == "0003_a_b_c.json"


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


def test_narration_switch(cfg):
    assert narration_on(cfg, None) is bool(cfg.narration["enabled"])
    assert narration_on(cfg, True) is True and narration_on(cfg, False) is False
    n, u = make_narrator(cfg, False)
    assert isinstance(n, TemplateNarrator) and u.calls == 0


def test_plan_identical_with_narration_on_and_off(cfg):
    """Narration may only change the rationale text; every decision field must be identical."""
    class Loud:
        def narrate(self, request_id, facts, draft):
            return "NARRATED: " + draft[::-1]
    off, _, _, _ = run_agent(cfg, narration=False)
    on, _, _, _ = run_agent(cfg, narrator=Loud())
    assert len(off) == len(on)
    for a, b in zip(off, on):
        assert a.rationale != b.rationale
        assert replace(a, rationale="") == replace(b, rationale="")


def test_overrides_from():
    class A:
        requests, output, traces_dir, evaluation_dir = "r.csv", None, "t", None
    assert overrides_from(A()) == {"request.path": "r.csv", "run.traces_dir": "t"}


def test_run_agent_deterministic(cfg):
    _, _, _, a = run_agent(cfg)
    _, _, _, b = run_agent(cfg)
    assert a == b


def test_write_outputs_and_main(tmp_path, synth_cfg_path, cfg):
    out = tmp_path / "o.csv"
    assert main(["--config", str(synth_cfg_path), "--output", str(out), "--traces-dir", str(tmp_path / "t"),
                 "--evaluation-dir", str(tmp_path / "e"), "--no-log", "--narration", "off"]) == 0
    assert out.is_file() and (tmp_path / "e" / "run_usage.json").is_file()
    assert main(["check", "--config", str(synth_cfg_path)]) == 0
    plans, _, usage, text = run_agent(cfg)
    c2 = replace(cfg, output_path=tmp_path / "x.csv", traces_dir=tmp_path / "t2", evaluation_dir=tmp_path / "e2")
    write_outputs(c2, plans, usage, text)
    assert (tmp_path / "x.csv").read_text(encoding="utf-8") == text


def test_main_fails_loudly(tmp_path):
    assert main(["--config", str(tmp_path / "missing.toml"), "--no-log"]) == 2
