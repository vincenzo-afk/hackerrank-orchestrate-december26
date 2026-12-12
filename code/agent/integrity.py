"""Generic data-quality profile of a validated Store (runs after the contract check, before decisions).

The contract check (``contract.build_store``) already stops on unreadable values, duplicate
ids, dangling references and broken cross-field rules. This module adds checks that need the
whole normalized store. Each check has a code, and its severity comes from
``[quality.severity]``:

- error:   decisions could be wrong, so the run stops (nothing is written) and every finding is listed;
- warning: reported; decisions are made with the documented rule (for example, the latest snapshot wins);
- info:    reported for completeness.

No record is dropped or preferred silently. Every finding names its entity, source file and record ids.
Checks use only declared fields and relationships, never column names or dataset words.
"""
from __future__ import annotations

import json
from collections import defaultdict
from dataclasses import asdict, dataclass, field
from datetime import date
from typing import Any

from .config import Config
from .context import RunContext
from .metric_engine import MetricError, Obs, aggregate
from .metrics import pool
from .model import Store
from .retrieve import evidence_for, is_visible, matches_any

SEVERITIES = ("error", "warning", "info")
CHECKS = {
    "snapshot_tie": "two snapshots of one key reported on the same date with different values",
    "duplicate_delivery_content": "deliveries with the same quality.delivery_identity values under different ids",
    "repeated_delivery_values": "deliveries share scope, ad, date and spend but quality.delivery_identity trusts their ids",
    "duplicate_snapshot_content": "snapshots with identical content under different ids",
    "mixed_windows": "a pooled group combines secondary snapshots measured over different windows",
    "pooling_mismatch": "the declared-semantics recomputation disagrees with the decision engine's pool",
    "snapshot_decrease": "a later snapshot reports a lower count without a declared restatement definition "
                         "(latest-wins is not justified)",
    "restated_snapshot": "a later snapshot lowers the count and its definition matches quality.restatement_patterns",
    "definition_change": "one delivery's usable snapshots change measurement definition without a declared restatement",
    "definition_restatement": "one delivery's usable snapshots change to a definition matching quality.restatement_patterns",
    "out_of_order": "source order disagrees with report date order",
    "future_record": "reported after every request cutoff (never visible)",
    "settles_before_report": "settles_on is before reported_on",
    "unused_parent": "an ad or scope that no delivery references",
    "stale_evidence": "the latest visible snapshot used for a request is older than quality.stale_after_days",
    "source_conflict_resolved": "two sources disagreed on a value and a declared on_conflict precedence chose one",
    "constraint_unknown_id": "a configured constraint names a request or ad id that the data does not contain",
    "report_before_delivery": "an outcome or secondary report is dated before the delivery it measures",
    "campaign_mismatch": "a delivery runs an ad from a different campaign than the request its scope belongs to",
    "rate_over_one": "a secondary snapshot reports a numerator larger than its denominator",
    "limit_without_delivery": "an ad limit names a (scope, ad) pair that no delivery ever ran",
}


class IntegrityError(Exception):
    """Error-severity data-quality findings; decisions are not made."""

    def __init__(self, findings: list["Finding"]) -> None:
        self.findings = findings
        lines = [f"- [{f.code}] {f.message} ({f.entity} in {f.file}: {', '.join(f.ids[:6])})" for f in findings[:60]]
        more = f"\n- ... and {len(findings) - 60} more" if len(findings) > 60 else ""
        super().__init__(f"{len(findings)} data-quality error(s); no decision is made:\n" + "\n".join(lines) + more)


@dataclass(frozen=True)
class Finding:
    """One data-quality finding with source provenance."""

    code: str
    severity: str
    entity: str
    file: str
    ids: tuple[str, ...]
    message: str
    request: str | None = None


@dataclass
class Profile:
    """All findings plus per-entity record counts and per-request evidence summaries."""

    counts: dict[str, int]
    findings: list[Finding] = field(default_factory=list)
    evidence: dict[str, dict[str, Any]] = field(default_factory=dict)
    severity: dict[str, str] = field(default_factory=dict)

    def by_severity(self, sev: str) -> list[Finding]:
        return [f for f in self.findings if f.severity == sev]


def _file(cfg: Config, entity: str) -> str:
    src = cfg.entities.get(entity)
    return src.location if src is not None else entity


