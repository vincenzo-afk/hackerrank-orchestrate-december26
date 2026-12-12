"""Candidate scoring, budget allocation and plan assembly."""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Protocol

from .benchmark import benchmark_ref, peer_benchmarks
from . import experiment_stats
from .compare import analyze_comparisons, find_segment_idea, propose_test
from .creative import brief_entry, gather, make_brief, recommend
from .vision import VisionClient, usable
from .context import RunContext
from .metrics import Pooled, worst_status, effective_kind, primary_unit, fmt_primary, meets_limit, pool, primary_value
from .model import Ad, Scope, by_order
from .question import Terms, extract_terms
from .retrieve import Evidence, active_limits, visible_limit_texts
from .vocab import CapKind, MetricKind, Op


class Blocker(str, Enum):
    """Why a candidate cannot be funded (values are the trace/rationale wording)."""

    SCOPE_INELIGIBLE = "scope not eligible"
    NOT_CLIENT_AD = "not a client ad of this campaign"
    OUTCOME_PENDING = "qualifying outcome pending"
    OUTCOME_UNAVAILABLE = "qualifying outcome unavailable"
    PRIMARY_UNDEFINED = "primary metric undefined"
    SECONDARY_PENDING = "secondary pending"
    SECONDARY_UNAVAILABLE = "secondary unavailable"
    SECONDARY_MISSES = "secondary misses limit"
    NO_ROOM = "no spend room"
    TOO_FEW_OUTCOMES = "fewer confirmed outcomes than constraints.min_outcomes"
    VALUE_NOT_POSITIVE = "net value per $ at or below policy.min_net_value_per_usd"
    EXTRA_SECONDARY = "an additional secondary limit (constraints.secondary_limit) is missed or not confirmed"


OUTCOME_BLOCKER = {"pending": Blocker.OUTCOME_PENDING, "unavailable": Blocker.OUTCOME_UNAVAILABLE}
SECONDARY_BLOCKER = {"pending": Blocker.SECONDARY_PENDING, "unavailable": Blocker.SECONDARY_UNAVAILABLE}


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
    blockers: list[Blocker] = field(default_factory=list)
    extra_limits: list[dict[str, Any]] = field(default_factory=list)  # constraints.secondary_limit results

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
    primary_unit: str = "money"  # unit family of primary values (money | count)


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
                return float(m.group("value")), lid
    if ev.request.outcome_value is not None:
        return ev.request.outcome_value, ev.request.id
    return None, None


def build_candidates(ev: Evidence, terms: Terms, ctx: RunContext) -> list[Candidate]:
    """Score every (own scope, ad) pair with delivery evidence at the cutoff (source order)."""
    req, store = ev.request, ev.store
    out: list[Candidate] = []
    for scope in ev.scopes:
        by_ad: dict[str, list] = {}
        for d in ev.deliveries.get(scope.id, []):
            by_ad.setdefault(d.ad, []).append(d)
        for ad in by_order(store.ads[a] for a in by_ad):
            p = pool(store, req, by_ad[ad.id], ctx.exclude, ctx.rules, ctx.grains)
            lims = active_limits(store, scope.id, ad.id, req.cutoff)
            lim_texts = [(lim.id, lim.reason or "") for lim in lims]
            uv, _ = (_unit_value(ev, terms, ad.id, lim_texts, ctx.patterns)
                     if req.objective_kind in (MetricKind.VALUE, MetricKind.RATIO) else (None, None))
            pv, rank = primary_value(req.objective_kind, p, uv, req.incentive_cost, ctx.metric_spec(req.objective))
            rate = p.rate
            ok = meets_limit(rate, req.secondary_op, req.secondary_limit)
            caps = [scope.cap] + [lim.cap for lim in lims]
            room = min(c.room() for c in caps)
            indivisible = next((c.amount for c in reversed(caps) if c.kind is CapKind.INDIVISIBLE), None)
            c = Candidate(scope, ad, p, pv, rank, rate, ok, uv, None if math.isinf(room) else room,
                          [lim.id for lim in lims], indivisible)
            if not scope.eligible:
                c.blockers.append(Blocker.SCOPE_INELIGIBLE)
            if not ad.is_client or ad.campaign != req.campaign:
                c.blockers.append(Blocker.NOT_CLIENT_AD)
            if p.outcome_status != "confirmed":
                c.blockers.append(OUTCOME_BLOCKER[p.outcome_status])
            elif pv is None or rank is None:
                c.blockers.append(Blocker.PRIMARY_UNDEFINED)
            elif effective_kind(req.objective_kind, ctx.metric_spec(req.objective)) is MetricKind.VALUE \
                    and rank <= float(ctx.policy.get("min_net_value_per_usd", 0.0)):
                c.blockers.append(Blocker.VALUE_NOT_POSITIVE)
            if p.sec_status != "confirmed":
                c.blockers.append(SECONDARY_BLOCKER[p.sec_status])
            elif ok is False:
                c.blockers.append(Blocker.SECONDARY_MISSES)
            if room <= 0:
                c.blockers.append(Blocker.NO_ROOM)
            for con in ctx.constraints_for(req.id, "min_outcomes"):
                if p.outcome_status == "confirmed" and (p.outcomes or 0) < int(con["n"]):
                    c.blockers.append(Blocker.TOO_FEW_OUTCOMES)
            for con in ctx.constraints_for(req.id, "secondary_limit"):
                res = extra_limit(store, req, by_ad[ad.id], con, ctx)
                c.extra_limits.append(res)
                if not res["meets"] and Blocker.EXTRA_SECONDARY not in c.blockers:
                    c.blockers.append(Blocker.EXTRA_SECONDARY)
            out.append(c)
    return out


