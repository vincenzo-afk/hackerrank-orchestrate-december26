"""Cutoff-aware evidence retrieval.

This is the only module that applies the evidence cutoff: a record is visible
iff it was reported on or before the request's cutoff date.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from typing import Sequence

from .model import (AdLimit, Brief, ComparisonArm, Delivery, Request, Scope, SecondarySnapshot,
                    Segment, Store, by_order)
from .vocab import CapKind, Status



@dataclass(frozen=True)
class OutcomeState:
    """Qualifying-outcome state of one delivery at the cutoff."""

    count: int | None
    status: str  # confirmed | pending | unavailable
    report_id: str | None
    excluded: tuple[tuple[str, str], ...] = ()  # (report_id, definition)
    settles_on: date | None = None
    report_ids: tuple[str, ...] = ()  # incremental grain: every contributing report (else just report_id)


@dataclass(frozen=True)
class SecondaryState:
    """Secondary-metric state of one delivery at the cutoff."""

    numerator: int | None
    denominator: int | None
    status: str
    report_id: str | None
    settles_on: date | None = None
    report_ids: tuple[str, ...] = ()


@dataclass
class Evidence:
    """Everything retrieved for one request."""

    request: Request
    brief: Brief | None
    scopes: list[Scope]
    deliveries: dict[str, list[Delivery]]
    store: Store
    log: list[str] = field(default_factory=list)
    brief_found: bool = False


def is_visible(reported_on: date | None, cutoff: date) -> bool:
    """True iff a record reported on ``reported_on`` may be used at ``cutoff``."""
    return reported_on is not None and reported_on <= cutoff


def matches_any(patterns: Sequence[str], text: str | None) -> bool:
    """True iff ``text`` matches any regex in ``patterns``."""
    return bool(text) and any(re.search(p, text) for p in patterns)


def snapshot_status(value: int | None, declared: str | None, settles_on: date | None, cutoff: date,
                    rules: dict[str, str]) -> str:
    """Status of one visible snapshot: a declared status word wins, else the configured rules."""
    if settles_on is not None and settles_on > cutoff:
        return rules["future_settle"]
    if value is None:
        return rules["null_value"]
    if declared is not None:
        return declared
    return Status.CONFIRMED.value


def outcome_state(store: Store, delivery_id: str, event: str, cutoff: date, rules: dict[str, str],
                  exclude: Sequence[str] = (), grain: str = "snapshot") -> OutcomeState:
    """Qualifying-outcome state of a delivery at the cutoff.

    snapshot / cumulative grain: the latest visible, comparable report (ties: source order).
    incremental grain: the sum of every visible, comparable report; any pending increment makes the
    whole delivery pending (a partial sum is never reported as a confirmed count).
    """
    snaps = [o for o in store.outcomes_by_delivery.get(delivery_id, [])
             if o.event == event and o.is_outcome and is_visible(o.reported_on, cutoff)]
    snaps.sort(key=lambda o: (o.reported_on, o.order))
    def is_excluded(o) -> bool:
        return o.status == Status.EXCLUDED.value or matches_any(exclude, o.definition)
    excluded = tuple((o.id, o.definition or "declared status: excluded") for o in snaps if is_excluded(o))
    usable = [o for o in snaps if not is_excluded(o)]
    if not usable:
        status = rules["excluded_only"] if excluded else rules["no_snapshot"]
        return OutcomeState(None, status, excluded[-1][0] if excluded else None, excluded)
    if grain == "incremental":
        ids = tuple(o.id for o in usable)
        for o in usable:
            st = snapshot_status(o.count, o.status, o.settles_on, cutoff, rules)
            if st != Status.CONFIRMED.value:
                return OutcomeState(None, st, o.id, excluded, o.settles_on, ids)
        return OutcomeState(sum(o.count or 0 for o in usable), Status.CONFIRMED.value, usable[-1].id, excluded,
                            None, ids)
    last = usable[-1]
    status = snapshot_status(last.count, last.status, last.settles_on, cutoff, rules)
    if status != Status.CONFIRMED.value:
        return OutcomeState(None, status, last.id, excluded, last.settles_on)
    return OutcomeState(last.count, status, last.id, excluded)


def secondary_state(store: Store, delivery_id: str, metric: str, cutoff: date,
                    rules: dict[str, str], grain: str = "snapshot") -> SecondaryState:
    """Secondary state of a delivery: latest visible snapshot (ties: source order), or for incremental
    grain the summed numerators and denominators of every visible report (any pending part -> pending)."""
    snaps: list[SecondarySnapshot] = [
        s for s in store.secondaries_by_delivery.get(delivery_id, [])
        if s.metric == metric and is_visible(s.reported_on, cutoff) and s.status != Status.EXCLUDED.value]
    if not snaps:
        return SecondaryState(None, None, rules["no_snapshot"], None)
    if grain == "incremental":
        snaps.sort(key=lambda s: (s.reported_on, s.order))
        ids = tuple(s.id for s in snaps)
        for s in snaps:
            st = snapshot_status(s.numerator, s.status, s.settles_on, cutoff, rules)
            if st != Status.CONFIRMED.value:
                return SecondaryState(None, None, st, s.id, s.settles_on, ids)
        num, den = sum(s.numerator or 0 for s in snaps), sum(s.denominator or 0 for s in snaps)
        if not den:
            return SecondaryState(num, den, rules["zero_denominator"], snaps[-1].id, None, ids)
        return SecondaryState(num, den, Status.CONFIRMED.value, snaps[-1].id, None, ids)
    last = max(snaps, key=lambda s: (s.reported_on, s.order))
    status = snapshot_status(last.numerator, last.status, last.settles_on, cutoff, rules)
    if status != Status.CONFIRMED.value:
        return SecondaryState(None, last.denominator, status, last.id, last.settles_on)
    if not last.denominator:
        return SecondaryState(last.numerator, last.denominator, rules["zero_denominator"], last.id)
    return SecondaryState(last.numerator, last.denominator, status, last.id)


def active_limits(store: Store, scope_id: str, ad_id: str, cutoff: date) -> list[AdLimit]:
    """Ad limits in force at the cutoff for (scope, ad).

    Visible, effective by the cutoff, cap kind not ``inactive``; of those, the
    most recent (effective_on, reported_on) group wins (source order within it).
    """
    cands = [lim for lim in store.limits_by_scope.get(scope_id, [])
             if lim.ad == ad_id and is_visible(lim.reported_on, cutoff)
             and (lim.effective_on is None or lim.effective_on <= cutoff)
             and lim.cap.kind is not CapKind.INACTIVE]
    if not cands:
        return []
    key = max((lim.effective_on or lim.reported_on, lim.reported_on) for lim in cands)
    return by_order(lim for lim in cands if (lim.effective_on or lim.reported_on, lim.reported_on) == key)


def visible_limit_texts(store: Store, scope_ids: Sequence[str], cutoff: date) -> list[tuple[str, str]]:
    """(limit_id, reason) for every visible limit in the given scopes."""
    out = []
    for sid in scope_ids:
        for lim in store.limits_by_scope.get(sid, []):
            if is_visible(lim.reported_on, cutoff) and lim.reason:
                out.append((lim.id, lim.reason))
    return [(lim.id, lim.reason or "") for lim in by_order(store.limits[i] for i, _ in out)]


def visible_arms(store: Store, delivery_ids: Sequence[str], cutoff: date) -> dict[str, list[ComparisonArm]]:
    """Completed comparisons touching any of ``delivery_ids`` with every row visible."""
    comps: set[str] = set()
    for d in delivery_ids:
        for a in store.arms_by_delivery.get(d, []):
            comps.add(a.comparison)
    out: dict[str, list[ComparisonArm]] = {}
    for c in sorted(comps, key=lambda c: store.comparison_order[c]):
        rows = store.arms_by_comparison[c]
        if any(a.status == "proposed" for a in rows):
            continue
        if all(is_visible(a.reported_on, cutoff) for a in rows):
            out[c] = rows
    return out


def visible_segments(store: Store, delivery_id: str, cutoff: date) -> list[Segment]:
    """Video segments for a delivery visible at the cutoff, ordered by start time."""
    segs = [s for s in store.segments_by_delivery.get(delivery_id, []) if is_visible(s.reported_on, cutoff)]
    return sorted(segs, key=lambda s: (s.start_ms, s.order))


def evidence_for(store: Store, request: Request) -> Evidence:
    """Retrieve the brief, own scopes and their visible-date deliveries for a request."""
    scopes = list(store.scopes_by_request.get(request.id, []))
    deliveries: dict[str, list[Delivery]] = {}
    for s in scopes:
        ds = [d for d in store.deliveries_by_scope.get(s.id, [])
              if d.date is None or d.date <= request.cutoff]
        deliveries[s.id] = ds
    ev = Evidence(request, store.briefs.get(request.campaign), scopes, deliveries, store)
    ev.brief_found = ev.brief is not None
    ev.log.append(f"retrieved brief={'yes' if ev.brief else 'no'} scopes={[s.id for s in scopes]} "
                  f"deliveries={sum(len(v) for v in deliveries.values())}")
    return ev
