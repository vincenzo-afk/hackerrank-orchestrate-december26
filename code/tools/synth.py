"""Synthetic dataset generator for tests and the generalization proof.

Every naming choice (files, formats, columns, casing, IDs, channels, metric and
event names, objective labels, enum values, brief layout, question phrasing)
comes from a :class:`SynthSpec`, so datasets can differ from the kickoff data
in every surface detail while keeping the same logical structure. The
generator also writes a matching TOML config.
"""
from __future__ import annotations

import copy
import csv
import json
import random
import re
import sqlite3
import tomllib
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from agent.schema import schema_version
from tools import tomlw

LOGICAL: dict[str, list[str]] = {
    "request": ["id", "campaign", "question", "cutoff", "deadline", "budget", "objective", "success_event",
                "outcome_value", "incentive_cost", "secondary_metric", "secondary_operator", "secondary_limit"],
    "ad": ["id", "campaign", "copy", "cta", "media", "source", "brand"],
    "scope": ["id", "request", "market", "channel", "eligible", "max_spend"],
    "delivery": ["id", "scope", "ad", "date", "spend", "impressions"],
    "outcome": ["id", "delivery", "event", "stage", "count", "reported_on", "settles_on", "definition"],
    "secondary": ["id", "delivery", "metric", "numerator", "denominator", "window", "reported_on", "settles_on"],
    "ad_limit": ["id", "scope", "ad", "max_spend", "capacity", "effective_on", "reported_on", "reason"],
    "comparison": ["comparison", "arm", "delivery", "assignment", "changed", "held_fixed", "reported_on"],
    "segment": ["id", "delivery", "start_ms", "end_ms", "start_count", "end_count", "cta_clicks", "reported_on"],
}


@dataclass
class SynthSpec:
    """Surface-level choices for one synthetic dataset."""

    name: str
    seed: int = 7
    n_campaigns: int = 4
    n_requests: int = 12
    files: dict[str, tuple[str, str, str | None]] = field(default_factory=dict)  # entity -> (kind, name, table)
    columns: dict[str, dict[str, str]] = field(default_factory=dict)            # entity -> logical -> physical
    id_prefix: dict[str, str] = field(default_factory=dict)
    channels: list[str] = field(default_factory=lambda: ["feed_a", "feed_b", "video_c"])
    markets: list[str] = field(default_factory=lambda: ["North", "South", "East", "West"])
    events: list[str] = field(default_factory=lambda: ["qualified_signup", "kept_order", "verified_trial"])
    metrics: list[str] = field(default_factory=lambda: ["refund_rate", "churn_rate", "error_rate"])
    objective_labels: dict[str, str] = field(default_factory=lambda: {
        "minimize_cost_per_outcome": "cpa", "maximize_outcomes": "volume", "maximize_net_value": "profit"})
    stage_values: tuple[str, str] = ("outcome", "funnel")
    source_values: tuple[str, str] = ("campaign", "peer")
    eligible_values: tuple[Any, Any] = (1, 0)
    brief_label: str = "Campaign ID"
    per_arm_phrase: str = "${n} per arm"
    unit_value_phrase: str = "unit margin ${v} on {ad}"
    novel: bool = False


def _phys(spec: SynthSpec, entity: str, logical: str) -> str:
    return spec.columns.get(entity, {}).get(logical, logical)


def _pid(spec: SynthSpec, entity: str, n: int) -> str:
    return f"{spec.id_prefix.get(entity, entity)}_{n}"


