"""Completed A/B comparison analysis and proposed-test design."""
from __future__ import annotations

import math
import re
from dataclasses import dataclass
from datetime import timedelta
from typing import Any, Sequence

from .context import RunContext
from .metrics import effective_kind, fmt_primary, lower_is_better, meets_limit, pool, primary_value
from .model import Delivery, by_order
from .question import Terms
from .retrieve import Evidence, visible_arms, visible_segments
from .vocab import MetricKind, Op


@dataclass(frozen=True)
class SegmentIdea:
    """A later video segment that out-engages the opening."""

    ad_id: str
    delivery_id: str
    segment_id: str
    opening_id: str
    reference: str
    best_rate: float
    opening_rate: float
    best_clicks: int
    best_starts: int


def ms_to_clock(ms: int) -> str:
    """Format milliseconds as ``MM:SS``."""
    s = ms // 1000
    return f"{s // 60:02d}:{s % 60:02d}"


def split_list(text: str) -> list[str]:
    """Split ``"a, b, and c"`` into ``["a", "b", "c"]``."""
    parts = re.split(r",\s*(?:and\s+)?|\s+and\s+", text.strip().rstrip("."))
    return [p.strip() for p in parts if p.strip()]


def parse_design(changed: Sequence[str | None], held: Sequence[str | None],
                 patterns: dict[str, Any]) -> tuple[list[str], list[str]]:
    """Extract (varied, held_fixed) lists from comparison prose."""
    varied: list[str] = []
    for pat in patterns.get("changed_from", []):
        for t in changed:
            m = re.search(pat, t or "")
            if m and m.group(1) not in varied:
                varied.append(m.group(1).strip())
        if varied:
            break
    fixed: list[str] = []
    for pat in patterns.get("held_fixed_list", []):
        for t in held:
            m = re.search(pat, t or "")
            if m:
                for item in split_list(m.group(1)):
                    if item not in fixed:
                        fixed.append(item)
        if fixed:
            break
    return varied or ["full ad (arms differ in more than one element)"], fixed


def analyze_comparisons(ev: Evidence, ctx: RunContext) -> tuple[list[dict], list[dict]]:
    """Analyze completed comparisons touching this request's deliveries.

    Returns (comparison entries, evidence refs). Arms are listed in source order.
    """
    req, store, patterns = ev.request, ev.store, ctx.patterns
    own = [d.id for ds in ev.deliveries.values() for d in ds]
    comps, refs = [], []
    for cid, rows in visible_arms(store, own, req.cutoff).items():
        by_arm: dict[str, list] = {}
        for a in by_order(rows):
            by_arm.setdefault(a.arm, []).append(a)
        arm_results, parts = [], []
        for arm_id in by_arm:
            dels: list[Delivery] = [store.deliveries[a.delivery] for a in by_arm[arm_id]]
            p = pool(store, req, dels, ctx.exclude, ctx.rules)
            ad_ids = [a.id for a in by_order({store.ads[d.ad] for d in dels})]
            uv = req.outcome_value if req.objective_kind in (MetricKind.VALUE, MetricKind.RATIO) else None
            pv, _ = primary_value(req.objective_kind, p, uv, req.incentive_cost, ctx.metric_spec(req.objective))
            ok = meets_limit(p.rate, req.secondary_op, req.secondary_limit)
            arm_results.append({
                "arm_id": arm_id, "ad_variant_ids": ad_ids, "delivery_ids": p.delivery_ids,
                "spend_usd": p.spend, "qualifying_outcomes": p.outcomes,
                "primary_value": None if pv is None else round(pv, 2), "primary_status": p.outcome_status,
                "secondary_value": None if p.rate is None else round(p.rate, 2),
                "secondary_status": p.sec_status, "meets_limit": ok,
            })
            sec_txt = (f"{p.sec_num}/{p.sec_den} = {p.rate:.2f}% ({'meets' if ok else 'misses'} "
                       f"{ctx.op(req.secondary_op)} {req.secondary_limit:g}%)") if p.rate is not None \
                else f"secondary {p.sec_status}"
            parts.append(f"{arm_id} ({', '.join(ad_ids)}): ${p.spend:g} spend, "
                         f"{p.outcomes if p.outcomes is not None else 'pending'} outcomes, "
                         f"{fmt_primary(req.objective_kind, pv, ctx.metric_spec(req.objective))}; {sec_txt}")
            for rid in p.outcome_ids + p.sec_ids:
                refs.append({"source_id": rid, "detail": f"{cid} {arm_id} evidence"})
        varied, held = parse_design([a.changed for a in rows], [a.held_fixed for a in rows], patterns)
        need = patterns.get("isolation_required", [])
        held_txt = " ".join(held).lower()
        isolates = bool(need) and all(w.lower() in held_txt for w in need)
        passing = [r for r in arm_results if r["meets_limit"] and r["primary_value"] is not None]
        alpha = ctx.min_significance
        pvals = [a.p_value for a in rows if a.p_value is not None]
        significant = alpha is None or (bool(pvals) and min(pvals) <= alpha)
        if passing and not significant:
            verdict = (f"The comparison is not significant at the configured level {alpha:g} "
                       f"(p = {min(pvals):g})" if pvals else f"No p-value is reported for the configured level {alpha:g}")
            verdict += ", so no arm is named the winner."
        elif passing:
            sign = 1 if lower_is_better(req.objective_kind, ctx.metric_spec(req.objective)) else -1
            best = min(passing, key=lambda r: sign * r["primary_value"])
            verdict = f"Among arms meeting the limit, {best['arm_id']} wins on the primary metric."
        else:
            verdict = "No arm has a settled primary result that also meets the secondary limit."
        credit = ("The design holds audience, placement and offer fixed, so the difference can be credited "
                  "to the changed element." if isolates else
                  "The arms differ in more than the named element, so compare them as full ads only.")
        comps.append({
            "status": "analyzed", "comparison_id": cid,
            "arms": list(by_arm), "varied": varied, "held_fixed": held,
            "finding": " ".join(["; ".join(parts) + ".", verdict, credit]),
            "arm_results": arm_results, "isolates_element": isolates,
        })
        stated = next((a.finding for a in rows if a.finding), None)
        refs.insert(0, {"source_id": cid, "detail": f"Completed comparison: {', '.join(varied)}"
                        + (f"; stated finding (cited, recomputed above): {stated[:90]}" if stated else "")})
    return comps, refs


