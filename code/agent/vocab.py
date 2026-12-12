"""Ingest-time normalizers: raw cell -> internal value.

Every conversion of units, booleans, operators, status words, closed
vocabularies, caps, dates and numbers happens here, driven only by config.
Nothing here knows a dataset's words; unknown inputs raise :class:`ParseError`.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from enum import Enum
from typing import Any, Sequence


class ParseError(ValueError):
    """A raw value could not be normalized under the current config."""


class MetricKind(str, Enum):
    """What kind of metric a name denotes (direction comes from the kind)."""

    COST = "cost"
    COUNT = "count"
    VALUE = "value"
    RATE = "rate"
    RATIO = "ratio"


class Op(str, Enum):
    """Internal comparison operators."""

    LE = "le"
    GE = "ge"
    LT = "lt"
    GT = "gt"

    def holds(self, value: float, limit: float) -> bool:
        """Apply the operator (equality passes for LE/GE)."""
        v = round(value, 9)
        return {Op.LE: v <= limit, Op.GE: v >= limit, Op.LT: v < limit, Op.GT: v > limit}[self]


class Status(str, Enum):
    """Internal evidence status."""

    CONFIRMED = "confirmed"
    PENDING = "pending"
    UNAVAILABLE = "unavailable"
    EXCLUDED = "excluded"


class CapKind(str, Enum):
    """Internal cap types; the validator enforces each one differently."""

    AMOUNT = "amount"
    ZERO = "zero"
    INDIVISIBLE = "indivisible"
    UNCAPPED = "uncapped"
    INACTIVE = "inactive"


@dataclass(frozen=True)
class Cap:
    """A typed spend cap in internal money units."""

    kind: CapKind
    amount: float | None = None

    def room(self) -> float:
        """Maximum spend this cap allows on its own (inf when uncapped)."""
        if self.kind in (CapKind.ZERO,):
            return 0.0
        if self.kind in (CapKind.UNCAPPED, CapKind.INACTIVE):
            return float("inf")
        return float(self.amount or 0.0)


ZERO_WIDTH = dict.fromkeys(map(ord, "\u200b\u200c\u200d\u2060\ufeff"))


def clean(s: Any) -> str:
    """Canonical text for parsing (never for free text): NFC, NBSP and other spaces -> ' ', zero-width removed, trimmed."""
    t = unicodedata.normalize("NFC", str(s)).translate(ZERO_WIDTH)
    t = "".join(" " if unicodedata.category(ch) == "Zs" else ch for ch in t)
    return t.strip()


def _norm_word(s: Any) -> str:
    return " ".join(clean(s).lower().split())


def build_word_map(table: dict[str, Sequence[str]], members: Sequence[str], name: str) -> dict[str, str]:
    """Invert ``{internal: [raw words]}`` into ``{normalized raw word: internal}``; reject clashes/unknown keys."""
    unknown = set(table) - set(members)
    if unknown:
        raise ParseError(f"vocab.{name}: unknown internal values {sorted(unknown)} (allowed {list(members)})")
    out: dict[str, str] = {}
    for internal, words in table.items():
        for w in words:
            k = _norm_word(w)
            if k in out and out[k] != internal:
                raise ParseError(f"vocab.{name}: word '{w}' maps to both {out[k]} and {internal}")
            out[k] = internal
    return out


def map_word(value: Any, word_map: dict[str, str], name: str) -> str:
    """Map a raw word through a vocabulary; unknown words raise."""
    if isinstance(value, bool):
        value = "true" if value else "false"
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    k = _norm_word(value)
    if k not in word_map:
        raise ParseError(f"unmapped {name} word '{value}' (add it to config [vocab.{name}])")
    return word_map[k]


@dataclass(frozen=True)
class NumberFormat:
    """How numbers are written in the source."""

    decimal_separator: str
    thousands_separator: str
    strip_symbols: tuple[str, ...]
    grouping: str = "thousands"   # thousands | any (e.g. Indian 1,00,000)
    digits: str = "ascii"         # ascii | unicode (any Unicode decimal digit)


_NUM = re.compile(r"[+-]?(\d+(\.\d*)?|\.\d+)([eE][+-]?\d+)?")


def _number_hint(raw: str, fmt: NumberFormat) -> str:
    """Suggest readings of an ambiguous number (message only; never applied)."""
    s = raw
    for sym in fmt.strip_symbols:
        s = s.replace(sym, "")
    s = s.strip()
    if s.startswith(("=", "+", "@")) and not _NUM.fullmatch(s):
        return " (looks like a spreadsheet formula; formulas are never evaluated)"
    if s.startswith("#") and s.endswith(("!", "A", "?")):
        return " (looks like a spreadsheet error value; list it under [missing] if it means missing)"
    m = re.fullmatch(r"\d+([.,])\d+", s)
    if m and m.group(1) != fmt.decimal_separator:
        sep = m.group(1)
        a, b = s.replace(sep, "."), s.replace(sep, "")
        return (f"; did you mean {a} (decimal {sep!r}) or {b} (thousands {sep!r})? "
                f"Fix: numbers.decimal_separator / numbers.thousands_separator")
    if re.fullmatch(r"[A-Za-z /.-]+", s):
        return " (if this word means missing, add it to [missing])"
    return ""


def parse_number(value: Any, fmt: NumberFormat) -> float:
    """Parse a number honoring the declared separators, symbols, grouping and digits."""
    if isinstance(value, bool):
        raise ParseError(f"boolean {value!r} is not a number")
    if isinstance(value, (int, float)):
        return float(value)
    raw = str(value)
    s = clean(raw)
    if fmt.digits == "unicode":
        s = "".join(str(unicodedata.decimal(ch)) if ch.isdecimal() else ch for ch in s)
    for sym in sorted(fmt.strip_symbols, key=len, reverse=True):
        s = s.replace(sym, "")
    s = s.strip()
    ts = fmt.thousands_separator
    if ts and ts in s:
        intpart = s.split(fmt.decimal_separator)[0].lstrip("+-")
        groups = intpart.split(ts)
        ok = (all(g.isdigit() for g in groups) and 1 <= len(groups[0]) <= 3 and all(len(g) == 3 for g in groups[1:])) \
            if fmt.grouping == "thousands" else \
            (all(g.isdigit() for g in groups) and len(groups[-1]) == 3 and all(1 <= len(g) <= 3 for g in groups))
        if not ok:
            hint = " (set numbers.grouping = \"any\" for other digit grouping)" if fmt.grouping == "thousands" else ""
            raise ParseError(f"{raw!r} has irregular digit grouping for thousands separator {ts!r}{hint}"
                             + _number_hint(raw, fmt))
        s = s.replace(ts, "")
    if fmt.decimal_separator != ".":
        if "." in s:
            raise ParseError(f"{raw!r} is not a valid number with decimal separator {fmt.decimal_separator!r}")
        s = s.replace(fmt.decimal_separator, ".")
    s = s.replace(" ", "")
    if not _NUM.fullmatch(s):
        raise ParseError(f"not a number: {raw!r}; expected digits with decimal separator "
                         f"{fmt.decimal_separator!r}" + (f" and thousands separator {ts!r}" if ts else "")
                         + _number_hint(raw, fmt))
    return float(s)


def parse_count(value: Any, fmt: NumberFormat) -> int:
    """Parse a non-negative integer count."""
    f = parse_number(value, fmt)
    if f != int(f) or f < 0:
        raise ParseError(f"{value!r} is not a non-negative whole-number count")
    return int(f)


ISO_DURATION = re.compile(r"P(?:(?P<w>\d+(?:\.\d+)?)W)?(?:(?P<d>\d+(?:\.\d+)?)D)?"
                          r"(?:T(?:(?P<h>\d+(?:\.\d+)?)H)?(?:(?P<m>\d+(?:\.\d+)?)M)?(?:(?P<s>\d+(?:\.\d+)?)S)?)?")


def parse_iso_duration_seconds(value: Any) -> float:
    """ISO 8601 duration (PnW / PnDTnHnMnS; no years or months, which have no fixed length) -> seconds."""
    s = clean(value).upper()
    m = ISO_DURATION.fullmatch(s)
    if not m or s in ("P", "PT") or s.endswith("T"):
        raise ParseError(f"{value!r} is not an ISO 8601 duration (e.g. 'P7D', 'PT30S'; years and months "
                         f"are not allowed because their length varies)")
    g = {k: float(v) if v else 0.0 for k, v in m.groupdict().items()}
    return g["w"] * 604800 + g["d"] * 86400 + g["h"] * 3600 + g["m"] * 60 + g["s"]


def convert(value: float, unit: str, factors: dict[str, float], family: str) -> float:
    """Convert ``value`` in ``unit`` to the family's internal unit."""
    if unit not in factors:
        raise ParseError(f"unknown {family} unit '{unit}' (known: {sorted(factors)})")
    return round(value * factors[unit], 9)


