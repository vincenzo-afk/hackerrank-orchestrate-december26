"""Command-line interface: ``run`` (default) and ``check`` (startup contract check only)."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Sequence

from . import diagnostics, integrity, manifest, schema
from .config import Config, ConfigError, _resolve, load_config
from .context import RunContext
from .contract import ContractError, build_store
from .emit import OutputContractError, render, write_atomic, write_bytes, write_traces
from .ingest import SourceError
from .logtxt import append_entry, format_turn, now_iso
from .model import Store
from .narrate import GroqNarrator, Usage
from .reason import Plan, TemplateNarrator, plan_request
from .retrieve import evidence_for
from .validate import PlanViolation, enforce
from .vision import VisionClient, VisionError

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
                     params=dict(cfg.narration.get("params", {})), max_calls=cfg.narration.get("max_calls"),
                     endpoint=str(cfg.narration["endpoint"]), api_key_env=str(cfg.narration["api_key_env"]),
                     system_prompt=str(cfg.narration["system_prompt"]),
                     forbidden_new_claims=[str(w) for w in cfg.narration.get("forbidden_new_claims", [])])
    return n, n.usage


class MemoryLimitError(RuntimeError):
    """The loaded evidence is estimated to exceed run.max_memory_mb."""


def check_memory(cfg: Config, store: Store) -> None:
    """Stop with a clear message if the in-memory evidence store exceeds the declared limit (0 = no limit)."""
    limit = float(cfg.run_opts.get("max_memory_mb", 0))
    if not limit:
        return
    n = (len(store.requests) + len(store.ads) + len(store.scopes) + len(store.deliveries) + len(store.outcomes)
         + len(store.secondaries) + len(store.limits) + len(store.arms) + len(store.segments))
    est_mb = n * 600 / 1e6 + sum(len(r.question) for r in store.requests.values()) / 1e6
    if est_mb > limit:
        raise MemoryLimitError(f"evidence tables need ~{est_mb:,.0f} MB ({n:,} records), above run.max_memory_mb = "
                               f"{limit:g}; raise the limit or split the request file")


def make_vision(cfg: Config, enabled: bool | None) -> VisionClient | None:
    """Vision client when enabled (config vision.enabled, overridden by --vision)."""
    on = bool(cfg.vision["enabled"]) if enabled is None else enabled
    if not on:
        return None
    root = Path(_resolve(cfg.path.parent, str(cfg.raw["data_root"])))
    return VisionClient(cfg.vision, schema.vision_fields(), cfg.cache_dir / str(cfg.vision["cache_file"]), root)


def run_agent(cfg: Config, narration: bool | None = None, narrator: object | None = None,
              vision: VisionClient | None = None, vision_on: bool | None = None, report_all: bool = False
              ) -> tuple[list[Plan], Store, Usage, str]:
    """Run the full pipeline; return (plans, store, usage, rendered output). Raises on any violation.

    The rendered output is ``str`` for text formats (csv, json, jsonl) and ``bytes`` for sqlite.

    Plans are produced in request source order. ``narrator`` overrides the
    configured one (used by tests).
    """
    store = build_store(cfg)
    check_memory(cfg, store)
    integrity.enforce(integrity.profile(store, cfg))
    ctx = RunContext.from_config(cfg)
    usage = Usage()
    if narrator is None:
        narrator, usage = make_narrator(cfg, narration_on(cfg, narration))
    if vision is None:
        vision = make_vision(cfg, vision_on)
    every = int(cfg.run_opts.get("progress_every", 0))
    ids = store.request_ids()
    plans = []
    for i, rid in enumerate(ids, start=1):
        plans.append(plan_request(evidence_for(store, store.requests[rid]), ctx, narrator, vision))  # type: ignore[arg-type]
        if every and (i % every == 0 or i == len(ids)):
            print(f"planned {i}/{len(ids)} requests", file=sys.stderr, flush=True)
    enforce(plans, store, ctx, cfg.header, limit=None if report_all else 60)
    data = render(plans, cfg)
    text: str | bytes = data if cfg.output_opts["format"] == "sqlite" else data.decode(cfg.output_opts["encoding"])
    if isinstance(narrator, GroqNarrator):
        narrator.save()
    if vision is not None:
        vision.save()
        usage.vision = vision.usage.to_dict()  # type: ignore[attr-defined]
    return plans, store, usage, text


def write_outputs(cfg: Config, plans: list[Plan], usage: Usage, text: str | bytes, store: Store | None = None) -> None:
    """Write the output file, traces, the usage record and (with ``store``) the data-quality profile."""
    if store is not None:
        prof = integrity.profile(store, cfg)
        write_atomic(cfg.evaluation_dir / "data_quality.json", integrity.report_json(prof))
        write_atomic(cfg.evaluation_dir / "data_quality.md", integrity.report_markdown(prof))
    write_bytes(cfg.output_path, text if isinstance(text, bytes) else text.encode(cfg.output_opts["encoding"]))
    write_traces(plans, cfg.traces_dir, cfg)
    usage_d = usage.to_dict() | {"requests": len(plans), "seed": SEED}
    write_atomic(cfg.evaluation_dir / "run_usage.json", json.dumps(usage_d, indent=1, sort_keys=True) + "\n")
    out = text if isinstance(text, bytes) else text.encode(cfg.output_opts["encoding"])
    write_atomic(cfg.evaluation_dir / "run_manifest.json", manifest.dumps(manifest.build(cfg, out, cfg.traces_dir)))


def overrides_from(args: argparse.Namespace) -> dict[str, str]:
    """Config overrides from CLI flags."""
    pairs = {"request.path": getattr(args, "requests", None), "run.output_path": getattr(args, "output", None),
             "run.traces_dir": getattr(args, "traces_dir", None),
             "run.evaluation_dir": getattr(args, "evaluation_dir", None),
             "run.cache_dir": getattr(args, "cache_dir", None)}
    return {k: v for k, v in pairs.items() if v}


def _write_diagnostics(path: str | None, exc: BaseException) -> None:
    """Structured form of a refusal (agent/diagnostics.py); the stderr text is unchanged."""
    if path:
        Path(path).write_bytes(diagnostics.dumps(diagnostics.from_exception(exc)).encode("utf-8"))


def main(argv: Sequence[str] | None = None) -> int:
    """Entry point. Exit codes: 0 ok, 2 config/contract error, 3 plan violation."""
    ap = argparse.ArgumentParser(prog="campaign-agent")
    ap.add_argument("command", nargs="?", default="run", choices=["run", "check", "profile", "verify", "compat"])
    ap.add_argument("--config", default=str(DEFAULT_CONFIG))
    ap.add_argument("--requests", help="override the request source path")
    ap.add_argument("--output", help="override the output CSV path")
    ap.add_argument("--traces-dir", help="override the traces directory")
    ap.add_argument("--evaluation-dir", help="override the evaluation directory")
    ap.add_argument("--cache-dir", help="override the narration cache directory")
    ap.add_argument("--narration", choices=["on", "off"], help="override config narration.enabled")
    ap.add_argument("--vision", choices=["on", "off"], help="override config vision.enabled")
    ap.add_argument("--report-all", action="store_true",
                    help="on a plan violation, list every violation of every case (nothing is written either way)")
    ap.add_argument("--diagnostics-json", help="on refusal, also write structured diagnostics (codes, sources) here")
    ap.add_argument("--no-log", action="store_true", help="do not append a run entry to log.txt")
    a = ap.parse_args(argv)
    narration = None if a.narration is None else a.narration == "on"
    vision_on = None if a.vision is None else a.vision == "on"
    try:
        cfg = load_config(a.config, overrides_from(a))
        if a.command == "check":
            store = build_store(cfg)
            print(f"contract OK: {len(store.requests)} requests, {len(store.ads)} ads, {len(store.scopes)} scopes, "
                  f"{len(store.deliveries)} deliveries")
            return 0
        if a.command == "verify":
            def rerun() -> bytes:
                _, _, _, t = run_agent(cfg, narration, vision_on=vision_on)
                return t if isinstance(t, bytes) else t.encode(cfg.output_opts["encoding"])
            return manifest.main_verify(cfg, cfg.evaluation_dir / "run_manifest.json", rerun)
        if a.command == "compat":
            from . import compat
            mpath = cfg.evaluation_dir / "run_manifest.json"
            base = json.loads(mpath.read_text(encoding="utf-8")).get("schema_snapshot") if mpath.is_file() else None
            if base is None:
                print(f"no schema baseline in {mpath} (run once to record one)", file=sys.stderr)
                return 2
            diffs = compat.compare(base, compat.snapshot(cfg))
            for d in diffs:
                print(f"{d['kind']:10} {d['where']}: {d['message']}")
            breaking = sum(d["kind"] == "breaking" for d in diffs)
            print(f"{len(diffs)} difference(s), {breaking} breaking")
            return 2 if breaking else 0
        if a.command == "profile":
            prof = integrity.profile(build_store(cfg), cfg)
            print(integrity.report_markdown(prof), end="")
            return 2 if prof.by_severity("error") else 0
        plans, store, usage, text = run_agent(cfg, narration, vision_on=vision_on, report_all=a.report_all)
        write_outputs(cfg, plans, usage, text, store)
    except (ConfigError, SourceError, ContractError, OutputContractError, MemoryLimitError, VisionError, integrity.IntegrityError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        _write_diagnostics(a.diagnostics_json, exc)
        return 2
    except PlanViolation as exc:
        print(f"PLAN VIOLATION (nothing written): {exc}", file=sys.stderr)
        _write_diagnostics(a.diagnostics_json, exc)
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
