"""Unseen-dataset proof across three unrelated business domains.

Each domain is a synthetic dataset with its own vocabulary, column names, id scheme,
file formats and metric names, generated with its own config. The agent source is
hashed before and after: only configs and data differ. Every dataset is run through
the agent CLI and checked by the independent evaluator. Writes evaluation/domains.md.

    python tools/domains.py [--out DIR]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tools.generalize import run  # noqa: E402
from tools.synth import LOGICAL, SynthSpec  # noqa: E402


def _cols(prefix_map: dict[str, str], style) -> dict[str, dict[str, str]]:
    return {e: {k: style(prefix_map.get(e, e), k) for k in ks} for e, ks in LOGICAL.items()}


def specs() -> list[SynthSpec]:
    """Healthcare outreach, B2B SaaS trials, municipal utility enrollment."""
    ents = list(LOGICAL)
    return [
        SynthSpec(  # a clinic network spending on appointment-reminder outreach
            name="health_reminders_json", seed=101, n_campaigns=4, n_requests=30,
            files={e: ("json", f"{e}s.json", None) for e in ents} | {"brief": ("markdown_dir", "care_plans", None)},
            columns=_cols({"request": "case", "ad": "message", "scope": "cohort", "delivery": "send"},
                          lambda p, k: f"{p}_{k}"),
            id_prefix={"request": "CASE", "campaign": "CLINIC", "ad": "MSG", "scope": "COH", "delivery": "SEND",
                       "outcome": "VISIT", "secondary": "SAFE", "ad_limit": "QUOTA", "comparison": "TRIAL",
                       "segment": "CLIP"},
            channels=["sms", "email", "ivr_call"], markets=["Riverside", "Hillcrest", "Old Town"],
            events=["kept_appointment", "booked_screening"], metrics=["opt_out_rate", "complaint_rate"],
            objective_labels={"minimize_cost_per_outcome": "cost_per_kept_visit",
                              "maximize_outcomes": "most_kept_visits", "maximize_net_value": "net_care_value"},
            stage_values=("attended", "scheduled"), source_values=("clinic", "public_health"),
            eligible_values=("Y", "N"), brief_label="Clinic", per_arm_phrase="${n} per cohort arm"),
        SynthSpec(  # a B2B software vendor buying trial sign-ups
            name="saas_trials_sqlite", seed=202, n_campaigns=6, n_requests=45,
            files={e: ("sqlite", "warehouse.db", f"fact_{e}") for e in ents} | {"brief": ("markdown_dir", "gtm_docs", None)},
            columns=_cols({}, lambda p, k: f"{k.upper()}"),
            id_prefix={"request": "OPP", "campaign": "PRODUCT", "ad": "CREATIVE", "scope": "SEGMENT",
                       "delivery": "BURST", "outcome": "ACT", "secondary": "RISK", "ad_limit": "CAP",
                       "comparison": "EXP", "segment": "DEMO"},
            channels=["linkedin_sponsored", "g2_listing", "webinar_partner"], markets=["DACH", "Nordics", "UKI"],
            events=["activated_workspace", "paid_seat"], metrics=["trial_abuse_rate", "seat_refund_rate"],
            objective_labels={"minimize_cost_per_outcome": "CAC", "maximize_outcomes": "PIPELINE",
                              "maximize_net_value": "NET_ARR"},
            stage_values=("closed", "lead"), source_values=("own", "peer"), eligible_values=(1, 0),
            brief_label="Product", per_arm_phrase="${n} per arm", novel=True),
        SynthSpec(  # a municipal water utility promoting paperless billing enrollment
            name="utility_paperless_csv", seed=303, n_campaigns=3, n_requests=35,
            files={e: ("csv", f"{e.upper()}.csv", None) for e in ents} | {"brief": ("markdown_dir", "council_memos", None)},
            columns=_cols({}, lambda p, k: k.replace("_", " ").title().replace(" ", "")),
            id_prefix={"request": "WO", "campaign": "DIST", "ad": "NOTICE", "scope": "ROUTE", "delivery": "DROP",
                       "outcome": "ENR", "secondary": "REV", "ad_limit": "LIM", "comparison": "PILOT",
                       "segment": "SPOT"},
            channels=["bill_insert", "door_hanger", "app_push"], markets=["Ward 1", "Ward 2", "Ward 3", "Ward 4"],
            events=["enrolled_paperless"], metrics=["enrollment_reversal_rate"],
            objective_labels={"minimize_cost_per_outcome": "cost per enrollment",
                              "maximize_outcomes": "max enrollments", "maximize_net_value": "net savings"},
            stage_values=("confirmed", "started"), source_values=("utility", "neighbor_city"),
            eligible_values=("true", "false"), brief_label="District", per_arm_phrase="${n} each arm"),
    ]


def agent_hash() -> str:
    h = hashlib.sha256()
    for p in sorted((ROOT / "agent").rglob("*.py")):
        h.update(p.relative_to(ROOT).as_posix().encode() + b"\0" + p.read_bytes())
    return h.hexdigest()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT.parent / "synthetic_runs" / "domains"))
    a = ap.parse_args(argv)
    before = agent_hash()
    s = run(Path(a.out), specs())
    after = agent_hash()
    ok = all(r.get("agent_exit") == 0 and r.get("pass") == r.get("requests") for r in s) and before == after
    lines = ["# Unseen datasets from unrelated domains", "",
             "Generated by `tools/domains.py`. Only data and config differ; the agent source hash is "
             f"`{before[:16]}` before and `{after[:16]}` after the runs ({'unchanged' if before == after else 'CHANGED'}).", "",
             "| dataset | formats | requests | evaluator PASS | deterministic | funded |", "|---|---|---|---|---|---|"]
    for r in s:
        lines.append(f"| {r['dataset']} | {', '.join(r.get('formats', []))} | {r.get('requests')} | "
                     f"{r.get('pass')} | {r.get('deterministic')} | {r.get('funded')} |")
    (ROOT / "evaluation" / "domains.md").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(s, indent=1))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
