"""Optional LLM narrator (Groq, OpenAI-compatible API) with a disk cache.

Numbers are decided by code; the model only rewrites the rationale prose and
is rejected if it changes any number. Responses are cached by prompt hash so
reruns are byte-identical and make zero calls. The API key is read from the
``GROQ_API_KEY`` environment variable and never written anywhere.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
SYSTEM_PROMPT = (
    "You rewrite a campaign budget rationale for a marketing client in at most 3 short sentences. "
    "Use only the facts given. Keep every number, ad ID and percentage exactly as written. "
    "Do not add claims. Output plain text only.")


@dataclass
class Usage:
    """Token accounting for the run."""

    provider: str = "none"
    model: str = ""
    calls: int = 0
    cache_hits: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    rejected: int = 0
    failed: int = 0
    retries: int = 0
    capped: int = 0  # narrations that used the template because narration.max_calls was reached

    def to_dict(self) -> dict[str, Any]:
        """Serializable view."""
        return dict(self.__dict__)


def numbers_in(text: str) -> set[str]:
    """Numeric tokens (normalized) in ``text``."""
    return {format(float(n), "g") for n in re.findall(r"\d+(?:\.\d+)?", text.replace(",", ""))}


@dataclass
class GroqNarrator:
    """Narrator that calls Groq chat completions at temperature 0."""

    model: str
    cache_path: Path
    usage: Usage = field(default_factory=Usage)
    post: Callable[[dict[str, Any]], dict[str, Any]] | None = None
    params: dict[str, Any] = field(default_factory=dict)
    max_calls: int | None = None

    def __post_init__(self) -> None:
        self.usage.provider, self.usage.model = "groq", self.model
        self._cache: dict[str, str] = {}
        self._used: set[str] = set()
        if self.cache_path.is_file():
            self._cache = json.loads(self.cache_path.read_text(encoding="utf-8"))

    def _post(self, payload: dict[str, Any]) -> dict[str, Any]:
        if self.post is not None:
            return self.post(payload)
        key = os.environ.get("GROQ_API_KEY")
        if not key:
            raise RuntimeError("GROQ_API_KEY is not set; use narrator kind 'template' or export the key")
        req = urllib.request.Request(GROQ_URL, data=json.dumps(payload).encode(), method="POST",
                                     headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json",
                                              "User-Agent": "campaign-agent/1.0"})
        for attempt in range(8):
            try:
                with urllib.request.urlopen(req, timeout=60) as resp:  # noqa: S310 - fixed https URL
                    return json.loads(resp.read().decode())
            except urllib.error.HTTPError as exc:
                if exc.code not in (429, 500, 502, 503) or attempt == 7:
                    raise
                self.usage.retries += 1
                wait = float(exc.headers.get("retry-after") or 2 ** attempt)
                time.sleep(min(wait, 60.0))
        raise RuntimeError("unreachable")

    def narrate(self, request_id: str, facts: str, draft: str) -> str:
        """Return a model rewrite of ``draft``; fall back to ``draft`` if numbers drift."""
        payload = {"model": self.model, "temperature": 0, "seed": 0, "max_tokens": 220, **self.params,
                   "messages": [{"role": "system", "content": SYSTEM_PROMPT},
                                {"role": "user", "content": f"Facts:\n{facts}"}]}
        key = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
        self._used.add(key)
        if key in self._cache:
            self.usage.cache_hits += 1
            text = self._cache[key]
        elif self.max_calls is not None and self.usage.calls + self.usage.failed >= self.max_calls:
            self.usage.capped += 1
            return draft
        else:
            try:
                resp = self._post(payload)
            except Exception:  # noqa: BLE001 - network/model failure falls back to the factual draft
                self.usage.failed += 1
                return draft
            self.usage.calls += 1
            u = resp.get("usage", {})
            self.usage.input_tokens += int(u.get("prompt_tokens", 0))
            self.usage.output_tokens += int(u.get("completion_tokens", 0))
            text = (resp["choices"][0]["message"].get("content") or "").strip()
            if not text:
                self.usage.failed += 1
                return draft
            self._cache[key] = text
        if not numbers_in(text) <= numbers_in(draft):
            self.usage.rejected += 1
            return draft
        return " ".join(text.split())

    def save(self) -> None:
        """Persist the responses used by this run (sorted keys for stable bytes); stale entries are dropped."""
        self.cache_path.parent.mkdir(parents=True, exist_ok=True)
        used = {k: v for k, v in self._cache.items() if k in self._used}
        self.cache_path.write_text(json.dumps(used, indent=1, sort_keys=True, ensure_ascii=False) + "\n",
                                   encoding="utf-8")
