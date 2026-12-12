"""Build ``code.zip`` from a clean staging copy of ``code/`` (SUBMISSION.md "Code ZIP").

``python code/tools/package.py`` stages allowed files into ``submission-stage/``,
adds the design docs, refuses secrets, zips the staged contents to ``code.zip``
at the repository root (moving any earlier zip aside), then verifies the archive.
"""
from __future__ import annotations

import csv
import re
import shutil
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CODE = ROOT / "code"
STAGE = ROOT / "submission-stage"
EXCLUDE_DIRS = {"__pycache__", ".venv", "venv", "node_modules", ".pytest_cache", ".mypy_cache", ".idea", ".vscode"}
EXCLUDE_SUFFIX = {".pyc", ".pyo", ".tmp", ".zip", ".swp", ".swo", ".bak", ".orig"}
EXCLUDE_NAMES = {".DS_Store", "Thumbs.db", "desktop.ini"}
SECRET_RE = re.compile(r"gsk_[A-Za-z0-9]{20,}|sk-[A-Za-z0-9]{20,}|BEGIN [A-Z ]*PRIVATE KEY"
                       r"|(?:GROQ|MISTRAL|UNOROUTER)_API_KEY\s*=\s*['\"]?[A-Za-z0-9_-]{12,}")
REQUIRED = ["README.md", "main.py", "requirements.txt", "config/default.toml", "config/schema.json", "evaluation/evaluation.md", "evaluation/run_manifest.json", "evaluation/data_quality.md",
            "evaluation/usage_report.md", "evaluation/main.py", "agent/cli.py", "evaluate/main.py",
            "cache/groq_narration.json", "cache/vision_cache.json"]


def stage() -> list[Path]:
    """Copy allowed files into STAGE; return their relative paths."""
    if STAGE.exists():
        shutil.rmtree(STAGE)
    files = []
    for p in sorted(CODE.rglob("*")):
        rel = p.relative_to(CODE)
        if p.is_dir() or set(rel.parts) & EXCLUDE_DIRS or p.suffix in EXCLUDE_SUFFIX or p.name == ".env" \
                or p.name in EXCLUDE_NAMES or p.name.endswith("~"):
            continue
        dst = STAGE / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(p, dst)
        files.append(rel)
    for doc in sorted((ROOT / "docs").glob("*.md")):
        dst = STAGE / "docs" / doc.name
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(doc, dst)
        files.append(Path("docs") / doc.name)
    return files


def scan_secrets(files: list[Path]) -> list[str]:
    """Return staged files containing anything that looks like a credential."""
    hits = []
    for rel in files:
        try:
            if SECRET_RE.search((STAGE / rel).read_text(encoding="utf-8")):
                hits.append(str(rel))
        except UnicodeDecodeError:
            continue
    return hits


def build_zip(files: list[Path]) -> Path:
    """Zip staged files with paths relative to STAGE root."""
    out = ROOT / "code.zip"
    if out.exists():
        out.replace(ROOT / "code.previous.zip")
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        for rel in files:
            zf.write(STAGE / rel, rel.as_posix())
    return out


def verify(zip_path: Path, n_cases: int) -> list[str]:
    """Check required members, trace count, no nested archives, no dataset."""
    problems = []
    with zipfile.ZipFile(zip_path) as zf:
        if zf.testzip() is not None:
            problems.append("zip integrity check failed")
        names = set(zf.namelist())
    problems += [f"missing {r}" for r in REQUIRED if r not in names]
    traces = [n for n in names if n.startswith("traces/") and n.endswith(".json")]
    if len(traces) != n_cases:
        problems.append(f"expected {n_cases} traces, found {len(traces)}")
    problems += [f"nested archive {n}" for n in names if n.endswith(".zip")]
    problems += [f"dataset file {n}" for n in names if n.startswith("dataset/")]
    problems += [f"unsafe member name {n}" for n in names
                 if n.startswith("/") or ".." in n.replace("\\", "/").split("/") or ":" in n.split("/")[0]]
    return problems


def main() -> int:
    """Stage, scan, zip and verify; exit non-zero on any problem."""
    files = stage()
    leaks = scan_secrets(files)
    if leaks:
        print(f"REFUSING: possible secrets in {leaks}")
        return 2
    with open(ROOT / "dataset" / "marketing_requests.csv", encoding="utf-8", newline="") as fh:
        n_cases = sum(1 for _ in csv.DictReader(fh))
    z = build_zip(files)
    problems = verify(z, n_cases)
    print(f"{z}: {len(files)} files")
    for p in problems:
        print("PROBLEM:", p)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