def profile(store: Store, cfg: Config) -> Profile:
    """Run every check. Severity comes from config; a check absent from [quality.severity] is a config error."""
    q = cfg.raw["quality"]
    sev: dict[str, str] = dict(q["severity"])
    stale_days = int(q["stale_after_days"])
    ctx = RunContext.from_config(cfg)
    rules, exclude = dict(ctx.rules), ctx.exclude
    restate = [str(x) for x in q.get("restatement_patterns", [])]
    is_snapshot = {e: cfg.raw["semantics"][e]["grain"] in ("snapshot", "cumulative") for e in ("outcome", "secondary")}
    snapshot_grain = is_snapshot["outcome"]
    out = Profile({"request": len(store.requests), "ad": len(store.ads), "scope": len(store.scopes),
                   "delivery": len(store.deliveries), "outcome": len(store.outcomes),
                   "secondary": len(store.secondaries), "ad_limit": len(store.limits),
                   "comparison_arm": len(store.arms), "segment": len(store.segments)}, severity=sev)

    def add(code: str, entity: str, ids: list[str], msg: str, request: str | None = None) -> None:
        out.findings.append(Finding(code, sev[code], entity, _file(cfg, entity), tuple(ids), msg, request))

    series: dict[str, dict[tuple, list]] = {
        "outcome": defaultdict(list), "secondary": defaultdict(list)}
    for o in store.outcomes.values():
        series["outcome"][(o.delivery, o.event)].append(o)
    for s in store.secondaries.values():
        series["secondary"][(s.delivery, s.metric)].append(s)

    def val(ent: str, r: Any) -> Any:
        return r.count if ent == "outcome" else (r.numerator, r.denominator, r.window)

    for ent, groups in series.items():
        for key, rs in sorted(groups.items(), key=lambda kv: repr(kv[0])):
            by_day: dict[date, list] = defaultdict(list)
            for r in rs:
                by_day[r.reported_on].append(r)
            for day, same in sorted(by_day.items()):
                if not is_snapshot[ent]:
                    break  # incremental reports: several per day are expected and all are summed
                if len({repr(val(ent, r)) for r in same}) > 1:
                    add("snapshot_tie", ent, [r.id for r in same],
                        f"{key[0]} / {key[1]}: {len(same)} snapshots on {day} disagree; the source order would "
                        f"pick one arbitrarily")
                elif len(same) > 1:
                    add("duplicate_snapshot_content", ent, [r.id for r in same],
                        f"{key[0]} / {key[1]}: {len(same)} identical snapshots on {day}")
            ordered = sorted(rs, key=lambda r: r.order)
            if any(a.reported_on > b.reported_on for a, b in zip(ordered, ordered[1:])):
                add("out_of_order", ent, [r.id for r in ordered],
                    f"{key[0]} / {key[1]}: rows are not in report-date order (selection uses the report date)")
            if ent == "outcome" and snapshot_grain:
                seq = [r for r in sorted(rs, key=lambda r: (r.reported_on, r.order))
                       if r.count is not None and not matches_any(exclude, r.definition)]
                for a, b in [(a, b) for a, b in zip(seq, seq[1:]) if b.count < a.count]:
                    ok = matches_any(restate, b.definition)
                    add("restated_snapshot" if ok else "snapshot_decrease", ent, [a.id, b.id],
                        f"{key[0]} / {key[1]}: count {a.count} on {a.reported_on} then {b.count} on {b.reported_on}"
                        + ("; the later report declares a restatement, so it replaces the earlier one" if ok else
                           f"; definition {str(b.definition)[:60]!r} matches no quality.restatement_patterns entry"))
            for r in rs:
                if r.settles_on is not None and r.settles_on < r.reported_on:
                    add("settles_before_report", ent, [r.id], f"settles {r.settles_on} before reported {r.reported_on}")

    # identity of a delivery run is declared, not inferred: by default identical (scope, ad, date, spend)
    # means the same run reported twice; datasets with legitimately identical flights declare ["id"]
    ident = [str(x) for x in q["delivery_identity"]]
    trusted = "id" in ident
    key_fields = ["scope", "ad", "date", "spend"] if trusted else ident
    sig: dict[tuple, list[str]] = defaultdict(list)
    for d in store.deliveries.values():
        sig[tuple(getattr(d, f) for f in key_fields)].append(d.id)
    for k, ids in sorted(sig.items(), key=lambda kv: repr(kv[0])):
        if len(ids) < 2:
            continue
        msg = ", ".join(f"{f} {v}" for f, v in zip(key_fields, k)) + f" appear {len(ids)} times"
        if trusted:
            add("repeated_delivery_values", "delivery", ids, msg + "; ids are trusted as distinct runs "
                "(quality.delivery_identity includes id), so all are pooled")
        else:
            add("duplicate_delivery_content", "delivery", ids,
                msg + f"; identical on quality.delivery_identity {ident}, so pooling would count the spend and "
                f"outcomes more than once (declare \"id\" in the identity if these are distinct runs)")

    # definitions that are pooled (not excluded) must not change, unless the change is a declared restatement
    for key, rs in sorted(series["outcome"].items(), key=lambda kv: repr(kv[0])):
        seq = [r for r in sorted(rs, key=lambda r: (r.reported_on, r.order)) if not matches_any(exclude, r.definition)]
        changes = [(a, b) for a, b in zip(seq, seq[1:]) if (a.definition or "") != (b.definition or "")]
        if not changes:
            continue
        unexplained = [(a, b) for a, b in changes if not matches_any(restate, b.definition)]
        a, b = (unexplained or changes)[0]
        add("definition_change" if unexplained else "definition_restatement", "outcome", [a.id, b.id],
            f"{key[0]} / {key[1]}: definition {str(a.definition)[:50]!r} then {str(b.definition)[:50]!r}"
            + ("" if unexplained else " (declared restatement; the later report replaces the earlier)"))

    if store.requests:
        last_cut = max(r.cutoff for r in store.requests.values())
        for ent, recs in (("outcome", store.outcomes.values()), ("secondary", store.secondaries.values())):
            late = [r.id for r in recs if r.reported_on > last_cut]
            if late:
                add("future_record", ent, late, f"{len(late)} record(s) reported after the latest cutoff {last_cut}")

    for rc in store.extra.get("reconciliations", []):
        add("source_conflict_resolved", rc["entity"], [str(rc["key"])],
            f"column {rc['column']!r}: kept {rc['kept']['value']!r} from {rc['kept']['file']} row {rc['kept']['row']}, "
            f"discarded {rc['discarded']['value']!r} from {rc['discarded']['file']} row {rc['discarded']['row']} "
            f"(on_conflict = {rc['policy']})")

    from .policy import lint_against_store  # local import: policy imports reason
    for msg in lint_against_store(list(cfg.constraints), store):
        add("constraint_unknown_id", "request", [], msg + "; the constraint never applies")

    used_ads = {d.ad for d in store.deliveries.values()}
    used_scopes = {d.scope for d in store.deliveries.values()}
    unused_ads = sorted(set(store.ads) - used_ads)
    unused_scopes = sorted(set(store.scopes) - used_scopes)

    # cross-entity consistency: relations between files that each pass their own contract
    for ent, coll in (("outcome", store.outcomes), ("secondary", store.secondaries)):
        early = [r.id for r in coll.values() if r.delivery in store.deliveries
                 and store.deliveries[r.delivery].date is not None and r.reported_on < store.deliveries[r.delivery].date]
        if early:
            add("report_before_delivery", ent, early, f"{len(early)} report(s) dated before their delivery")
    mism = [d.id for d in store.deliveries.values()
            if d.ad in store.ads and d.scope in store.scopes and store.scopes[d.scope].request in store.requests
            and store.ads[d.ad].campaign != store.requests[store.scopes[d.scope].request].campaign]
    if mism:
        add("campaign_mismatch", "delivery", mism, f"{len(mism)} delivery(ies) run an ad of another campaign")
    over = [s.id for s in store.secondaries.values()
            if s.numerator is not None and s.denominator is not None and s.numerator > s.denominator]
    if over:
        add("rate_over_one", "secondary", over, f"{len(over)} snapshot(s) with numerator > denominator")
    ran = {(d.scope, d.ad) for d in store.deliveries.values()}
    idle = [lim.id for lim in store.limits.values() if (lim.scope, lim.ad) not in ran]
    if idle:
        add("limit_without_delivery", "ad_limit", idle, f"{len(idle)} ad limit(s) on pairs never delivered")
    if unused_ads:
        add("unused_parent", "ad", unused_ads, f"{len(unused_ads)} ad(s) have no delivery")
    if unused_scopes:
        add("unused_parent", "scope", unused_scopes, f"{len(unused_scopes)} scope(s) have no delivery")

    for rid in store.request_ids():
        req = store.requests[rid]
        ev = evidence_for(store, req)
        summary = {"deliveries": 0, "confirmed": 0, "pending": 0, "unavailable": 0, "oldest_used": None}
        for scope in ev.scopes:
            by_ad: dict[str, list] = defaultdict(list)
            for d in ev.deliveries.get(scope.id, []):
                by_ad[d.ad].append(d)
            for ad, dels in by_ad.items():
                _check_pool(store, req, dels, rules, exclude, add, summary, stale_days, ctx.grains)
        out.evidence[rid] = summary
    return out


