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
from agent import schema
from agent.emit import Codec, decode_cells, decode_row
from agent.metrics import effective_kind, primary_unit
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


def _extra_rate(store: Store, req: Request, scope_id: str, ad_id: str, metric: str, grain: str) -> float | None:
    """Independent pooled rate (percent) of ``metric`` for (scope, ad); None unless every delivery is confirmed."""
    dels = [d for d in store.deliveries_by_scope.get(scope_id, []) if d.ad == ad_id
            and (d.date is None or d.date <= req.cutoff)]
    num = den = 0
    for d in dels:
        ss = [s for s in store.secondaries_by_delivery.get(d.id, []) if s.metric == metric
              and s.status != "excluded" and s.reported_on <= req.cutoff]
        use = ss if grain == "incremental" else [x for x in [latest(ss, req.cutoff)] if x is not None]
        if not use or not all(_confirmed(x, x.numerator, req.cutoff) for x in use):
            return None
        num += sum(x.numerator for x in use)
        den += sum(x.denominator or 0 for x in use)
    return 100.0 * num / den if dels and den else None


def _grains(cfg: Config) -> tuple[str, str]:
    sem = cfg.raw.get("semantics", {})
    return (str(sem.get("outcome", {}).get("grain", "snapshot")), str(sem.get("secondary", {}).get("grain", "snapshot")))


def _confirmed(r: Any, value: Any, cutoff) -> bool:
    return value is not None and (r.settles_on is None or r.settles_on <= cutoff) and r.status in (None, "confirmed")


def recompute(store: Store, req: Request, scope_id: str, ad_id: str, exclude: list[str],
              grains: tuple[str, str] = ("snapshot", "snapshot")) -> dict[str, Any]:
    """Recompute spend, outcomes and secondary rate for (scope, ad) at the cutoff.

    Independent of agent.retrieve: snapshot/cumulative grain uses the latest visible report per
    delivery; incremental grain sums every visible report and needs all of them confirmed.
    """
    dels = [d for d in store.deliveries_by_scope.get(scope_id, []) if d.ad == ad_id
            and (d.date is None or d.date <= req.cutoff)]
    spend = sum(d.spend for d in dels)
    outs, num, den, o_ok, s_ok = 0, 0, 0, bool(dels), bool(dels)
    out_ids, sec_ids = set(), set()
    for d in dels:
        os_ = [o for o in store.outcomes_by_delivery.get(d.id, []) if o.event == req.success_event
               and o.is_outcome and o.status != "excluded"
               and not any(re.search(p, o.definition or "") for p in exclude)]
        if grains[0] == "incremental":
            vis = [o for o in os_ if o.reported_on <= req.cutoff]
            if not vis or not all(_confirmed(o, o.count, req.cutoff) for o in vis):
                o_ok = False
            else:
                outs += sum(o.count for o in vis)
                out_ids |= {o.id for o in vis}
        else:
            o = latest(os_, req.cutoff)
            if o is None or not _confirmed(o, o.count, req.cutoff):
                o_ok = False
            else:
                outs += o.count
                out_ids.add(o.id)
        ss = [s for s in store.secondaries_by_delivery.get(d.id, []) if s.metric == req.secondary_metric
              and s.status != "excluded"]
        vis_s = [x for x in ss if x.reported_on <= req.cutoff] if grains[1] == "incremental" else \
            [x for x in [latest(ss, req.cutoff)] if x is not None]
        if not vis_s or not all(_confirmed(x, x.numerator, req.cutoff) for x in vis_s) \
                or not sum(x.denominator or 0 for x in vis_s):
            s_ok = False
        else:
            num += sum(x.numerator for x in vis_s)
            den += sum(x.denominator for x in vis_s)
            sec_ids |= {x.id for x in vis_s}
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


def primary(req: Request, m: dict[str, Any], unit_value: float | None, spec: dict | None = None) -> float | None:
    """Rank score (higher is better) for a recomputed candidate."""
    if m["outcomes"] is None or not m["spend"]:
        return None
    if req.objective_kind is MetricKind.RATIO:
        spec = spec or {}
        src = {"spend": m["spend"], "outcomes": float(m["outcomes"]),
               "value": None if unit_value is None else m["outcomes"] * (unit_value - (req.incentive_cost or 0))}
        a, b = src.get(spec.get("num", "")), src.get(spec.get("den", ""))
        if a is None or not b:
            return None
        return -a / b if spec.get("direction") == "lower" else a / b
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


