"""Policy catalog, priority, version and lint (evaluation stays in ``reason.build_candidates``/``allocate``).

Every business rule the engine applies is listed in ``RULES``, in the order it is applied, with the
config path that defines it and the trace wording it produces. The config declares
``policy.version`` (written to every trace) and ``policy.priority`` (must equal the engine order:
the order is a property of the engine, and declaring it makes a mismatch fail loudly instead of
being silently ignored). ``lint`` finds definitions that are invalid, duplicated, or in conflict
(a rule that can never be satisfied together with another), and constraints that name ids the data
does not have. Allocation optimization is separate and unchanged.
"""
from __future__ import annotations

from typing import Any

from .model import Store
from .reason import Blocker

# (rule id, config source, what it does, trace wording)
RULES: tuple[tuple[str, str, str, str], ...] = (
    ("eligibility", "entities.scope.columns.eligible", "only eligible scopes of the request are fundable",
     Blocker.SCOPE_INELIGIBLE.value),
    ("ownership", "vocab.ad_source", "only the client's own ads of the campaign are fundable", Blocker.NOT_CLIENT_AD.value),
    ("evidence_status", "status_rule", "pending or unavailable outcomes/secondaries block funding (never zero)",
     f"{Blocker.OUTCOME_PENDING.value} | {Blocker.OUTCOME_UNAVAILABLE.value} | {Blocker.SECONDARY_PENDING.value}"),
    ("secondary_limit", "request secondary_operator/secondary_limit", "the pooled secondary rate must meet the limit",
     Blocker.SECONDARY_MISSES.value),
    ("min_outcomes", "constraints (kind min_outcomes)", "a minimum number of confirmed outcomes",
     Blocker.TOO_FEW_OUTCOMES.value),
    ("min_net_value", "policy.min_net_value_per_usd", "value objectives need net value per $ above the floor",
     Blocker.VALUE_NOT_POSITIVE.value),
    ("caps", "entities.scope max_spend, entities.ad_limit, caps.null_policy, caps.reason_patterns",
     "spend never exceeds the smallest active cap; indivisible caps are all-or-nothing", Blocker.NO_ROOM.value),
    ("allocation_constraints", "constraints (min_spend, exclusive, requires)",
     "floors, mutual exclusion and required pairs bind during allocation", "skip"),
    ("hold", "policy.hold_requires_test", "budget left unallocated is held; optionally a test must be proposed", "hold"),
    ("test_constraints", "constraints (max_test_budget, test_deadline)", "a proposed test must fit budget and deadline",
     "comparison_proposed"),
)
ENGINE_ORDER = [r[0] for r in RULES]


TIE_BREAKS = ("file_order", "id_order")
"""file_order: ad position, then scope position, in their source files. id_order: ad id, then scope id."""


def check_config(policy: dict[str, Any], constraints: list[dict[str, Any]]) -> list[str]:
    """Static checks: version present, priority equals the engine order, constraints consistent."""
    errs: list[str] = []
    if not isinstance(policy.get("version"), str) or not policy.get("version"):
        errs.append("policy.version must be a non-empty string (it is written to every trace)")
    tb = policy.get("tie_break")
    if tb == "source_order":
        errs.append("policy.tie_break: 'source_order' was renamed 'file_order' (same behaviour); "
                    "declare file_order or id_order")
    elif tb not in TIE_BREAKS:
        errs.append(f"policy.tie_break: {tb!r} must be declared explicitly as one of {list(TIE_BREAKS)} "
                    f"(no default: ties change allocations, so the dataset owner chooses)")
    pr = policy.get("priority")
    if pr is not None and list(pr) != ENGINE_ORDER:
        errs.append(f"policy.priority {list(pr)} differs from the order the engine applies rules {ENGINE_ORDER}; "
                    f"reordering is not supported")
    return errs + lint(constraints)


def lint(constraints: list[dict[str, Any]]) -> list[str]:
    """Invalid, duplicated or conflicting constraint definitions."""
    errs: list[str] = []
    seen: dict[str, int] = {}
    for i, c in enumerate(constraints):
        key = repr(sorted(c.items()))
        if key in seen:
            errs.append(f"constraints[{i}] duplicates constraints[{seen[key]}]")
        seen.setdefault(key, i)
        k = c.get("kind")
        if k in ("min_spend", "max_test_budget") and float(c.get("amount", 0)) <= 0:
            errs.append(f"constraints[{i}] ({k}): amount must be > 0")
        if k == "min_outcomes" and int(c.get("n", 0)) < 0:
            errs.append(f"constraints[{i}] (min_outcomes): n must be >= 0 (0 is a no-op)")
        if k == "exclusive" and len(set(c.get("members", []))) < 2:
            errs.append(f"constraints[{i}] (exclusive): needs at least 2 distinct members")
    # conflict: A requires B while A and B are mutually exclusive for the same request -> A can never be funded
    for i, r in enumerate(constraints):
        if r.get("kind") != "requires":
            continue
        for j, x in enumerate(constraints):
            rq_r, rq_x = r.get("request"), x.get("request")
            if x.get("kind") != "exclusive" or (rq_r and rq_x and rq_r != rq_x):
                continue
            members = set(x.get("members", []))
            clash = [n for n in r.get("needs", []) if n != r.get("ad") and r.get("ad") in members and n in members]
            if clash:
                errs.append(f"constraints[{i}] (requires) and constraints[{j}] (exclusive) conflict: ad "
                            f"{r.get('ad')!r} needs {clash} but they are mutually exclusive, so it can never be funded")
    mins: dict[tuple[Any, Any], list[int]] = {}
    for i, c in enumerate(constraints):
        if c.get("kind") == "min_outcomes":
            mins.setdefault((c.get("request"), c.get("ad")), []).append(i)
    for key, idx in mins.items():
        if len(idx) > 1 and len({constraints[i]["n"] for i in idx}) > 1:
            errs.append(f"constraints{idx} (min_outcomes) give different n for the same target {key}; "
                        f"declare one")
    return errs


def lint_against_store(constraints: list[dict[str, Any]], store: Store) -> list[str]:
    """Constraints naming request or ad ids the data does not contain (reported as data-quality warnings:
    such a constraint never applies, which may be intended or a typo)."""
    errs: list[str] = []
    for i, c in enumerate(constraints):
        if "request" in c and c["request"] not in store.requests:
            errs.append(f"constraints[{i}].request {c['request']!r} is not a request id in the data")
        ads = [c.get("ad")] + list(c.get("needs", [])) + list(c.get("members", []))
        for a in [a for a in ads if a is not None]:
            if a not in store.ads:
                errs.append(f"constraints[{i}] names ad {a!r}, which is not in the data")
    return errs


def catalog(policy: dict[str, Any]) -> list[dict[str, str]]:
    """Rules with priority, source and wording (for docs and the trace header)."""
    return [{"priority": str(n), "rule": r, "source": s, "effect": e, "trace": t}
            for n, (r, s, e, t) in enumerate(RULES, start=1)] + [{"priority": "-", "rule": "version",
                                                                 "source": "policy.version",
                                                                 "effect": str(policy.get("version")), "trace": ""}]
