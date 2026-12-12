"""Structured diagnostics: every refusal as {code, severity, message, source} records.

The human-readable error text is unchanged; this module classifies the same problems
into stable codes with source references (config key, file, row, column, record ids),
so a pipeline can act on them without parsing prose. Codes are listed in CODES.
"""
from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from typing import Any

# Ordered: the first matching pattern names the code. Kept small and testable.
CODES: dict[str, tuple[str, str]] = {
    # code: (exception kind, description)
    "CFG_NOT_FOUND": ("config", "config file missing"),
    "CFG_TOML": ("config", "config is not valid TOML"),
    "CFG_DRAFT": ("config", "config is an unreviewed suggest_config draft"),
    "CFG_SCHEMA_VERSION": ("config", "config targets another schema version"),
    "CFG_PATH_ESCAPE": ("config", "a data path resolves outside data_root"),
    "CFG_MISSING": ("config", "a required key is not declared"),
    "CFG_UNKNOWN_KEY": ("config", "an undeclared key, option or field"),
    "CFG_TIE_BREAK": ("config", "policy.tie_break not declared or not supported"),
    "CFG_INVALID": ("config", "a declared value is invalid"),
    "SRC_NOT_FOUND": ("source", "a source file is missing"),
    "SRC_UNSAFE": ("source", "an unsafe identifier or archive member"),
    "SRC_DECODE": ("source", "a source cannot be decoded or decompressed"),
    "SRC_READ": ("source", "a source cannot be read"),
    "CONTRACT_COLUMN": ("contract", "a configured column is not in the source"),
    "CONTRACT_VALUE": ("contract", "a cell does not parse under the declared format"),
    "CONTRACT_REFERENCE": ("contract", "a record references an id that does not exist"),
    "CONTRACT_DUPLICATE": ("contract", "a duplicate id or header"),
    "CONTRACT_OTHER": ("contract", "another contract problem"),
    "PLAN_VIOLATION": ("plan", "a plan breaks a hard constraint"),
    "OUTPUT_CONTRACT": ("output", "the output mapping is incomplete"),
    "MEMORY_LIMIT": ("resource", "a declared memory limit was exceeded"),
    "VISION": ("vision", "media description failed"),
}
_RULES: list[tuple[str, str]] = [
    ("CFG_NOT_FOUND", r"^config not found"), ("CFG_TOML", r"invalid TOML"),
    ("CFG_DRAFT", r"unreviewed draft"), ("CFG_SCHEMA_VERSION", r"targets schema_version"),
    ("CFG_PATH_ESCAPE", r"outside data_root"), ("CFG_TIE_BREAK", r"^policy\.tie_break"),
    ("CFG_MISSING", r"^missing config"), ("CFG_UNKNOWN_KEY", r"unknown option|not a field in schema|undeclared|unknown key"),
]
_SRC_RULES = [("SRC_NOT_FOUND", r"not found"), ("SRC_UNSAFE", r"refused|invalid SQL identifier"),
              ("SRC_DECODE", r"decode|decompress|not a zip")]
_CONTRACT_RULES = [("CONTRACT_COLUMN", r"column .*not found|not found.*column"),
                   ("CONTRACT_REFERENCE", r"unknown|does not exist|no such|not in "),
                   ("CONTRACT_DUPLICATE", r"duplicate"),
                   ("CONTRACT_VALUE", r"cannot parse|not a (number|date)|invalid|unit")]
_KEY = re.compile(r"^(?:missing config: )?((?:entities|run|output|policy|quality|semantics|experiments|constraints|"
                  r"vision|narration|brief|benchmarks|language|fx|patterns|rules|metrics)[\w.\[\]-]*)")
_FILE_ROW = re.compile(r"(?P<file>[\w.-]+\.(?:csv|tsv|json|jsonl|xlsx|sqlite|parquet|zip|gz|txt|md))"
                       r"(?:.*?\brow (?P<row>\d+))?(?:.*?\bcolumn '(?P<col>[^']+)')?")


@dataclass(frozen=True)
class Diagnostic:
    code: str
    severity: str
    message: str
    config_key: str = ""
    file: str = ""
    row: int = 0
    column: str = ""
    ids: tuple[str, ...] = field(default_factory=tuple)


def _match(rules: list[tuple[str, str]], msg: str, default: str) -> str:
    return next((c for c, pat in rules if re.search(pat, msg, re.I)), default)


def _where(msg: str) -> dict[str, Any]:
    out: dict[str, Any] = {}
    k = _KEY.match(msg)
    if k:
        out["config_key"] = k.group(1).rstrip(".:")
    f = _FILE_ROW.search(msg)
    if f:
        out["file"] = f.group("file")
        if f.group("row"):
            out["row"] = int(f.group("row"))
        if f.group("col"):
            out["column"] = f.group("col")
    return out


def from_exception(exc: BaseException) -> list[Diagnostic]:
    """Classify a refusal into diagnostics. Unknown exception types become one generic record."""
    name = type(exc).__name__
    if name == "ConfigError":
        msgs = list(getattr(exc, "problems", None) or [str(exc)])
        return [Diagnostic(_match(_RULES, m, "CFG_INVALID"), "error", m, **_where(m)) for m in msgs]
    if name == "ContractError":
        return [Diagnostic(_match(_CONTRACT_RULES, m, "CONTRACT_OTHER"), "error", m, **_where(m)) for m in exc.problems]
    if name == "SourceError":
        m = str(exc)
        return [Diagnostic(_match(_SRC_RULES, m, "SRC_READ"), "error", m, **_where(m))]
    if name == "IntegrityError":
        return [Diagnostic(f"DQ_{f.code.upper()}", f.severity, f.message, file=f.file, ids=tuple(f.ids))
                for f in exc.findings]
    fixed = {"PlanViolation": "PLAN_VIOLATION", "OutputContractError": "OUTPUT_CONTRACT",
             "MemoryLimitError": "MEMORY_LIMIT", "VisionError": "VISION"}
    return [Diagnostic(fixed.get(name, "INTERNAL"), "error", str(exc))]


def dumps(diags: list[Diagnostic]) -> str:
    """Stable JSON (sorted keys, LF) for the --diagnostics-json file."""
    return json.dumps({"diagnostics": [asdict(d) | {"ids": list(d.ids)} for d in diags],
                       "codes": sorted({d.code for d in diags})}, indent=2, sort_keys=True) + "\n"