def _unheld_dims(held: list[str], raw: list[str | None], patterns: dict[str, Any]) -> list[str]:
    """Isolation dimensions not stated as held (evaluator's own reading of patterns.isolation_required)."""
    import re as _re
    req = patterns.get("isolation_required", {})
    dims = req if isinstance(req, dict) else {w: [w] for w in req}
    negs = [_re.compile(p) for p in patterns.get("isolation_negations", [])]
    kept = []
    for t in raw:
        for sent in _re.split(r"(?<=[.;])\s+", t or ""):
            if not any(n.search(sent) for n in negs):
                kept.append(sent)
    text = " ".join(list(held) + kept).lower()
    return [d for d, ws in dims.items() if not any(_re.search(r"(?<![a-z])" + _re.escape(w.lower()) + r"(?![a-z])", text)
                                                   for w in ws)]


def _language_credit_problems(arms: list[Any], store: Store, cfg: Config) -> str:
    """If the comparison varies language, every arm's copy script must match its audience language."""
    import re as _re
    import unicodedata as _ud
    lang = cfg.language
    if not any(_re.search(p, a.changed or "") for p in lang.get("element_patterns", []) for a in arms):
        return ""
    for a in arms:
        d = store.deliveries.get(a.delivery)
        scope = store.scopes.get(d.scope) if d else None
        tag = scope.attr(str(lang["scope_attribute"])) if scope else None
        want = lang.get("scripts", {}).get((tag or "").split("-")[0].lower(), [])
        letters = [_ud.name(ch, "?").split()[0] for ch in (store.ads[d.ad].copy if d else "") or "" if ch.isalpha()]
        top = max(set(letters), key=lambda k: (letters.count(k), k)) if letters else None
        if not top or not any(top.startswith(w) for w in want):
            return f"{a.delivery} copy script {top} does not match audience language {tag!r}"
    return ""