def tie_key(c: Candidate, ctx: RunContext | None) -> tuple[Any, ...]:
    """Deterministic order among candidates with an equal rank score (declared policy.tie_break).

    source_order: the ad's, then the scope's position in its source file (default);
    id_order: the ad id, then the scope id (independent of file order).
    """
    if ctx is not None and ctx.policy.get("tie_break") == "id_order":
        return (c.ad.id, c.scope.id)
    return (c.ad.order, c.scope.order)


def tie_groups(cands: list[Candidate], ctx: RunContext | None) -> list[list[Candidate]]:
    """Fundable candidates sharing an exact rank score, each group in tie-break order."""
    groups: dict[float, list[Candidate]] = {}
    for c in cands:
        if c.fundable and c.rank is not None:
            groups.setdefault(c.rank, []).append(c)
    return [sorted(g, key=lambda c: tie_key(c, ctx)) for _, g in sorted(groups.items(), key=lambda kv: -kv[0])
            if len(g) > 1]


def extra_limit(store: Any, req: Any, dels: list, con: dict[str, Any], ctx: RunContext) -> dict[str, Any]:
    """Pooled rate of an additional secondary metric for one candidate; pending or missing never passes."""
    from .retrieve import secondary_state
    states = [secondary_state(store, d.id, con["metric"], req.cutoff, ctx.rules, ctx.grains[1]) for d in dels]
    ids = [i for s in states if s.report_id for i in (s.report_ids or (s.report_id,))]
    status = worst_status([s.status for s in states]) if states else ctx.rules["no_snapshot"]
    num = sum(s.numerator or 0 for s in states)
    den = sum(s.denominator or 0 for s in states)
    rate = 100.0 * num / den if status == "confirmed" and den else None
    meets = rate is not None and Op(con["op"]).holds(rate, float(con["limit"]))
    return {"metric": con["metric"], "op": con["op"], "limit": float(con["limit"]), "status": status,
            "rate": None if rate is None else round(rate, 4), "meets": meets, "evidence": ids}


def _greedy(ranked: list[Candidate], budget: float, step: float, floor: float, exclusive: list[set[str]],
            banned: set[str], notes: dict[tuple[str, str], str]) -> list[tuple[Candidate, float, str]]:
    left = budget
    scope_used: dict[str, float] = {}
    funded_ads: set[str] = set()
    out: list[tuple[Candidate, float, str]] = []
    for c in ranked:
        key = (c.scope.id, c.ad.id)
        if c.ad.id in banned:
            notes[key] = "constraint requires: a needed ad is not funded"
            continue
        group = next((g for g in exclusive if c.ad.id in g and (g - {c.ad.id}) & funded_ads), None)
        if group:
            notes[key] = f"constraint exclusive: {sorted((group - {c.ad.id}) & funded_ads)[0]} already funded"
            continue
        limits = {"budget": left, "scope cap": c.scope.cap.room() - scope_used.get(c.scope.id, 0.0)}
        if c.cap is not None:
            limits["ad limit"] = c.cap
        bound = min(limits, key=lambda k: (limits[k], list(limits).index(k)))
        room = limits[bound]
        amt: float = math.floor(room / step + 1e-9) * step
        why = bound if amt + step > room + 1e-9 else "step"
        if c.indivisible is not None:
            amt, why = (c.indivisible, "indivisible amount") if room + 1e-9 >= c.indivisible else (0, bound)
        if 0 < amt < floor - 1e-9:
            notes[key] = f"constraint min_spend: room {amt:g} is below the floor {floor:g}"
            continue
        if amt == int(amt):
            amt = int(amt)
        if amt <= 0:
            notes[key] = f"no room left ({bound})"
            continue
        out.append((c, amt, why))
        funded_ads.add(c.ad.id)
        left -= amt
        scope_used[c.scope.id] = scope_used.get(c.scope.id, 0.0) + amt
    return out