def generate(out_dir: Path, spec: SynthSpec) -> Path:
    """Write the dataset and a config; return the config path."""
    rng = random.Random(spec.seed)
    out_dir.mkdir(parents=True, exist_ok=True)
    data: dict[str, list[dict[str, Any]]] = {k: [] for k in LOGICAL}
    briefs: list[tuple[str, str]] = []
    counters: dict[str, int] = {k: 0 for k in LOGICAL}

    def nid(entity: str) -> str:
        counters[entity] += 1
        return _pid(spec, entity, counters[entity])

    camp_ads: dict[str, list[str]] = {}
    for ci in range(1, spec.n_campaigns + 1):
        cid = _pid(spec, "campaign", ci)
        briefs.append((f"brief-{ci}.md", f"# Brand {ci}\n\n- **{spec.brief_label}** `{cid}`\n\nGoal: grow "
                       f"{spec.events[ci % len(spec.events)]}.\n"))
        ads = []
        for k in range(3):
            aid = nid("ad")
            ads.append(aid)
            data["ad"].append({"id": aid, "campaign": cid, "copy": f"Variant {k} line one. Second line.",
                               "cta": ["Sign up", "Order", "Try"][k], "media": f"media/{aid}.mp4",
                               "source": spec.source_values[0], "brand": f"Brand {ci}"})
        peer = nid("ad")
        data["ad"].append({"id": peer, "campaign": cid, "copy": "Peer line.", "cta": "Go", "media": "",
                           "source": spec.source_values[1], "brand": "Peer"})
        camp_ads[cid] = ads

    base = date(2026, 3, 1)
    for ri in range(1, spec.n_requests + 1):
        rid = nid("request")
        ci = (ri - 1) % spec.n_campaigns + 1
        cid = _pid(spec, "campaign", ci)
        cutoff = base + timedelta(days=ri * 3)
        kind = ri % 5
        objective = {0: "maximize_outcomes", 1: "maximize_net_value"}.get(kind, "minimize_cost_per_outcome")
        event = spec.events[ci % len(spec.events)]
        metric = spec.metrics[ci % len(spec.metrics)]
        op = ">=" if ri % 7 == 0 else "<="
        limit = 85.0 if op == ">=" else float(rng.choice([8, 10, 12]))
        budget = float(rng.randint(60, 200))
        wants_test = ri % 3 == 0
        question = f"Where should the ${budget:g} go for {cid}?"
        if wants_test:
            question += f" Also propose a test of the opening; media is {spec.per_arm_phrase.format(n=20)}."
        outcome_value = 12.0 if objective == "maximize_net_value" else None
        incentive = None
        if spec.novel and objective == "maximize_net_value":
            # Novel request type: net value after a per-outcome incentive, with a different
            # contribution per ad stated only in the free-text question.
            incentive = 2.0
            outcome_value = None
            margins = ", ".join(spec.unit_value_phrase.format(v=10 + 3 * k, ad=a)
                                for k, a in enumerate(camp_ads[cid]))
            question += f" Count net value after the incentive; {margins}."
        data["request"].append({"id": rid, "campaign": cid, "question": question, "cutoff": cutoff.isoformat(),
                                "deadline": (cutoff + timedelta(days=3)).isoformat(), "budget": budget,
                                "objective": spec.objective_labels[objective], "success_event": event,
                                "outcome_value": outcome_value, "incentive_cost": incentive,
                                "secondary_metric": metric, "secondary_operator": op, "secondary_limit": limit})
        for si in range(3):
            sid = nid("scope")
            eligible = si < 2
            cap = float(rng.randint(30, 90)) if si == 0 else (None if ri % 2 else float(rng.randint(40, 80)))
            data["scope"].append({"id": sid, "request": rid, "market": spec.markets[si % len(spec.markets)],
                                  "channel": spec.channels[(ri + si) % len(spec.channels)],
                                  "eligible": spec.eligible_values[0] if eligible else spec.eligible_values[1],
                                  "max_spend": cap if eligible else None})
            dels = []
            for ai, aid in enumerate(camp_ads[cid]):
                did = nid("delivery")
                spend = float(rng.randint(40, 100))
                data["delivery"].append({"id": did, "scope": sid, "ad": aid,
                                         "date": (cutoff - timedelta(days=8)).isoformat(),
                                         "spend": spend, "impressions": rng.randint(1000, 9000)})
                dels.append(did)
                rep = (cutoff - timedelta(days=4)).isoformat()
                pending = (ri + ai) % 6 == 0
                cnt = rng.randint(5, 30)
                data["outcome"].append({"id": nid("outcome"), "delivery": did, "event": event,
                                        "stage": spec.stage_values[0], "count": None if pending else cnt,
                                        "reported_on": rep,
                                        "settles_on": (cutoff + timedelta(days=2)).isoformat() if pending else None,
                                        "definition": None})
                data["outcome"].append({"id": nid("outcome"), "delivery": did, "event": "click_through",
                                        "stage": spec.stage_values[1], "count": cnt * 5, "reported_on": rep,
                                        "settles_on": None, "definition": None})
                if (ri + ai) % 4 == 1:  # inflated dashboard snapshot that must be excluded
                    data["outcome"].append({"id": nid("outcome"), "delivery": did, "event": event,
                                            "stage": spec.stage_values[0], "count": cnt * 9, "reported_on":
                                            (cutoff - timedelta(days=1)).isoformat(), "settles_on": None,
                                            "definition": "Dashboard placeholder. Signed report controls."})
                if (ri + ai) % 5 == 2:  # a post-cutoff report that must be ignored
                    data["outcome"].append({"id": nid("outcome"), "delivery": did, "event": event,
                                            "stage": spec.stage_values[0], "count": cnt * 7, "reported_on":
                                            (cutoff + timedelta(days=1)).isoformat(), "settles_on": None,
                                            "definition": None})
                den = rng.randint(20, 40)
                if op == "<=":
                    num = rng.choice([0, 1, 2, int(den * 0.3)])
                else:
                    num = rng.choice([den, den - 1, int(den * 0.6)])
                sec_pending = (ri + ai) % 7 == 3
                data["secondary"].append({"id": nid("secondary"), "delivery": did, "metric": metric,
                                          "numerator": None if sec_pending else num, "denominator": den,
                                          "window": 7, "reported_on": rep,
                                          "settles_on": (cutoff + timedelta(days=3)).isoformat() if sec_pending else None})
                if ai == 0 and si == 0 and ri % 2 == 0:
                    data["ad_limit"].append({"id": nid("ad_limit"), "scope": sid, "ad": aid,
                                             "max_spend": float(rng.randint(15, 30)), "capacity": None,
                                             "effective_on": rep, "reported_on": rep,
                                             "reason": "Operations cleared limited additional spend."})
                    data["ad_limit"].append({"id": nid("ad_limit"), "scope": sid, "ad": aid, "max_spend": 500.0,
                                             "capacity": None, "effective_on": (cutoff + timedelta(days=5)).isoformat(),
                                             "reported_on": rep, "reason": "Next window after current booking."})
                if ai == 1 and si == 0 and wants_test:
                    for s_i, (st, en) in enumerate([(0, 3000), (3000, 6000), (6000, 9000)]):
                        starts = 1000 - s_i * 200
                        data["segment"].append({"id": nid("segment"), "delivery": did, "start_ms": st, "end_ms": en,
                                                "start_count": starts, "end_count": starts - 150,
                                                "cta_clicks": [5, 40, 12][s_i], "reported_on": rep})
            if si == 0 and ri % 4 == 0:
                comp = nid("comparison")
                for arm_i, did in enumerate(dels[:2]):
                    data["comparison"].append({
                        "comparison": comp, "arm": f"arm_{arm_i + 1}", "delivery": did,
                        "assignment": "Randomized split of the eligible audience.",
                        "changed": "The headline changed from benefit-led to price-led.",
                        "held_fixed": "Both arms shared audience, placement, offer, and spend.",
                        "reported_on": (cutoff - timedelta(days=2)).isoformat()})

    for entity, rows in data.items():
        kind, fname, table = spec.files[entity]
        cols = [_phys(spec, entity, f) for f in LOGICAL[entity]]
        prow = [{_phys(spec, entity, k): v for k, v in r.items()} for r in rows]
        _write(out_dir, kind, fname, table, cols, prow)
    bdir = out_dir / spec.files.get("brief", ("markdown_dir", "briefs", None))[1]
    bdir.mkdir(exist_ok=True)
    for fname, text in briefs:
        (bdir / fname).write_text(text, encoding="utf-8")
    return _write_config(out_dir, spec)


