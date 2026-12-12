"""Deterministic CSV and trace writers."""
from __future__ import annotations

import csv
import io
import json
import os
from pathlib import Path
from typing import Any, Sequence

from .reason import Plan

PUBLIC_KEYS_DROP = {"fundable", "blockers", "secondary_counts"}


def to_json(value: Any) -> str:
    """Compact, stable JSON (no whitespace, UTF-8 kept)."""
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def _clean(obj: Any) -> Any:
    if isinstance(obj, float):
        return int(obj) if obj.is_integer() else round(obj, 2)
    if isinstance(obj, dict):
        return {k: _clean(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_clean(v) for v in obj]
    return obj


def plan_to_cells(plan: Plan) -> dict[str, str]:
    """Map a plan to output roles → cell strings."""
    metrics = [{k: v for k, v in m.items() if k not in PUBLIC_KEYS_DROP} for m in plan.decision_metrics]
    comps = plan.comparisons
    return {
        "request_id": plan.request_id,
        "allocations": to_json(_clean(plan.allocations)),
        "unallocated": to_json(_clean(plan.unallocated)),
        "decision_metrics": to_json(_clean(metrics)),
        "creative_recommendations": to_json(_clean(plan.creative_recommendations)),
        "comparisons": to_json(_clean(comps)),
        "evidence_refs": to_json(_clean(plan.evidence_refs)),
        "rationale": plan.rationale,
    }


def render_csv(plans: Sequence[Plan], columns: Sequence[tuple[str, str]]) -> str:
    """Render plans to CSV text with LF line endings."""
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n", quoting=csv.QUOTE_MINIMAL)
    w.writerow([name for _, name in columns])
    for p in plans:
        cells = plan_to_cells(p)
        w.writerow([cells[role] for role, _ in columns])
    return buf.getvalue()


def write_atomic(path: Path, text: str) -> None:
    """Write UTF-8 text (no BOM, LF) via temp file + rename."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8", newline="") as fh:
        fh.write(text)
    os.replace(tmp, path)


def write_traces(plans: Sequence[Plan], traces_dir: Path) -> None:
    """Write one JSON trace per plan (plan + reasoning steps)."""
    traces_dir.mkdir(parents=True, exist_ok=True)
    for p in plans:
        body = {"trace": p.trace, "plan": {**plan_to_cells(p), "decision_metrics_internal": p.decision_metrics}}
        write_atomic(traces_dir / f"{p.request_id}.json", json.dumps(_clean(body), ensure_ascii=False, indent=1) + "\n")
