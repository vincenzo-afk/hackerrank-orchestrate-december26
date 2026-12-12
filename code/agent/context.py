"""Per-run settings handed to the reasoning modules (all taken from the validated Config)."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .config import Config
from .vocab import Op


@dataclass(frozen=True)
class RunContext:
    """Patterns, status rules and output words used while planning."""

    patterns: dict[str, Any]
    rules: dict[str, str]
    operator_words: dict[str, str]
    allocation_step: float
    metric_specs: dict[str, dict[str, Any]] = field(default_factory=dict)
    constraints: tuple[dict[str, Any], ...] = ()
    min_significance: float | None = None
    vision: dict[str, Any] = field(default_factory=dict)
    brief: dict[str, Any] = field(default_factory=dict)
    policy: dict[str, Any] = field(default_factory=dict)
    benchmarks: dict[str, Any] = field(default_factory=dict)
    language: dict[str, Any] = field(default_factory=dict)
    experiments: dict[str, Any] = field(default_factory=dict)
    grains: tuple[str, str] = ("snapshot", "snapshot")  # declared (outcome, secondary) grain

    @classmethod
    def from_config(cls, cfg: Config) -> "RunContext":
        """Build from a validated config."""
        from . import schema
        money = schema.unit_factors("money")
        cons = tuple(dict(c) | ({"amount": float(c["amount"]) * money[c.get("unit", "USD")]} if "amount" in c else {})
                     for c in cfg.constraints)
        return cls(cfg.patterns, cfg.status_rule, cfg.output.operator_words, cfg.allocation_step,
                   cfg.metric_specs, cons, cfg.comparisons.get("min_significance"),
                   cfg.vision, cfg.brief, cfg.policy, cfg.benchmarks, cfg.language,
                   {**cfg.raw.get("experiments", {}),
                    "min_practical_difference": float(cfg.raw.get("experiments", {}).get("min_practical_difference_pp", 0)) / 100},
                   (str(cfg.raw["semantics"]["outcome"]["grain"]), str(cfg.raw["semantics"]["secondary"]["grain"])))

    def metric_spec(self, name: str) -> dict[str, Any]:
        """Config spec of a metric (kind, and for ratios direction/num/den)."""
        return self.metric_specs.get(name, {})

    def constraints_for(self, request_id: str, kind: str) -> list[dict[str, Any]]:
        """Constraints of a kind that apply to a request (no ``request`` key = every request)."""
        return [c for c in self.constraints if c["kind"] == kind and c.get("request", request_id) == request_id]

    @property
    def exclude(self) -> list[str]:
        """Outcome measurement definitions excluded from ranking."""
        return list(self.patterns.get("exclude_definition", []))

    def op(self, op: Op) -> str:
        """Output word for an operator (used in prose)."""
        return self.operator_words[op.value]