def _write(out_dir: Path, kind: str, fname: str, table: str | None, cols: list[str],
           rows: list[dict[str, Any]]) -> None:
    if kind == "csv":
        with open(out_dir / fname, "w", encoding="utf-8", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=cols, lineterminator="\n")
            w.writeheader()
            for r in rows:
                w.writerow({k: ("" if v is None else v) for k, v in r.items()})
    elif kind == "sqlite":
        path = out_dir / fname
        con = sqlite3.connect(path)
        con.execute(f'drop table if exists "{table}"')
        con.execute(f'create table "{table}" ({", ".join(chr(34) + c + chr(34) for c in cols)})')
        con.executemany(f'insert into "{table}" values ({",".join("?" * len(cols))})',
                        [[r.get(c) for c in cols] for r in rows])
        con.commit()
        con.close()
    elif kind in ("json", "http"):
        target = out_dir / ("fixtures" if kind == "http" else ".") / (fname if kind == "json" else f"{fname}.json")
        target.parent.mkdir(parents=True, exist_ok=True)
        payload: Any = {table: rows} if table else rows
        target.write_text(json.dumps(payload, indent=1), encoding="utf-8")
    else:
        raise ValueError(kind)


DEFAULT_CONFIG = Path(__file__).resolve().parents[1] / "config" / "default.toml"
SHARED_SECTIONS = ("dates", "numbers", "vocab", "status_rule", "caps", "narration", "output", "vision", "brief", "policy",
                   "benchmarks", "language", "quality", "semantics", "experiments")
UNITS = {"request": {"budget": "USD", "outcome_value": "USD", "incentive_cost": "USD", "secondary_limit": "percent"},
         "scope": {"max_spend": "USD"}, "delivery": {"spend": "USD"}, "secondary": {"window": "days"},
         "ad_limit": {"max_spend": "USD"}, "segment": {"start_ms": "ms", "end_ms": "ms"}}
KIND_OF_OBJECTIVE = {"minimize_cost_per_outcome": "cost", "maximize_outcomes": "count", "maximize_net_value": "value"}
SCHEMA_FIELDS_ABSENT = {"outcome": ["status"], "secondary": ["status", "value"],
                        "comparison": ["status", "p_value", "sample_size", "finding"],
                        "segment": ["outcomes"]}


