"""Configuration loading and validation.

A config file (TOML) binds a concrete dataset to the logical roles in
``docs/CONTRACT.md``. Paths inside the config are resolved relative to the
config file's own directory so the same code can run on any dataset.
"""
from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

ENTITY_NAMES: tuple[str, ...] = (
    "request", "brief", "ad", "scope", "delivery", "outcome",
    "secondary", "ad_limit", "comparison", "segment",
)
REQUIRED_ENTITIES: tuple[str, ...] = (
    "request", "ad", "scope", "delivery", "outcome", "secondary",
)
OUTPUT_ROLES: tuple[str, ...] = (
    "request_id", "allocations", "unallocated", "decision_metrics",
    "creative_recommendations", "comparisons", "evidence_refs", "rationale",
)
OBJECTIVES: tuple[str, ...] = (
    "minimize_cost_per_outcome", "maximize_outcomes", "maximize_net_value",
)


class ConfigError(ValueError):
    """Raised when a config file is missing, malformed or inconsistent."""


@dataclass(frozen=True)
class EntitySource:
    """Where one logical entity is read from and how its columns bind."""

    entity: str
    kind: str
    location: str
    table: str | None
    columns: dict[str, str]
    options: dict[str, Any]


@dataclass(frozen=True)
class Config:
    """Fully resolved runtime configuration."""

    path: Path
    entities: dict[str, EntitySource]
    values: dict[str, list[str]]
    objectives: dict[str, str]
    patterns: dict[str, Any]
    output_columns: list[tuple[str, str]]
    output_path: Path
    traces_dir: Path
    evaluation_dir: Path
    cache_dir: Path
    log_path: Path | None
    narrator: str = "template"
    narrator_model: str = ""
    narrator_params: dict[str, Any] = field(default_factory=dict)
    extra: dict[str, Any] = field(default_factory=dict)

    @property
    def header(self) -> list[str]:
        """Return the output CSV header in configured order."""
        return [name for _, name in self.output_columns]


def _resolve(base: Path, value: str) -> str:
    """Resolve a filesystem path relative to ``base``; leave URLs untouched."""
    if "://" in value:
        return value
    return str((base / value).resolve())


def load_config(path: str | Path, overrides: dict[str, str] | None = None) -> Config:
    """Load, validate and resolve a TOML config.

    ``overrides`` maps ``entity.location``-style keys (e.g. ``request.path``)
    to replacement values, applied before path resolution.
    """
    cfg_path = Path(path).resolve()
    if not cfg_path.is_file():
        raise ConfigError(f"config not found: {cfg_path}")
    try:
        with cfg_path.open("rb") as fh:
            raw = tomllib.load(fh)
    except tomllib.TOMLDecodeError as exc:
        raise ConfigError(f"{cfg_path}: invalid TOML: {exc}") from exc
    base = cfg_path.parent
    data_root = base / raw.get("data_root", ".")

    ents_raw = raw.get("entities")
    if not isinstance(ents_raw, dict):
        raise ConfigError("config needs an [entities] table")
    unknown = set(ents_raw) - set(ENTITY_NAMES)
    if unknown:
        raise ConfigError(f"unknown entities in config: {sorted(unknown)}")
    missing = [e for e in REQUIRED_ENTITIES if e not in ents_raw]
    if missing:
        raise ConfigError(f"config is missing required entities: {missing}")

    overrides = overrides or {}
    entities: dict[str, EntitySource] = {}
    for name, spec in sorted(ents_raw.items()):
        if not isinstance(spec, dict) or "kind" not in spec or "path" not in spec:
            raise ConfigError(f"entity '{name}' needs 'kind' and 'path'")
        loc = overrides.get(f"{name}.path", spec["path"])
        options = {k: (_resolve(data_root, str(v)) if k.endswith("_dir") else v)
                   for k, v in spec.items() if k not in {"kind", "path", "table", "columns"}}
        entities[name] = EntitySource(
            entity=name,
            kind=str(spec["kind"]),
            location=_resolve(data_root, str(loc)),
            table=spec.get("table"),
            columns={str(k): str(v) for k, v in spec.get("columns", {}).items()},
            options=options,
        )

    objectives = {str(k): str(v) for k, v in raw.get("objectives", {}).items()}
    bad = {v for v in objectives.values() if v not in OBJECTIVES}
    if bad:
        raise ConfigError(f"objective map targets unknown objectives: {sorted(bad)}")

    out = raw.get("output", {})
    cols = out.get("columns", [])
    output_columns = [(str(c["role"]), str(c["name"])) for c in cols]
    roles = [r for r, _ in output_columns]
    if sorted(roles) != sorted(OUTPUT_ROLES):
        raise ConfigError(f"output.columns must cover roles {list(OUTPUT_ROLES)} exactly; got {roles}")

    def p(key: str, default: str) -> Path:
        return Path(_resolve(base, str(out.get(key, default))))

    log_raw = out.get("log_path")
    values = {str(k): [str(x) for x in v] for k, v in raw.get("values", {}).items()}
    narr = raw.get("narrator", {})
    return Config(
        path=cfg_path,
        entities=entities,
        values=values,
        objectives=objectives,
        patterns=dict(raw.get("patterns", {})),
        output_columns=output_columns,
        output_path=Path(overrides.get("output.path", str(p("path", "output.csv")))),
        traces_dir=Path(overrides.get("output.traces_dir", str(p("traces_dir", "traces")))),
        evaluation_dir=Path(overrides.get("output.evaluation_dir", str(p("evaluation_dir", "evaluation")))),
        cache_dir=p("cache_dir", "cache"),
        log_path=Path(_resolve(base, str(log_raw))) if log_raw else None,
        narrator=str(narr.get("kind", "template")),
        narrator_model=str(narr.get("model", "")),
        narrator_params=dict(narr.get("params", {})),
        extra=dict(raw.get("extra", {})),
    )