def check_case(row: dict[str, str], cfg: Config, store: Store, trace: dict[str, Any] | None) -> CaseResult:
    """Run every check for one output row (decoded from the configured output form)."""
    roles = dict(cfg.output_columns)
    patterns = cfg.patterns
    rid = row["request_id"] if cfg.output_opts["granularity"] == "allocation" else row[roles["request_id"]]
    res = CaseResult(rid)
    req = store.requests.get(rid)
    if req is None:
        res.decision.append("case_id not in request file")
        return res
    data: dict[str, Any] = {}
    spec = cfg.metric_specs.get(req.objective, {})
    try:
        if cfg.output_opts["granularity"] == "allocation":
            decoded = decode_allocation_record(row, cfg, req, trace)
        else:
            decoded = decode_row(row, cfg, primary_unit(req.objective_kind, cfg.metric_specs.get(req.objective)))
    except (ValueError, KeyError, TypeError) as exc:
        res.reasoning.append(f"row does not decode under the output contract ({exc})")
        decoded = {c: [] for c in JSON_COLS} | {"unallocated": float("nan"), "rationale": ""}
    for c in JSON_COLS:
        v = decoded[c]
        if not isinstance(v, list) or not all(isinstance(o, dict) for o in v):
            res.reasoning.append(f"{c}: not an array of objects")
            v = []
        data[c] = v
    exclude = patterns.get("exclude_definition", [])
    grains = _grains(cfg)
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
        m = recompute(store, req, sid, aid, exclude, grains)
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
        worst = min((primary(req, m, req.outcome_value, spec) for (s, _), m in funded.items() if s == sid
                     and primary(req, m, req.outcome_value, spec) is not None), default=None)
        if worst is None or req.objective_kind is MetricKind.VALUE or cfg.constraints:
            continue
        for ad_id in dict.fromkeys(d.ad for d in store.deliveries_by_scope.get(sid, [])):
            if (sid, ad_id) in funded or not store.ads[ad_id].is_client:
                continue
            m = recompute(store, req, sid, ad_id, exclude, grains)
            sc = primary(req, m, req.outcome_value, spec)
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
        if effective_kind(req.objective_kind, spec) is MetricKind.COST and m["outcomes"]:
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
                missing = _unheld_dims(c.get("held_fixed", []), [a.held_fixed for a in arms], patterns)
                if missing:
                    res.reasoning.append(f"{cid}: credits an element without holding {', '.join(missing)} fixed")
                lang_bad = _language_credit_problems(arms, store, cfg)
                if lang_bad:
                    res.reasoning.append(f"{cid}: credits a language change but {lang_bad}")
        elif c.get("status") == "proposed":
            if c.get("comparison_id") is not None or not c.get("decision_rule"):
                res.reasoning.append("proposed test needs a null comparison_id and a decision_rule")
            if f"{req.secondary_limit:g}" not in str(c.get("decision_rule", "")):
                res.reasoning.append("proposed test's decision rule does not state the secondary limit")
            if "estimated_cost_usd" in c:
                avail = round(req.budget - total, 2)
                test_caps = [constraint_usd(x) for x in constraints_for(cfg, rid, "max_test_budget")]
                if test_caps:
                    avail = round(min(avail, min(test_caps)), 2)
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
    if cfg.policy.get("hold_requires_test") and not allocs and req.budget > 0 and not proposed:
        res.decision.append("budget held without a proposed test (policy.hold_requires_test = true)")
    if not data["evidence_refs"] and not proposed:
        res.evidence.append("no evidence cited and no proposed test")
    if cfg.output_opts["rationale"] == "required" and not str(decoded.get("rationale") or "").strip():
        res.reasoning.append("empty rationale")
    check_constraints(res, cfg, store, req, allocs, exclude)
    check_trace(res, trace, allocs, data["decision_metrics"], data["comparisons"], unalloc, known)
    res.notes.append(f"{len(allocs)} allocation(s) totalling ${total:g}; {len(data['comparisons'])} comparison(s); "
                     f"{len(cited)} cited source(s)")
    return res


def constraints_for(cfg: Config, rid: str, kind: str) -> list[dict[str, Any]]:
    """Configured constraints of a kind that apply to a request."""
    return [c for c in cfg.constraints if c["kind"] == kind and c.get("request", rid) == rid]


def constraint_usd(c: dict[str, Any]) -> float:
    """A constraint amount in internal USD."""
    return float(c["amount"]) * schema.unit_factors("money")[c.get("unit", "USD")]


def check_constraints(res: CaseResult, cfg: Config, store: Store, req: Request, allocs: list[dict[str, Any]],
                      exclude: list[str]) -> None:
    """Every declared constraint holds in the output (independent of the agent's implementation)."""
    rid = req.id
    amounts: dict[str, float] = {}
    for a in allocs:
        amounts[a.get("ad_variant_id")] = amounts.get(a.get("ad_variant_id"), 0.0) + float(a.get("allocation_usd", 0))
    for c in constraints_for(cfg, rid, "min_spend"):
        floor = constraint_usd(c)
        for a in allocs:
            if float(a.get("allocation_usd", 0)) < floor - TOL:
                res.decision.append(f"{a.get('ad_variant_id')}: allocation below the min_spend floor {floor:g}")
    for c in constraints_for(cfg, rid, "exclusive"):
        both = [m for m in c["members"] if m in amounts]
        if len(both) > 1:
            res.decision.append(f"ads {both} are mutually exclusive but more than one is funded")
    for c in constraints_for(cfg, rid, "requires"):
        if c["ad"] in amounts and not set(c["needs"]) <= set(amounts):
            res.decision.append(f"{c['ad']} is funded but requires {sorted(set(c['needs']) - set(amounts))}")
    for c in constraints_for(cfg, rid, "secondary_limit"):
        for a in allocs:
            sid = (a.get("scope") or {}).get("scope_id")
            rate = _extra_rate(store, req, sid, a.get("ad_variant_id"), c["metric"], _grains(cfg)[1])
            ok = rate is not None and {"le": rate <= c["limit"], "ge": rate >= c["limit"], "lt": rate < c["limit"],
                                       "gt": rate > c["limit"]}[c["op"]]
            if not ok:
                res.decision.append(f"{a.get('ad_variant_id')}@{sid}: funded but secondary_limit {c['metric']} "
                                    f"{c['op']} {c['limit']} is not met (recomputed rate {rate})")
    for c in constraints_for(cfg, rid, "min_outcomes"):
        for a in allocs:
            sid = (a.get("scope") or {}).get("scope_id")
            m = recompute(store, req, sid, a.get("ad_variant_id"), exclude, _grains(cfg))
            if m["outcomes"] is not None and m["outcomes"] < int(c["n"]):
                res.decision.append(f"{a.get('ad_variant_id')}@{sid}: {m['outcomes']} outcomes < min_outcomes {c['n']}")


