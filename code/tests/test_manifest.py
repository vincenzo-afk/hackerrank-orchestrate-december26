"""Reproducibility: deterministic run manifest and verification."""
from __future__ import annotations

import shutil

from agent import manifest
from agent.cli import run_agent
from agent.config import load_config


def _copy(synth_cfg_path, tmp_path):
    d = tmp_path / "ds"
    shutil.copytree(synth_cfg_path.parent, d)
    return load_config(d / synth_cfg_path.name)


def test_manifest_is_deterministic_and_relative(synth_cfg_path, tmp_path):
    cfg = _copy(synth_cfg_path, tmp_path)
    a = manifest.dumps(manifest.build(cfg, b"x", tmp_path / "none"))
    b = manifest.dumps(manifest.build(cfg, b"x", tmp_path / "none"))
    assert a == b
    m = manifest.build(cfg, b"x", tmp_path / "none")
    assert m["inputs"] and all(":" not in k and not k.startswith("/") for k in m["inputs"])  # no machine paths
    assert len(m["run_id"]) == 16


def test_verify_reproduces_then_detects_changes(synth_cfg_path, tmp_path):
    cfg = _copy(synth_cfg_path, tmp_path)
    _, _, _, text = run_agent(cfg, narration=False)
    out = text.encode() if isinstance(text, str) else text
    m = manifest.build(cfg, out, tmp_path / "none")
    assert manifest.verify(cfg, m, out) == [] or all(d.startswith("note:") for d in manifest.verify(cfg, m, out))
    # same inputs, different output -> nondeterminism is named
    assert any("nondeterminism" in d for d in manifest.verify(cfg, m, out + b" "))
    # a changed input file is named
    name = sorted(m["inputs"])[0]
    target = next(p for p in (tmp_path / "ds").rglob("*") if p.is_file() and p.as_posix().endswith(name))
    target.write_bytes(target.read_bytes() + b"\n")
    assert f"input changed: {name}" in manifest.verify(cfg, m, None)
