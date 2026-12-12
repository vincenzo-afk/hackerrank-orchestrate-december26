"""Decision sensitivity report: how fragile each allocation is. Never changes allocations.

For every request the plan is re-made in memory under small perturbations and compared
with the base plan; output.csv and the traces are not touched. Perturbations:

* tie_break  -- the declared policy.tie_break flipped (file_order <-> id_order);
* drop_record -- each outcome / secondary record cited by a funded line removed, one at a time
                (as if that report had not arrived by the cutoff).

Also reported from the base trace: the rank margin between the last funded and the best
fundable-but-skipped candidate. Writes <evaluation_dir>/sensitivity.json and .md.

    python tools/sensitivity.py [--config code/config/default.toml] [--limit N]
"""
from __future__ import annotations

import argparse
import dataclasses
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agent.cli import DEFAULT_CONFIG, run_agent  # noqa: E402
from agent.config import load_config  # noqa: E402
from agent.context import RunContext  # noqa: E402
from agent.contract import build_store  # noqa: E402
from agent.reason import TemplateNarrator, plan_request  # noqa: E402
from agent.retrieve import evidence_for  # noqa: E402

FLIP = {"file_order": "id_order", "id_order": "file_order"}


def _alloc(plan) -> list:
    return sorted(json.dumps(a, sort_keys=True, default=str) for a in plan.allocations)


def _without(store, rid: str):
    for name in ("outcomes", "secondaries"):
        coll = getattr(store, name)
        if rid in coll:
            fields = {f.name: getattr(store, f.name) for f in dataclasses.fields(store) if f.init}
            return type(store)(**(fields | {name: {k: v for k, v in coll.items() if k != rid}}))
    return None


def analyse(cfg, limit: int | None = None) -> dict:
    store = build_store(cfg)
    ctx = RunContext.from_config(cfg)
    flipped = dataclasses.replace(ctx, policy=dict(ctx.policy) | {"tie_break": FLIP[ctx.policy["tie_break"]]})
    vision = None  # models only describe media; allocations do not depend on it (checked below)
    nar = TemplateNarrator()
    out = []
    base_alloc: dict[str, list] = {}
    for rid in store.request_ids()[:limit]:
        req = store.requests[rid]
        base = plan_request(evidence_for(store, req), ctx, nar, vision)
        b = base_alloc[rid] = _alloc(base)
        decs = base.trace["decisions"]
        funded = [d for d in decs if d["decision"] == "fund"]
        skipped = [d for d in decs if d["decision"] == "skip" and "rank_score" in d]
        margin = None
        if funded and skipped:
            margin = round(min(d["rank_score"] for d in funded) - max(d["rank_score"] for d in skipped), 6)
        changes = []
        if _alloc(plan_request(evidence_for(store, req), flipped, nar, vision)) != b:
            changes.append({"perturbation": "tie_break", "detail": f"policy.tie_break = {flipped.policy['tie_break']}"})
        for rec in sorted({e for d in funded for e in d.get("evidence", []) if e != rid}):
            st2 = _without(store, rec)
            if st2 is None:
                continue
            p2 = plan_request(evidence_for(st2, st2.requests[rid]), ctx, nar, vision)
            if _alloc(p2) != b:
                cited = {(d["ad"], d["scope"]) for d in funded if rec in d.get("evidence", [])}
                blocked = any(d["decision"] == "block" and (d.get("ad"), d.get("scope")) in cited
                              for d in p2.trace["decisions"])
                changes.append({"perturbation": "drop_record", "detail": rec,
                                "effect": "sole_evidence_line_blocked" if blocked else "value_changed_ranking"})
        out.append({"request": rid, "funded_lines": len(funded), "rank_margin": margin,
                    "stable": not changes, "changes": changes})
    ref = {p.request_id: _alloc(p) for p in run_agent(cfg, narration=False)[0]} if limit is None else {}
    mismatch = sorted(r["request"] for r in out if ref and ref[r["request"]] != base_alloc[r["request"]])
    return {"policy_tie_break": ctx.policy["tie_break"], "requests": out,
            "base_matches_run": not mismatch if ref else None, "base_mismatches": mismatch,
            "summary": {"requests": len(out), "stable": sum(r["stable"] for r in out),
                        "tie_sensitive": sum(any(c["perturbation"] == "tie_break" for c in r["changes"]) for r in out),
                        "evidence_sole": sum(any(c.get("effect") == "sole_evidence_line_blocked" for c in r["changes"])
                                             for r in out),
                        "evidence_value": sum(any(c.get("effect") == "value_changed_ranking" for c in r["changes"])
                                              for r in out),
                        "rank_margin_lt_1pct": sum(r["rank_margin"] is not None and abs(r["rank_margin"]) < 0.01
                                                   for r in out)}}


def markdown(rep: dict) -> str:
    s = rep["summary"]
    lines = ["# Decision sensitivity", "",
             "Allocations are re-made in memory under small perturbations; output.csv is unchanged.", "",
             f"- requests: {s['requests']}", f"- stable under every perturbation: {s['stable']}",
             f"- change if policy.tie_break is flipped: {s['tie_sensitive']}",
             f"- a funded line rests on one report (removing it blocks the line): {s['evidence_sole']}",
             f"- removing one cited report changes a value enough to reorder funding: {s['evidence_value']}",
             f"- rank margin between last funded and best skipped below 0.01: {s['rank_margin_lt_1pct']}",
             f"- base plans (vision off) identical to the full run's allocations: {rep['base_matches_run']}", "",
             "Requests that change under a perturbation other than sole-evidence removal:", "",
             "| request | funded lines | rank margin | changes under |", "|---|---|---|---|"]
    for r in rep["requests"]:
        notable = [c for c in r["changes"] if c.get("effect") != "sole_evidence_line_blocked"]
        if notable:
            what = "; ".join(f"{c['perturbation']} ({c['detail']})" for c in notable[:4])
            more = f" +{len(notable) - 4}" if len(notable) > 4 else ""
            lines.append(f"| {r['request']} | {r['funded_lines']} | {r['rank_margin']} | {what}{more} |")
    return "\n".join(lines) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default=str(DEFAULT_CONFIG))
    ap.add_argument("--limit", type=int)
    a = ap.parse_args(argv)
    cfg = load_config(a.config)
    rep = analyse(cfg, a.limit)
    cfg.evaluation_dir.mkdir(parents=True, exist_ok=True)
    (cfg.evaluation_dir / "sensitivity.json").write_bytes((json.dumps(rep, indent=2, sort_keys=True) + "\n").encode())
    (cfg.evaluation_dir / "sensitivity.md").write_bytes(markdown(rep).encode())
    print(json.dumps(rep["summary"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
