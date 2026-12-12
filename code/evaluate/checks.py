"""Independent per-case checks of a generated plan file.

The evaluator shares only ingest/normalize (data loading) with the agent. All
metrics are recomputed here from raw snapshots with a separate implementation,
so an agent bug is not silently mirrored by the checker.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any

from agent.model import Request, Store

JSON_COLS = ("allocations", "decision_metrics", "creative_recommendations", "comparisons", "evidence_refs")
TOL = 0.011


@dataclass
class CaseResult:
    """Outcome of all checks for one case."""

    case_id: str
    evidence: list[str] = field(default_factory=list)   # failures
    reasoning: list[str] = field(default_factory=list)
    decision: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)      # passing observations / steps

    @property
    def verdict(self) -> str:
        """PASS iff no dimension recorded a failure."""
        return "PASS" if not (self.evidence or self.reasoning or self.decision) else "FAIL"


def latest(snaps: list[Any], cutoff) -> Any | None:
    """Latest snapshot reported on or before ``cutoff`` (ties broken by id)."""
    vis = [s for s in snaps if s.reported_on <= cutoff]
    return max(vis, key=lambda s: (s.reported_on, s.id)) if vis else None


def recompute(store: Store, req: Request, scope_id: str, ad_id: str, exclude: list[str]) -> dict[str, Any]:
    """Recompute spend, outcomes and secondary rate for (scope, ad) at the cutoff."""
    dels = [d for d in store.deliveries_by_scope.get(scope_id, []) if d.ad == ad_id
            and (d.date is None or d.date <= req.cutoff)]
    spend = sum(d.spend for d in dels)
    outs, num, den, o_ok, s_ok = 0, 0, 0, bool(dels), bool(dels)
    out_ids, sec_ids = set(), set()
    for d in dels:
        os_ = [o for o in store.outcomes_by_delivery.get(d.id, []) if o.event == req.success_event
               and o.is_outcome and not any(re.search(p, o.definition or "") for p in exclude)]
        o = latest(os_, req.cutoff)
        if o is None or o.count is None:
            o_ok = False
        else:
            outs += o.count
            out_ids.add(o.id)
        ss = [s for s in store.secondaries_by_delivery.get(d.id, []) if s.metric == req.secondary_metric]
        s = latest(ss, req.cutoff)
        if s is None or s.numerator is None or not s.denominator:
            s_ok = False
        else:
            num += s.numerator
            den += s.denominator
            sec_ids.add(s.id)
    rate = 100.0 * num / den if s_ok and den else None
    return {"deliveries": [d.id for d in dels], "spend": spend, "outcomes": outs if o_ok else None,
            "rate": rate, "out_ids": out_ids, "sec_ids": sec_ids}


def passes(rate: float | None, op: str, limit: float) -> bool | None:
    """Evaluator's own operator application."""
    if rate is None:
        return None
    return {"<=": rate <= limit + 1e-9, ">=": rate >= limit - 1e-9, "<": rate < limit, ">": rate > limit}[op]


def primary(req: Request, m: dict[str, Any], unit_value: float | None) -> float | None:
    """Rank score (higher is better) for a recomputed candidate."""
    if m["outcomes"] is None or not m["spend"]:
        return None
    if req.objective == "minimize_cost_per_outcome":
        return -m["spend"] / m["outcomes"] if m["outcomes"] else None
    if req.objective == "maximize_outcomes":
        return m["outcomes"] / m["spend"]
    if unit_value is None:
        return None
    return (m["outcomes"] * (unit_value - (req.incentive_cost or 0)) - m["spend"]) / m["spend"]


def record_date(store: Store, sid: str):
    """Reported date of a cited record, if dated."""
    for coll in (store.outcomes, store.secondaries, store.limits, store.segments):
        if sid in coll:
            return coll[sid].reported_on
    for a in store.arms:
        if a.comparison == sid:
            return max(x.reported_on for x in store.arms_by_comparison[sid])
    return None