SPECIAL_DATE_FORMATS = ("iso8601", "unix_s", "unix_ms", "excel_1900", "excel_1904", "iso_week",
                        "year_month", "fiscal_quarter")
EXCEL_EPOCH = {"excel_1900": date(1899, 12, 30), "excel_1904": date(1904, 1, 1)}


def _period_end(kind: str, s: str, fiscal_start: int) -> date:
    if kind == "iso_week":
        m = re.fullmatch(r"(\d{4})-?W(\d{2})", s)
        if not m:
            raise ValueError
        return date.fromisocalendar(int(m.group(1)), int(m.group(2)), 7)
    if kind == "year_month":
        m = re.fullmatch(r"(\d{4})-(\d{2})", s)
        if not m:
            raise ValueError
        y, mo = int(m.group(1)), int(m.group(2))
        nxt = date(y + (mo == 12), mo % 12 + 1, 1)
        return nxt - timedelta(days=1)
    m = re.fullmatch(r"FY(\d{2}|\d{4})\s*-?\s*Q([1-4])", s, re.I)
    if not m:
        raise ValueError
    fy = int(m.group(1)) + (2000 if len(m.group(1)) == 2 else 0)
    q = int(m.group(2))
    # fiscal year FY<n> ends in calendar year n; its first month is fiscal_start of year n-1 (or n if Jan)
    start_year = fy - 1 if fiscal_start != 1 else fy
    month0 = fiscal_start - 1 + 3 * q  # months after start of fiscal year, exclusive end
    y, mo = start_year + month0 // 12, month0 % 12 + 1
    return date(y, mo, 1) - timedelta(days=1)


