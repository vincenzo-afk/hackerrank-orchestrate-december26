"""Extract numeric/date terms from free text (request question, limit terms).

All regexes come from the config ``[patterns]`` table; this module only knows
how to apply them.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Sequence

_WORDS = {"zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
          "seven": 7, "eight": 8, "nine": 9, "ten": 10}
_MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], start=1)}


@dataclass
class Terms:
    """Parameters found in request text and visible limit terms."""

    per_arm_cost: float | None = None
    setup_fee: float | None = None
    per_arm_needed: int | None = None
    per_arm_per_day: int | None = None
    review_days: int | None = None
    test_start: date | None = None
    result_deadline: date | None = None
    unit_values: dict[str, float] = field(default_factory=dict)
    wants_creative: bool = False
    wants_test: bool = False
    sources: dict[str, str] = field(default_factory=dict)  # term -> source id


def to_int(token: str) -> int | None:
    """Parse ``"2"`` or ``"two"`` to an int; None if neither."""
    t = token.strip().lower()
    if t.isdigit():
        return int(t)
    return _WORDS.get(t)


def parse_loose_date(text: str, ref: date) -> date | None:
    """Parse ISO dates or ``"January 31"``/``"Jan 31"`` (year taken from ``ref``, rolling forward)."""
    text = text.strip()
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})", text)
    if m:
        return date(int(m[1]), int(m[2]), int(m[3]))
    m = re.match(r"([A-Za-z]+)\.? (\d{1,2})", text)
    if m and m[1][:3].lower() in _MONTHS:
        d = date(ref.year, _MONTHS[m[1][:3].lower()], int(m[2]))
        if (ref - d).days > 180:
            d = date(ref.year + 1, d.month, d.day)
        return d
    return None


def first_match(patterns: Sequence[str], texts: Sequence[tuple[str, str]]) -> tuple[str, str] | None:
    """First (group-1 value, source id) for any pattern across (source id, text) pairs."""
    for pat in patterns:
        for sid, text in texts:
            m = re.search(pat, text or "")
            if m:
                return m.group(1), sid
    return None


def any_match(patterns: Sequence[str], text: str) -> bool:
    """True iff any pattern matches ``text``."""
    return any(re.search(p, text or "") for p in patterns)


def extract_terms(question: str, request_id: str, limit_texts: Sequence[tuple[str, str]],
                  patterns: dict[str, Any], known_ads: Sequence[str], ref: date) -> Terms:
    """Pull test pricing, timing, unit values and intent flags from text."""
    texts = [(request_id, question)] + list(limit_texts)
    t = Terms()

    def num(key: str) -> tuple[float | None, str | None]:
        hit = first_match(patterns.get(key, []), texts)
        return (float(hit[0]), hit[1]) if hit else (None, None)

    t.per_arm_cost, s1 = num("per_arm_cost")
    t.setup_fee, s2 = num("setup_fee")
    for key in ("per_arm_needed", "per_arm_per_day", "review_days"):
        hit = first_match(patterns.get(key, []), texts)
        if hit:
            setattr(t, key, to_int(hit[0]))
            t.sources[key] = hit[1]
    for key in ("test_start", "result_deadline"):
        hit = first_match(patterns.get(key, []), texts if key == "test_start" else [(request_id, question)])
        if hit:
            setattr(t, key, parse_loose_date(hit[0], ref))
            t.sources[key] = hit[1]
    if s1:
        t.sources["per_arm_cost"] = s1
    if s2:
        t.sources["setup_fee"] = s2
    ads = set(known_ads)
    for pat in patterns.get("unit_value_question", []):
        for m in re.finditer(pat, question or ""):
            named = m.groupdict()
            value, ad = (named["value"], named["ad"]) if {"value", "ad"} <= named.keys() else (m.group(1), m.group(2))
            if ad in ads:
                t.unit_values.setdefault(ad, float(value))
    t.wants_creative = any_match(patterns.get("creative_trigger", []), question)
    t.wants_test = any_match(patterns.get("test_trigger", []), question)
    return t
