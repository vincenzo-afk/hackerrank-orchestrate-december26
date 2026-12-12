"""Command-line interface: ``run`` (default) and ``check`` (startup contract check only)."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Sequence

from .config import Config, ConfigError, load_config
from .context import RunContext
from .contract import ContractError, build_store
from .emit import OutputContractError, render_csv, write_atomic, write_traces
from .ingest import SourceError
from .logtxt import append_entry, format_turn, now_iso
from .model import Store
from .narrate import GroqNarrator, Usage
from .reason import Plan, TemplateNarrator, plan_request
from .retrieve import evidence_for
from .validate import PlanViolation, enforce

DEFAULT_CONFIG = Path(__file__).resolve().parent.parent / "config" / "default.toml"
SEED = 0  # recorded for reproducibility; the decision path uses no randomness


def narration_on(cfg: Config, override: bool | None) -> bool:
    """Effective narration switch: CLI override, else config ``narration.enabled``."""
    return bool(cfg.narration["enabled"]) if override is None else override


def make_narrator(cfg: Config, enabled: bool) -> tuple[object, Usage]:
    """Build the narrator for the switch state and its usage tracker."""
    if not enabled or cfg.narration["provider"] == "template":
        return TemplateNarrator(), Usage()
    n = GroqNarrator(str(cfg.narration["model"]), cfg.cache_dir / "groq_narration.json",
                     params=dict(cfg.narration.get("params", {})))
    return n, n.usage


def run_agent(cfg: Config, narration: bool | None = None, narrator: object | None = None
              ) -> tuple[list[Plan], Store, Usage, str]:
    """Run the full pipeline; return (plans, store, usage, csv text). Raises on any violation.

    Plans are produced in request source order. ``narrator`` overrides the
    configured one (used by tests).
    """
    store = build_store(cfg)
    ctx = RunContext.from_config(cfg)
    usage = Usage()
    if narrator is None:
        narrator, usage = make_narrator(cfg, narration_on(cfg, narration))
    plans = [plan_request(evidence_for(store, store.requests[rid]), ctx, narrator)  # type: ignore[arg-type]
             for rid in store.request_ids()]
    enforce(plans, store, ctx, cfg.header)
    text = render_csv(plans, cfg)
    if isinstance(narrator, GroqNarrator):
        narrator.save()
    return plans, store, usage, text


def write_outputs(cfg: Config, plans: list[Plan], usage: Usage, text: str) -> None:
    """Write CSV, traces and the usage record."""
    write_atomic(cfg.output_path, text)
    write_traces(plans, cfg.traces_dir, cfg)
    usage_d = usage.to_dict() | {"requests": len(plans), "seed": SEED}
    write_atomic(cfg.evaluation_dir / "run_usage.json", json.dumps(usage_d, indent=1, sort_keys=True) + "\n")


def overrides_from(args: argparse.Namespace) -> dict[str, str]:
    """Config overrides from CLI flags."""
    pairs = {"request.path": getattr(args, "requests", None), "run.output_path": getattr(args, "output", None),
             "run.traces_dir": getattr(args, "traces_dir", None),
             "run.evaluation_dir": getattr(args, "evaluation_dir", None)}
    return {k: v for k, v in pairs.items() if v}


def main(argv: Sequence[str] | None = None) -> int:
    """Entry point. Exit codes: 0 ok, 2 config/contract error, 3 plan violation."""
    ap = argparse.ArgumentParser(prog="campaign-agent")
    ap.add_argument("command", nargs="?", default="run", choices=["run", "check"])
    ap.add_argument("--config", default=str(DEFAULT_CONFIG))
    ap.add_argument("--requests", help="override the request source path")
    ap.add_argument("--output", help="override the output CSV path")
    ap.add_argument("--traces-dir", help="override the traces directory")
    ap.add_argument("--evaluation-dir", help="override the evaluation directory")
    ap.add_argument("--narration", choices=["on", "off"], help="override config narration.enabled")
    ap.add_argument("--no-log", action="store_true", help="do not append a run entry to log.txt")
    a = ap.parse_args(argv)
    narration = None if a.narration is None else a.narration == "on"
    try:
        cfg = load_config(a.config, overrides_from(a))
        if a.command == "check":
            store = build_store(cfg)
            print(f"contract OK: {len(store.requests)} requests, {len(store.ads)} ads, {len(store.scopes)} scopes, "
                  f"{len(store.deliveries)} deliveries")
            return 0
        plans, store, usage, text = run_agent(cfg, narration)
        write_outputs(cfg, plans, usage, text)
    except (ConfigError, SourceError, ContractError, OutputContractError) as exc:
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
            "campaign-agent CLI", usage.model or "none (narration off or template)",
            [f"config={cfg.path.name}"]))
    return 0
