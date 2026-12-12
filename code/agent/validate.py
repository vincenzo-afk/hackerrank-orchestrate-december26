"""Hard-constraint validator (docs/CONTRACT.md §3). Violations abort the run before any file is written.

Works on plans in internal form (internal units, enum values). Every cap kind
is enforced explicitly: zero = nothing, indivisible = exactly the amount or
nothing, amount = at most the amount, uncapped = budget only; ineligible
scopes are never funded.
"""
from __future__ import annotations

from typing import Sequence

from .context import RunContext
from .metrics import effective_kind, meets_limit, pool
from .model import Store
from .reason import Plan
from .retrieve import active_limits, evidence_for, is_visible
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
        p = pool(store, req, dels, ctx.exclude, ctx.rules, ctx.grains)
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
    if ctx.policy.get("hold_requires_test") and not plan.allocations and req.budget > 0 \
            and not any(c.get("status") == "proposed" for c in plan.comparisons):
        v.append(f"{req.id}: budget held with no proposed test (policy.hold_requires_test = true)")
    # Primary direction: within a scope, an unfunded fundable candidate must not beat a funded one
    # while budget is left. Only cost-kind values are directly comparable (count/value report totals).
    if effective_kind(req.objective_kind, ctx.metric_spec(req.objective)) is MetricKind.COST:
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


def _delivery_of(store: Store, sid: str) -> str | None:
    for coll in (store.outcomes, store.secondaries, store.segments):
        if sid in coll:
            return coll[sid].delivery
    return sid if sid in store.deliveries else None


def scope_problems(plan: Plan, store: Store, ctx: RunContext) -> list[str]:
    """Every cited id must be in the request's scope: its own scopes, an ad of its campaign or delivered in
    its scopes, a comparison touching its deliveries (and that comparison's arm evidence), or a peer report
    that passes the benchmark match (recomputed here)."""
    from .benchmark import peer_benchmarks
    req = store.requests[plan.request_id]
    own_scopes = {s.id for s in store.scopes_by_request.get(req.id, [])}
    own_dels = {d.id for sid in own_scopes for d in store.deliveries_by_scope.get(sid, [])}
    comps = {a.comparison for d in own_dels for a in store.arms_by_delivery.get(d, [])}
    comp_dels = {a.delivery for c in comps for a in store.arms_by_comparison.get(c, [])}
    ads_ok = {store.deliveries[d].ad for d in own_dels | comp_dels}
    bench: set[str] | None = None
    v = []
    for r in plan.evidence_refs:
        sid = r["source_id"]
        if sid == req.id or sid in own_scopes or sid in comps:
            continue
        if sid in store.briefs:
            if store.briefs[sid].campaign != req.campaign if hasattr(store.briefs[sid], "campaign") else False:
                v.append(f"{req.id}: cited brief {sid} is not this campaign's")
            continue
        if sid in store.ads:
            if store.ads[sid].campaign != req.campaign and sid not in ads_ok:
                v.append(f"{req.id}: cited ad {sid} is outside the request's scope")
            continue
        if sid in store.limits:
            if store.limits[sid].scope not in own_scopes:
                v.append(f"{req.id}: cited ad limit {sid} belongs to another scope")
            continue
        did = _delivery_of(store, sid)
        if did is None:
            continue  # unknown ids are reported by the existence check
        if did in own_dels or did in comp_dels:
            continue
        if bench is None:
            used, _ = peer_benchmarks(evidence_for(store, req), ctx)
            bench = {x for b in used for x in b.report_ids}
        if sid not in bench:
            v.append(f"{req.id}: cited {sid} ({did}) is outside the request's scopes and is not a matched peer benchmark")
    return v


def trace_problems(plan: Plan, known: set[str]) -> list[str]:
    """Every decision must be traceable: a structured record, with existing evidence, for each allocation,
    each candidate, the held amount and each comparison. Shared by the validator and the evaluator."""
    v: list[str] = []
    rid = plan.request_id
    decisions = plan.trace.get("decisions")
    if not isinstance(decisions, list):
        return [f"{rid}: trace has no structured decisions"]
    funds = {(d.get("scope"), d.get("ad")): d for d in decisions if d.get("decision") == "fund"}
    for a in plan.allocations:
        key = (a["scope"]["scope_id"], a["ad_variant_id"])
        d = funds.pop(key, None)
        if d is None:
            v.append(f"{rid}: allocation {key[1]}@{key[0]} has no fund decision in the trace (untraceable)")
            continue
        if abs(float(d.get("amount", -1)) - float(a["allocation_usd"])) > EPS:
            v.append(f"{rid}: trace amount {d.get('amount')} != allocation {a['allocation_usd']} for {key[1]}@{key[0]}")
        if not d.get("evidence") or not d.get("rule") or not d.get("amount_bounded_by"):
            v.append(f"{rid}: fund decision {key[1]}@{key[0]} lacks evidence, rule or amount bound")
    for key in funds:
        v.append(f"{rid}: trace funds {key[1]}@{key[0]} but the plan does not")
    cand = {(m["scope"]["scope_id"], m["ad_variant_id"]) for m in plan.decision_metrics}
    traced = {(d.get("scope"), d.get("ad")) for d in decisions if d.get("decision") in ("fund", "block", "skip")}
    for key in sorted(cand - traced):
        v.append(f"{rid}: candidate {key[1]}@{key[0]} has no decision record (untraceable)")
    for d in decisions:
        if d.get("decision") == "block" and not d.get("blockers"):
            v.append(f"{rid}: block decision for {d.get('ad')}@{d.get('scope')} names no blocker")
        for e in d.get("evidence", []) or []:
            if e not in known:
                v.append(f"{rid}: trace evidence {e} does not exist")
    if plan.unallocated > EPS and not any(d.get("decision") == "hold" for d in decisions):
        v.append(f"{rid}: {plan.unallocated} held without a hold decision in the trace (untraceable)")
    n_comp = sum(1 for d in decisions if str(d.get("decision", "")).startswith("comparison_"))
    if n_comp != len(plan.comparisons):
        v.append(f"{rid}: {len(plan.comparisons)} comparisons but {n_comp} comparison decisions in the trace")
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


def enforce(plans: Sequence[Plan], store: Store, ctx: RunContext, header: list[str], limit: int | None = 60) -> None:
    """Raise PlanViolation listing every violation across all plans (all of them when ``limit`` is None)."""
    errs = check_run(plans, store, header, header)
    known = store.known_ids()
    for p in plans:
        errs.extend(check_plan(p, store, ctx))
        errs.extend(scope_problems(p, store, ctx))
        errs.extend(trace_problems(p, known))
    if errs:
        cases = sorted({e.split(":", 1)[0] for e in errs})
        shown = errs if limit is None else errs[:limit]
        more = "" if len(shown) == len(errs) else f"\n... {len(errs) - len(shown)} more (use --report-all)"
        raise PlanViolation(f"{len(errs)} violations in {len(cases)} case(s) [{', '.join(cases)}]:\n"
                            + "\n".join(shown) + more)
