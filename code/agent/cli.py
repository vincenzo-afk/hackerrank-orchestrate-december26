"""Command-line interface: ``run`` (default) and ``validate-config``."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Sequence

from .config import Config, ConfigError, load_config
from .emit import render_csv, write_atomic, write_traces
from .ingest import SourceError
from .logtxt import append_entry, format_turn, now_iso
from .model import Store, natural_key
from .narrate import GroqNarrator, Usage
from .normalize import DataError, SchemaError, build_store
from .reason import Plan, TemplateNarrator, plan_request
from .retrieve import evidence_for
from .validate import PlanViolation, enforce

DEFAULT_CONFIG = Path(__file__).resolve().parent.parent / "configs" / "default.toml"
SEED = 0  # recorded for reproducibility; the decision path uses no randomness


def make_narrator(cfg: Config, kind: str | None) -> tuple[object, Usage]:
    """Build the configured narrator and its usage tracker."""
    kind = kind or cfg.narrator
    if kind == "groq":
        n = GroqNarrator(cfg.narrator_model, cfg.cache_dir / "groq_narration.json", params=cfg.narrator_params)
        return n, n.usage
    if kind != "template":
        raise ConfigError(f"unknown narrator '{kind}'")
    return TemplateNarrator(), Usage()


def run_agent(cfg: Config, narrator_kind: str | None = None) -> tuple[list[Plan], Store, Usage, str]:
    """Run the full pipeline; return (plans, store, usage, csv text). Raises on any violation."""
    store = build_store(cfg)
    narrator, usage = make_narrator(cfg, narrator_kind)
    plans = [plan_request(evidence_for(store, store.requests[rid]), cfg.patterns, narrator)  # type: ignore[arg-type]
             for rid in sorted(store.requests, key=natural_key)]
    enforce(plans, store, cfg.patterns, cfg.header)
    if isinstance(narrator, GroqNarrator):
        narrator.save()
    return plans, store, usage, render_csv(plans, cfg.output_columns)


def write_outputs(cfg: Config, plans: list[Plan], usage: Usage, text: str) -> None:
    """Write CSV, traces and the usage record."""
    write_atomic(cfg.output_path, text)
    write_traces(plans, cfg.traces_dir)
    usage_d = usage.to_dict() | {"requests": len(plans), "seed": SEED}
    write_atomic(cfg.evaluation_dir / "run_usage.json", json.dumps(usage_d, indent=1, sort_keys=True) + "\n")


def main(argv: Sequence[str] | None = None) -> int:
    """Entry point. Exit codes: 0 ok, 2 config/data error, 3 plan violation."""
    ap = argparse.ArgumentParser(prog="campaign-agent")
    ap.add_argument("command", nargs="?", default="run", choices=["run", "validate-config"])
    ap.add_argument("--config", default=str(DEFAULT_CONFIG))
    ap.add_argument("--requests", help="override the request source path")
    ap.add_argument("--output", help="override the output CSV path")
    ap.add_argument("--traces-dir", help="override the traces directory")
    ap.add_argument("--evaluation-dir", help="override the evaluation directory")
    ap.add_argument("--narrator", choices=["template", "groq"])
    ap.add_argument("--no-log", action="store_true", help="do not append a run entry to log.txt")
    a = ap.parse_args(argv)
    overrides = {k: v for k, v in {"request.path": a.requests, "output.path": a.output,
                                   "output.traces_dir": a.traces_dir,
                                   "output.evaluation_dir": a.evaluation_dir}.items() if v}
    try:
        cfg = load_config(a.config, overrides)
        if a.command == "validate-config":
            store = build_store(cfg)
            print(json.dumps(store.bindings, indent=1))
            return 0
        plans, store, usage, text = run_agent(cfg, a.narrator)
        write_outputs(cfg, plans, usage, text)
    except (ConfigError, SourceError, SchemaError, DataError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    except PlanViolation as exc:
        print(f"PLAN VIOLATION (nothing written): {exc}", file=sys.stderr)
        return 3
    funded = sum(bool(p.allocations) for p in plans)
    msg = f"wrote {len(plans)} plans to {cfg.output_path} ({funded} with allocations)"
    print(msg)
    if cfg.log_path and not a.no_log:
        append_entry(cfg.log_path, format_turn(
            now_iso(), "Campaign agent run", f"(automated run) python code/main.py --config {Path(a.config).name}",
            msg, [f"output={cfg.output_path.name}", f"traces={len(plans)} files", f"model_calls={usage.calls}"],
            "campaign-agent CLI", usage.model or "none (deterministic template narrator)",
            [f"config={cfg.path.name}"]))
    return 0
