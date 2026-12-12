"""Hard-constraint validator (docs/CONTRACT.md §3). Violations abort the run."""
from __future__ import annotations

from typing import Sequence

from .metrics import meets_limit, pool
from .model import Store, natural_key
from .reason import Plan
from .retrieve import active_limits, is_visible


class PlanViolation(RuntimeError):
    """Raised when a plan breaks a hard constraint."""


def _record_date(store: Store, sid: str):
    for coll in (store.outcomes, store.secondaries, store.limits, store.segments):
        if sid in coll:
            return coll[sid].reported_on
    if sid in store.deliveries:
        return store.deliveries[sid].date
    return None


def check_plan(plan: Plan, store: Store, patterns: dict) -> list[str]:
    """Return every constraint violation in ``plan`` (empty list = valid)."""
    v: list[str] = []
    req = store.requests.get(plan.request_id)
    if req is None:
        return [f"{plan.request_id}: unknown request"]
    exclude = patterns.get("exclude_definition", [])
    inactive = patterns.get("inactive_limit", [])
    total = 0.0
    per_scope: dict[str, float] = {}
    for a in plan.allocations:
        sid, aid, amt = a["scope"]["scope_id"], a["ad_variant_id"], a["allocation_usd"]
        total += amt
        per_scope[sid] = per_scope.get(sid, 0.0) + amt
        if amt <= 0:
            v.append(f"{req.id}: non-positive allocation {aid}@{sid}")
        scope = store.scopes.get(sid)
        if scope is None or scope.request != req.id:
            v.append(f"{req.id}: scope {sid} does not belong to request")
            continue
        if not scope.eligible:
            v.append(f"{req.id}: scope {sid} is not eligible")
        ad = store.ads.get(aid)
        if ad is None or not ad.is_client or ad.campaign != req.campaign:
            v.append(f"{req.id}: {aid} is not a client ad of {req.campaign}")
        dels = [d for d in store.deliveries_by_scope.get(sid, []) if d.ad == aid
                and (d.date is None or d.date <= req.cutoff)]
        if not dels:
            v.append(f"{req.id}: {aid}@{sid} has no delivery evidence")
            continue
        p = pool(store, req, dels, exclude)
        if p.outcome_status != "confirmed":
            v.append(f"{req.id}: {aid}@{sid} primary outcome not confirmed")
        if p.sec_status != "confirmed":
            v.append(f"{req.id}: {aid}@{sid} secondary not confirmed")
        elif not meets_limit(p.rate, req.secondary_operator, req.secondary_limit):
            v.append(f"{req.id}: {aid}@{sid} secondary {p.rate:.2f}% violates {req.secondary_operator} {req.secondary_limit}")
        for lim in active_limits(store, sid, aid, req.cutoff, inactive):
            if lim.max_spend is not None and amt > lim.max_spend + 1e-9:
                v.append(f"{req.id}: {aid}@{sid} ${amt} exceeds ad limit {lim.id} ${lim.max_spend}")
        cited = {r["source_id"] for r in plan.evidence_refs}
        if not (set(p.outcome_ids) & cited) or not (set(p.sec_ids) & cited):
            v.append(f"{req.id}: {aid}@{sid} funded without citing its outcome and secondary reports")
    for sid, amt in per_scope.items():
        cap = store.scopes[sid].max_spend if sid in store.scopes else None
        if cap is not None and amt > cap + 1e-9:
            v.append(f"{req.id}: scope {sid} ${amt} exceeds cap ${cap}")
    if total > req.budget + 1e-9:
        v.append(f"{req.id}: allocations ${total} exceed budget ${req.budget}")
    if abs(round(req.budget - total, 2) - plan.unallocated) > 0.005:
        v.append(f"{req.id}: unallocated {plan.unallocated} != budget - allocations {req.budget - total}")
    if not plan.evidence_refs:
        v.append(f"{req.id}: no evidence cited")
    known = store.known_ids()
    for r in plan.evidence_refs:
        sid = r["source_id"]
        if sid not in known:
            v.append(f"{req.id}: cited id {sid} does not exist")
            continue
        d = _record_date(store, sid)
        if d is not None and not is_visible(d, req.cutoff):
            v.append(f"{req.id}: cited {sid} reported {d} after cutoff {req.cutoff}")
    for c in plan.comparisons:
        if c.get("status") == "analyzed" and c.get("comparison_id") not in known:
            v.append(f"{req.id}: analyzed comparison {c.get('comparison_id')} does not exist")
        if c.get("status") == "proposed" and (c.get("comparison_id") is not None or not c.get("decision_rule")):
            v.append(f"{req.id}: proposed comparison must have null id and a decision rule")
    if not plan.allocations and req.budget > 0 and not any(c.get("status") == "proposed" for c in plan.comparisons):
        v.append(f"{req.id}: budget held with no proposed test")
    # primary direction: a funded candidate must not be outranked by an unfunded fundable one with room in the same scope
    for m in plan.decision_metrics:
        if not m.get("fundable"):
            continue
        key = (m["scope"]["scope_id"], m["ad_variant_id"])
        if key in {(a["scope"]["scope_id"], a["ad_variant_id"]) for a in plan.allocations}:
            continue
        better_than = [a for a in plan.allocations if a["scope"]["scope_id"] == key[0]]
        for a in better_than:
            fm = next((x for x in plan.decision_metrics if x["ad_variant_id"] == a["ad_variant_id"]
                       and x["scope"]["scope_id"] == key[0]), None)
            if fm is None:
                v.append(f"{req.id}: funded {a['ad_variant_id']}@{key[0]} has no decision metric entry")
                continue
            if fm["primary"]["value"] is None or m["primary"]["value"] is None:
                continue
            lower_better = req.objective == "minimize_cost_per_outcome"
            worse = fm["primary"]["value"] > m["primary"]["value"] if lower_better else False
            if worse and plan.unallocated >= 1 and not m["blockers"]:
                v.append(f"{req.id}: funded {a['ad_variant_id']} over better {key[1]} in {key[0]} with budget left")
    return v


def check_run(plans: Sequence[Plan], store: Store, header: list[str], expected_header: list[str]) -> list[str]:
    """Run-level checks: coverage and header."""
    v = []
    ids = [p.request_id for p in plans]
    if len(ids) != len(set(ids)):
        v.append("duplicate plans for a request")
    if sorted(ids, key=natural_key) != sorted(store.requests, key=natural_key):
        v.append("plans do not cover the request set exactly")
    if header != expected_header:
        v.append(f"header {header} != {expected_header}")
    return v


def enforce(plans: Sequence[Plan], store: Store, patterns: dict, header: list[str]) -> None:
    """Raise PlanViolation listing every violation across all plans."""
    errs = check_run(plans, store, header, header)
    for p in plans:
        errs.extend(check_plan(p, store, patterns))
    if errs:
        raise PlanViolation(f"{len(errs)} violations:\n" + "\n".join(errs[:60]))
