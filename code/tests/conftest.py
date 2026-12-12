"""Shared fixtures: a small synthetic dataset, its config and store."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from agent.config import load_config  # noqa: E402
from agent.contract import build_store  # noqa: E402
from tools.synth import SynthSpec, default_files, generate  # noqa: E402


@pytest.fixture(scope="session")
def synth_cfg_path(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Config path of a generated CSV dataset."""
    d = tmp_path_factory.mktemp("synth")
    return generate(d, SynthSpec(name="t", files=default_files("csv")))


@pytest.fixture(scope="session")
def cfg(synth_cfg_path: Path):
    """Loaded config for the synthetic dataset."""
    return load_config(synth_cfg_path)


@pytest.fixture(scope="session")
def store(cfg):
    """Store built from the synthetic dataset."""
    return build_store(cfg)


@pytest.fixture()
def request0(store):
    """First synthetic request."""
    return store.requests["request_1"]


@pytest.fixture(scope="session")
def ctx(cfg):
    """Run context for the synthetic dataset."""
    from agent.context import RunContext
    return RunContext.from_config(cfg)


@pytest.fixture(scope="session")
def rules(cfg):
    """Configured status rules."""
    return cfg.status_rule