def parse_date(value: Any, formats: Sequence[str], default_tz: str | None = None, fiscal_start: int = 1) -> date:
    """Parse a date using the configured formats.

    Offset-aware datetimes are converted to UTC. A naive datetime with a time
    part is interpreted in ``default_tz`` (an offset like ``+05:30``) when one
    is declared. Period labels (ISO week, year-month, fiscal quarter) resolve
    to the period's last day.
    """
    if isinstance(value, datetime):
        dt = value
    elif isinstance(value, date):
        return value
    else:
        s = clean(value)
        dt = None
        for f in formats:
            try:
                if f == "iso8601":
                    dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
                elif f in ("unix_s", "unix_ms"):
                    if not re.fullmatch(r"-?\d+(\.\d+)?", s):
                        raise ValueError
                    secs = float(s) / (1000 if f == "unix_ms" else 1)
                    dt = datetime.fromtimestamp(secs, tz=timezone.utc)
                elif f in EXCEL_EPOCH:
                    if not re.fullmatch(r"\d+(\.\d+)?", s):
                        raise ValueError
                    return EXCEL_EPOCH[f] + timedelta(days=int(float(s)))
                elif f in ("iso_week", "year_month", "fiscal_quarter"):
                    return _period_end(f, s, fiscal_start)
                else:
                    dt = datetime.strptime(s, f)
                break
            except (ValueError, OverflowError, OSError):
                continue
        if dt is None:
            hint = ""
            if re.fullmatch(r"\d{9,13}", s):
                hint = "; if these are Unix timestamps add 'unix_s' or 'unix_ms' to the date formats"
            elif re.fullmatch(r"\d{4,5}(\.\d+)?", s):
                hint = "; if these are spreadsheet serial dates add 'excel_1900' to the date formats"
            raise ParseError(f"{value!r} is not a date in formats {list(formats)}{hint}")
    if dt.tzinfo is None and default_tz and (dt.hour or dt.minute or dt.second):
        dt = dt.replace(tzinfo=parse_offset(default_tz))
    if dt.tzinfo is not None:
        dt = dt.astimezone(timezone.utc)
    return dt.date()


