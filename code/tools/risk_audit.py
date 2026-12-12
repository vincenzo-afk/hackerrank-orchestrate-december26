"""T7 audits: greedy vs exhaustive allocation, exact money reconciliation, null/zero handling,
and cross-region same-ad candidates. Prints JSON findings; does not change anything.

``python -m tools.risk_audit [--requests path] [--output output.csv]``
"""
from __future__ import annotations

import argparse
import csv
import itertools
import json
import sys
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from agent.config import load_config  # noqa: E402
from agent.context import RunContext  # noqa: E402
from agent.contract import build_store  # noqa: E402
from agent.question import extract_terms  # noqa: E402
from agent.reason import _greedy, allocate_explained, build_candidates  # noqa: E402
from agent.metrics import effective_kind  # noqa: E402
from agent.retrieve import evidence_for, visible_limit_texts  # noqa: E402
from agent.vocab import MetricKind  # noqa: E402


STATE = {"cost": False}  # objective kind of the request being audited


def per_dollar(c) -> float:  # noqa: ANN001
    """Primary yield per dollar: outcomes per $ (1 / cost) for cost metrics, else the per-dollar rank score."""
    if STATE["cost"]:
        return 1.0 / c.primary if c.primary else 0.0
    return c.rank or 0.0


def score(out) -> float:  # noqa: ANN001
    """Expected primary yield of an allocation."""
    return sum(a * per_dollar(c) for c, a, _ in out)


def exhaustive(fundable, budget, step, ctx, rid):  # noqa: ANN001
    """Best yield over every ordered subset (n <= 6), using the same capped fill and constraints."""
    floor = max([float(c["amount"]) for c in ctx.constraints_for(rid, "min_spend")], default=0.0)
    excl = [set(c["members"]) for c in ctx.constraints_for(rid, "exclusive")]
    req = [(c["ad"], set(c["needs"])) for c in ctx.constraints_for(rid, "requires")]
    best = 0.0
    for k in range(1, len(fundable) + 1):
        for perm in itertools.permutations(fundable, k):
            out = _greedy(list(perm), budget, step, floor, excl, set(), {})
            funded = {c.ad.id for c, _, _ in out}
            if any(ad in funded and not needs <= funded for ad, needs in req):
                continue
            best = max(best, score(out))
    return best


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default=str(ROOT / "config" / "default.toml"))
    ap.add_argument("--requests")
    ap.add_argument("--output", help="output.csv to reconcile (money exactness, null/zero)")
    a = ap.parse_args(argv)
    cfg = load_config(Path(a.config), {"request.path": str(Path(a.requests).resolve())} if a.requests else {})
    store, ctx = build_store(cfg), RunContext.from_config(cfg)
    gaps, skipped, cross = [], 0, []
    for rid in store.request_ids():
        ev = evidence_for(store, store.requests[rid])
        req = ev.request
        terms = extract_terms(req.question, req.id, visible_limit_texts(store, [s.id for s in ev.scopes], req.cutoff),
                              ctx.patterns, [d.ad for ds in ev.deliveries.values() for d in ds], req.cutoff)
        cands = build_candidates(ev, terms, ctx)
        STATE["cost"] = effective_kind(req.objective_kind, ctx.metric_spec(req.objective)) is MetricKind.COST
        fundable = [c for c in cands if c.fundable]
        by_ad: dict[str, list[str]] = {}
        for c in cands:
            if c.scope.eligible and c.ad.is_client:
                by_ad.setdefault(c.ad.id, []).append(c.scope.id)
        cross += [{"case": rid, "ad": ad, "scopes": s} for ad, s in by_ad.items() if len(s) > 1]
        if len(fundable) > 6:
            skipped += 1
            continue
        g = score(allocate_explained(cands, req.budget, ctx.allocation_step, ctx, rid, None, STATE["cost"]))
        best = exhaustive(fundable, req.budget, ctx.allocation_step, ctx, rid)
        if best > g + 1e-6:
            gaps.append({"case": rid, "greedy": round(g, 4), "exhaustive": round(best, 4)})
    res = {"requests": len(store.requests), "greedy_worse_than_exhaustive": gaps,
           "skipped_more_than_6_fundable": skipped, "cross_region_same_ad_cases": len({x["case"] for x in cross}),
           "cross_region_examples": cross[:3]}
    if a.output:
        csv.field_size_limit(10**8)
        roles = dict(cfg.output_columns)
        bad_money, null_issues = [], []
        for row in csv.DictReader(open(a.output, encoding="utf-8", newline="")):
            rid = row[roles["request_id"]]
            allocs = json.loads(row[roles["allocations"]])
            total = sum(Decimal(str(x["allocation_usd"])) for x in allocs) + Decimal(row[roles["unallocated"]])
            if total != Decimal(str(store.requests[rid].budget)):
                bad_money.append(rid)
            for m in json.loads(row[roles["decision_metrics"]]):
                for side in ("primary", "secondary"):
                    st, v = m[side]["status"], m[side]["value"]
                    if (st != "confirmed" and v is not None) or (st == "confirmed" and v is None):
                        null_issues.append((rid, side, st, v))
        raw = Path(a.output).read_bytes()
        res |= {"money_not_exact": bad_money, "status_value_mismatch": null_issues[:10],
                "crlf_present": b"\r\n" in raw, "zero_values_confirmed": raw.count(b'"value":0,')}
    print(json.dumps(res, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
