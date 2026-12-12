"""Describe what is visible in ad media (images, sampled video frames) with a vision model.

The model only describes pixels; it never decides anything. Every setting (endpoint,
model, prompt, prompt version, key variable, frame tool, result fields) comes from
config ``[vision]`` and ``schema.json`` ``vision_fields``. Results are cached by
SHA-256 of the media bytes + model + prompt version (+ frame timestamp), so a rerun
makes zero calls and needs neither the key nor ffmpeg. The key is read from the
environment only and never written anywhere.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import shutil
import subprocess
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

UNAVAILABLE = {"status": "unavailable"}


class VisionError(RuntimeError):
    """Vision cannot run for a reason the operator must fix (missing key, missing frame tool, missing file)."""


@dataclass
class VisionUsage:
    """Call accounting for the vision provider."""

    provider: str = "none"
    model: str = ""
    calls: int = 0
    cache_hits: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    invalid: int = 0     # responses rejected by the key/type check (each triggers the one retry)
    unavailable: int = 0  # media whose result is {"status": "unavailable"}
    retries: int = 0      # HTTP retries (429/5xx)

    def to_dict(self) -> dict[str, Any]:
        """Serializable view."""
        return dict(self.__dict__)


def validate_result(obj: Any, fields: dict[str, str], confidence_words: list[str]) -> dict[str, Any] | None:
    """Return ``obj`` if it has exactly the declared keys with the declared types, else None.

    ``fields`` maps key -> ``"string|null"``, ``"list[string]"`` or ``"confidence"``.
    """
    if not isinstance(obj, dict) or set(obj) != set(fields):
        return None
    out: dict[str, Any] = {}
    for key, kind in fields.items():
        v = obj[key]
        if kind == "string|null":
            if v is not None and not isinstance(v, str):
                return None
            v = (" ".join(v.split()) or None) if isinstance(v, str) else None
        elif kind == "list[string]":
            if not isinstance(v, list) or not all(isinstance(x, str) for x in v):
                return None
            v = [" ".join(x.split()) for x in v if x.strip()]
        elif kind == "confidence":
            if v not in confidence_words:
                return None
        else:
            return None
        out[key] = v
    return out


def mmss(ms: int) -> str:
    """Milliseconds from the start of the original video as ``MM:SS``."""
    s = ms // 1000
    return f"{s // 60:02d}:{s % 60:02d}"


@dataclass
class VisionClient:
    """Cached, JSON-forced vision description of media files and video frames."""

    settings: dict[str, Any]
    fields: dict[str, str]
    cache_path: Path
    media_root: Path
    usage: VisionUsage = field(default_factory=VisionUsage)
    post: Callable[[dict[str, Any]], dict[str, Any]] | None = None       # test hook
    collect: list[dict[str, Any]] | None = None                          # collect mode: record misses, no calls
    extract: Callable[[Path, int], bytes] | None = None                   # test hook for frame grabs

    def __post_init__(self) -> None:
        self.model = str(self.settings["model"])
        self.version = str(self.settings["prompt_version"])
        self.usage.provider, self.usage.model = str(self.settings["provider"]), self.model
        self._cache: dict[str, Any] = {}
        self._used: set[str] = set()
        self._sha: dict[Path, str] = {}
        if self.cache_path.is_file():
            self._cache = json.loads(self.cache_path.read_text(encoding="utf-8"))

    # -------------------------------------------------------------- plumbing
    def path_for(self, media: str) -> Path:
        """Absolute path of a media reference from the ad table (relative to data_root)."""
        p = Path(media)
        return p if p.is_absolute() else (self.media_root / p)

    def _file_sha(self, path: Path) -> str:
        if path not in self._sha:
            if not path.is_file():
                raise VisionError(f"vision: media file not found: {path} (ads media path; check data_root)")
            self._sha[path] = hashlib.sha256(path.read_bytes()).hexdigest()
        return self._sha[path]

    def _key(self, sha: str, at_ms: int | None) -> str:
        return "|".join([sha, self.model, self.version] + ([f"t={at_ms}"] if at_ms is not None else []))

    def _frame(self, path: Path, at_ms: int) -> bytes:
        if self.extract is not None:
            return self.extract(path, at_ms)
        tool = str(self.settings["frame_tool"])
        exe = shutil.which(tool)
        if not exe:
            raise VisionError(f"vision: video frames need '{tool}' (config vision.frame_tool) on PATH, and it is not "
                              f"installed; install it (e.g. 'scoop install ffmpeg' or 'apt install ffmpeg') or set "
                              f"vision.enabled = false. Needed for {path.name} at {mmss(at_ms)}.")
        cmd = [exe, "-v", "error", "-ss", f"{at_ms / 1000:.3f}", "-i", str(path), "-frames:v", "1",
               "-f", "image2pipe", "-vcodec", "mjpeg", "pipe:1"]
        res = subprocess.run(cmd, capture_output=True, timeout=120, check=False)  # noqa: S603 - fixed argv
        if res.returncode != 0 or not res.stdout:
            raise VisionError(f"vision: {tool} could not read a frame of {path} at {mmss(at_ms)}: "
                              f"{res.stderr.decode(errors='replace').strip()[:200]}")
        return res.stdout

    def _http(self, payload: dict[str, Any]) -> dict[str, Any]:
        if self.post is not None:
            return self.post(payload)
        var = str(self.settings["api_key_env"])
        key = os.environ.get(var)
        if not key:
            raise VisionError(f"vision: {var} is not set and a media description is not cached; export {var} "
                              f"or set vision.enabled = false")
        req = urllib.request.Request(str(self.settings["endpoint"]), data=json.dumps(payload).encode(), method="POST",
                                     headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json",
                                              "User-Agent": "campaign-agent/1.0"})
        for attempt in range(8):
            try:
                with urllib.request.urlopen(req, timeout=120) as resp:  # noqa: S310 - endpoint from config
                    return json.loads(resp.read().decode())
            except urllib.error.HTTPError as exc:
                if exc.code not in (429, 500, 502, 503) or attempt == 7:
                    raise
                self.usage.retries += 1
                time.sleep(min(float(exc.headers.get("retry-after") or 2 ** attempt), 60.0))
        raise RuntimeError("unreachable")

    def _ask(self, image: bytes, mime: str) -> dict[str, Any]:
        """One JSON-forced call with one retry on an invalid answer; else the unavailable marker."""
        url = f"data:{mime};base64,{base64.b64encode(image).decode()}"
        payload = {"model": self.model, "temperature": 0,
                   "response_format": {"type": "json_object"},
                   "max_tokens": int(self.settings.get("max_tokens", 400)),
                   "messages": [{"role": "system", "content": str(self.settings["prompt"])},
                                {"role": "user", "content": [{"type": "text", "text": str(self.settings["user_prompt"])},
                                                             {"type": "image_url", "image_url": {"url": url}}]}]}
        for _ in range(2):
            resp = self._http(payload)
            self.usage.calls += 1
            u = resp.get("usage", {})
            self.usage.input_tokens += int(u.get("prompt_tokens", 0))
            self.usage.output_tokens += int(u.get("completion_tokens", 0))
            try:
                text = resp["choices"][0]["message"]["content"] or ""
                ok = validate_result(json.loads(text), self.fields, list(self.settings["confidence_words"]))
            except (KeyError, IndexError, TypeError, ValueError):
                ok = None
            if ok is not None:
                return ok
            self.usage.invalid += 1
        return dict(UNAVAILABLE)

    def _cached(self, key: str, make: Callable[[], dict[str, Any]], what: dict[str, Any] | None = None
                ) -> dict[str, Any]:
        self._used.add(key)
        if key not in self._cache and self.collect is not None:
            if not any(c["key"] == key for c in self.collect):
                self.collect.append({"key": key} | (what or {}))
            return dict(UNAVAILABLE)
        if key not in self._cache and str(self.settings["provider"]) == "claude_code":
            raise VisionError(f"vision: no cached description for {what} (provider 'claude_code' describes media "
                              f"offline: run 'python -m tools.vision_offline collect', describe, then 'import')")
        if key in self._cache:
            self.usage.cache_hits += 1
            result = self._cache[key]
        else:
            result = make()
            self._cache[key] = result
        if result.get("status") == "unavailable":
            self.usage.unavailable += 1
        return dict(result)

    # -------------------------------------------------------------- public API
    def inspect_image(self, path: Path) -> dict[str, Any]:
        """Fixed-key description of an image, or ``{"status": "unavailable"}``."""
        key = self._key(self._file_sha(path), None)
        return self._cached(key, lambda: self._ask(path.read_bytes(), "image/jpeg"), {"path": str(path)})

    def inspect_frame(self, path: Path, at_ms: int) -> dict[str, Any]:
        """Fixed-key description of the video frame at ``at_ms`` from the start of the original video."""
        key = self._key(self._file_sha(path), at_ms)
        return self._cached(key, lambda: self._ask(self._frame(path, at_ms), "image/jpeg"),
                            {"path": str(path), "at_ms": at_ms})

    def is_video(self, media: str) -> bool:
        """True if the media reference is a video (suffix list from config)."""
        return Path(media).suffix.lower() in {s.lower() for s in self.settings["video_suffixes"]}

    def save(self) -> None:
        """Persist only the entries this run used (sorted keys for stable bytes)."""
        self.cache_path.parent.mkdir(parents=True, exist_ok=True)
        used = {k: v for k, v in self._cache.items() if k in self._used}
        self.cache_path.write_text(json.dumps(used, indent=1, sort_keys=True, ensure_ascii=False) + "\n",
                                   encoding="utf-8")


def usable(result: dict[str, Any] | None, min_confidence: list[str]) -> bool:
    """A result may ground a claim only if it is available and its confidence is in the allowed list."""
    return bool(result) and result.get("status") != "unavailable" and result.get("confidence") in min_confidence
