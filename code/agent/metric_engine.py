"""Generic metric operations chosen by declared semantics, never by metric name.

Each operation takes observations (value, unit, key, time, source id) and returns a result
together with its lineage (the source ids that contributed). An operation that the declared
semantics does not support, mixed units, or a missing numerator or denominator gives a
MetricError or an explicit ``None`` with a reason. It never gives a guessed number.

The decision engine (``metrics.pool``) implements "latest snapshot per key, then sum" for counts
and "ratio of summed parts" for rates. ``[semantics]`` must declare exactly those operations
(checked by ``check_semantics``), and ``integrity.verify_pooling`` recomputes every pool with
this module, independently of ``metrics.pool``.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Any, Iterable, Sequence


class MetricError(ValueError):
    """An aggregation that cannot be computed safely."""


@dataclass(frozen=True)
class Obs:
    """One observation of a value."""

    source_id: str
    value: float | None
    unit: str | None = None
    key: tuple[Any, ...] = ()
    at: date | None = None
    order: int = 0
    denominator: float | None = None  # only for ratio observations


@dataclass
class Result:
    """Aggregated value with lineage; ``value`` is None when it cannot be computed, with ``reason`` saying why."""

    value: float | None
    unit: str | None
    sources: list[str] = field(default_factory=list)
    reason: str | None = None


ADDITIVE = {"sum", "count", "latest_then_sum", "incremental_sum"}
OPS = ("sum", "count", "distinct_count", "min", "max", "mean", "weighted_mean", "ratio_of_sums",
       "latest", "latest_then_sum", "cumulative_latest", "incremental_sum")
GRAINS = ("entity", "event", "snapshot", "cumulative", "incremental", "aggregate")


def _unit(obs: Sequence[Obs]) -> str | None:
    units = {o.unit for o in obs if o.value is not None}
    if len(units) > 1:
        raise MetricError(f"incompatible units {sorted(map(str, units))}: convert to one unit before aggregating")
    return next(iter(units), None)


def _check_unique(obs: Sequence[Obs]) -> None:
    seen: set[str] = set()
    for o in obs:
        if o.source_id in seen:
            raise MetricError(f"duplicate contribution from {o.source_id!r}: one record would be counted twice")
        seen.add(o.source_id)


def latest_per_key(obs: Sequence[Obs]) -> dict[tuple[Any, ...], Obs]:
    """Latest observation per key by (time, source order). Same-time, different-value ties raise MetricError."""
    out: dict[tuple[Any, ...], Obs] = {}
    for o in obs:
        if o.at is None:
            raise MetricError(f"{o.source_id}: a snapshot needs an observation time")
        cur = out.get(o.key)
        if cur is None or (o.at, o.order) > (cur.at, cur.order):
            if cur is not None and cur.at == o.at and cur.value != o.value:
                raise MetricError(f"conflicting snapshots {cur.source_id} and {o.source_id} for key {o.key} on {o.at}")
            out[o.key] = o
        elif cur.at == o.at and cur.value != o.value:
            raise MetricError(f"conflicting snapshots {cur.source_id} and {o.source_id} for key {o.key} on {o.at}")
    return out


def aggregate(op: str, obs: Iterable[Obs]) -> Result:
    """Apply ``op`` to observations. Missing values make the result None (never zero)."""
    obs = list(obs)
    if op not in OPS:
        raise MetricError(f"unknown aggregation {op!r}; supported: {', '.join(OPS)}")
    _check_unique(obs)
    unit = _unit(obs)
    if op == "distinct_count":
        vals = {o.value for o in obs if o.value is not None}
        return Result(float(len(vals)), None, [o.source_id for o in obs])
    if op in ("latest", "cumulative_latest", "latest_then_sum"):
        last = latest_per_key(obs)
        chosen = [last[k] for k in sorted(last, key=repr)]
        if op != "latest_then_sum" and len(last) > 1:
            raise MetricError(f"{op} expects one key, got {len(last)}; use latest_then_sum to combine keys")
        obs = chosen
    if op == "ratio_of_sums":
        if any(o.value is None or o.denominator is None for o in obs):
            miss = [o.source_id for o in obs if o.value is None or o.denominator is None]
            return Result(None, unit, [o.source_id for o in obs], f"numerator or denominator missing in {miss}")
        den = sum(o.denominator for o in obs)  # type: ignore[misc]
        if den == 0:
            return Result(None, unit, [o.source_id for o in obs], "denominator is zero")
        return Result(sum(o.value for o in obs) / den, unit, [o.source_id for o in obs])  # type: ignore[misc]
    if any(o.value is None for o in obs):
        return Result(None, unit, [o.source_id for o in obs],
                      "missing value in " + ", ".join(o.source_id for o in obs if o.value is None))
    vals = [float(o.value) for o in obs]  # type: ignore[arg-type]
    ids = [o.source_id for o in obs]
    if op == "count":
        return Result(float(len(vals)), None, ids)
    if not vals:
        return Result(None, unit, ids, "no observations")
    if op in ("sum", "latest_then_sum", "incremental_sum"):
        return Result(sum(vals), unit, ids)
    if op in ("latest", "cumulative_latest"):
        return Result(vals[0], unit, ids)
    if op == "min":
        return Result(min(vals), unit, ids)
    if op == "max":
        return Result(max(vals), unit, ids)
    if op == "mean":
        return Result(sum(vals) / len(vals), unit, ids)
    # weighted_mean: weights ride in ``denominator``
    if any(o.denominator is None for o in obs):
        return Result(None, unit, ids, "weight missing")
    w = sum(o.denominator for o in obs)  # type: ignore[misc]
    if w == 0:
        return Result(None, unit, ids, "weights sum to zero")
    return Result(sum(v * o.denominator for v, o in zip(vals, obs)) / w, unit, ids)  # type: ignore[operator]


# What the decision engine implements for each declared value: (entity, field) -> allowed (grain, op)
# snapshot / cumulative: the latest report per delivery is the running value (restatements replace it);
# incremental: every visible report adds to the delivery's value (rates: numerators and denominators add).
ENGINE: dict[tuple[str, str], tuple[tuple[str, str], ...]] = {
    ("delivery", "spend"): (("event", "sum"),),
    ("outcome", "count"): (("snapshot", "latest_then_sum"), ("cumulative", "latest_then_sum"),
                           ("incremental", "incremental_sum")),
    ("secondary", "rate"): (("snapshot", "ratio_of_sums"), ("cumulative", "ratio_of_sums"),
                            ("incremental", "ratio_of_sums")),
}


def check_semantics(sem: dict[str, Any]) -> list[str]:
    """Declared [semantics] must cover every engine value and match what the engine implements."""
    errs: list[str] = []
    for (ent, fld), allowed in ENGINE.items():
        d = sem.get(ent, {})
        g, a = d.get("grain"), d.get("aggregation", {}).get(fld)
        alts = " or ".join(f"{x} / {y}" for x, y in allowed)
        if g is None or a is None:
            errs.append(f"semantics.{ent}: declare grain and aggregation.{fld} (the engine supports {alts})")
            continue
        if g not in GRAINS:
            errs.append(f"semantics.{ent}.grain: {g!r} is not one of {', '.join(GRAINS)}")
        if a not in OPS:
            errs.append(f"semantics.{ent}.aggregation.{fld}: {a!r} is not one of {', '.join(OPS)}")
        if (g, a) not in allowed and g in GRAINS and a in OPS:
            errs.append(f"semantics.{ent}: declared {g} / {a} for {fld}, but the decision engine only implements "
                        f"{alts}; the data cannot be used as declared (no decision is made)")
    for ent in sem:
        if ent not in {e for e, _ in ENGINE}:
            errs.append(f"semantics.{ent}: no engine value is defined for this entity")
    return errs
