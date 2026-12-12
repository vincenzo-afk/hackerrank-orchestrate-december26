"""Decision sensitivity report: computed in memory, never changes allocations or outputs."""
from __future__ import annotations

import shutil

from agent.config import load_config
from tools import sensitivity


def test_sensitivity_report_shape_and_no_output_written(synth_cfg_path, tmp_path):
    d = tmp_path / "ds"
    shutil.copytree(synth_cfg_path.parent, d)
    cfg = load_config(d / synth_cfg_path.name)
    before = sorted(p.name for p in d.rglob("*"))
    rep = sensitivity.analyse(cfg)
    assert sorted(p.name for p in d.rglob("*")) == before  # analyse writes nothing
    assert rep["base_matches_run"] is True
    s = rep["summary"]
    assert s["requests"] == len(rep["requests"]) and 0 <= s["stable"] <= s["requests"]
    for r in rep["requests"]:
        assert r["stable"] == (not r["changes"])
        for c in r["changes"]:
            assert c["perturbation"] in ("tie_break", "drop_record")
    assert sensitivity.analyse(cfg) == rep  # deterministic
    assert "# Decision sensitivity" in sensitivity.markdown(rep)
