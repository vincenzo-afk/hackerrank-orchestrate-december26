"""Generalization proof: three synthetic datasets, same code, config-only changes.

``python code/tools/generalize.py [--out DIR]`` generates each dataset (with its
own config), runs the agent and the evaluator on it, and writes
``docs/GENERALIZATION.md``. No dataset-specific branch exists in ``agent/``.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from agent.cli import main as agent_main  # noqa: E402
from agent.config import load_config  # noqa: E402
from evaluate.main import evaluate  # noqa: E402
from tools.synth import SynthSpec, generate  # noqa: E402

CAMEL = {
    "request": {"id": "ticketId", "campaign": "programRef", "question": "askText", "cutoff": "asOfDate",
                "deadline": "decideBy", "budget": "budgetAmount", "objective": "goal", "success_event": "winEvent",
                "outcome_value": "valuePerWin", "incentive_cost": "incentivePerWin", "secondary_metric": "guardrail",
                "secondary_operator": "guardrailOp", "secondary_limit": "guardrailPct"},
    "ad": {"id": "creativeId", "campaign": "programRef", "copy": "bodyText", "cta": "buttonLabel",
           "media": "assetUri", "source": "ownership", "brand": "advertiser"},
    "scope": {"id": "placementId", "request": "ticketId", "market": "dma", "channel": "surface",
              "eligible": "bookable", "max_spend": "spendCapUsd"},
    "delivery": {"id": "flightId", "scope": "placementId", "ad": "creativeId", "date": "flightDate",
                 "spend": "mediaSpend", "impressions": "imps"},
    "outcome": {"id": "outcomeRowId", "delivery": "flightId", "event": "eventName", "stage": "funnelStage",
                "count": "eventCount", "reported_on": "publishedOn", "settles_on": "dueDate",
                "definition": "measurementNote"},
    "secondary": {"id": "guardRowId", "delivery": "flightId", "metric": "metricName", "numerator": "hits",
                  "denominator": "cohortSize", "window": "reviewWindowDays", "reported_on": "publishedOn",
                  "settles_on": "dueDate"},
    "ad_limit": {"id": "capId", "scope": "placementId", "ad": "creativeId", "max_spend": "capUsd",
                 "capacity": "unitsLeft", "effective_on": "startsOn", "reported_on": "publishedOn", "reason": "terms"},
    "comparison": {"comparison": "experimentId", "arm": "variantArm", "delivery": "flightId",
                   "assignment": "assignment", "changed": "treatment", "held_fixed": "controls",
                   "reported_on": "publishedOn"},
    "segment": {"id": "segmentId", "delivery": "flightId", "start_ms": "fromMs", "end_ms": "toMs",
                "start_count": "playsAtStart", "end_count": "playsAtEnd", "cta_clicks": "buttonTaps",
                "reported_on": "publishedOn"},
}

UPPER = {e: {k: f"{e[:3].upper()}_{k.upper()}" for k in fields} for e, fields in {
    "request": CAMEL["request"], "ad": CAMEL["ad"], "scope": CAMEL["scope"], "delivery": CAMEL["delivery"],
    "outcome": CAMEL["outcome"], "secondary": CAMEL["secondary"], "ad_limit": CAMEL["ad_limit"],
    "comparison": CAMEL["comparison"], "segment": CAMEL["segment"]}.items()}

TITLE = {e: {k: k.replace("_", " ").title() for k in fields} for e, fields in CAMEL.items()}


def specs() -> list[SynthSpec]:
    """The three generalization datasets."""
    ents = list(CAMEL)
    return [
        SynthSpec(
            name="alpha_json_camel", seed=11, n_campaigns=5, n_requests=40,
            files={e: ("json", f"{e}_feed.json", "records") for e in ents} | {"brief": ("markdown_dir", "program_notes", None)},
            columns=CAMEL,
            # names discovery cannot guess from synonyms are bound explicitly in config
            explicit={"request": ["campaign", "question", "success_event", "deadline", "secondary_operator", "secondary_limit"], "ad": ["campaign", "media"],
                      "scope": ["max_spend"], "secondary": ["id", "numerator"], "ad_limit": ["capacity"],
                      "comparison": ["arm", "changed", "held_fixed"], "segment": ["start_count", "end_count", "cta_clicks"],
                      "outcome": ["id", "definition"]},
            id_prefix={"request": "tkt", "campaign": "prog", "ad": "cr", "scope": "plc", "delivery": "flt",
                       "outcome": "orow", "secondary": "grow", "ad_limit": "cap", "comparison": "exp", "segment": "seg"},
            channels=["tiktok_spark", "pinterest_idea", "snap_story"], markets=["Lyon", "Porto", "Gdansk"],
            events=["kept_subscription", "booked_consult"], metrics=["chargeback_rate", "no_show_pct"],
            objective_labels={"minimize_cost_per_outcome": "lowest_cpa", "maximize_outcomes": "most_wins",
                              "maximize_net_value": "best_margin"},
            stage_values=("FINAL", "FUNNEL"), source_values=("OWNED", "COMPETITOR"), eligible_values=("yes", "no"),
            brief_label="Program Ref", per_arm_phrase="arm budget ${n}"),
        SynthSpec(
            name="beta_sqlite_upper_novel", seed=23, n_campaigns=7, n_requests=80,
            files={e: ("sqlite", f"wh_{e}.sqlite3", f"T_{e.upper()}") for e in ents} | {"brief": ("markdown_dir", "BRIEFS", None)},
            columns=UPPER, explicit={e: list(UPPER[e]) for e in UPPER if e != "scope"} | {
                "scope": ["id", "request", "eligible", "max_spend"]},
            id_prefix={"request": "REQ", "campaign": "CMP", "ad": "VAR", "scope": "SLOT", "delivery": "RUN",
                       "outcome": "OUT", "secondary": "SEC", "ad_limit": "LIM", "comparison": "AB", "segment": "SEGM"},
            channels=["ctv_hulu", "search_brand", "dooh_screen", "podcast_midroll"],
            markets=["Osaka", "Fukuoka", "Sapporo"], events=["activated_card", "funded_account"],
            metrics=["fraud_flag_rate", "kyc_fail_rate", "dispute_rate"],
            objective_labels={"minimize_cost_per_outcome": "CPA_MIN", "maximize_outcomes": "VOLUME_MAX",
                              "maximize_net_value": "NET_AFTER_INCENTIVE"},
            stage_values=("settled", "pre"), source_values=("first_party", "benchmark"), eligible_values=(1, 0),
            brief_label="Account Code", per_arm_phrase="{n} USD per arm".replace("{n}", "${n}"),
            unit_value_phrase="{ad} nets ${v} per activation".replace("{ad}", "{ad}"), novel=True),
        SynthSpec(
            name="gamma_mixed_http_title", seed=5, n_campaigns=3, n_requests=25,
            files={"request": ("csv", "Requests Q4.csv", None), "ad": ("csv", "creative_library.csv", None),
                   "scope": ("json", "placements.json", None), "delivery": ("http", "deliveries", None),
                   "outcome": ("http", "outcomes", None), "secondary": ("sqlite", "quality.db", "guardrails"),
                   "ad_limit": ("json", "caps.json", "caps"), "comparison": ("csv", "experiments.csv", None),
                   "segment": ("sqlite", "video.db", "segments"), "brief": ("markdown_dir", "Briefs", None)},
            columns=TITLE, explicit={"request": ["question", "success_event", "secondary_operator", "secondary_limit",
                                                 "outcome_value", "incentive_cost"],
                                     "ad": ["source", "media"], "scope": ["request", "max_spend"],
                                     "secondary": ["window"], "ad_limit": ["capacity", "effective_on"],
                                     "comparison": ["comparison", "changed", "held_fixed"],
                                     "segment": ["start_count", "end_count"], "outcome": ["definition"]},
            id_prefix={"request": "rq", "campaign": "brand", "ad": "v", "scope": "pl", "delivery": "d",
                       "outcome": "oc", "secondary": "qa", "ad_limit": "lim", "comparison": "test", "segment": "sg"},
            channels=["youtube_shorts", "reddit_feed"], markets=["Austin", "Denver"],
            events=["paid_trial_conversion"], metrics=["refund_within_14d_rate"],
            objective_labels={"minimize_cost_per_outcome": "Cost Per Conversion",
                              "maximize_outcomes": "Max Conversions", "maximize_net_value": "Net Contribution"},
            stage_values=("conversion", "micro"), source_values=("brand", "rival"), eligible_values=("true", "false"),
            brief_label="Brand Key", per_arm_phrase="${n} each arm"),
    ]


def run(out_dir: Path) -> list[dict]:
    """Generate, run and evaluate every dataset; return a summary row per dataset."""
    summary = []
    for spec in specs():
        d = out_dir / spec.name
        cfg_path = generate(d, spec)
        code = agent_main(["--config", str(cfg_path), "--no-log"])
        row = {"dataset": spec.name, "agent_exit": code}
        if code == 0:
            cfg = load_config(cfg_path)
            results, facts = evaluate(str(cfg_path))
            rows = list(csv.DictReader(cfg.output_path.read_text(encoding="utf-8").splitlines()))
            row.update({
                "requests": len(results), "pass": sum(r.verdict == "PASS" for r in results),
                "header_ok": facts["header_ok"], "coverage_ok": facts["coverage_ok"],
                "deterministic": facts["deterministic"],
                "funded": sum(r[cfg.header[1]] != "[]" for r in rows),
                "analyzed": sum('"analyzed"' in r[cfg.header[5]] for r in rows),
                "proposed": sum('"proposed"' in r[cfg.header[5]] for r in rows),
                "formats": sorted({s.kind for s in cfg.entities.values()}),
                "explicit_bindings": sum(len(s.columns) for s in cfg.entities.values()),
                "header": cfg.header[0],
            })
        summary.append(row)
    return summary


def main(argv: list[str] | None = None) -> int:
    """CLI entry: run all datasets and print a JSON summary."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT.parent / "synthetic_runs"))
    a = ap.parse_args(argv)
    s = run(Path(a.out))
    print(json.dumps(s, indent=1))
    return 0 if all(r.get("agent_exit") == 0 and r.get("pass") == r.get("requests") for r in s) else 1


if __name__ == "__main__":
    raise SystemExit(main())