def check_case(row: dict[str, str], roles: dict[str, str], store: Store, patterns: dict[str, Any],
               trace: dict[str, Any] | None) -> CaseResult:
    """Run every check for one output row."""
    rid = row[roles["request_id"]]
    res = CaseResult(rid)
    req = store.requests.get(rid)
    if req is None:
        res.decision.append("case_id not in request file")
        return res
    data: dict[str, Any] = {}
    for c in JSON_COLS:
        try:
            v = json.loads(row[roles[c]])
        except json.JSONDecodeError as exc:
            res.reasoning.append(f"{c}: invalid JSON ({exc})")
            v = []
        if not isinstance(v, list) or not all(isinstance(o, dict) for o in v):
            res.reasoning.append(f"{c}: not an array of objects")
            v = []
        data[c] = v
    exclude = patterns.get("exclude_definition", [])
    allocs = data["allocations"]
    known = store.known_ids()
    cited = {r.get("source_id") for r in data["evidence_refs"]}

    # ---- Evidence
    if trace is None:
        res.evidence.append("no agent trace for this case")
    elif not any(str(s).startswith("retrieved brief=yes") for s in trace.get("steps", [])):
        res.evidence.append("trace shows the brief was not retrieved")
    else:
        res.notes.append(trace["steps"][0])
    if rid not in cited:
        res.evidence.append("request record not cited")
    if req.campaign in store.briefs and req.campaign not in cited:
        res.notes.append("brief retrieved but not cited (style note)")
    for sid in sorted(c for c in cited if c):
        if sid not in known:
            res.evidence.append(f"cited id {sid} does not exist")
            continue
        d = record_date(store, sid)
        if d is not None and d > req.cutoff:
            res.evidence.append(f"cited {sid} reported {d}, after cutoff {req.cutoff}")
        if sid in store.scopes and store.scopes[sid].request not in (rid, None):
            res.evidence.append(f"cited scope {sid} belongs to another request")

    # ---- Decision
    try:
        unalloc = float(row[roles["unallocated"]])
    except ValueError:
        unalloc = float("nan")
        res.decision.append("unallocated is not a number")
    total = sum(float(a.get("allocation_usd", 0)) for a in allocs)
    if total > req.budget + TOL:
        res.decision.append(f"allocations ${total:g} exceed budget ${req.budget:g}")
    if abs(req.budget - total - unalloc) > TOL:
        res.decision.append(f"unallocated {unalloc:g} != budget - allocations {req.budget - total:g}")
    per_scope: dict[str, float] = {}
    funded: dict[tuple[str, str], dict[str, Any]] = {}
    for a in allocs:
        sid = (a.get("scope") or {}).get("scope_id")
        aid = a.get("ad_variant_id")
        amt = float(a.get("allocation_usd", 0))
        sc = store.scopes.get(sid)
        if sc is None or sc.request != rid:
            res.decision.append(f"{aid}@{sid}: scope not part of this request")
            continue
        if not sc.eligible:
            res.decision.append(f"{aid}@{sid}: scope is ineligible")
        ad = store.ads.get(aid)
        if ad is None or not ad.is_client or ad.campaign != req.campaign:
            res.decision.append(f"{aid}: not a client ad of {req.campaign}")
        per_scope[sid] = per_scope.get(sid, 0) + amt
        m = recompute(store, req, sid, aid, exclude)
        funded[(sid, aid)] = m
        if m["outcomes"] is None:
            res.decision.append(f"{aid}@{sid}: primary outcome not settled at cutoff")
        ok = passes(m["rate"], req.secondary_operator, req.secondary_limit)
        if ok is not True:
            state = "unsettled" if ok is None else f"{m['rate']:.2f}% fails"
            res.decision.append(f"{aid}@{sid}: secondary {state} {req.secondary_operator} {req.secondary_limit:g}")
        if not (m["out_ids"] & cited) or not (m["sec_ids"] & cited):
            res.evidence.append(f"{aid}@{sid}: funded without citing its own outcome and secondary reports")
        for lim in store.limits_by_scope.get(sid, []):
            if lim.ad == aid and lim.reported_on <= req.cutoff and (lim.effective_on or lim.reported_on) <= req.cutoff \
                    and lim.max_spend is not None and amt > lim.max_spend + TOL:
                # only the latest effective limit binds; flag if it exceeds every active one
                newer = [x for x in store.limits_by_scope[sid] if x.ad == aid and x.reported_on <= req.cutoff
                         and (x.effective_on or x.reported_on) <= req.cutoff
                         and (x.effective_on or x.reported_on, x.reported_on) > (lim.effective_on or lim.reported_on, lim.reported_on)]
                inactive = any(re.search(p, lim.reason or "") for p in patterns.get("inactive_limit", []))
                if not newer and not inactive:
                    res.decision.append(f"{aid}@{sid}: ${amt:g} exceeds ad limit {lim.id} (${lim.max_spend:g})")
    for sid, amt in per_scope.items():
        cap = store.scopes[sid].max_spend
        if cap is not None and amt > cap + TOL:
            res.decision.append(f"scope {sid}: ${amt:g} exceeds cap ${cap:g}")
    # primary direction: no better passing candidate in a funded scope left without spend while room remained
    for sid in per_scope:
        cap = store.scopes[sid].max_spend
        room = (cap - per_scope[sid]) if cap is not None else float("inf")
        if min(room, unalloc) < 1:
            continue
        worst = min((primary(req, m, req.outcome_value) for (s, _), m in funded.items() if s == sid
                     and primary(req, m, req.outcome_value) is not None), default=None)
        if worst is None or req.objective == "maximize_net_value":
            continue
        for ad_id in sorted({d.ad for d in store.deliveries_by_scope.get(sid, [])}):
            if (sid, ad_id) in funded or not store.ads[ad_id].is_client:
                continue
            m = recompute(store, req, sid, ad_id, exclude)
            sc = primary(req, m, req.outcome_value)
            capped = any(x.ad == ad_id and x.reported_on <= req.cutoff for x in store.limits_by_scope.get(sid, []))
            if sc is not None and sc > worst + 1e-9 and passes(m["rate"], req.secondary_operator,
                                                                 req.secondary_limit) and not capped:
                res.decision.append(f"{sid}: better passing {ad_id} unfunded while room remained")

    # ---- Reasoning
    metrics_by_key = {((m.get("scope") or {}).get("scope_id"), m.get("ad_variant_id")): m for m in data["decision_metrics"]}
    for key, m in funded.items():
        dm = metrics_by_key.get(key)
        if dm is None:
            res.reasoning.append(f"{key[1]}@{key[0]}: no decision metric reported for a funded placement")
            continue
        if dm.get("spend_usd") is not None and abs(float(dm["spend_usd"]) - m["spend"]) > TOL:
            res.reasoning.append(f"{key[1]}@{key[0]}: reported spend {dm['spend_usd']} != {m['spend']:g}")
        if m["outcomes"] is not None and dm.get("qualifying_outcomes") not in (None, m["outcomes"]):
            res.reasoning.append(f"{key[1]}@{key[0]}: reported outcomes {dm.get('qualifying_outcomes')} != {m['outcomes']}")
        sv = (dm.get("secondary") or {}).get("value")
        if m["rate"] is not None and sv is not None and abs(float(sv) - m["rate"]) > TOL:
            res.reasoning.append(f"{key[1]}@{key[0]}: reported secondary {sv} != {m['rate']:.2f}")
        if req.objective == "minimize_cost_per_outcome" and m["outcomes"]:
            pv = (dm.get("primary") or {}).get("value")
            if pv is not None and abs(float(pv) - m["spend"] / m["outcomes"]) > TOL:
                res.reasoning.append(f"{key[1]}@{key[0]}: reported cost {pv} != {m['spend'] / m['outcomes']:.2f}")
    own_dels = {d.id for s in store.scopes_by_request.get(rid, []) for d in store.deliveries_by_scope.get(s.id, [])}
    proposed = [c for c in data["comparisons"] if c.get("status") == "proposed"]
    for c in data["comparisons"]:
        for k in ("arms", "varied", "held_fixed"):
            if not isinstance(c.get(k), list) or not all(isinstance(x, str) for x in c.get(k) or []):
                res.reasoning.append(f"comparison {c.get('comparison_id')}: '{k}' must be a list of strings")
        if c.get("status") == "analyzed":
            cid = c.get("comparison_id")
            arms = store.arms_by_comparison.get(cid)
            if not arms:
                res.reasoning.append(f"analyzed comparison {cid} does not exist")
                continue
            if not {a.delivery for a in arms} & own_dels:
                res.reasoning.append(f"{cid} does not touch this request's deliveries")
            if sorted(c.get("arms", [])) != sorted({a.arm for a in arms}):
                res.reasoning.append(f"{cid}: arms {c.get('arms')} do not match recorded arms")
            if not c.get("finding"):
                res.reasoning.append(f"{cid}: analyzed without a finding")
            if c.get("isolates_element"):
                held = " ".join(c.get("held_fixed", [])).lower()
                if not all(w in held for w in patterns.get("isolation_required", [])):
                    res.reasoning.append(f"{cid}: credits an element without holding audience/placement/offer fixed")
        elif c.get("status") == "proposed":
            if c.get("comparison_id") is not None or not c.get("decision_rule"):
                res.reasoning.append("proposed test needs a null comparison_id and a decision_rule")
            if f"{req.secondary_limit:g}" not in str(c.get("decision_rule", "")):
                res.reasoning.append("proposed test's decision rule does not state the secondary limit")
            if "estimated_cost_usd" in c:
                avail = round(req.budget - total, 2)
                if abs(float(c.get("available_for_test_usd", -1)) - avail) > TOL:
                    res.reasoning.append(f"available_for_test_usd {c.get('available_for_test_usd')} != {avail}")
                if bool(c.get("fits_budget")) != (float(c["estimated_cost_usd"]) <= avail + TOL):
                    res.reasoning.append("fits_budget inconsistent with cost and availability")
        else:
            res.reasoning.append(f"comparison status '{c.get('status')}' is not analyzed/proposed")
    for cr in data["creative_recommendations"]:
        src = cr.get("source_id")
        if src and src not in cited:
            res.reasoning.append(f"creative recommendation cites {src} without an evidence ref")
        if not cr.get("element") or not cr.get("proposed_change"):
            res.reasoning.append("creative recommendation missing element or proposed_change")
    if not allocs and req.budget > 0 and not proposed:
        res.decision.append("budget held without a proposed test")
    if not data["evidence_refs"] and not proposed:
        res.evidence.append("no evidence cited and no proposed test")
    if not row[roles["rationale"]].strip():
        res.reasoning.append("empty rationale")
    res.notes.append(f"{len(allocs)} allocation(s) totalling ${total:g}; {len(data['comparisons'])} comparison(s); "
                     f"{len(cited)} cited source(s)")
    return res
