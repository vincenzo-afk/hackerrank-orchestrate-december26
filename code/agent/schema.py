"""Loader for ``code/config/schema.json``, the single source of truth for fields and config sections."""
from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

SCHEMA_PATH = Path(__file__).resolve().parent.parent / "config" / "schema.json"


@dataclass(frozen=True)
class FieldDef:
    """One logical field of an entity, as declared in the schema."""

    entity: str
    name: str
    type: str
    required: bool
    nullable: bool
    unique: bool = False
    references: str | None = None
    vocab: str | None = None
    kinds: tuple[str, ...] = ()
    min: float | None = None
    max: float | None = None

    @property
    def unit_type(self) -> str | None:
        """Unit family that must be declared in config for this field, if any."""
        return load_schema()["field_types"][self.type]["unit_type"]


@lru_cache(maxsize=4)
def load_schema(path: str | None = None) -> dict[str, Any]:
    """Parse the schema JSON (cached)."""
    with open(path or SCHEMA_PATH, encoding="utf-8") as fh:
        return json.load(fh)


def entity_names() -> list[str]:
    """All entities in schema order."""
    return list(load_schema()["entities"])


def entity_spec(entity: str) -> dict[str, Any]:
    """Raw schema block for an entity."""
    return load_schema()["entities"][entity]


def fields(entity: str) -> list[FieldDef]:
    """Typed field definitions for an entity, in schema order."""
    return list(_fields(entity))


@lru_cache(maxsize=64)
def _fields(entity: str) -> tuple[FieldDef, ...]:
    out = []
    for name, f in entity_spec(entity)["fields"].items():
        out.append(FieldDef(entity, name, f["type"], bool(f["required"]), bool(f["nullable"]),
                            bool(f.get("unique", False)), f.get("references"), f.get("vocab"),
                            tuple(f.get("kinds", ())), f.get("min"), f.get("max")))
    return tuple(out)


def enum_values(name: str) -> list[str]:
    """Members of an internal enum declared in the schema."""
    return list(load_schema()["enums"][name])


def unit_factors(unit_type: str) -> dict[str, float]:
    """Unit name -> multiplier into the internal unit for a unit family."""
    return dict(load_schema()["unit_types"][unit_type]["factors"])


def output_keys() -> list[str]:
    """Internal output keys that config [output.keys] must map."""
    return list(load_schema()["output"]["keys"])


def output_roles() -> list[str]:
    """Output column roles that config [[output.columns]] must cover."""
    return list(load_schema()["output"]["roles"])


def required_config_paths() -> list[str]:
    """Dotted config paths the schema marks as unconditionally required."""
    return [k for k, v in load_schema()["config_sections"].items() if v.get("required") is True]


def money_keys() -> set[str]:
    """Output keys whose values are money (converted to output.money_unit)."""
    return set(load_schema()["output"]["money_keys"])


def rate_keys() -> set[str]:
    """Output keys whose values are rates (converted to output.rate_unit)."""
    return set(load_schema()["output"]["rate_keys"])


def schema_version() -> int:
    """Version a config must declare in ``schema_version``."""
    return int(load_schema()["schema_version"])


def entity_options() -> dict[str, str]:
    """Documented per-entity config options (name -> meaning)."""
    return dict(load_schema()["entity_options"])


def option_names() -> set[str]:
    """Every individual entity option key accepted in config."""
    out: set[str] = set()
    for k in entity_options():
        out |= {x.strip() for x in k.split(",")}
    return out


def vision_fields() -> dict[str, str]:
    """Fixed keys and types of a vision description (``schema.json`` ``vision_fields``)."""
    return dict(load_schema()["vision_fields"])
