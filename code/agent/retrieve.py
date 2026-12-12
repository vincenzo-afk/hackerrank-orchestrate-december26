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
                    Segment, Store, natural_key)


@dataclass(frozen=True)
class OutcomeState:
    """Qualifying-outcome state of one delivery at the cutoff."""

    count: int | None
    status: str  # confirmed | pending | unavailable
    report_id: str | None
    excluded: tuple[tuple[str, str], ...] = ()  # (report_id, definition)
    settles_on: date | None = None


@dataclass(frozen=True)
class SecondaryState:
    """Secondary-metric state of one delivery at the cutoff."""

    numerator: int | None
    denominator: int | None
    status: str
    report_id: str | None
    settles_on: date | None = None


@dataclass
class Evidence:
    """Everything retrieved for one request."""

    request: Request
    brief: Brief | None
    scopes: list[Scope]
    deliveries: dict[str, list[Delivery]]
    store: Store
    log: list[str] = field(default_factory=list)


def is_visible(reported_on: date | None, cutoff: date) -> bool:
    """True iff a record reported on ``reported_on`` may be used at ``cutoff``."""
    return reported_on is not None and reported_on <= cutoff


def matches_any(patterns: Sequence[str], text: str | None) -> bool:
    """True iff ``text`` matches any regex in ``patterns``."""
    return bool(text) and any(re.search(p, text) for p in patterns)


def outcome_state(store: Store, delivery_id: str, event: str, cutoff: date,
                  exclude: Sequence[str] = ()) -> OutcomeState:
    """Latest visible, comparable qualifying-outcome snapshot for a delivery."""
    snaps = [o for o in store.outcomes_by_delivery.get(delivery_id, [])
             if o.event == event and o.is_outcome and is_visible(o.reported_on, cutoff)]
    snaps.sort(key=lambda o: (o.reported_on, natural_key(o.id)))
    excluded = tuple((o.id, o.definition or "") for o in snaps if matches_any(exclude, o.definition))
    usable = [o for o in snaps if not matches_any(exclude, o.definition)]
    if not usable:
        status = "pending" if excluded else "unavailable"
        return OutcomeState(None, status, excluded[-1][0] if excluded else None, excluded)
    last = usable[-1]
    if last.count is None or (last.settles_on is not None and last.settles_on > cutoff):
        return OutcomeState(None, "pending", last.id, excluded, last.settles_on)
    return OutcomeState(last.count, "confirmed", last.id, excluded)


def secondary_state(store: Store, delivery_id: str, metric: str, cutoff: date) -> SecondaryState:
    """Latest visible secondary snapshot for a delivery."""
    snaps: list[SecondarySnapshot] = [
        s for s in store.secondaries_by_delivery.get(delivery_id, [])
        if s.metric == metric and is_visible(s.reported_on, cutoff)]
    if not snaps:
        return SecondaryState(None, None, "unavailable", None)
    last = max(snaps, key=lambda s: (s.reported_on, natural_key(s.id)))
    if last.numerator is None or (last.settles_on is not None and last.settles_on > cutoff):
        return SecondaryState(None, last.denominator, "pending", last.id, last.settles_on)
    if not last.denominator:
        return SecondaryState(last.numerator, last.denominator, "unavailable", last.id)
    return SecondaryState(last.numerator, last.denominator, "confirmed", last.id)


def active_limits(store: Store, scope_id: str, ad_id: str, cutoff: date,
                  inactive: Sequence[str] = ()) -> list[AdLimit]:
    """Ad limits in force at the cutoff for (scope, ad).

    Visible, effective by the cutoff, not flagged inactive; of those, the most
    recent (effective_on, reported_on) group wins.
    """
    cands = [lim for lim in store.limits_by_scope.get(scope_id, [])
             if lim.ad == ad_id and is_visible(lim.reported_on, cutoff)
             and (lim.effective_on is None or lim.effective_on <= cutoff)
             and not matches_any(inactive, lim.reason)]
    if not cands:
        return []
    key = max((lim.effective_on or lim.reported_on, lim.reported_on) for lim in cands)
    return sorted((lim for lim in cands if (lim.effective_on or lim.reported_on, lim.reported_on) == key),
                  key=lambda lim: natural_key(lim.id))


def visible_limit_texts(store: Store, scope_ids: Sequence[str], cutoff: date) -> list[tuple[str, str]]:
    """(limit_id, reason) for every visible limit in the given scopes."""
    out = []
    for sid in scope_ids:
        for lim in store.limits_by_scope.get(sid, []):
            if is_visible(lim.reported_on, cutoff) and lim.reason:
                out.append((lim.id, lim.reason))
    return sorted(out, key=lambda t: natural_key(t[0]))


def visible_arms(store: Store, delivery_ids: Sequence[str], cutoff: date) -> dict[str, list[ComparisonArm]]:
    """Completed comparisons touching any of ``delivery_ids`` with every row visible."""
    comps: set[str] = set()
    for d in delivery_ids:
        for a in store.arms_by_delivery.get(d, []):
            comps.add(a.comparison)
    out: dict[str, list[ComparisonArm]] = {}
    for c in sorted(comps, key=natural_key):
        rows = store.arms_by_comparison[c]
        if all(is_visible(a.reported_on, cutoff) for a in rows):
            out[c] = rows
    return out


def visible_segments(store: Store, delivery_id: str, cutoff: date) -> list[Segment]:
    """Video segments for a delivery visible at the cutoff, ordered by start time."""
    segs = [s for s in store.segments_by_delivery.get(delivery_id, []) if is_visible(s.reported_on, cutoff)]
    return sorted(segs, key=lambda s: (s.start_ms, natural_key(s.id)))


def evidence_for(store: Store, request: Request) -> Evidence:
    """Retrieve the brief, own scopes and their visible-date deliveries for a request."""
    scopes = sorted(store.scopes_by_request.get(request.id, []), key=lambda s: natural_key(s.id))
    deliveries: dict[str, list[Delivery]] = {}
    for s in scopes:
        ds = [d for d in store.deliveries_by_scope.get(s.id, [])
              if d.date is None or d.date <= request.cutoff]
        deliveries[s.id] = sorted(ds, key=lambda d: natural_key(d.id))
    ev = Evidence(request, store.briefs.get(request.campaign), scopes, deliveries, store)
    ev.log.append(f"retrieved brief={'yes' if ev.brief else 'no'} scopes={[s.id for s in scopes]} "
                  f"deliveries={sum(len(v) for v in deliveries.values())}")
    return ev
