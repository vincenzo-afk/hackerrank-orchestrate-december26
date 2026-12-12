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

from agent.config import Config
from agent.emit import decode_row
from agent.metrics import PRIMARY_UNIT
from agent.model import Request, Store
from agent.vocab import Cap, CapKind, MetricKind, Op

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
    """Latest snapshot reported on or before ``cutoff`` (ties broken by source order)."""
    vis = [s for s in snaps if s.reported_on <= cutoff]
    return max(vis, key=lambda s: (s.reported_on, s.order)) if vis else None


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
        if o is None or o.count is None or (o.settles_on is not None and o.settles_on > req.cutoff) \
                or o.status not in (None, "confirmed"):
            o_ok = False
        else:
            outs += o.count
            out_ids.add(o.id)
        ss = [s for s in store.secondaries_by_delivery.get(d.id, []) if s.metric == req.secondary_metric]
        s = latest(ss, req.cutoff)
        if s is None or s.numerator is None or not s.denominator \
                or (s.settles_on is not None and s.settles_on > req.cutoff) or s.status not in (None, "confirmed"):
            s_ok = False
        else:
            num += s.numerator
            den += s.denominator
            sec_ids.add(s.id)
    rate = 100.0 * num / den if s_ok and den else None
    return {"deliveries": [d.id for d in dels], "spend": spend, "outcomes": outs if o_ok else None,
            "rate": rate, "out_ids": out_ids, "sec_ids": sec_ids}


def passes(rate: float | None, op: Op, limit: float) -> bool | None:
    """Evaluator's own operator application."""
    if rate is None:
        return None
    return {Op.LE: rate <= limit + 1e-9, Op.GE: rate >= limit - 1e-9, Op.LT: rate < limit, Op.GT: rate > limit}[op]


def cap_breach(cap: Cap, amount: float) -> str | None:
    """Evaluator's own cap-kind rule: zero, indivisible (all or nothing), amount, uncapped."""
    if cap.kind is CapKind.ZERO and amount > 0:
        return "zero cap (do not fund)"
    if cap.kind is CapKind.INDIVISIBLE and amount > 0 and abs(amount - (cap.amount or 0)) > TOL:
        return f"indivisible ${cap.amount:g} must be funded whole"
    if cap.kind is CapKind.AMOUNT and amount > (cap.amount or 0) + TOL:
        return f"exceeds ${cap.amount:g}"
    return None


def primary(req: Request, m: dict[str, Any], unit_value: float | None) -> float | None:
    """Rank score (higher is better) for a recomputed candidate."""
    if m["outcomes"] is None or not m["spend"]:
        return None
    if req.objective_kind is MetricKind.COST:
        return -m["spend"] / m["outcomes"] if m["outcomes"] else None
    if req.objective_kind is MetricKind.COUNT:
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


def check_case(row: dict[str, str], cfg: Config, store: Store, trace: dict[str, Any] | None) -> CaseResult:
    """Run every check for one output row (decoded from the configured output form)."""
    roles = dict(cfg.output_columns)
    patterns = cfg.patterns
    rid = row[roles["request_id"]]
    res = CaseResult(rid)
    req = store.requests.get(rid)
    if req is None:
        res.decision.append("case_id not in request file")
        return res
    data: dict[str, Any] = {}
    try:
        decoded = decode_row(row, cfg, PRIMARY_UNIT[req.objective_kind])
    except (ValueError, KeyError) as exc:
        res.reasoning.append(f"row does not decode under the output contract ({exc})")
        decoded = {c: [] for c in JSON_COLS} | {"unallocated": float("nan")}
    for c in JSON_COLS:
        v = decoded[c]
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
    elif req.campaign in store.briefs and trace.get("brief_found") is not True:
        res.evidence.append("trace shows the brief was not retrieved")
    else:
        res.notes.append(f"brief_found={trace.get('brief_found')} scopes={trace.get('scopes')}")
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
    unalloc = float(decoded["unallocated"])
    if unalloc != unalloc:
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
        ok = passes(m["rate"], req.secondary_op, req.secondary_limit)
        if ok is not True:
            state = "unsettled" if ok is None else f"{m['rate']:.2f}% fails"
            res.decision.append(f"{aid}@{sid}: secondary {state} {req.secondary_op.value} {req.secondary_limit:g}")
        if not (m["out_ids"] & cited) or not (m["sec_ids"] & cited):
            res.evidence.append(f"{aid}@{sid}: funded without citing its own outcome and secondary reports")
        live = [x for x in store.limits_by_scope.get(sid, []) if x.ad == aid and x.reported_on <= req.cutoff
                and (x.effective_on or x.reported_on) <= req.cutoff and x.cap.kind is not CapKind.INACTIVE]
        if live:
            newest = max((x.effective_on or x.reported_on, x.reported_on) for x in live)
            for lim in live:
                if (lim.effective_on or lim.reported_on, lim.reported_on) == newest:
                    why = cap_breach(lim.cap, amt)
                    if why:
                        res.decision.append(f"{aid}@{sid}: ${amt:g} breaks ad limit {lim.id}: {why}")
    for sid, amt in per_scope.items():
        why = cap_breach(store.scopes[sid].cap, amt)
        if why:
            res.decision.append(f"scope {sid}: ${amt:g} breaks scope cap: {why}")
    # primary direction: no better passing candidate in a funded scope left without spend while room remained
    for sid in per_scope:
        room = store.scopes[sid].cap.room() - per_scope[sid]
        if min(room, unalloc) < 1:
            continue
        worst = min((primary(req, m, req.outcome_value) for (s, _), m in funded.items() if s == sid
                     and primary(req, m, req.outcome_value) is not None), default=None)
        if worst is None or req.objective_kind is MetricKind.VALUE:
            continue
        for ad_id in dict.fromkeys(d.ad for d in store.deliveries_by_scope.get(sid, [])):
            if (sid, ad_id) in funded or not store.ads[ad_id].is_client:
                continue
            m = recompute(store, req, sid, ad_id, exclude)
            sc = primary(req, m, req.outcome_value)
            capped = any(x.ad == ad_id and x.reported_on <= req.cutoff for x in store.limits_by_scope.get(sid, []))
            if sc is not None and sc > worst + 1e-9 and passes(m["rate"], req.secondary_op,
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
        if req.objective_kind is MetricKind.COST and m["outcomes"]:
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
    if not decoded.get("rationale", row[roles["rationale"]]).strip():
        res.reasoning.append("empty rationale")
    res.notes.append(f"{len(allocs)} allocation(s) totalling ${total:g}; {len(data['comparisons'])} comparison(s); "
                     f"{len(cited)} cited source(s)")
    return res