def allocate(cands: list[Candidate], budget: float, step: float = 1.0, ctx: RunContext | None = None,
             request_id: str = "", notes: dict[tuple[str, str], str] | None = None) -> list[tuple[Candidate, float]]:
    """Greedy fill, in multiples of ``step``, of the best-ranked fundable candidates under all caps.

    Ties in rank are broken by source order (ad, then scope). An indivisible cap
    receives exactly its amount or nothing. Declared constraints apply: a
    ``min_spend`` floor (fund at least the floor or nothing), ``exclusive``
    groups (at most one member funded) and ``requires`` (an ad is dropped, and
    the fill redone, until every funded ad's requirements are funded).
    ``notes`` receives, per skipped (scope, ad), the reason it got nothing.
    """
    return [(c, a) for c, a, _ in allocate_explained(cands, budget, step, ctx, request_id, notes)]


def allocate_explained(cands: list[Candidate], budget: float, step: float = 1.0, ctx: RunContext | None = None,
                       request_id: str = "", notes: dict[tuple[str, str], str] | None = None,
                       cost_kind: bool = False) -> list[tuple[Candidate, float, str]]:
    """:func:`allocate` plus, per allocation, what bounded its amount (budget, scope cap, ad limit, step, ...)."""
    notes = {} if notes is None else notes
    ranked = sorted((c for c in cands if c.fundable),
                    key=lambda c: (-(c.rank or 0.0), *tie_key(c, ctx)))
    floor = max([float(c["amount"]) for c in ctx.constraints_for(request_id, "min_spend")] if ctx else [0.0],
                default=0.0)
    exclusive = [set(c["members"]) for c in ctx.constraints_for(request_id, "exclusive")] if ctx else []
    requires = [(c["ad"], set(c["needs"])) for c in ctx.constraints_for(request_id, "requires")] if ctx else []
    banned: set[str] = set()
    while True:
        out = _greedy(ranked, budget, step, floor, exclusive, banned, notes)
        funded = {c.ad.id for c, _, _ in out}
        newly = {ad for ad, needs in requires if ad in funded and not needs <= funded}
        if not newly:
            break
        banned |= newly
    limit = int(ctx.policy.get("exhaustive_max_candidates", 0)) if ctx else 0
    if any(c.indivisible is not None for c in ranked) and 0 < len(ranked) <= limit:
        out = _best_ordering(ranked, out, budget, step, floor, exclusive, requires, cost_kind, notes)
    return out


def _yield(out: list[tuple[Candidate, float, str]], cost_kind: bool) -> float:
    """Expected primary yield: outcomes bought (amount / cost) for cost metrics, else amount x per-$ score."""
    return sum(a * ((1.0 / c.primary if c.primary else 0.0) if cost_kind else (c.rank or 0.0)) for c, a, _ in out)