def parse_offset(tz: str) -> timezone:
    """'+05:30' / '-02:00' / 'UTC' -> timezone (named zones are not supported: no tz database is assumed)."""
    if tz.upper() in ("UTC", "Z"):
        return timezone.utc
    m = re.fullmatch(r"([+-])(\d{2}):?(\d{2})", tz)
    if not m:
        raise ParseError(f"default_tz {tz!r} must be 'UTC' or an offset like '+05:30'")
    sign = 1 if m.group(1) == "+" else -1
    return timezone(sign * timedelta(hours=int(m.group(2)), minutes=int(m.group(3))))


def has_offset(value: Any) -> bool | None:
    """True/False if a datetime string carries/lacks a UTC offset; None if it has no time part."""
    if isinstance(value, datetime):
        return value.tzinfo is not None
    s = clean(value) if value is not None else ""
    if not re.search(r"\d[T ]\d{1,2}:\d{2}", s):
        return None
    return bool(re.search(r"(Z|[+-]\d{2}:?\d{2})$", s))


def ambiguous_formats(formats: Sequence[str]) -> list[tuple[str, str]]:
    """Pairs of strptime formats that both parse a common date differently (e.g. %m/%d and %d/%m)."""
    probe = [date(2026, 3, 4), date(2026, 11, 12), date(2026, 1, 2)]
    out = []
    fs = [f for f in formats if f not in SPECIAL_DATE_FORMATS]
    for i, a in enumerate(fs):
        for b in fs[i + 1:]:
            for d in probe:
                txt = d.strftime(a)
                try:
                    other = datetime.strptime(txt, b).date()
                except ValueError:
                    continue
                if other != d:
                    out.append((a, b))
                    break
    return out


def parse_cap(value: Any, fmt: NumberFormat, unit: str, factors: dict[str, float], null_policy: str,
              text_patterns: Sequence[dict[str, str]]) -> Cap:
    """Turn a raw cap cell into a typed :class:`Cap`."""
    if value is None or (isinstance(value, str) and not value.strip()):
        if null_policy == "error":
            raise ParseError("empty cap but config [caps.null_policy] is 'error'")
        return Cap(CapKind(null_policy))
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        amt = convert(float(value), unit, factors, "money")
        return Cap(CapKind.ZERO, 0.0) if amt == 0 else Cap(CapKind.AMOUNT, amt)
    text = clean(value)
    for p in text_patterns:
        m = re.fullmatch(p["pattern"], text)
        if m:
            kind = CapKind(p["kind"])
            if kind in (CapKind.AMOUNT, CapKind.INDIVISIBLE):
                amt = convert(parse_number(m.group("amount"), fmt), unit, factors, "money")
                if kind is CapKind.AMOUNT and amt == 0:
                    return Cap(CapKind.ZERO, 0.0)
                return Cap(kind, amt)
            return Cap(kind)
    try:
        amt = convert(parse_number(text, fmt), unit, factors, "money")
    except ParseError:
        raise ParseError(f"unrecognized cap format {text!r}; expected a number or text matching "
                         f"[caps.text_patterns] (add a pattern there)") from None
    return Cap(CapKind.ZERO, 0.0) if amt == 0 else Cap(CapKind.AMOUNT, amt)
