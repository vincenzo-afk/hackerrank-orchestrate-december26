"""Peer-ad benchmarks and the ad-copy language check.

A peer result is a benchmark only: it is cited and described, never used to rank or
fund anything. A peer is used only when the outcome event (goal), every configured
audience attribute and the measurement window match the client's placement.
"""
from __future__ import annotations

import unicodedata
from dataclasses import dataclass
from typing import Any, Sequence

from .metrics import pool
from .model import Delivery, Scope, Store, by_order


@dataclass(frozen=True)
class Benchmark:
    """One matched peer delivery and its result."""

    client_scope: str
    peer_scope: str
    peer_ad: str
    delivery_id: str
    spend: float
    outcomes: int
    rate: float | None
    report_ids: tuple[str, ...]


def _windows(store: Store, delivery_ids: Sequence[str], metric: str, cutoff) -> set[float]:  # noqa: ANN001
    return {s.window for s in store.secondaries.values()
            if s.delivery in delivery_ids and s.metric == metric and s.reported_on <= cutoff and s.window is not None}


def _definitions(store: Store, delivery_ids: Sequence[str], event: str, cutoff) -> set[str | None]:  # noqa: ANN001
    return {o.definition for o in store.outcomes.values()
            if o.delivery in delivery_ids and o.event == event and o.is_outcome and o.reported_on <= cutoff}


def peer_benchmarks(ev: Any, ctx: Any) -> tuple[list[Benchmark], list[dict[str, Any]]]:
    """(used benchmarks, rejection records) for a request's eligible scopes.

    Rejections name the peer delivery and the first mismatched criterion (audience, goal, window).
    """
    store: Store = ev.store
    req = ev.request
    cfg = ctx.benchmarks
    if not cfg.get("enabled"):
        return [], []
    match = list(cfg.get("match_attributes", []))
    peers = [s for s in by_order(store.scopes.values()) if s.request is None]
    used: list[Benchmark] = []
    rejected: list[dict[str, Any]] = []
    for s in ev.scopes:
        if not s.eligible:
            continue
        own = [d for d in ev.deliveries.get(s.id, []) if store.ads[d.ad].is_client]
        if not own:
            continue
        own_ids = [d.id for d in own]
        own_win = _windows(store, own_ids, req.secondary_metric, req.cutoff)
        own_def = _definitions(store, own_ids, req.success_event, req.cutoff)
        for ps in peers:
            dels = [d for d in store.deliveries_by_scope.get(ps.id, [])
                    if not store.ads[d.ad].is_client and (d.date is None or d.date <= req.cutoff)]
            for d in dels:
                why = mismatch(s, ps, match)
                if why is None and not _definitions(store, [d.id], req.success_event, req.cutoff):
                    why = f"goal: no '{req.success_event}' outcome report"
                if why is None:
                    if not own_win or _windows(store, [d.id], req.secondary_metric, req.cutoff) != own_win:
                        why = "measurement window differs"
                    elif _definitions(store, [d.id], req.success_event, req.cutoff) != own_def:
                        why = "outcome measurement definition differs"
                if why is not None:
                    if why.startswith("audience") and len(rejected) > 50:
                        continue  # keep the trace small: audience mismatches are the common case
                    rejected.append({"client_scope": s.id, "peer_delivery": d.id, "reason": why})
                    continue
                p = pool(store, req, [d], ctx.exclude, ctx.rules, ctx.grains)
                if p.outcome_status != "confirmed" or not p.outcomes:
                    rejected.append({"client_scope": s.id, "peer_delivery": d.id, "reason": "peer outcome not confirmed"})
                    continue
                used.append(Benchmark(s.id, ps.id, d.ad, d.id, p.spend, p.outcomes, p.rate,
                                      tuple(dict.fromkeys(p.outcome_ids + p.sec_ids))))
    return used, rejected


def mismatch(client: Scope, peer: Scope, match: Sequence[str]) -> str | None:
    """First audience attribute that differs (or is missing), else None."""
    for a in match:
        cv, pv = client.attr(a), peer.attr(a)
        if cv is None or pv is None or cv != pv:
            return f"audience: {a} {pv!r} != client {cv!r}"
    return None


def benchmark_ref(b: Benchmark) -> list[dict[str, str]]:
    """Evidence refs for one used benchmark (every report id, each labelled as a benchmark)."""
    per = f"${b.spend / b.outcomes:.2f} per outcome" if b.outcomes else "no outcomes"
    txt = (f"Peer benchmark only, not a basis for allocation: {b.peer_ad} ({b.delivery_id}) in {b.peer_scope} "
           f"had {b.outcomes} outcomes on ${b.spend:g} spend ({per}); goal, audience and window match {b.client_scope}")
    return [{"source_id": rid, "detail": txt} for rid in b.report_ids]


# ------------------------------------------------------------------ language
def copy_scripts(text: str | None) -> set[str]:
    """Unicode script names (first word of each letter's character name) used by the letters of ``text``."""
    out: set[str] = set()
    for ch in text or "":
        if ch.isalpha():
            try:
                out.add(unicodedata.name(ch).split()[0])
            except ValueError:
                continue
    return out


def language_matches(copy: str | None, tag: str | None, scripts: dict[str, list[str]]) -> tuple[bool, str]:
    """(credit allowed, reason) for one arm: the copy's dominant script must belong to the audience language."""
    if not tag:
        return False, "audience language setting is missing"
    prefix = tag.split("-")[0].split("_")[0].lower()
    expected = scripts.get(prefix)
    if not expected:
        return False, f"no script declared for language '{tag}' (config language.scripts)"
    found = copy_scripts(copy)
    if not found:
        return False, "ad copy has no letters to check"
    counts: dict[str, int] = {}
    for ch in copy or "":
        if ch.isalpha():
            try:
                k = unicodedata.name(ch).split()[0]
            except ValueError:
                continue
            counts[k] = counts.get(k, 0) + 1
    dominant = max(counts, key=lambda k: (counts[k], k))
    if any(dominant.startswith(e) for e in expected):
        return True, f"copy script {dominant} matches audience language '{tag}'"
    return False, f"copy script {dominant} does not match audience language '{tag}'"


def arm_language_check(store: Store, deliveries: Sequence[Delivery], attr: str,
                       scripts: dict[str, list[str]]) -> list[tuple[str, bool, str]]:
    """(delivery id, ok, reason) for each arm delivery."""
    out = []
    for d in deliveries:
        scope = store.scopes.get(d.scope)
        ok, why = language_matches(store.ads[d.ad].copy, scope.attr(attr) if scope else None, scripts)
        out.append((d.id, ok, why))
    return out
