"""Typed, immutable records for every logical entity (see docs/CONTRACT.md)."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from typing import Any

_NUM_SPLIT = re.compile(r"(\d+)")


def natural_key(value: Any) -> tuple:
    """Sort key that orders ``ad_2`` before ``ad_10`` and is total over mixed types."""
    if value is None:
        return ((0, ""),)
    parts = _NUM_SPLIT.split(str(value))
    return tuple((1, int(p)) if p.isdigit() else (2, p) for p in parts)


@dataclass(frozen=True)
class Request:
    """One client decision."""

    id: str
    campaign: str
    question: str
    cutoff: date
    deadline: date | None
    budget: float
    objective: str
    success_event: str
    outcome_value: float | None
    incentive_cost: float | None
    secondary_metric: str
    secondary_operator: str
    secondary_limit: float
    extra: dict[str, Any] = field(default_factory=dict, compare=False)
    objective_label: str = ""


@dataclass(frozen=True)
class Brief:
    """Campaign brief document."""

    id: str
    text: str
    file: str


@dataclass(frozen=True)
class Ad:
    """Creative variant."""

    id: str
    campaign: str
    copy: str | None
    cta: str | None
    media: str | None
    is_client: bool
    brand: str | None


@dataclass(frozen=True)
class Scope:
    """Bookable (or peer) placement."""

    id: str
    request: str | None
    eligible: bool | None
    max_spend: float | None
    extra: dict[str, Any] = field(default_factory=dict, compare=False)
    label_fields: tuple[str, ...] = ()

    def label(self) -> str:
        """Human-readable descriptor from configured label columns (else all descriptive columns)."""
        keys = self.label_fields or tuple(sorted(self.extra))
        vals = [str(self.extra[k]) for k in keys if self.extra.get(k) not in (None, "")]
        return f"{self.id} ({' / '.join(vals[:4])})" if vals else self.id


@dataclass(frozen=True)
class Delivery:
    """One ad run in one scope."""

    id: str
    scope: str
    ad: str
    date: date | None
    spend: float
    extra: dict[str, Any] = field(default_factory=dict, compare=False)


@dataclass(frozen=True)
class OutcomeSnapshot:
    """Funnel/outcome count snapshot for a delivery."""

    id: str
    delivery: str
    event: str
    is_outcome: bool
    count: int | None
    reported_on: date
    settles_on: date | None
    definition: str | None


@dataclass(frozen=True)
class SecondarySnapshot:
    """Secondary-metric rate snapshot for a delivery."""

    id: str
    delivery: str
    metric: str
    numerator: int | None
    denominator: int | None
    window: int | None
    reported_on: date
    settles_on: date | None


@dataclass(frozen=True)
class AdLimit:
    """Ad-specific cap in a scope."""

    id: str
    scope: str
    ad: str
    max_spend: float | None
    capacity: int | None
    effective_on: date | None
    reported_on: date
    reason: str | None


@dataclass(frozen=True)
class ComparisonArm:
    """One (comparison, arm, delivery) assignment row."""

    comparison: str
    arm: str
    delivery: str
    assignment: str | None
    changed: str | None
    held_fixed: str | None
    reported_on: date


@dataclass(frozen=True)
class Segment:
    """Video segment engagement window."""

    id: str
    delivery: str
    start_ms: int
    end_ms: int
    start_count: int
    end_count: int
    cta_clicks: int | None
    reported_on: date


@dataclass
class Store:
    """All normalized records with lookup indexes."""

    requests: dict[str, Request]
    briefs: dict[str, Brief]
    ads: dict[str, Ad]
    scopes: dict[str, Scope]
    deliveries: dict[str, Delivery]
    outcomes: dict[str, OutcomeSnapshot]
    secondaries: dict[str, SecondarySnapshot]
    limits: dict[str, AdLimit]
    arms: list[ComparisonArm]
    segments: dict[str, Segment]
    bindings: dict[str, dict[str, str]] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.scopes_by_request: dict[str, list[Scope]] = {}
        for s in self.scopes.values():
            if s.request is not None:
                self.scopes_by_request.setdefault(s.request, []).append(s)
        self.deliveries_by_scope: dict[str, list[Delivery]] = {}
        for d in self.deliveries.values():
            self.deliveries_by_scope.setdefault(d.scope, []).append(d)
        self.outcomes_by_delivery: dict[str, list[OutcomeSnapshot]] = {}
        for o in self.outcomes.values():
            self.outcomes_by_delivery.setdefault(o.delivery, []).append(o)
        self.secondaries_by_delivery: dict[str, list[SecondarySnapshot]] = {}
        for s2 in self.secondaries.values():
            self.secondaries_by_delivery.setdefault(s2.delivery, []).append(s2)
        self.limits_by_scope: dict[str, list[AdLimit]] = {}
        for lim in self.limits.values():
            self.limits_by_scope.setdefault(lim.scope, []).append(lim)
        self.arms_by_delivery: dict[str, list[ComparisonArm]] = {}
        self.arms_by_comparison: dict[str, list[ComparisonArm]] = {}
        for a in self.arms:
            self.arms_by_delivery.setdefault(a.delivery, []).append(a)
            self.arms_by_comparison.setdefault(a.comparison, []).append(a)
        self.segments_by_delivery: dict[str, list[Segment]] = {}
        for seg in self.segments.values():
            self.segments_by_delivery.setdefault(seg.delivery, []).append(seg)
        for idx in (self.scopes_by_request, self.deliveries_by_scope, self.outcomes_by_delivery,
                    self.secondaries_by_delivery, self.limits_by_scope, self.arms_by_delivery,
                    self.arms_by_comparison, self.segments_by_delivery):
            for k in idx:
                idx[k].sort(key=lambda r: natural_key(getattr(r, "id", None) or (r.comparison, r.arm, r.delivery)))

    def known_ids(self) -> set[str]:
        """Every citable source ID in the store."""
        ids: set[str] = set(self.requests) | set(self.briefs) | set(self.ads) | set(self.scopes)
        ids |= set(self.deliveries) | set(self.outcomes) | set(self.secondaries)
        ids |= set(self.limits) | set(self.segments)
        ids |= {a.comparison for a in self.arms}
        return ids
