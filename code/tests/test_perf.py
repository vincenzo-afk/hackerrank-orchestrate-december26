"""Axis 13: scale. Synthetic datasets of 5, 5,000 and (opt-in) 50,000 requests.

5 requests always runs. Set PERF=1 for 5,000 (target < 60 s of planning on a laptop) and
PERF=full for the adversarial 50,000 (target < 5 minutes). The memory guard and progress
lines are tested on the small dataset.
"""
from __future__ import annotations

import os
import time

import pytest

from agent.cli import MemoryLimitError, run_agent
from agent.config import load_config
from tools import tomlw
from tools.synth import SynthSpec, default_files, generate

import tomllib


def make(tmp_path, n: int):
    return generate(tmp_path / f"perf{n}", SynthSpec(name=f"perf{n}", n_requests=n, n_campaigns=max(4, n // 50),
                                                     files=default_files("csv")))


def timed(cp):
    t = time.perf_counter()
    plans, *_ = run_agent(load_config(cp), narration=False)
    return plans, time.perf_counter() - t


def test_perf_5(tmp_path):
    plans, secs = timed(make(tmp_path, 5))
    assert len(plans) == 5 and secs < 30


@pytest.mark.skipif(os.environ.get("PERF") not in ("1", "full"), reason="set PERF=1")
def test_perf_5000(tmp_path):
    plans, secs = timed(make(tmp_path, 5000))
    assert len(plans) == 5000 and secs < 60, secs


@pytest.mark.skipif(os.environ.get("PERF") != "full", reason="set PERF=full")
def test_perf_adversarial_50000(tmp_path):
    plans, secs = timed(make(tmp_path, 50_000))
    assert len(plans) == 50_000 and secs < 300, secs


def _with_run(cp, **kw):
    raw = tomllib.loads(cp.read_text(encoding="utf-8"))
    raw["run"] |= kw
    cp.write_text(tomlw.dumps(raw), encoding="utf-8")
    return cp


def test_memory_guard_stops(tmp_path):
    from agent.cli import check_memory
    from agent.contract import build_store
    cfg = load_config(make(tmp_path, 5))
    store = build_store(cfg)
    object.__setattr__(cfg, "run_opts", cfg.run_opts | {"max_memory_mb": 1e-6})
    with pytest.raises(MemoryLimitError, match="above run.max_memory_mb"):
        check_memory(cfg, store)


def test_progress_lines(tmp_path, capsys):
    cp = _with_run(make(tmp_path, 5), progress_every=2)
    run_agent(load_config(cp), narration=False)
    err = capsys.readouterr().err
    assert "planned 2/5 requests" in err and "planned 5/5 requests" in err


@pytest.mark.skipif(os.environ.get("PERF") not in ("1", "full"), reason="set PERF=1")
def test_perf_over_50k_records(tmp_path):
    """Regression for the >50,000-record claim: count what is actually loaded, then run end to end."""
    from agent.contract import build_store
    cp = make(tmp_path, 1100)
    store = build_store(load_config(cp))
    total = sum(len(getattr(store, c)) for c in ("requests", "ads", "scopes", "deliveries", "outcomes",
                                                  "secondaries", "limits", "arms", "segments"))
    assert total > 50_000, total
    plans, secs = timed(cp)
    assert len(plans) == 1100 and secs < 120, secs
