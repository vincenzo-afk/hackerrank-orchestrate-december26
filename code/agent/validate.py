"""Hard-constraint validator (docs/CONTRACT.md §3). Violations abort the run before any file is written.

Works on plans in internal form (internal units, enum values). Every cap kind
is enforced explicitly: zero = nothing, indivisible = exactly the amount or
nothing, amount = at most the amount, uncapped = budget only; ineligible
scopes are never funded.
"""
from __future__ import annotations

from typing import Sequence

from .context import RunContext
from .metrics import meets_limit, pool
from .model import Store
from .reason import Plan
from .retrieve import active_limits, is_visible
from .vocab import Cap, CapKind, MetricKind

EPS = 1e-9


class PlanViolation(RuntimeError):
    """Raised when a plan breaks a hard constraint."""


def _record_date(store: Store, sid: str):
    for coll in (store.outcomes, store.secondaries, store.limits, store.segments):
        if sid in coll:
            return coll[sid].reported_on
    if sid in store.deliveries:
        return store.deliveries[sid].date
    return None


def cap_violation(cap: Cap, amount: float) -> str | None:
    """Describe how ``amount`` breaks ``cap``, or None if it complies."""
    if cap.kind in (CapKind.UNCAPPED, CapKind.INACTIVE):
        return None
    if cap.kind is CapKind.ZERO:
        return "cap is zero (do not fund)" if amount > EPS else None
    if cap.kind is CapKind.INDIVISIBLE:
        return None if abs(amount - (cap.amount or 0.0)) <= EPS or amount <= EPS else \
            f"indivisible cap needs exactly ${cap.amount:g} or nothing"
    return f"exceeds cap ${cap.amount:g}" if amount > (cap.amount or 0.0) + EPS else None


def check_plan(plan: Plan, store: Store, ctx: RunContext) -> list[str]:
    """Return every constraint violation in ``plan`` (empty list = valid)."""
    v: list[str] = []
    req = store.requests.get(plan.request_id)
    if req is None:
        return [f"{plan.request_id}: unknown request"]
    total = 0.0
    per_scope: dict[str, float] = {}
    cited = {r["source_id"] for r in plan.evidence_refs}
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
            v.append(f"{req.id}: scope {sid} is not eligible (do not fund)")
        ad = store.ads.get(aid)
        if ad is None or not ad.is_client or ad.campaign != req.campaign:
            v.append(f"{req.id}: {aid} is not a client ad of {req.campaign}")
        dels = [d for d in store.deliveries_by_scope.get(sid, []) if d.ad == aid
                and (d.date is None or d.date <= req.cutoff)]
        if not dels:
            v.append(f"{req.id}: {aid}@{sid} has no delivery evidence")
            continue
        p = pool(store, req, dels, ctx.exclude, ctx.rules)
        if p.outcome_status != "confirmed":
            v.append(f"{req.id}: {aid}@{sid} primary outcome not confirmed")
        if p.sec_status != "confirmed":
            v.append(f"{req.id}: {aid}@{sid} secondary not confirmed")
        elif not meets_limit(p.rate, req.secondary_op, req.secondary_limit):
            v.append(f"{req.id}: {aid}@{sid} secondary {p.rate:.2f} violates {req.secondary_op.value} "
                     f"{req.secondary_limit}")
        for lim in active_limits(store, sid, aid, req.cutoff):
            why = cap_violation(lim.cap, amt)
            if why:
                v.append(f"{req.id}: {aid}@{sid} ${amt} breaks ad limit {lim.id}: {why}")
        if not (set(p.outcome_ids) & cited) or not (set(p.sec_ids) & cited):
            v.append(f"{req.id}: {aid}@{sid} funded without citing its outcome and secondary reports")
    for sid, amt in per_scope.items():
        if sid in store.scopes:
            why = cap_violation(store.scopes[sid].cap, amt)
            if why:
                v.append(f"{req.id}: scope {sid} ${amt}: {why}")
    if total > req.budget + EPS:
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
    # Primary direction: within a scope, an unfunded fundable candidate must not beat a funded one
    # while budget is left. Only cost-kind values are directly comparable (count/value report totals).
    if req.objective_kind is MetricKind.COST:
        funded = {(a["scope"]["scope_id"], a["ad_variant_id"]) for a in plan.allocations}
        by_key = {(m["scope"]["scope_id"], m["ad_variant_id"]): m for m in plan.decision_metrics}
        for key, m in by_key.items():
            if not m.get("fundable") or key in funded or m["primary"]["value"] is None:
                continue
            for fk in funded:
                fm = by_key.get(fk)
                if fm is None:
                    v.append(f"{req.id}: funded {fk[1]}@{fk[0]} has no decision metric entry")
                    continue
                if fk[0] == key[0] and fm["primary"]["value"] is not None \
                        and fm["primary"]["value"] > m["primary"]["value"] and plan.unallocated >= 1:
                    v.append(f"{req.id}: funded {fk[1]} over better {key[1]} in {key[0]} with budget left")
    return v


def check_run(plans: Sequence[Plan], store: Store, header: list[str], expected_header: list[str]) -> list[str]:
    """Run-level checks: coverage and header."""
    v = []
    ids = [p.request_id for p in plans]
    if len(ids) != len(set(ids)):
        v.append("duplicate plans for a request")
    if set(ids) != set(store.requests):
        v.append("plans do not cover the request set exactly")
    if header != expected_header:
        v.append(f"header {header} != {expected_header}")
    return v


def enforce(plans: Sequence[Plan], store: Store, ctx: RunContext, header: list[str]) -> None:
    """Raise PlanViolation listing every violation across all plans."""
    errs = check_run(plans, store, header, header)
    for p in plans:
        errs.extend(check_plan(p, store, ctx))
    if errs:
        raise PlanViolation(f"{len(errs)} violations:\n" + "\n".join(errs[:60]))
