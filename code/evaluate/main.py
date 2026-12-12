"""Evaluator CLI.

``python code/evaluate/main.py [--config C] [--output CSV] [--skip-determinism]``

Reads the agent's output CSV and traces, runs independent checks per case,
reruns the agent twice into temporary folders to prove byte-identical output,
and writes ``evaluation.md`` and ``usage_report.md``.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
from pathlib import Path
from typing import Sequence

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agent.emit import read_records, request_records  # noqa: E402
from agent.cli import DEFAULT_CONFIG, narration_on, overrides_from, run_agent  # noqa: E402
from agent.config import load_config  # noqa: E402
from agent.contract import build_store  # noqa: E402
from agent.emit import write_atomic  # noqa: E402
from evaluate.checks import CaseResult, check_case  # noqa: E402
from evaluate.report import evaluation_markdown, usage_markdown  # noqa: E402


def sha(text: str) -> str:
    """SHA-256 hex of UTF-8 text."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def load_traces(traces_dir: Path) -> dict[str, dict]:
    """Index agent traces by request ID (file names are not interpreted)."""
    out: dict[str, dict] = {}
    for f in sorted(traces_dir.glob("*.json")):
        body = json.loads(f.read_text(encoding="utf-8"))
        out[str(body.get("request_id"))] = dict(body.get("trace", {})) | {"_plan": body.get("plan", {})}
    return out


def evaluate(config: str, output: str | None = None, skip_determinism: bool = False,
             narration: bool | None = None, overrides: dict[str, str] | None = None) -> tuple[list[CaseResult], dict]:
    """Evaluate a generated output file; return per-case results and run facts."""
    cfg = load_config(config, overrides)
    store = build_store(cfg)
    out_path = Path(output) if output else cfg.output_path
    raw = out_path.read_bytes()
    header, recs = read_records(raw, cfg)
    rows = request_records(recs, cfg)
    roles = {role: name for role, name in cfg.output_columns}
    id_key = "request_id" if cfg.output_opts["granularity"] == "allocation" else roles["request_id"]
    ids = [r[id_key] for r in rows]
    expected_ids = set(store.requests) if cfg.output_opts["include"] == "all" else \
        {r for r in store.requests if r in ids}
    facts = {
        "requests_file": Path(cfg.entities["request"].location).name,
        "header_ok": header == cfg.header,
        "coverage_ok": len(ids) == len(set(ids)) and set(ids) == expected_ids,
        "sha256": hashlib.sha256(raw).hexdigest(), "deterministic": "skipped",
        "narrator": (f"{cfg.narration['provider']} ({cfg.narration.get('model', '')})"
                     if narration_on(cfg, narration) and cfg.narration["provider"] != "template"
                     else "off (deterministic template)"),
        "lf_only": b"\r" not in raw if cfg.output_opts["newline"] == "\n" else "n/a (CRLF declared)",
    }
    text: str | bytes = raw if cfg.output_opts["format"] == "sqlite" else raw.decode(cfg.output_opts["encoding"])
    if not skip_determinism:
        a = run_agent(cfg, narration)[3]
        b = run_agent(cfg, narration)[3]
        facts["deterministic"] = a == b and a == text
        if a != text:
            facts["deterministic_note"] = "rerun differs from the evaluated file"
    traces = load_traces(cfg.traces_dir)
    results = [check_case(r, cfg, store, traces.get(r[id_key])) for r in rows]
    missing = [i for i in store.request_ids() if i not in set(ids) and cfg.output_opts["include"] == "all"]
    for m in missing:
        cr = CaseResult(m)
        cr.decision.append("no plan in output")
        results.append(cr)
    return results, facts


def main(argv: Sequence[str] | None = None) -> int:
    """Run the evaluator and write both reports. Exit 1 if any case fails."""
    ap = argparse.ArgumentParser(prog="campaign-evaluator")
    ap.add_argument("--config", default=str(DEFAULT_CONFIG))
    ap.add_argument("--output", help="CSV to evaluate (default: config output path)")
    ap.add_argument("--requests", help="override the request source path")
    ap.add_argument("--traces-dir")
    ap.add_argument("--evaluation-dir")
    ap.add_argument("--narration", choices=["on", "off"], help="override config narration.enabled for reruns")
    ap.add_argument("--skip-determinism", action="store_true")
    a = ap.parse_args(argv)
    ov = overrides_from(a)
    narration = None if a.narration is None else a.narration == "on"
    results, facts = evaluate(a.config, a.output, a.skip_determinism, narration, ov)
    cfg = load_config(a.config, ov)
    write_atomic(cfg.evaluation_dir / "evaluation.md", evaluation_markdown(results, facts))
    usage_file = cfg.evaluation_dir / "run_usage.json"
    usage = json.loads(usage_file.read_text(encoding="utf-8")) if usage_file.is_file() else {"requests": len(results)}
    pricing = dict(cfg.narration.get("pricing", {}))
    prior_file = cfg.evaluation_dir / "prior_runs.json"
    prior = json.loads(prior_file.read_text(encoding="utf-8")) if prior_file.is_file() else []
    off_file = cfg.evaluation_dir / "vision_offline.json"
    offline = json.loads(off_file.read_text(encoding="utf-8")) if off_file.is_file() else []
    write_atomic(cfg.evaluation_dir / "usage_report.md",
                 usage_markdown(usage, pricing, prior, dict(cfg.vision.get("pricing", {})), offline))
    passed = sum(r.verdict == "PASS" for r in results)
    print(f"evaluated {len(results)} cases: {passed} PASS, {len(results) - passed} FAIL; "
          f"header_ok={facts['header_ok']} coverage_ok={facts['coverage_ok']} deterministic={facts['deterministic']}")
    return 0 if passed == len(results) and facts["header_ok"] and facts["coverage_ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
