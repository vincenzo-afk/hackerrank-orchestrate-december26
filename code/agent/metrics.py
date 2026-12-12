"""Pooled metric computation shared by reasoning, comparisons and evaluation."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Sequence

from .model import Delivery, Request, Store
from .retrieve import outcome_state, secondary_state
from .vocab import MetricKind, Op

# Unit family of the primary value per metric kind (output words come from config [output.unit_words]).
PRIMARY_UNIT = {MetricKind.COST: "money", MetricKind.COUNT: "count", MetricKind.VALUE: "money",
                MetricKind.RATIO: "ratio"}


def effective_kind(kind: MetricKind, spec: dict | None = None) -> MetricKind:
    """A ratio declared as 'spend / outcomes' (lower is better) is cost per outcome by definition."""
    s = spec or {}
    if kind is MetricKind.RATIO and s.get("num") == "spend" and s.get("den") == "outcomes" \
            and s.get("direction") == "lower":
        return MetricKind.COST
    return kind


def primary_unit(kind: MetricKind, spec: dict | None = None) -> str:
    """Unit family of a primary value: money/count by kind; ratios are money per outcome or a plain ratio."""
    s = spec or {}
    if kind is MetricKind.RATIO:
        return "money" if s.get("num") in ("spend", "value") and s.get("den") == "outcomes" else "ratio"
    return PRIMARY_UNIT[kind]


def lower_is_better(kind: MetricKind, spec: dict | None = None) -> bool:
    """Direction of a primary metric: cost and 'lower' ratios are minimized."""
    return kind is MetricKind.COST or (kind is MetricKind.RATIO and (spec or {}).get("direction") == "lower")


@dataclass
class Pooled:
    """Pooled outcome and secondary evidence for a set of deliveries."""

    delivery_ids: list[str]
    spend: float
    outcomes: int | None
    outcome_status: str
    outcome_ids: list[str]
    excluded: list[tuple[str, str]]
    sec_num: int | None
    sec_den: int | None
    sec_status: str
    sec_ids: list[str]
    pending_until: list[str] = field(default_factory=list)

    @property
    def rate(self) -> float | None:
        """Secondary rate in percent, or None if not confirmed."""
        if self.sec_status != "confirmed" or not self.sec_den:
            return None
        return 100.0 * (self.sec_num or 0) / self.sec_den


def worst_status(statuses: Sequence[str]) -> str:
    """Combine statuses: any pending → pending; else any unavailable → unavailable."""
    if not statuses:
        return "unavailable"
    if "pending" in statuses:
        return "pending"
    if "unavailable" in statuses:
        return "unavailable"
    return "confirmed"


def pool(store: Store, request: Request, deliveries: Sequence[Delivery],
         exclude: Sequence[str], rules: dict[str, str], grains: tuple[str, str] = ("snapshot", "snapshot")) -> Pooled:
    """Pool spend, qualifying outcomes and secondary counts across deliveries.

    ``grains`` = declared (outcome, secondary) grain from [semantics]; see ``retrieve.outcome_state``.
    """
    ostates = [outcome_state(store, d.id, request.success_event, request.cutoff, rules, exclude, grains[0])
               for d in deliveries]
    sstates = [secondary_state(store, d.id, request.secondary_metric, request.cutoff, rules, grains[1])
               for d in deliveries]
    ost = worst_status([o.status for o in ostates])
    sst = worst_status([s.status for s in sstates])
    pending_until = [f"{o.report_id} settles {o.settles_on}" for o in ostates if o.settles_on]
    pending_until += [f"{s.report_id} settles {s.settles_on}" for s in sstates if s.settles_on]
    return Pooled(
        delivery_ids=[d.id for d in deliveries],
        spend=round(sum(d.spend for d in deliveries), 2),
        outcomes=sum(o.count or 0 for o in ostates) if ost == "confirmed" else None,
        outcome_status=ost,
        outcome_ids=[i for o in ostates if o.report_id and o.status != "unavailable" for i in (o.report_ids or (o.report_id,))]
        + [o.report_id for o in ostates if o.report_id and o.status == "unavailable"],
        excluded=[e for o in ostates for e in o.excluded],
        sec_num=sum(s.numerator or 0 for s in sstates) if sst == "confirmed" else None,
        sec_den=sum(s.denominator or 0 for s in sstates) if sst == "confirmed" else None,
        sec_status=sst,
        sec_ids=[i for s in sstates if s.report_id for i in (s.report_ids or (s.report_id,))],
        pending_until=pending_until,
    )


def meets_limit(rate: float | None, op: Op, limit: float) -> bool | None:
    """Apply the request operator; None if the rate is unknown. Equality passes for le/ge."""
    if rate is None:
        return None
    return op.holds(round(rate, 6), limit)


def primary_value(kind: MetricKind, p: Pooled, unit_value: float | None,
                  incentive: float | None, spec: dict | None = None) -> tuple[float | None, float | None]:
    """Return (reported primary value, rank score where higher is better) for a metric kind.

    A ``ratio`` metric divides two pooled sources declared in config (spend, outcomes, value);
    its rank follows the declared direction. An undefined ratio (zero denominator) has no value.
    """
    if p.outcome_status != "confirmed" or p.outcomes is None:
        return None, None
    if kind is MetricKind.RATIO:
        spec = spec or {}
        src = {"spend": p.spend, "outcomes": float(p.outcomes),
               "value": None if unit_value is None else p.outcomes * (unit_value - (incentive or 0.0))}
        num, den = src.get(spec.get("num", "")), src.get(spec.get("den", ""))
        if num is None or not den:
            return None, None
        v = num / den
        return v, (-v if spec.get("direction") == "lower" else v)
    if kind is MetricKind.COST:
        if p.outcomes == 0:
            return None, None
        v = p.spend / p.outcomes
        return v, -v
    if kind is MetricKind.COUNT:
        return float(p.outcomes), (p.outcomes / p.spend if p.spend else None)
    if kind is MetricKind.VALUE:
        if unit_value is None:
            return None, None
        v = p.outcomes * (unit_value - (incentive or 0.0)) - p.spend
        return v, (v / p.spend if p.spend else None)
    raise ValueError(f"metric kind {kind} cannot be a primary objective")


def fmt_primary(kind: MetricKind, value: float | None, spec: dict | None = None) -> str:
    """Short human text for a primary value (narration only)."""
    kind = effective_kind(kind, spec)
    if value is None:
        return "no settled primary value"
    if kind is MetricKind.COST:
        return f"${value:.2f} per qualifying outcome"
    if kind is MetricKind.COUNT:
        return f"{value:.0f} confirmed outcomes"
    if kind is MetricKind.RATIO:
        return f"ratio {value:.4g}"
    return f"${value:.2f} net value"