def find_segment_idea(ev: Evidence, ad_ids: Sequence[str]) -> SegmentIdea | None:
    """Best later video segment (CTA clicks per 100 starts) beating the opening, for given ads."""
    best: SegmentIdea | None = None
    for sid in ev.deliveries:
        for d in ev.deliveries[sid]:
            if d.ad not in ad_ids:
                continue
            segs = [s for s in visible_segments(ev.store, d.id, ev.request.cutoff) if s.start_count]
            if len(segs) < 2:
                continue
            rate = lambda s: 100.0 * (s.cta_clicks or 0) / s.start_count  # noqa: E731
            opening = segs[0]
            top = max(segs[1:], key=lambda s: (rate(s), -s.start_ms))
            if rate(top) > rate(opening) and (best is None or rate(top) > best.best_rate):
                best = SegmentIdea(d.ad, d.id, top.id, opening.id,
                                   f"{ms_to_clock(top.start_ms)}–{ms_to_clock(top.end_ms)}",
                                   rate(top), rate(opening), top.cta_clicks or 0, top.start_count)
    return best


# Prose for the proposed-test decision rule (narration text, not a contract value).
OP_PROSE = {Op.LE: "at or below", Op.LT: "below", Op.GE: "at or above", Op.GT: "above"}
GOAL_PROSE = {MetricKind.COST: "lowers cost per qualifying outcome",
              MetricKind.COUNT: "raises confirmed qualifying outcomes per dollar",
              MetricKind.VALUE: "raises net value per dollar",
              MetricKind.RATIO: "improves the primary ratio"}


def propose_test(ev: Evidence, terms: Terms, base_ad: str | None, alt_ad: str | None,
                 allocated: float, idea: SegmentIdea | None, scope_label: str,
                 test_cap: float | None = None, deadline_from_request: bool = False,
                 spec: dict | None = None) -> dict:
    """Design one proposed A/B test with decision rule and feasibility fields."""
    req = ev.request
    if idea is not None:
        arms = ["current opening", f"cut opening with {idea.reference}"]
        varied = ["opening scene"]
    elif terms.wants_creative and base_ad:
        arms = [f"{base_ad} current copy", f"{base_ad} revised copy line"]
        varied = ["copy line"]
    elif base_ad and alt_ad and alt_ad != base_ad:
        arms = [base_ad, alt_ad]
        varied = ["ad variant"]
    else:
        arms = [f"{base_ad or 'current ad'} as is", f"{base_ad or 'current ad'} with one creative change"]
        varied = ["single creative element"]
    held = [f"audience ({scope_label})", "placement", "offer", "CTA", "spend per arm"]
    if varied == ["copy line"]:
        held.insert(1, "visual")
    op_word = OP_PROSE[req.secondary_op]
    goal = GOAL_PROSE[effective_kind(req.objective_kind, spec)]
    out: dict[str, Any] = {
        "status": "proposed", "comparison_id": None, "arms": arms, "varied": varied, "held_fixed": held,
        "decision_rule": (f"Switch if the {arms[1]} arm {goal} ({req.success_event}) and "
                          f"{req.secondary_metric} stays {op_word} {req.secondary_limit:g}% after both arms settle."),
    }
    if terms.per_arm_cost is not None:
        est = round(2 * terms.per_arm_cost + (terms.setup_fee or 0.0), 2)
        avail = round(req.budget - allocated, 2)
        if test_cap is not None:
            avail = round(min(avail, test_cap), 2)
        out["estimated_cost_usd"] = est
        out["available_for_test_usd"] = avail
        out["fits_budget"] = est <= avail
        out["budget_gap_usd"] = round(avail - est, 2)
    if terms.per_arm_needed and terms.per_arm_per_day:
        days = math.ceil(terms.per_arm_needed / terms.per_arm_per_day)
        out["sample_size_per_arm"] = terms.per_arm_needed
        out["delivery_days"] = days
        if terms.review_days is not None:
            out["review_days"] = terms.review_days
        if terms.test_start is not None:
            result = terms.test_start + timedelta(days=days + (terms.review_days or 0))
            out["test_start"] = terms.test_start.isoformat()
            out["estimated_result_date"] = result.isoformat()
            deadline = terms.result_deadline or (req.deadline if deadline_from_request else None)
            if deadline is not None:
                out["fits_deadline"] = result <= deadline
    return out
