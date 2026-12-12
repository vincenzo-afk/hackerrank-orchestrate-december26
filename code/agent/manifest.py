"""Deterministic run manifest and verification (reproducibility and auditability).

The manifest records what a run depended on and what it produced:

- sha256 of the config file;
- every input source file (globs expanded, part files included) with its size and hash;
- the narration and vision caches;
- the agent code;
- schema, policy and semantics versions;
- the Python version;
- hashes of the output file and of all traces.

Paths are relative to the data root, the config or the code directory, so no machine paths leak
into the archive. The manifest has no timestamp, so the same inputs give the same ``run_id``.

``verify`` recomputes every input fingerprint, compares it with the manifest, re-runs the agent in
memory and compares the output hash. It reports each difference. It writes no output, trace or
manifest, though the re-run saves the narration and vision caches again (same entries; a changed
cache is itself reported as a difference).
"""
from __future__ import annotations

import glob
import hashlib
import json
import platform
from pathlib import Path
from typing import Any

from .config import Config

CODE_DIRS = ("agent", "evaluate")


def _sha(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _rel(path: Path, roots: list[Path]) -> str:
    for r in roots:
        try:
            return path.resolve().relative_to(r.resolve()).as_posix()
        except ValueError:
            continue
    return path.name


def _input_files(cfg: Config) -> list[Path]:
    files: set[Path] = set()
    for src in cfg.entities.values():
        if "://" in src.location:
            continue
        loc = Path(src.location)
        if loc.is_dir():
            files |= {p for p in loc.rglob("*") if p.is_file()}
        else:
            files |= {Path(p) for p in glob.glob(src.location)}
        for part in src.options.get("parts", []):
            files |= {Path(p) for p in glob.glob(str(part.get("_location", "")))}
    return sorted(files, key=lambda p: p.as_posix())


def fingerprints(cfg: Config) -> dict[str, Any]:
    """Everything an output depends on, hashed."""
    code_root = Path(__file__).resolve().parents[1]
    data_root = Path(cfg.path.parent, str(cfg.raw.get("data_root", "."))).resolve()
    roots = [data_root, cfg.path.parent, code_root]
    inputs = {_rel(p, roots): {"bytes": p.stat().st_size, "sha256": _sha(p)} for p in _input_files(cfg)}
    caches = {p.name: _sha(p) for p in sorted(cfg.cache_dir.glob("*.json"))} if cfg.cache_dir.is_dir() else {}
    h = hashlib.sha256()
    for d in CODE_DIRS:
        for p in sorted((code_root / d).glob("*.py")):
            h.update(p.relative_to(code_root).as_posix().encode() + b"\0" + p.read_bytes())
    sem = json.dumps(cfg.raw.get("semantics", {}), sort_keys=True)
    return {"config": {"file": cfg.path.name, "sha256": _sha(cfg.path)}, "inputs": inputs, "caches": caches,
            "code_sha256": h.hexdigest(),
            "versions": {"schema": cfg.raw.get("schema_version"), "policy": cfg.raw.get("policy", {}).get("version"),
                         "semantics_sha256": hashlib.sha256(sem.encode()).hexdigest(),
                         "python": platform.python_version(), "dependencies": "stdlib only"}}


def run_id(fp: dict[str, Any]) -> str:
    """Deterministic id of a run: the hash of its inputs (the interpreter version excluded)."""
    core = {k: v for k, v in fp.items() if k != "versions"} | {
        "versions": {k: v for k, v in fp["versions"].items() if k != "python"}}
    return hashlib.sha256(json.dumps(core, sort_keys=True).encode()).hexdigest()[:16]


def build(cfg: Config, output: bytes, traces_dir: Path) -> dict[str, Any]:
    """Manifest for a finished run."""
    fp = fingerprints(cfg)
    th = hashlib.sha256()
    names = sorted(traces_dir.glob("*.json")) if traces_dir.is_dir() else []
    for p in names:
        th.update(p.name.encode() + b"\0" + p.read_bytes())
    from . import compat
    return {"run_id": run_id(fp), **fp, "schema_snapshot": compat.snapshot(cfg),
            "outputs": {"output": {"file": cfg.output_path.name, "sha256": hashlib.sha256(output).hexdigest()},
                        "traces": {"count": len(names), "sha256": th.hexdigest()}}}


def dumps(m: dict[str, Any]) -> str:
    return json.dumps(m, indent=1, sort_keys=True) + "\n"


def verify(cfg: Config, manifest: dict[str, Any], rerun_output: bytes | None) -> list[str]:
    """Differences between the recorded manifest and now; empty means reproduced."""
    now = fingerprints(cfg)
    diffs: list[str] = []
    if now["config"]["sha256"] != manifest["config"]["sha256"]:
        diffs.append("config changed")
    old, new = manifest["inputs"], now["inputs"]
    diffs += [f"input removed: {k}" for k in sorted(set(old) - set(new))]
    diffs += [f"input added: {k}" for k in sorted(set(new) - set(old))]
    diffs += [f"input changed: {k}" for k in sorted(set(old) & set(new)) if old[k]["sha256"] != new[k]["sha256"]]
    diffs += [f"cache changed: {k}" for k in sorted(set(manifest["caches"]) | set(now["caches"]))
              if manifest["caches"].get(k) != now["caches"].get(k)]
    if now["code_sha256"] != manifest["code_sha256"]:
        diffs.append("agent code changed")
    for k in ("schema", "policy", "semantics_sha256"):
        if now["versions"].get(k) != manifest["versions"].get(k):
            diffs.append(f"{k} version changed: {manifest['versions'].get(k)} -> {now['versions'].get(k)}")
    if "schema_snapshot" in manifest:
        from . import compat
        diffs += [f"schema {d['kind']}: {d['where']}: {d['message']}"
                  for d in compat.compare(manifest["schema_snapshot"], compat.snapshot(cfg)) if d["kind"] == "breaking"]
    if rerun_output is not None:
        got = hashlib.sha256(rerun_output).hexdigest()
        if got != manifest["outputs"]["output"]["sha256"]:
            diffs.append("re-run output differs from the recorded output"
                         + (" although every input is unchanged (nondeterminism)" if not diffs else ""))
    if now["versions"]["python"] != manifest["versions"]["python"]:
        diffs.append(f"note: python {manifest['versions']['python']} recorded, {now['versions']['python']} now")
    return diffs


def main_verify(cfg: Config, manifest_path: Path, run: Any) -> int:
    """CLI helper: print differences; exit 0 when reproduced (notes allowed), 1 otherwise."""
    m = json.loads(manifest_path.read_text(encoding="utf-8"))
    out = run()
    diffs = verify(cfg, m, out)
    real = [d for d in diffs if not d.startswith("note:")]
    print(f"run_id {m['run_id']}: " + ("reproduced" if not real else f"{len(real)} difference(s)"))
    for d in diffs:
        print(f"- {d}")
    return 0 if not real else 1

