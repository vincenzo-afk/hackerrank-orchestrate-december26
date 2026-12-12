"""Offline vision for provider 'claude_code': list what a run needs, then import written descriptions.

  python -m tools.vision_offline collect --out DIR
      Runs the planner in collect mode (no model calls). Writes DIR/needed.json and, for every video
      timestamp, the exact frame as DIR/frames/<n>.jpg (ffmpeg). Images are listed by their dataset path.
  python -m tools.vision_offline import --descriptions FILE
      FILE maps each needed key to a description with exactly the schema vision_fields. Every entry is
      validated (keys, types, confidence) before it is written to the vision cache; any problem stops.
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from agent import schema  # noqa: E402
from agent.cli import make_vision  # noqa: E402
from agent.config import load_config  # noqa: E402
from agent.context import RunContext  # noqa: E402
from agent.contract import build_store  # noqa: E402
from agent.reason import TemplateNarrator, plan_request  # noqa: E402
from agent.retrieve import evidence_for  # noqa: E402
from agent.vision import validate_result  # noqa: E402


def collect(cfg_path: Path, out: Path, requests: str | None = None) -> list[dict]:
    """Media descriptions the run needs that are not cached yet."""
    cfg = load_config(cfg_path, {"request.path": str(Path(requests).resolve())} if requests else {})
    store, ctx = build_store(cfg), RunContext.from_config(cfg)
    vision = make_vision(cfg, True)
    vision.collect = []
    for rid in store.request_ids():
        plan_request(evidence_for(store, store.requests[rid]), ctx, TemplateNarrator(), vision)
    (out / "frames").mkdir(parents=True, exist_ok=True)
    exe = shutil.which(str(cfg.vision["frame_tool"]))
    for i, item in enumerate(vision.collect, start=1):
        if "at_ms" in item:
            if not exe:
                raise SystemExit(f"{cfg.vision['frame_tool']} is required to extract video frames")
            frame = out / "frames" / f"{i:04d}.jpg"
            subprocess.run([exe, "-v", "error", "-y", "-ss", f"{item['at_ms'] / 1000:.3f}", "-i", item["path"],
                            "-frames:v", "1", "-vf", "scale=640:-2", str(frame)], check=True)  # noqa: S603
            item["frame"] = str(frame)
    (out / "needed.json").write_text(json.dumps(vision.collect, indent=1), encoding="utf-8")
    return vision.collect


def import_descriptions(cfg_path: Path, file: Path) -> int:
    """Validate and merge descriptions into the vision cache."""
    cfg = load_config(cfg_path)
    fields = schema.vision_fields()
    words = list(cfg.vision["confidence_words"])
    data = json.loads(file.read_text(encoding="utf-8"))
    bad = [k for k, v in data.items() if validate_result(v, fields, words) is None]
    if bad:
        raise SystemExit(f"{len(bad)} invalid description(s), nothing imported: {bad[:5]}")
    path = cfg.cache_dir / str(cfg.vision["cache_file"])
    cache = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    cache.update({k: validate_result(v, fields, words) for k, v in data.items()})
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(cache, indent=1, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
    return len(data)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=["collect", "import"])
    ap.add_argument("--config", default=str(ROOT / "config" / "default.toml"))
    ap.add_argument("--out")
    ap.add_argument("--requests", help="collect for another request file (e.g. the 37 sample requests)")
    ap.add_argument("--descriptions")
    a = ap.parse_args(argv)
    if a.command == "collect":
        items = collect(Path(a.config), Path(a.out), a.requests)
        print(f"{len(items)} descriptions needed "
              f"({sum('at_ms' in i for i in items)} video frames, {sum('at_ms' not in i for i in items)} images)")
    else:
        print(f"imported {import_descriptions(Path(a.config), Path(a.descriptions))} descriptions")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
