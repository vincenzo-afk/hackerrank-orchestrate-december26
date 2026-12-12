"""Typed, immutable records for every logical entity (see config/schema.json).

Every record carries ``order``: its position in its source. Source order is
the only tie-break used anywhere; no meaning is read from an ID's text.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Any, Iterable, TypeVar

from .vocab import Cap, MetricKind, Op

T = TypeVar("T")


def by_order(records: Iterable[T]) -> list[T]:
    """Records sorted by source order."""
    return sorted(records, key=lambda r: r.order)  # type: ignore[attr-defined]


@dataclass(frozen=True)
class Request:
    """One client decision. Money is internal USD, rates internal percent."""

    id: str
    campaign: str
    question: str
    cutoff: date
    deadline: date | None
    budget: float
    objective: str
    objective_kind: MetricKind
    success_event: str
    outcome_value: float | None
    incentive_cost: float | None
    secondary_metric: str
    secondary_op: Op
    secondary_limit: float
    order: int = 0


@dataclass(frozen=True)
class Brief:
    """Campaign brief document."""

    id: str
    text: str
    file: str
    order: int = 0


@dataclass(frozen=True)
class Ad:
    """Creative variant."""

    id: str
    campaign: str
    copy: str | None
    cta: str | None
    media: str | None
    source: str  # ad_source enum value
    brand: str | None
    order: int = 0

    @property
    def is_client(self) -> bool:
        """True iff the ad belongs to the client (fundable source)."""
        return self.source == "client"


@dataclass(frozen=True)
class Scope:
    """Bookable (or peer) placement."""

    id: str
    request: str | None
    eligible: bool | None
    cap: Cap
    label_values: tuple[str, ...] = ()
    order: int = 0
    attributes: tuple[tuple[str, str | None], ...] = ()  # (column, value) from entities.scope.attribute_columns

    def attr(self, name: str) -> str | None:
        """Value of a declared scope attribute (None if absent or not declared)."""
        return dict(self.attributes).get(name)

    def label(self) -> str:
        """Human-readable descriptor from the configured label columns."""
        vals = [v for v in self.label_values if v]
        return f"{self.id} ({' / '.join(vals[:4])})" if vals else self.id


@dataclass(frozen=True)
class Delivery:
    """One ad run in one scope."""

    id: str
    scope: str
    ad: str
    date: date | None
    spend: float
    order: int = 0


@dataclass(frozen=True)
class OutcomeSnapshot:
    """Funnel/outcome count snapshot for a delivery."""

    id: str
    delivery: str
    event: str
    is_outcome: bool
    count: int | None
    status: str | None
    reported_on: date
    settles_on: date | None
    definition: str | None
    order: int = 0


@dataclass(frozen=True)
class SecondarySnapshot:
    """Secondary-metric rate snapshot for a delivery."""

    id: str
    delivery: str
    metric: str
    numerator: int | None
    denominator: int | None
    window: float | None
    status: str | None
    reported_on: date
    settles_on: date | None
    order: int = 0


@dataclass(frozen=True)
class AdLimit:
    """Ad-specific cap in a scope (cap kind already resolved from value and reason)."""

    id: str
    scope: str
    ad: str
    cap: Cap
    capacity: int | None
    effective_on: date | None
    reported_on: date
    reason: str | None
    order: int = 0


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
    order: int = 0
    status: str = "completed"     # comparison_input_status: completed | proposed
    p_value: float | None = None
    sample_size: int | None = None
    finding: str | None = None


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
    order: int = 0
    outcomes: int | None = None  # optional: qualifying outcomes per segment (schema field 'outcomes')


@dataclass
class Store:
    """All normalized records with lookup indexes (each index list in source order)."""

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
    extra: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        def index(records: Iterable[Any], key: str) -> dict[str, list[Any]]:
            out: dict[str, list[Any]] = {}
            for r in by_order(records):
                k = getattr(r, key)
                if k is not None:
                    out.setdefault(k, []).append(r)
            return out
        self.scopes_by_request = index(self.scopes.values(), "request")
        self.deliveries_by_scope = index(self.deliveries.values(), "scope")
        self.outcomes_by_delivery = index(self.outcomes.values(), "delivery")
        self.secondaries_by_delivery = index(self.secondaries.values(), "delivery")
        self.limits_by_scope = index(self.limits.values(), "scope")
        self.arms_by_delivery = index(self.arms, "delivery")
        self.arms_by_comparison = index(self.arms, "comparison")
        self.segments_by_delivery = index(self.segments.values(), "delivery")
        self.comparison_order = {c: rows[0].order for c, rows in self.arms_by_comparison.items()}

    def request_ids(self) -> list[str]:
        """Request IDs in source order."""
        return [r.id for r in by_order(self.requests.values())]

    def known_ids(self) -> frozenset[str]:
        """Every citable source ID in the store (computed once; the store is not mutated after build)."""
        cached = self.extra.get("_known_ids")
        if cached is None:
            ids: set[str] = set(self.requests) | set(self.briefs) | set(self.ads) | set(self.scopes)
            ids |= set(self.deliveries) | set(self.outcomes) | set(self.secondaries)
            ids |= set(self.limits) | set(self.segments)
            ids |= {a.comparison for a in self.arms}
            cached = self.extra["_known_ids"] = frozenset(ids)
        return cached  # type: ignore[return-value]
