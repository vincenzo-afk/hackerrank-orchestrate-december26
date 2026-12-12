"""Candidate scoring, budget allocation and plan assembly."""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Any, Protocol

from .compare import analyze_comparisons, find_segment_idea, propose_test
from .metrics import UNITS, Pooled, fmt_primary, meets_limit, pool, primary_value
from .model import Ad, Scope, natural_key
from .question import Terms, extract_terms
from .retrieve import Evidence, active_limits, visible_limit_texts


@dataclass
class Candidate:
    """One (scope, client ad) option for a request."""

    scope: Scope
    ad: Ad
    pooled: Pooled
    primary: float | None
    rank: float | None
    rate: float | None
    meets: bool | None
    unit_value: float | None
    cap: float | None
    limit_ids: list[str]
    indivisible: float | None
    blockers: list[str] = field(default_factory=list)

    @property
    def fundable(self) -> bool:
        """True iff no blocker prevents funding."""
        return not self.blockers


@dataclass
class Plan:
    """Validated-ready plan for one request."""

    request_id: str
    allocations: list[dict[str, Any]]
    unallocated: float
    decision_metrics: list[dict[str, Any]]
    creative_recommendations: list[dict[str, Any]]
    comparisons: list[dict[str, Any]]
    evidence_refs: list[dict[str, Any]]
    rationale: str
    trace: dict[str, Any] = field(default_factory=dict)


class Narrator(Protocol):
    """Rewrites a factual rationale draft into prose; must not change numbers."""

    def narrate(self, request_id: str, facts: str, draft: str) -> str: ...


class TemplateNarrator:
    """Deterministic narrator: returns the draft unchanged."""

    def narrate(self, request_id: str, facts: str, draft: str) -> str:
        """Return ``draft`` as-is."""
        return draft


def _unit_value(ev: Evidence, terms: Terms, ad_id: str, limit_texts: list[tuple[str, str]],
                patterns: dict[str, Any]) -> tuple[float | None, str | None]:
    if ad_id in terms.unit_values:
        return terms.unit_values[ad_id], ev.request.id
    for lid, text in limit_texts:
        for pat in patterns.get("unit_value_terms", []):
            m = re.search(pat, text)
            if m:
                return float(m.group(1)), lid
    if ev.request.outcome_value is not None:
        return ev.request.outcome_value, ev.request.id
    return None, None


def build_candidates(ev: Evidence, terms: Terms, patterns: dict[str, Any]) -> list[Candidate]:
    """Score every (own scope, client ad) pair with delivery evidence at the cutoff."""
    req, store = ev.request, ev.store
    exclude = patterns.get("exclude_definition", [])
    inactive = patterns.get("inactive_limit", [])
    out: list[Candidate] = []
    for scope in ev.scopes:
        by_ad: dict[str, list] = {}
        for d in ev.deliveries.get(scope.id, []):
            by_ad.setdefault(d.ad, []).append(d)
        for ad_id in sorted(by_ad, key=natural_key):
            ad = store.ads[ad_id]
            p = pool(store, req, by_ad[ad_id], exclude)
            lims = active_limits(store, scope.id, ad_id, req.cutoff, inactive)
            lim_texts = [(lim.id, lim.reason or "") for lim in lims]
            uv, _ = (_unit_value(ev, terms, ad_id, lim_texts, patterns)
                     if req.objective == "maximize_net_value" else (None, None))
            pv, rank = primary_value(req.objective, p, uv, req.incentive_cost)
            rate = p.rate
            ok = meets_limit(rate, req.secondary_operator, req.secondary_limit)
            cap = scope.max_spend
            indivisible = None
            for lim in lims:
                lcap = lim.max_spend
                if lcap is None and lim.capacity is not None and pv is not None \
                        and req.objective == "minimize_cost_per_outcome":
                    lcap = lim.capacity * pv
                if lcap is not None:
                    cap = lcap if cap is None else min(cap, lcap)
                for pat in patterns.get("indivisible_block", []):
                    m = re.search(pat, lim.reason or "")
                    if m:
                        indivisible = float(m.group(1))
            c = Candidate(scope, ad, p, pv, rank, rate, ok, uv, cap, [lim.id for lim in lims], indivisible)
            if not scope.eligible:
                c.blockers.append("scope not eligible")
            if not ad.is_client or ad.campaign != req.campaign:
                c.blockers.append("not a client ad of this campaign")
            if p.outcome_status != "confirmed":
                c.blockers.append(f"qualifying outcome {p.outcome_status}")
            elif pv is None or rank is None:
                c.blockers.append("primary metric undefined")
            if p.sec_status != "confirmed":
                c.blockers.append(f"secondary {p.sec_status}")
            elif ok is False:
                c.blockers.append("secondary misses limit")
            if cap is not None and cap <= 0:
                c.blockers.append("no spend room")
            out.append(c)
    return out