def _best_ordering(ranked, greedy_out, budget, step, floor, exclusive, requires, cost_kind, notes):  # noqa: ANN001
    """Indivisible caps make the fill a 0/1 knapsack: try every ordered subset (small n) with the same capped
    fill and constraints; keep the greedy result unless another strictly yields more."""
    import itertools
    best, best_y = greedy_out, _yield(greedy_out, cost_kind)
    for k in range(1, len(ranked) + 1):
        for perm in itertools.permutations(ranked, k):
            out = _greedy(list(perm), budget, step, floor, exclusive, set(), {})
            funded = {c.ad.id for c, _, _ in out}
            if any(ad in funded and not needs <= funded for ad, needs in requires):
                continue
            y = _yield(out, cost_kind)
            if y > best_y + 1e-9:
                best, best_y = out, y
    if best is not greedy_out:
        chosen = {(c.scope.id, c.ad.id) for c, _, _ in best}
        for c in ranked:
            if (c.scope.id, c.ad.id) not in chosen:
                notes[(c.scope.id, c.ad.id)] = ("indivisible caps: a different combination yields more primary "
                                                "outcomes within the budget")
        best = [(c, a, "indivisible amount" if c.indivisible is not None else w) for c, a, w in best]
    return best


def metric_entry(c: Candidate, ev: Evidence, spec: dict | None = None,
                 zero_status: str = "unavailable") -> dict[str, Any]:
    """decision_metrics entry for one candidate, in internal keys, words and units.

    A settled outcome count whose primary value is undefined (e.g. cost per outcome with zero
    outcomes: a zero denominator) is reported with ``status_rule.zero_denominator``, never as
    confirmed with a null value."""
    req = ev.request
    p_status = c.pooled.outcome_status
    if p_status == "confirmed" and c.primary is None:
        p_status = zero_status
    return {
        "ad_variant_id": c.ad.id, "scope": {"scope_id": c.scope.id},
        "primary": {"name": req.objective,
                    "value": None if c.primary is None else round(c.primary, 2),
                    "unit": primary_unit(req.objective_kind, spec), "status": p_status},
        "secondary": {"name": req.secondary_metric,
                      "value": None if c.rate is None else round(c.rate, 2),
                      "unit": "rate", "status": c.pooled.sec_status,
                      "operator": req.secondary_op.value, "limit": req.secondary_limit, "meets_limit": c.meets},
        "spend_usd": c.pooled.spend, "qualifying_outcomes": c.pooled.outcomes,
        "secondary_counts": {"numerator": c.pooled.sec_num, "denominator": c.pooled.sec_den},
        "fundable": c.fundable, "blockers": [b.value for b in c.blockers],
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
        refs.append({"source_id": lid, "detail": f"{c.ad.id} in {c.scope.id} capped at ${lim.cap.amount:g}: {(lim.reason or '')[:90]}"
                     if lim.cap.amount is not None else f"{c.ad.id} in {c.scope.id}: {lim.cap.kind.value} limit"})
    return refs


def _dedupe(refs: list[dict[str, str]]) -> list[dict[str, str]]:
    seen, out = set(), []
    for r in refs:
        if r["source_id"] not in seen:
            seen.add(r["source_id"])
            out.append(r)
    return out


def plan_request(ev: Evidence, ctx: RunContext, narrator: Narrator | None = None,
                 vision: VisionClient | None = None) -> Plan:
    """Retrieve-score-compare-allocate for one request; returns an unvalidated Plan (internal form)."""
    narrator = narrator or TemplateNarrator()
    req, store, patterns = ev.request, ev.store, ctx.patterns
    limit_texts = visible_limit_texts(store, [s.id for s in ev.scopes], req.cutoff)
    known_ads = [d.ad for ds in ev.deliveries.values() for d in ds]
    terms = extract_terms(req.question, req.id, limit_texts, patterns, known_ads, req.cutoff)
    cands = build_candidates(ev, terms, ctx)
    skip_notes: dict[tuple[str, str], str] = {}
    explained = allocate_explained(cands, req.budget, ctx.allocation_step, ctx, req.id, skip_notes,
                                   effective_kind(req.objective_kind, ctx.metric_spec(req.objective)) is MetricKind.COST)
    picks = [(c, a) for c, a, _ in explained]
    allocated = sum(a for _, a in picks)
    unallocated = round(req.budget - allocated, 2)

    allocations = [{"ad_variant_id": c.ad.id, "scope": {"scope_id": c.scope.id}, "allocation_usd": a}
                   for c, a in picks]
    funded_keys = {(c.scope.id, c.ad.id) for c, _ in picks}
    ordered = sorted(cands, key=lambda c: ((c.scope.id, c.ad.id) not in funded_keys,
                                           not c.scope.eligible, c.scope.order, c.ad.order))
    metrics = [metric_entry(c, ev, ctx.metric_spec(req.objective), ctx.rules["zero_denominator"]) for c in ordered]

    refs: list[dict[str, str]] = [{"source_id": req.id, "detail": (
        f"Budget ${req.budget:g}; objective {req.objective}; {req.secondary_metric} {ctx.op(req.secondary_op)} "
        f"{req.secondary_limit:g}%; evidence cutoff {req.cutoff}")}]
    if ev.brief:
        refs.append({"source_id": ev.brief.id, "detail": "Campaign brief: goal, qualifying outcome and budget"})
    for s in ev.scopes:
        refs.append({"source_id": s.id, "detail": f"{s.label()}: eligible={s.eligible}, cap="
                     f"{'none' if s.cap.amount is None else '$%g' % s.cap.amount}"})
    for c in ordered:
        refs.extend(_refs_for(c, ev))

    stat_inputs: list[dict[str, Any]] = []
    comps, comp_refs = analyze_comparisons(ev, ctx, stat_inputs)
    refs.extend(comp_refs)

    funded_ads = [c.ad.id for c, _ in picks]
    idea_ads = funded_ads or [c.ad.id for c in cands if c.scope.eligible]
    wants_media = terms.wants_creative or terms.wants_test
    idea = find_segment_idea(ev, idea_ads) if wants_media else None
    views: dict[str, Any] = {}
    ok_conf = list(ctx.vision.get("usable_confidence", []))
    vmodel = str(ctx.vision.get("model", ""))
    if vision is not None and wants_media:
        media_ads = funded_ads or [c.ad.id for c in cands if c.scope.eligible and c.ad.is_client]
        views = gather(ev, vision, [a for a in media_ads if store.ads[a].media])

    def fmt_result(c: Candidate) -> str:
        return (f"{fmt_primary(req.objective_kind, c.primary, ctx.metric_spec(req.objective))}, "
                f"{req.secondary_metric} " + ("pending" if c.rate is None else f"{c.rate:.2f}%"))

    creatives: list[dict[str, Any]] = []
    brief_trace: dict[str, Any] | None = None
    if idea is not None or terms.wants_creative:
        ranked_cands = sorted((c for c in cands if c.scope.eligible and c.ad.is_client),
                              key=lambda c: (not c.fundable, -(c.rank or 0.0), *tie_key(c, ctx)))
        recs, rec_refs = recommend(ev, picks, ranked_cands, idea, views, ok_conf, vmodel, fmt_result)
        creatives.extend(recs)
        refs.extend(rec_refs)
    if terms.wants_new_creative:
        base_c = picks[0][0] if picks else next((c for c in cands if c.scope.eligible and c.ad.is_client), None)
        brief, source = make_brief(req.question, patterns, base_c, views, ok_conf, _dedupe(refs),
                                   narrator if ctx.brief.get("enabled") else None, ctx.brief)
        creatives.append(brief_entry(brief))
        brief_trace = {"source": source, "brief": brief}

    benches, bench_rejects = peer_benchmarks(ev, ctx) if terms.wants_benchmark or ctx.benchmarks.get("always") else ([], [])
    for bm in benches:
        refs.extend(benchmark_ref(bm))

    blocked_better = [c for c in cands if not c.fundable and c.scope.eligible and c.ad.is_client
                      and any(b in (Blocker.SECONDARY_PENDING, Blocker.OUTCOME_PENDING) for b in c.blockers)]
    holds_all = not picks and req.budget > 0
    need_test = terms.wants_test or idea is not None or (holds_all and bool(ctx.policy.get("hold_requires_test")))
    if need_test:
        base = funded_ads[0] if funded_ads else (blocked_better[0].ad.id if blocked_better else
                                                 (cands[0].ad.id if cands else None))
        alt = next((c.ad.id for c in blocked_better if c.ad.id != base), None)
        label = picks[0][0].scope.label() if picks else (ev.scopes[0].label() if ev.scopes else "current audience")
        caps = [float(c["amount"]) for c in ctx.constraints_for(req.id, "max_test_budget")]
        proposal = propose_test(ev, terms, base, alt, allocated, idea, label, min(caps) if caps else None,
                                bool(ctx.constraints_for(req.id, "test_deadline")), ctx.metric_spec(req.objective))
        comps.append(proposal)
        for key in ("per_arm_cost", "setup_fee", "test_start", "per_arm_needed"):
            sid = terms.sources.get(key)
            if sid:
                refs.append({"source_id": sid, "detail": f"Test term '{key}' taken from this record"})

    # rationale draft (facts only)
    bits = []
    for c, a in picks:
        bits.append(f"Fund {c.ad.id} in {c.scope.label()} with ${a} ({fmt_primary(req.objective_kind, c.primary, ctx.metric_spec(req.objective))}, "
                    f"{req.secondary_metric} {c.rate:.2f}% vs {ctx.op(req.secondary_op)} {req.secondary_limit:g}%).")
    skipped = [c for c in cands if not c.fundable and c.scope.eligible][:3]
    for c in skipped:
        bits.append(f"Not {c.ad.id} in {c.scope.label()}: {', '.join(b.value for b in c.blockers)}.")
    same_ad: dict[str, list[Candidate]] = {}
    for c in cands:
        if c.scope.eligible and c.ad.is_client and c.primary is not None and c.pooled.outcome_status == "confirmed":
            same_ad.setdefault(c.ad.id, []).append(c)
    for ad_id, cs in list(same_ad.items())[:2]:
        if len(cs) > 1:
            spec = ctx.metric_spec(req.objective)
            bits.append(f"{ad_id} ran in " + " and ".join(
                f"{c.scope.label()} ({fmt_primary(req.objective_kind, c.primary, spec)})" for c in cs[:2])
                + "; same ad in two regions, reported side by side; the difference is not credited to a creative element.")
    if not picks:
        bits.append("No eligible ad has settled results that meet the limit, so spend is held.")
    if unallocated > 0:
        bits.append(f"${unallocated:g} stays unallocated because caps or evidence do not support more spend.")
    if any(x["status"] == "proposed" for x in comps):
        bits.append("A follow-up test is proposed; its cost is not deducted from the rollout.")
    if terms.wants_benchmark:
        if benches:
            bits.append(f"{len(benches)} matched peer result(s) are cited as benchmarks only, not as a basis for allocation.")
        else:
            why = next((r["reason"] for r in bench_rejects if not r["reason"].startswith("audience")), None)
            bits.append("No peer result is used as a benchmark: " + (why if why else "no peer placement matches the "
                        "audience") + ".")
    draft = " ".join(bits)
    facts = "\n".join(bits)
    rationale = narrator.narrate(req.id, facts, draft)

    decisions: list[dict[str, Any]] = []
    rank_pos = {id(c): i for i, c in enumerate(sorted((c for c in cands if c.fundable),
                                                      key=lambda c: (-(c.rank or 0.0), *tie_key(c, ctx))),
                                               start=1)}
    funded_amt = {(c.scope.id, c.ad.id): (a, why) for c, a, why in explained}
    for g in tie_groups(cands, ctx):
        decisions.append({"decision": "tie", "rank_score": g[0].rank,
                          "members": [{"ad": c.ad.id, "scope": c.scope.id,
                                       "funded": (c.scope.id, c.ad.id) in funded_amt} for c in g],
                          "rule": f"equal rank score; policy.tie_break = {ctx.policy.get('tie_break', 'source_order')} "
                                  f"orders them as listed",
                          "evidence": [c.ad.id for c in g]})
    for c in ordered:
        key = (c.scope.id, c.ad.id)
        evidence = list(dict.fromkeys(c.pooled.outcome_ids + c.pooled.sec_ids + c.limit_ids))
        base = {"ad": c.ad.id, "scope": c.scope.id, "primary": c.primary, "rank_score": c.rank,
                "secondary": c.rate, "meets_limit": c.meets, "evidence": evidence}
        if c.extra_limits:
            base["extra_secondary_limits"] = c.extra_limits
        if key in funded_amt:
            amt, why = funded_amt[key]
            decisions.append(base | {"decision": "fund", "amount": amt, "rank_position": rank_pos[id(c)],
                                     "amount_bounded_by": why,
                                     "rule": "fundable candidates are funded best rank first (ties: source order)"})
        elif not c.fundable:
            decisions.append(base | {"decision": "block", "blockers": [b.value for b in c.blockers],
                                     "rule": "a candidate with any blocker is never funded"})
        else:
            decisions.append(base | {"decision": "skip", "rank_position": rank_pos[id(c)],
                                     "why": skip_notes.get(key, "budget exhausted by better-ranked candidates"),
                                     "rule": "fundable but no room after better-ranked candidates and constraints"})
    term_keys = {"per_arm_cost": terms.per_arm_cost, "setup_fee": terms.setup_fee,
                 "per_arm_needed": terms.per_arm_needed, "per_arm_per_day": terms.per_arm_per_day,
                 "test_start": terms.test_start, "result_deadline": terms.result_deadline}
    decisions.append({"decision": "terms", "evidence": list(dict.fromkeys(terms.sources.values())) or [req.id],
                      "found": {k: str(v) for k, v in term_keys.items() if v is not None},
                      "no_pattern_matched": [k for k, v in term_keys.items() if v is None],
                      "rule": "free-text terms come only from [patterns]; an unmatched term omits its feasibility field"})
    if unallocated > 0:
        decisions.append({"decision": "hold", "amount": unallocated,
                          "why": "no fundable candidate" if not picks else "caps, constraints or step leave no room",
                          "evidence": [req.id]})
    for x in comps:
        decisions.append({"decision": "comparison_" + x["status"], "comparison_id": x.get("comparison_id"),
                          "evidence": [x["comparison_id"]] if x.get("comparison_id") else [req.id],
                          "rule": "completed comparisons are recomputed from pooled evidence" if x["status"] == "analyzed"
                          else "a test is proposed when asked or when a segment idea exists"
                          + (", or when all spend is held (policy.hold_requires_test)" if ctx.policy.get("hold_requires_test") else "")})
    for si in stat_inputs:
        decisions.append({"decision": "experiment_stats", "comparison_id": si["comparison_id"],
                          "evidence": [si["comparison_id"]],
                          "stats": experiment_stats.analyze(si["arms"], ctx.experiments),
                          "rule": "pairwise two-proportion tests on the secondary metric with Holm correction; "
                                  "reported for review only, never used to allocate"})
    if brief_trace is not None:
        decisions.append({"decision": "brief", "source": brief_trace["source"],
                          "evidence": [e for e in brief_trace["brief"]["evidence_ids"]] or [req.id],
                          "rejected": brief_trace["brief"].get("rejected", []),
                          "rule": "a model brief is used only if every evidence id is in the case evidence and every "
                                  "number is in the evidence; otherwise the deterministic template brief"})
    if terms.wants_benchmark:
        decisions.append({"decision": "benchmark", "used": [b.delivery_id for b in benches],
                          "evidence": [r for b in benches for r in b.report_ids] or [req.id],
                          "rejected": bench_rejects[:20],
                          "rule": "peer results are cited as benchmarks only when goal, audience and measurement "
                                  "window match; never a basis for allocation"})
    for ad_id, v in views.items():
        results = [v.image] if v.kind == "image" else [f.result for f in v.frames]
        decisions.append({"decision": "vision", "ad": ad_id, "kind": v.kind, "model": vmodel,
                          "usable": sum(1 for r in results if usable(r, ok_conf)), "described": len(results),
                          "evidence": [ad_id] if v.kind == "image" else list(dict.fromkeys(f.segment_id for f in v.frames)),
                          "rule": "vision describes media only; low confidence or unavailable never grounds a claim"})
    trace = {
        "request_id": req.id,
        "policy_version": ctx.policy.get("version"),
        "decisions": decisions,
        "brief_found": ev.brief_found,
        "scopes": [s.id for s in ev.scopes],
        "steps": ev.log + [
            f"terms: per_arm_cost={terms.per_arm_cost} fee={terms.setup_fee} wants_test={terms.wants_test} "
            f"wants_creative={terms.wants_creative} unit_values={terms.unit_values}",
            f"candidates={len(cands)} fundable={sum(c.fundable for c in cands)}",
            *[f"candidate {c.ad.id}@{c.scope.id}: primary={c.primary} rank={c.rank} rate={c.rate} "
              f"cap={c.cap} blockers={[b.value for b in c.blockers]}" for c in ordered],
            f"allocations={[(c.ad.id, c.scope.id, a) for c, a in picks]} unallocated={unallocated}",
            f"comparisons analyzed={[x['comparison_id'] for x in comps if x['status'] == 'analyzed']} "
            f"proposed={sum(x['status'] == 'proposed' for x in comps)}",
        ],
    }
    return Plan(req.id, allocations, unallocated, metrics, creatives, comps, _dedupe(refs), rationale, trace,
                primary_unit(req.objective_kind, ctx.metric_spec(req.objective)))
