"""Unconditional determinism on the December dataset, through the real CLI in fresh processes.

1. Two runs with narration off produce byte-identical output and traces.
2. A different working directory, a fresh (empty) narration cache (vision cache copied) and no API key
   produce the same
   output as narration off: the narrator can only ever fall back to the factual draft, never change
   a decision. With the shipped cache copied into a fresh directory, the shipped output.csv is
   reproduced byte for byte without any network access.
"""
from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

CODE = Path(__file__).resolve().parents[1]
MAIN = CODE / "main.py"
SHIPPED = CODE.parent / "output.csv"


def run(tmp: Path, name: str, *extra: str, cwd: Path | None = None, env: dict[str, str] | None = None) -> Path:
    out = tmp / name
    e = {k: v for k, v in os.environ.items() if k != "GROQ_API_KEY"} if env is None else env
    subprocess.run([sys.executable, str(MAIN), "run", "--no-log", "--output", str(out / "output.csv"),
                    "--traces-dir", str(out / "traces"), "--evaluation-dir", str(out / "evaluation"), *extra],
                   check=True, cwd=str(cwd or CODE), env=e, capture_output=True)
    return out


def digest(d: Path) -> dict[str, str]:
    return {str(p.relative_to(d)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(d.rglob("*")) if p.is_file() and p.name != "run_usage.json"}


def test_narration_off_twice_is_identical(tmp_path):
    a = run(tmp_path, "a", "--narration", "off")
    b = run(tmp_path, "b", "--narration", "off")
    assert digest(a) == digest(b)
    assert len(list((a / "traces").glob("*.json"))) == 500


def test_fresh_cache_other_cwd_no_key_matches_narration_off(tmp_path):
    off = run(tmp_path, "off", "--narration", "off")
    elsewhere = tmp_path / "somewhere" / "else"
    elsewhere.mkdir(parents=True)
    fresh = tmp_path / "empty_cache"
    fresh.mkdir()
    # media descriptions are evidence input (like the dataset), so the vision cache comes along;
    # the narration cache starts empty
    shutil.copy2(CODE / "cache" / "vision_cache.json", fresh / "vision_cache.json")
    on = run(tmp_path, "on", "--narration", "on", "--cache-dir", str(fresh), cwd=elsewhere)
    assert (on / "output.csv").read_bytes() == (off / "output.csv").read_bytes()


@pytest.mark.skipif(not SHIPPED.is_file(), reason="no shipped output.csv")
def test_shipped_output_reproduces_from_cache_in_fresh_dir(tmp_path):
    cache = tmp_path / "cache_copy"
    shutil.copytree(CODE / "cache", cache)
    elsewhere = tmp_path / "cwd"
    elsewhere.mkdir()
    out = run(tmp_path, "cached", "--narration", "on", "--cache-dir", str(cache), cwd=elsewhere)
    assert (out / "output.csv").read_bytes() == SHIPPED.read_bytes()