def allocate(cands: list[Candidate], budget: float) -> list[tuple[Candidate, int]]:
    """Greedy whole-dollar fill of the best-ranked fundable candidates under all caps."""
    ranked = sorted((c for c in cands if c.fundable),
                    key=lambda c: (-(c.rank or 0.0), natural_key(c.ad.id), natural_key(c.scope.id)))
    left = budget
    scope_used: dict[str, float] = {}
    out: list[tuple[Candidate, int]] = []
    for c in ranked:
        room = left
        if c.scope.max_spend is not None:
            room = min(room, c.scope.max_spend - scope_used.get(c.scope.id, 0.0))
        if c.cap is not None:
            room = min(room, c.cap)
        amt = math.floor(room + 1e-9)
        if c.indivisible is not None:
            amt = int(c.indivisible) if room + 1e-9 >= c.indivisible else 0
        if amt <= 0:
            continue
        out.append((c, amt))
        left -= amt
        scope_used[c.scope.id] = scope_used.get(c.scope.id, 0.0) + amt
    return out


def metric_entry(c: Candidate, ev: Evidence) -> dict[str, Any]:
    """decision_metrics_json entry for one candidate."""
    req = ev.request
    return {
        "ad_variant_id": c.ad.id, "scope": {"scope_id": c.scope.id},
        "primary": {"name": req.objective_label or req.objective,
                    "value": None if c.primary is None else round(c.primary, 2),
                    "unit": UNITS[req.objective], "status": c.pooled.outcome_status},
        "secondary": {"name": req.secondary_metric,
                      "value": None if c.rate is None else round(c.rate, 2),
                      "unit": "percent", "status": c.pooled.sec_status,
                      "operator": req.secondary_operator, "limit": req.secondary_limit, "meets_limit": c.meets},
        "spend_usd": c.pooled.spend, "qualifying_outcomes": c.pooled.outcomes,
        "secondary_counts": {"numerator": c.pooled.sec_num, "denominator": c.pooled.sec_den},
        "fundable": c.fundable, "blockers": c.blockers,
    }


def _refs_for(c: Candidate, ev: Evidence) -> list[dict[str, str]]:
    req, store = ev.request, ev.store
    refs = []
    for rid in c.pooled.outcome_ids:
        o = store.outcomes[rid]
        refs.append({"source_id": rid, "detail": f"{c.ad.id} in {c.scope.id}: {o.count if o.count is not None else 'pending'} "
                     f"{o.event} reported {o.reported_on}" + (f", settles {o.settles_on}" if o.settles_on else "")})
    for rid, definition in c.pooled.excluded:
        refs.append({"source_id": rid, "detail": f"Excluded from ranking: measurement definition '{definition[:90]}'"})
    for rid in c.pooled.sec_ids:
        s = store.secondaries[rid]
        val = f"{s.numerator}/{s.denominator}" if s.numerator is not None else f"pending (settles {s.settles_on})"
        refs.append({"source_id": rid, "detail": f"{c.ad.id} in {c.scope.id}: {req.secondary_metric} {val}"})
    for lid in c.limit_ids:
        lim = store.limits[lid]
        refs.append({"source_id": lid, "detail": f"{c.ad.id} in {c.scope.id} capped at ${lim.max_spend:g}: {(lim.reason or '')[:90]}"
                     if lim.max_spend is not None else f"{c.ad.id} capacity {lim.capacity}"})
    return refs