def check_trace(res: CaseResult, trace: dict[str, Any] | None, allocs: list[dict[str, Any]],
                metrics: list[dict[str, Any]], comps: list[dict[str, Any]], unalloc: float, known: set[str]) -> None:
    """Read the structured decision trace: every decision in the output must be traced, with real evidence."""
    if trace is None:
        return
    decisions = trace.get("decisions")
    if not isinstance(decisions, list):
        res.reasoning.append("trace has no structured decisions (untraceable)")
        return
    funds = {(d.get("scope"), d.get("ad")): d for d in decisions if d.get("decision") == "fund"}
    for a in allocs:
        key = ((a.get("scope") or {}).get("scope_id"), a.get("ad_variant_id"))
        d = funds.pop(key, None)
        if d is None:
            res.reasoning.append(f"{key[1]}@{key[0]}: allocation has no fund decision in the trace")
        elif abs(float(d.get("amount", -1)) - float(a.get("allocation_usd", 0))) > TOL:
            res.reasoning.append(f"{key[1]}@{key[0]}: trace amount {d.get('amount')} != output {a.get('allocation_usd')}")
        elif not d.get("evidence") or not d.get("amount_bounded_by"):
            res.reasoning.append(f"{key[1]}@{key[0]}: fund decision lacks evidence or amount bound")
    for key in funds:
        res.reasoning.append(f"trace funds {key[1]}@{key[0]} but the output does not")
    traced = {(d.get("scope"), d.get("ad")) for d in decisions if d.get("decision") in ("fund", "block", "skip")}
    for m in metrics:
        key = ((m.get("scope") or {}).get("scope_id"), m.get("ad_variant_id"))
        if key not in traced:
            res.reasoning.append(f"{key[1]}@{key[0]}: candidate has no decision record in the trace")
    for d in decisions:
        for e in d.get("evidence", []) or []:
            if e not in known:
                res.evidence.append(f"trace evidence {e} does not exist")
    if unalloc == unalloc and unalloc > TOL and not any(d.get("decision") == "hold" for d in decisions):
        res.reasoning.append(f"{unalloc:g} held without a hold decision in the trace")
    if sum(str(d.get("decision", "")).startswith("comparison_") for d in decisions) != len(comps):
        res.reasoning.append("comparison count in the trace differs from the output")
    res.notes.append(f"trace: {len(decisions)} structured decisions, all traced")


def decode_allocation_record(row: dict[str, Any], cfg: Config, req: Request, trace: dict[str, Any] | None
                             ) -> dict[str, Any]:
    """Allocation-granularity output: allocations come from the output; the JSON fields from the trace plan."""
    plan = (trace or {}).get("_plan") or {}
    base = decode_cells(plan, cfg, primary_unit(req.objective_kind, cfg.metric_specs.get(req.objective))) if plan else \
        {c: [] for c in JSON_COLS} | {"rationale": ""}
    codec = Codec(cfg.output, cfg.decimals)
    base["allocations"] = codec.decode(row["allocations"], primary_unit(req.objective_kind, cfg.metric_specs.get(req.objective)))
    base["unallocated"] = float(json.loads(row["unallocated"]) if isinstance(row["unallocated"], str)
                                else row["unallocated"]) * codec.money_f
    base["rationale"] = row.get("rationale", base.get("rationale", ""))
    return base

