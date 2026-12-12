"""Append entries to log.txt in the exact AGENTS.md development-transcript format."""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Sequence


def now_iso() -> str:
    """Current UTC time as ISO-8601 with seconds."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def format_session_start(ts: str, tool: str, model: str, repo_root: str, branch: str,
                         worktree: str, parent_agent: str) -> str:
    """Render a SESSION START entry."""
    return (f"## [{ts}] SESSION START\n\n"
            f"tool={tool}\nmodel={model}\nRepo Root: {repo_root}\nBranch: {branch}\n"
            f"Worktree: {worktree}\nParent Agent: {parent_agent}\n")


def format_turn(ts: str, title: str, user_prompt: str, summary: str, actions: Sequence[str],
                tool: str, model: str, context: Sequence[str]) -> str:
    """Render a per-turn entry with the four labelled sections in order."""
    acts = "\n".join(f"- {a}" for a in actions) or "- none"
    ctx = "\n".join(context)
    return (f"## [{ts}] {title}\n\nUser Prompt:\n{user_prompt}\n\nAgent Response Summary:\n{summary}\n\n"
            f"Actions:\n{acts}\n\nContext:\ntool={tool}\nmodel={model}\n{ctx}\n").rstrip("\n") + "\n"


def append_entry(path: Path, entry: str) -> None:
    """Append ``entry`` (UTF-8, LF) separated by a blank line from prior content."""
    prefix = ""
    if path.is_file() and path.stat().st_size:
        prefix = "\n" if path.read_bytes().endswith(b"\n") else "\n\n"
    with open(path, "a", encoding="utf-8", newline="\n") as fh:
        fh.write(prefix + entry)