def _dedupe(refs: list[dict[str, str]]) -> list[dict[str, str]]:
    seen, out = set(), []
    for r in refs:
        if r["source_id"] not in seen:
            seen.add(r["source_id"])
            out.append(r)
    return out


def plan_request(ev: Evidence, patterns: dict[str, Any], narrator: Narrator | None = None) -> Plan:
    """Retrieve-score-compare-allocate for one request; returns an unvalidated Plan."""
    narrator = narrator or TemplateNarrator()
    req, store = ev.request, ev.store
    limit_texts = visible_limit_texts(store, [s.id for s in ev.scopes], req.cutoff)
    known_ads = sorted({d.ad for ds in ev.deliveries.values() for d in ds}, key=natural_key)
    terms = extract_terms(req.question, req.id, limit_texts, patterns, known_ads, req.cutoff)
    cands = build_candidates(ev, terms, patterns)
    picks = allocate(cands, req.budget)
    allocated = sum(a for _, a in picks)
    unallocated = round(req.budget - allocated, 2)

    allocations = [{"ad_variant_id": c.ad.id, "scope": {"scope_id": c.scope.id}, "allocation_usd": a}
                   for c, a in picks]
    funded_keys = {(c.scope.id, c.ad.id) for c, _ in picks}
    ordered = sorted(cands, key=lambda c: ((c.scope.id, c.ad.id) not in funded_keys,
                                           not c.scope.eligible, natural_key(c.scope.id), natural_key(c.ad.id)))
    metrics = [metric_entry(c, ev) for c in ordered]

    refs: list[dict[str, str]] = [{"source_id": req.id, "detail": (
        f"Budget ${req.budget:g}; objective {req.objective_label}; {req.secondary_metric} {req.secondary_operator} "
        f"{req.secondary_limit:g}%; evidence cutoff {req.cutoff}")}]
    if ev.brief:
        refs.append({"source_id": ev.brief.id, "detail": "Campaign brief: goal, qualifying outcome and budget"})
    for s in ev.scopes:
        refs.append({"source_id": s.id, "detail": f"{s.label()}: eligible={s.eligible}, cap="
                     f"{'none' if s.max_spend is None else '$%g' % s.max_spend}"})
    for c in ordered:
        refs.extend(_refs_for(c, ev))

    comps, comp_refs = analyze_comparisons(ev, patterns)
    refs.extend(comp_refs)

    funded_ads = [c.ad.id for c, _ in picks]
    idea_ads = funded_ads or [c.ad.id for c in cands if c.scope.eligible]
    idea = find_segment_idea(ev, idea_ads) if (terms.wants_creative or terms.wants_test) else None
    creatives: list[dict[str, Any]] = []
    if idea:
        creatives.append({
            "ad_variant_id": idea.ad_id, "element": "video opening", "reference": idea.reference,
            "proposed_change": f"Open with the {idea.reference} segment, which drew {idea.best_clicks} CTA clicks on "
                               f"{idea.best_starts} playbacks ({idea.best_rate:.2f} per 100) versus "
                               f"{idea.opening_rate:.2f} per 100 in the current opening.",
            "reason": "Segment engagement suggests the later scene gives a clearer next step; judge the cut on "
                      "qualifying outcomes and the secondary limit, not clicks.",
            "source_id": idea.segment_id})
        refs.append({"source_id": idea.segment_id, "detail": f"{idea.reference}: {idea.best_rate:.2f} CTA clicks per 100 playbacks"})
        refs.append({"source_id": idea.opening_id, "detail": f"Opening segment: {idea.opening_rate:.2f} CTA clicks per 100 playbacks"})
    elif terms.wants_creative:
        for c, _ in picks[:2]:
            line = re.split(r"(?<=[.!?])\s", (c.ad.copy or "").strip())[0][:160]
            if line:
                creatives.append({"ad_variant_id": c.ad.id, "element": "ad copy", "reference": line,
                                  "proposed_change": f"Keep the line \"{line}\" and the current CTA{(' ' + repr(c.ad.cta)) if c.ad.cta else ''}; "
                                                     f"it is attached to the funded result.",
                                  "source_id": c.ad.id})
                refs.append({"source_id": c.ad.id, "detail": f"Ad copy and CTA for {c.ad.id}"})

    blocked_better = [c for c in cands if not c.fundable and c.scope.eligible and c.ad.is_client
                      and any(b.startswith(("secondary pending", "qualifying outcome pending")) for b in c.blockers)]
    need_test = terms.wants_test or idea is not None or (not picks and req.budget > 0)
    if need_test:
        base = funded_ads[0] if funded_ads else (blocked_better[0].ad.id if blocked_better else
                                                 (cands[0].ad.id if cands else None))
        alt = next((c.ad.id for c in blocked_better if c.ad.id != base), None)
        label = picks[0][0].scope.label() if picks else (ev.scopes[0].label() if ev.scopes else "current audience")
        proposal = propose_test(ev, terms, base, alt, allocated, idea, label)
        comps.append(proposal)
        for key in ("per_arm_cost", "setup_fee", "test_start", "per_arm_needed"):
            sid = terms.sources.get(key)
            if sid:
                refs.append({"source_id": sid, "detail": f"Test term '{key}' taken from this record"})

    # rationale draft (facts only)
    bits = []
    for c, a in picks:
        bits.append(f"Fund {c.ad.id} in {c.scope.label()} with ${a} ({fmt_primary(req.objective, c.primary)}, "
                    f"{req.secondary_metric} {c.rate:.2f}% vs {req.secondary_operator} {req.secondary_limit:g}%).")
    skipped = [c for c in cands if not c.fundable and c.scope.eligible][:3]
    for c in skipped:
        bits.append(f"Not {c.ad.id} in {c.scope.label()}: {', '.join(c.blockers)}.")
    if not picks:
        bits.append("No eligible ad has settled results that meet the limit, so spend is held.")
    if unallocated > 0:
        bits.append(f"${unallocated:g} stays unallocated because caps or evidence do not support more spend.")
    if any(x["status"] == "proposed" for x in comps):
        bits.append("A follow-up test is proposed; its cost is not deducted from the rollout.")
    draft = " ".join(bits)
    facts = "\n".join(bits)
    rationale = narrator.narrate(req.id, facts, draft)

    trace = {
        "request_id": req.id,
        "steps": ev.log + [
            f"terms: per_arm_cost={terms.per_arm_cost} fee={terms.setup_fee} wants_test={terms.wants_test} "
            f"wants_creative={terms.wants_creative} unit_values={terms.unit_values}",
            f"candidates={len(cands)} fundable={sum(c.fundable for c in cands)}",
            *[f"candidate {c.ad.id}@{c.scope.id}: primary={c.primary} rank={c.rank} rate={c.rate} "
              f"cap={c.cap} blockers={c.blockers}" for c in ordered],
            f"allocations={[(c.ad.id, c.scope.id, a) for c, a in picks]} unallocated={unallocated}",
            f"comparisons analyzed={[x['comparison_id'] for x in comps if x['status'] == 'analyzed']} "
            f"proposed={sum(x['status'] == 'proposed' for x in comps)}",
        ],
    }
    return Plan(req.id, allocations, unallocated, metrics, creatives, comps, _dedupe(refs), rationale, trace)
