"""Pairwise statistics for completed comparisons with two or more arms (deterministic, stdlib only).

The model is explicit: each arm's secondary metric is a binomial proportion (numerator successes
out of denominator trials, summed over the arm's deliveries at the cutoff). For every pair of
arms this module reports:

- a two-sided two-proportion z-test (pooled standard error);
- Holm-adjusted p-values over all pairs of the comparison (multiple-comparison correction);
- a Wilson confidence interval for each arm and a Wald interval for each difference;
- the power to detect the configured practical difference and the minimum detectable
  effect (MDE) at the configured power, both for the observed sample sizes.

A pair is classified as:

- insufficient_evidence: an arm's denominator is below the configured minimum;
- incomplete: an arm has no confirmed counts;
- (any pair) problems lists contamination: one delivery counted in two arms. Arms sharing a
  scope are listed as ``shared_scopes`` without judgement (randomized splits share scopes).
- significant_and_practical: the adjusted p is at most alpha and |difference| reaches the
  practical threshold;
- significant_not_practical: the adjusted p is at most alpha, but the difference is smaller
  than the threshold;
- inconclusive: otherwise.

The primary metric (outcomes per dollar) is not a proportion, and no distribution is declared
for it, so it is not tested here. Its comparison stays the recomputed, documented rule in
``compare.analyze_comparisons``. These statistics are written to the trace only and never change
an allocation.
"""
from __future__ import annotations

import math
from itertools import combinations
from typing import Any, Sequence


def _phi(x: float) -> float:
    return 0.5 * math.erfc(-x / math.sqrt(2))


def z_of(p: float) -> float:
    """Inverse standard normal CDF by bisection (deterministic, |error| < 1e-10)."""
    if not 0 < p < 1:
        raise ValueError("p must be in (0, 1)")
    lo, hi = -12.0, 12.0
    for _ in range(200):
        mid = (lo + hi) / 2
        if _phi(mid) < p:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def wilson(k: float, n: float, conf: float) -> tuple[float, float] | None:
    """Wilson score interval for k successes in n trials; None when n == 0."""
    if n <= 0:
        return None
    z = z_of(1 - (1 - conf) / 2)
    p = k / n
    den = 1 + z * z / n
    mid = (p + z * z / (2 * n)) / den
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return max(0.0, mid - half), min(1.0, mid + half)


def two_proportion(k1: float, n1: float, k2: float, n2: float) -> tuple[float, float]:
    """(difference p1 - p2, two-sided p-value) of the pooled two-proportion z-test."""
    p1, p2 = k1 / n1, k2 / n2
    pp = (k1 + k2) / (n1 + n2)
    se = math.sqrt(pp * (1 - pp) * (1 / n1 + 1 / n2))
    if se == 0:
        return p1 - p2, 1.0 if p1 == p2 else 0.0
    return p1 - p2, 2 * (1 - _phi(abs(p1 - p2) / se))


def holm(pvals: Sequence[float]) -> list[float]:
    """Holm step-down adjusted p-values (same order as the input)."""
    m = len(pvals)
    order = sorted(range(m), key=lambda i: (pvals[i], i))
    adj = [0.0] * m
    running = 0.0
    for rank, i in enumerate(order):
        running = max(running, min(1.0, (m - rank) * pvals[i]))
        adj[i] = running
    return adj


def power(p_base: float, delta: float, n1: float, n2: float, alpha: float) -> float:
    """Approximate power of the two-sided test to detect |delta| around p_base."""
    p2 = min(max(p_base + delta, 0.0), 1.0)
    se = math.sqrt(p_base * (1 - p_base) / n1 + p2 * (1 - p2) / n2)
    if se == 0:
        return 1.0 if delta else 0.0
    z = z_of(1 - alpha / 2)
    return _phi(abs(p2 - p_base) / se - z) + _phi(-abs(p2 - p_base) / se - z)