def _check_pool(store: Store, req: Any, dels: list, rules: dict[str, str], exclude: list[str], add: Any,
                summary: dict[str, Any], stale_days: int, grains: tuple[str, str] = ("snapshot", "snapshot")) -> None:
    """Window mixing, staleness and independent recomputation for one (scope, ad) pool of a request."""
    cut = req.cutoff
    summary["deliveries"] += len(dels)
    out_obs, sec_obs, windows, ages = [], [], {}, []
    for d in dels:
        snaps = [o for o in store.outcomes_by_delivery.get(d.id, [])
                 if o.event == req.success_event and o.is_outcome and is_visible(o.reported_on, cut)
                 and o.status != "excluded" and not matches_any(exclude, o.definition)]
        for o in snaps:
            out_obs.append(Obs(o.id, o.count, None, (d.id,), o.reported_on, o.order))
        secs = [s for s in store.secondaries_by_delivery.get(d.id, [])
                if s.metric == req.secondary_metric and is_visible(s.reported_on, cut) and s.status != "excluded"]
        used = secs if grains[1] == "incremental" else (
            [max(secs, key=lambda s: (s.reported_on, s.order))] if secs else [])
        for last in used:
            windows[last.id] = last.window
            sec_obs.append(Obs(last.id, last.numerator, None, (d.id,), last.reported_on, last.order,
                               last.denominator))
        if snaps:
            last_o = max(snaps, key=lambda o: (o.reported_on, o.order))
            ages.append((cut - last_o.reported_on).days)
            st = ("pending" if (last_o.settles_on and last_o.settles_on > cut) or last_o.count is None
                  else "confirmed")
            summary[st] += 1
        else:
            summary["unavailable"] += 1
    if ages:
        summary["oldest_used"] = max(ages if summary["oldest_used"] is None else ages + [summary["oldest_used"]])
        if stale_days and max(ages) > stale_days:
            add("stale_evidence", "outcome", [d.id for d in dels],
                f"latest outcome snapshot is {max(ages)} days older than the cutoff {cut}", req.id)
    if len({w for w in windows.values()}) > 1:
        add("mixed_windows", "secondary", sorted(windows),
            f"windows {sorted({str(w) for w in windows.values()})} would be pooled into one rate", req.id)
    p = pool(store, req, dels, exclude, rules, grains)
    try:
        if p.outcome_status == "confirmed" and out_obs:
            r = aggregate("incremental_sum" if grains[0] == "incremental" else "latest_then_sum", out_obs)
            if r.value is not None and r.value != p.outcomes:
                add("pooling_mismatch", "outcome", r.sources,
                    f"engine pooled {p.outcomes} outcomes, declared semantics give {r.value:g}", req.id)
        if p.sec_status == "confirmed" and sec_obs and p.sec_den:
            r = aggregate("ratio_of_sums", sec_obs)
            if r.value is not None and abs(r.value * 100 - (p.rate or 0)) > 1e-9:
                add("pooling_mismatch", "secondary", r.sources,
                    f"engine pooled rate {p.rate}, declared semantics give {r.value * 100}", req.id)
    except MetricError as exc:
        add("snapshot_tie", "outcome", [d.id for d in dels], f"{exc}", req.id)