def base_config() -> dict[str, Any]:
    """Shared (dataset-independent) sections copied from config/default.toml."""
    with open(DEFAULT_CONFIG, "rb") as fh:
        full = tomllib.load(fh)
    return {k: copy.deepcopy(full[k]) for k in SHARED_SECTIONS} | {"patterns": copy.deepcopy(full["patterns"])}


def config_dict(spec: SynthSpec) -> dict[str, Any]:
    """The full strict config for a synthetic dataset, as a dict."""
    cfg = base_config()
    cfg["output"]["columns"][0]["name"] = "request_key"
    cfg["narration"]["enabled"] = False
    cfg["narration"]["provider"] = "template"
    cfg["vocab"]["ad_source"] = {"client": [str(spec.source_values[0])], "peer": [str(spec.source_values[1])]}
    cfg["vocab"]["stage"] = {"outcome": [str(spec.stage_values[0])], "funnel": [str(spec.stage_values[1])]}
    cfg["vocab"]["boolean"] = {"true": [str(spec.eligible_values[0])], "false": [str(spec.eligible_values[1])]}
    entities: dict[str, Any] = {}
    for entity in LOGICAL:
        kind, fname, table = spec.files[entity]
        e: dict[str, Any] = {"kind": kind, "path": f"offline://{fname}" if kind == "http" else fname}
        if table and kind in ("sqlite", "json", "http"):
            e["table"] = table
        if kind == "http":
            e["fixtures_dir"] = "fixtures"
        if kind == "csv":
            e |= {"delimiter": ",", "quotechar": '"', "encoding": "utf-8"}
        if entity == "scope":
            e["label_columns"] = [_phys(spec, "scope", "market"), _phys(spec, "scope", "channel")]
        if entity in SCHEMA_FIELDS_ABSENT:
            e["absent"] = SCHEMA_FIELDS_ABSENT[entity]
        e["columns"] = {f: _phys(spec, entity, f) for f in LOGICAL[entity]
                        if f not in ("market", "channel", "impressions")}
        if entity in UNITS:
            e["units"] = dict(UNITS[entity])
        entities[entity] = e
    _, bname, _ = spec.files.get("brief", ("markdown_dir", "briefs", None))
    entities["brief"] = {"kind": "markdown_dir", "path": bname, "glob": "*.md",
                         "id_pattern": re.escape(spec.brief_label) + r"\*\*\s*`(?P<id>[^`]+)`"}
    per_arm_regex = re.escape(spec.per_arm_phrase).replace(r"\{n\}", r"(\d+(?:\.\d+)?)")
    uv_regex = (re.escape(spec.unit_value_phrase).replace(r"\{v\}", r"(?P<value>\d+(?:\.\d+)?)")
                .replace(r"\{ad\}", r"(?P<ad>{ad_id})"))
    cfg["patterns"] |= {"exclude_definition": ["(?i)placeholder"], "per_arm_cost": [per_arm_regex],
                        "unit_value_question": [uv_regex], "creative_trigger": ["(?i)opening", "(?i)copy"],
                        "test_trigger": [r"(?i)\btest\b"]}
    metrics = {spec.objective_labels[o]: k for o, k in KIND_OF_OBJECTIVE.items()}
    metrics |= {m: "rate" for m in spec.metrics}
    return {"schema_version": schema_version(), "data_root": ".",
            "run": {"output_path": "out/output.csv", "traces_dir": "out/traces", "evaluation_dir": "out/evaluation",
                    "cache_dir": "out/cache", "log_path": "", "allocation_step": 1, "decimals": 2},
            **{k: cfg[k] for k in ("dates", "numbers", "vocab", "status_rule", "caps")},
            "metrics": metrics, "entities": entities, "patterns": cfg["patterns"],
            "narration": cfg["narration"], "output": cfg["output"],
            **{k: cfg[k] for k in ("brief", "policy", "language", "quality", "semantics", "experiments")},
            "vision": cfg["vision"] | {"enabled": False},  # synthetic media paths point at no real files
            # synthetic scopes declare no attribute columns, so no peer benchmark can match
            "benchmarks": {"enabled": False, "match_attributes": []}}


def _write_config(out_dir: Path, spec: SynthSpec) -> Path:
    path = out_dir / "config.toml"
    path.write_text(tomlw.dumps(config_dict(spec)), encoding="utf-8")
    return path


def default_files(fmt: str = "csv") -> dict[str, tuple[str, str, str | None]]:
    """All entities in one format with plain file names."""
    ext = {"csv": "csv", "sqlite": "db", "json": "json", "http": ""}[fmt]
    return {e: (fmt, f"{e}.{ext}" if ext else e, e if fmt != "csv" else None) for e in LOGICAL}