def mde(p_base: float, n1: float, n2: float, alpha: float, target_power: float) -> float | None:
    """Smallest absolute difference detectable with ``target_power``; None if not reachable within [0, 1]."""
    lo, hi = 0.0, max(1.0 - p_base, p_base)
    if power(p_base, hi if p_base + hi <= 1 else -hi, n1, n2, alpha) < target_power:
        return None
    sign = 1 if p_base <= 0.5 else -1
    for _ in range(100):
        mid = (lo + hi) / 2
        if power(p_base, sign * mid, n1, n2, alpha) < target_power:
            lo = mid
        else:
            hi = mid
    return hi


def analyze(arms: Sequence[dict[str, Any]], settings: dict[str, Any]) -> dict[str, Any]:
    """Statistics for one comparison.

    ``arms``: [{arm_id, successes, trials, delivery_ids, scope_ids}] with None counts when not confirmed.
    ``settings``: alpha, confidence, power, min_practical_difference (proportion), min_trials.
    """
    alpha, conf = float(settings["alpha"]), float(settings["confidence"])
    tpow, practical = float(settings["power"]), float(settings["min_practical_difference"])
    min_n = float(settings["min_trials"])
    per_arm, problems = [], []
    seen_del: dict[str, str] = {}
    seen_scope: dict[str, str] = {}
    shared: set[str] = set()
    for a in arms:
        k, n = a["successes"], a["trials"]
        ci = wilson(k, n, conf) if k is not None and n else None
        per_arm.append({"arm_id": a["arm_id"], "successes": k, "trials": n,
                        "rate": None if ci is None else k / n, "ci": None if ci is None else [round(ci[0], 6), round(ci[1], 6)]})
        for d in a.get("delivery_ids", []):
            if d in seen_del and seen_del[d] != a["arm_id"]:
                problems.append(f"contamination: delivery {d} is in arms {seen_del[d]} and {a['arm_id']}")
            seen_del.setdefault(d, a["arm_id"])
        for s in a.get("scope_ids", []):
            if s in seen_scope and seen_scope[s] != a["arm_id"]:
                shared.add(s)
            seen_scope.setdefault(s, a["arm_id"])
    pairs, raw_p = [], []
    for x, y in combinations(per_arm, 2):
        pr: dict[str, Any] = {"arms": [x["arm_id"], y["arm_id"]]}
        if x["rate"] is None or y["rate"] is None:
            pr["classification"] = "incomplete"
        elif min(x["trials"], y["trials"]) < min_n:
            pr["classification"] = "insufficient_evidence"
            pr["why"] = f"an arm has fewer than {min_n:g} trials"
        else:
            d, p = two_proportion(x["successes"], x["trials"], y["successes"], y["trials"])
            z = z_of(1 - (1 - conf) / 2)
            se = math.sqrt(x["rate"] * (1 - x["rate"]) / x["trials"] + y["rate"] * (1 - y["rate"]) / y["trials"])
            base = (x["successes"] + y["successes"]) / (x["trials"] + y["trials"])
            m = mde(base, x["trials"], y["trials"], alpha, tpow)
            pr.update({"difference": round(d, 6), "ci": [round(d - z * se, 6), round(d + z * se, 6)],
                       "p_value": round(p, 6),
                       "power_at_practical_difference": round(power(base, practical, x["trials"], y["trials"], alpha), 4),
                       "mde": None if m is None else round(m, 6)})
            raw_p.append((len(pairs), p))
        pairs.append(pr)
    adj = holm([p for _, p in raw_p])
    for (i, _), a in zip(raw_p, adj):
        pr = pairs[i]
        pr["p_adjusted"] = round(a, 6)
        sig = a <= alpha
        pr["classification"] = ("significant_and_practical" if sig and abs(pr["difference"]) >= practical
                                else "significant_not_practical" if sig else "inconclusive")
    return {"arms": per_arm, "pairs": pairs, "correction": "holm", "alpha": alpha, "problems": problems,
            # arms in one scope are normal for a randomized split; whether the split was clean is stated
            # only in free text (assignment), which is not interpreted here
            "shared_scopes": sorted(shared),
            "model": "binomial secondary proportion per arm; primary metric not tested (no declared distribution)"}