def report_json(p: Profile) -> str:
    """Deterministic JSON report."""
    return json.dumps({"counts": p.counts, "findings": [asdict(f) for f in p.findings],
                       "evidence": p.evidence}, indent=1, sort_keys=True, default=str) + "\n"


def report_markdown(p: Profile) -> str:
    """Readable summary: counts per check and severity, then the first findings of each check."""
    lines = ["# Data-quality profile", "",
             "Generated by `agent/integrity.py` from the validated store. Severities come from `[quality.severity]`; "
             "error findings stop the run.", "",
             "| Entity | Records |", "| --- | --- |"]
    lines += [f"| {k} | {v} |" for k, v in p.counts.items()]
    lines += ["", "| Check | Severity | Findings | Meaning |", "| --- | --- | --- | --- |"]
    by: dict[str, list[Finding]] = defaultdict(list)
    for f in p.findings:
        by[f.code].append(f)
    for code, meaning in CHECKS.items():
        fs = by.get(code, [])
        lines.append(f"| {code} | {p.severity.get(code, '-')} | {len(fs)} | {meaning} |")
    for code, fs in by.items():
        lines += ["", f"## {code} (first {min(5, len(fs))} of {len(fs)})", ""]
        lines += [f"- {f.message} [{f.entity} in {f.file}: {', '.join(f.ids[:6])}"
                  + (f"; request {f.request}" if f.request else "") + "]" for f in fs[:5]]
    pend = sum(e["pending"] for e in p.evidence.values())
    unav = sum(e["unavailable"] for e in p.evidence.values())
    conf = sum(e["confirmed"] for e in p.evidence.values())
    lines += ["", "## Evidence completeness (per scope/ad pool, at each request's cutoff)", "",
              f"- confirmed {conf}, pending {pend}, no outcome snapshot {unav} (pending and missing are never zero)"]
    return "\n".join(lines) + "\n"


def enforce(p: Profile) -> None:
    """Raise IntegrityError when any finding has error severity."""
    errs = p.by_severity("error")
    if errs:
        raise IntegrityError(errs)
