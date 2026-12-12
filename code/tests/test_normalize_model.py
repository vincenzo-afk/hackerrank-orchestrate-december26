from datetime import date

import pytest

from agent.model import Scope, natural_key
from agent.normalize import (DataError, F, SchemaError, build_store, discover_columns, norm_name,
                             parse_value, type_rows)


def test_natural_key_orders_numbers():
    assert sorted(["ad_10", "ad_2", "ad_1"], key=natural_key) == ["ad_1", "ad_2", "ad_10"]


def test_scope_label():
    s = Scope("s1", None, True, 1.0, {"region": "X", "os": "iOS"}, ("region",))
    assert s.label() == "s1 (X)"


def test_store_known_ids(store):
    ids = store.known_ids()
    assert "request_1" in ids and "ad_1" in ids and any(i.startswith("outcome_") for i in ids)


def test_F():
    assert F("id", "str", True, "x").synonyms == ("x",)


def test_norm_name():
    assert norm_name("Spend_USD ") == "spendusd"


def test_discover_columns_heuristic_and_explicit():
    rows = [{"Case ID": "c1", "As Of": "2026-01-01", "x": 1}]
    b = discover_columns("request", [r | {"campaign": "k", "budget": 1, "objective": "o", "success_event": "e",
                                          "secondary_metric": "m", "secondary_operator": "<=",
                                          "secondary_limit": 5} for r in rows], {})
    assert b["id"] == "Case ID" and b["cutoff"] == "As Of"


def test_discover_columns_missing_required_fails():
    with pytest.raises(SchemaError):
        discover_columns("delivery", [{"foo": 1}], {})


def test_discover_columns_ambiguous_fails():
    with pytest.raises(SchemaError, match="ambiguous"):
        discover_columns("delivery", [{"Spend": 1, "spend ": 2, "id": "d", "scopeid": "s", "adid": "a"}], {})


def test_parse_value():
    assert parse_value("num", "$1,200") == 1200.0
    assert parse_value("date", "2026-01-02") == date(2026, 1, 2)
    assert parse_value("bool", "yes") is True
    assert parse_value("int", "") is None
    with pytest.raises(ValueError):
        parse_value("int", "1.5")


def test_type_rows_reports_errors():
    typed, errs = type_rows("delivery", [{"d": "x", "s": "y", "a": "z", "sp": "oops"}],
                            {"id": "d", "scope": "s", "ad": "a", "spend": "sp"})
    assert errs and typed[0]["id"] == "x"


def test_build_store(store):
    assert len(store.requests) == 12
    assert all(s.request for s in store.scopes.values())


def test_build_store_fails_loudly_on_bad_row(cfg, tmp_path):
    import csv
    src = cfg.entities["delivery"].location
    rows = list(csv.DictReader(open(src, encoding="utf-8")))
    rows[0]["spend"] = "not-a-number"
    out = tmp_path / "delivery.csv"
    with open(out, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    from dataclasses import replace
    bad = replace(cfg, entities={**cfg.entities, "delivery": replace(cfg.entities["delivery"], location=str(out))})
    with pytest.raises(DataError, match="spend"):
        build_store(bad)
