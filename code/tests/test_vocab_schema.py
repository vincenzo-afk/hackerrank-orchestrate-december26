from datetime import date, datetime, timedelta, timezone

import pytest

from agent import schema
from agent.vocab import (Cap, CapKind, NumberFormat, Op, ParseError, build_word_map, convert, map_word,
                         parse_cap, parse_count, parse_date, parse_number)

FMT = NumberFormat(".", ",", ("$",))
MONEY = schema.unit_factors("money")
PATTERNS = [{"kind": "uncapped", "pattern": r"(?i)no cap|cap\s*=\s*none"},
            {"kind": "indivisible", "pattern": r"(?i)indivisible \$?(?P<amount>[\d.]+)"},
            {"kind": "amount", "pattern": r"(?i)(?:cap\s*=\s*|capped at\s*)\$?(?P<amount>[\d.,]+)"}]


def test_op_holds_equality():
    assert Op.LE.holds(5, 5) and Op.GE.holds(5, 5) and not Op.LT.holds(5, 5) and Op.GT.holds(6, 5)


def test_cap_room():
    assert Cap(CapKind.ZERO, 0).room() == 0 and Cap(CapKind.UNCAPPED).room() == float("inf")
    assert Cap(CapKind.AMOUNT, 65).room() == 65 and Cap(CapKind.INACTIVE, 5).room() == float("inf")


def test_build_word_map_and_map_word():
    m = build_word_map({"le": ["<=", "At most"], "ge": [">="]}, ["le", "ge", "lt", "gt"], "operators")
    assert map_word("at   MOST", m, "operators") == "le"
    with pytest.raises(ParseError, match="unmapped operators word 'between'"):
        map_word("between", m, "operators")
    with pytest.raises(ParseError, match="maps to both"):
        build_word_map({"true": ["y"], "false": ["y"]}, ["true", "false"], "boolean")
    with pytest.raises(ParseError, match="unknown internal"):
        build_word_map({"maybe": ["?"]}, ["true", "false"], "boolean")


def test_map_word_bool_and_numeric_cells():
    m = build_word_map({"true": ["1", "true"], "false": ["0"]}, ["true", "false"], "boolean")
    assert map_word(1.0, m, "boolean") == "true" and map_word(True, m, "boolean") == "true"
    assert map_word(0, m, "boolean") == "false"


def test_parse_number_formats():
    assert parse_number("$1,234.5", FMT) == 1234.5
    assert parse_number("1.234,5", NumberFormat(",", ".", ())) == 1234.5
    with pytest.raises(ParseError):
        parse_number("abc", FMT)
    with pytest.raises(ParseError):
        parse_number(True, FMT)


def test_parse_count():
    assert parse_count("12", FMT) == 12 and parse_count(3.0, FMT) == 3
    with pytest.raises(ParseError):
        parse_count("1.5", FMT)


def test_convert_units():
    assert convert(6500, "USD_cents", MONEY, "money") == 65.0
    assert convert(250, "basis_points", schema.unit_factors("rate"), "rate") == 2.5
    with pytest.raises(ParseError):
        convert(1, "EUR", MONEY, "money")


def test_parse_date_formats_and_utc():
    assert parse_date("2026-12-15", ["iso8601"]) == date(2026, 12, 15)
    assert parse_date("15/12/2026", ["iso8601", "%d/%m/%Y"]) == date(2026, 12, 15)
    late = datetime(2026, 12, 15, 23, 30, tzinfo=timezone(timedelta(hours=-5)))
    assert parse_date(late.isoformat(), ["iso8601"]) == date(2026, 12, 16)
    with pytest.raises(ParseError, match="is not a date in formats"):
        parse_date("soon", ["iso8601"])


def test_parse_cap_kinds():
    assert parse_cap(65, FMT, "USD", MONEY, "uncapped", PATTERNS) == Cap(CapKind.AMOUNT, 65)
    assert parse_cap(0, FMT, "USD", MONEY, "uncapped", PATTERNS).kind is CapKind.ZERO
    assert parse_cap("cap=$65", FMT, "USD", MONEY, "uncapped", PATTERNS) == Cap(CapKind.AMOUNT, 65)
    assert parse_cap("capped at $0", FMT, "USD", MONEY, "uncapped", PATTERNS).kind is CapKind.ZERO
    assert parse_cap("cap=none", FMT, "USD", MONEY, "zero", PATTERNS).kind is CapKind.UNCAPPED
    assert parse_cap("indivisible $131", FMT, "USD", MONEY, "zero", PATTERNS) == Cap(CapKind.INDIVISIBLE, 131)
    assert parse_cap(None, FMT, "USD", MONEY, "uncapped", PATTERNS).kind is CapKind.UNCAPPED
    assert parse_cap(6500, FMT, "USD_cents", MONEY, "uncapped", PATTERNS) == Cap(CapKind.AMOUNT, 65)
    with pytest.raises(ParseError, match="empty cap"):
        parse_cap("", FMT, "USD", MONEY, "error", PATTERNS)
    with pytest.raises(ParseError, match="unrecognized cap format"):
        parse_cap("ask finance", FMT, "USD", MONEY, "uncapped", PATTERNS)


def test_schema_accessors():
    s = schema.load_schema()
    assert "request" in schema.entity_names() and schema.entity_spec("request")["required"] is True
    f = {x.name: x for x in schema.fields("request")}
    assert f["budget"].unit_type == "money" and f["objective"].kinds == ("cost", "count", "value", "ratio")
    assert schema.enum_values("operator") == ["le", "ge", "lt", "gt"]
    assert "allocation_usd" in schema.output_keys() and schema.output_roles()[0] == "request_id"
    assert "metrics" in schema.required_config_paths() and s["schema_version"] == 3
    assert "allocation_usd" in schema.money_keys() and "limit" in schema.rate_keys()
