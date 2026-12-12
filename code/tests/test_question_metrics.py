from datetime import date

from agent.metrics import Pooled, fmt_primary, meets_limit, pool, primary_value, worst_status
from agent.question import any_match, extract_terms, first_match, parse_loose_date, to_int
from agent.vocab import MetricKind, Op

MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]
WORDS = {"two": 2, "three": 3}

PATS = {"per_arm_cost": [r"\$(\d+) per arm"], "setup_fee": [r"setup is \$(\d+)"],
        "per_arm_needed": [r"book (\d+) distinct"], "per_arm_per_day": [r"(\d+) assigned per arm per day"],
        "review_days": [r"(?i)allow (\w+) days"], "test_start": [r"test slot is (\w+ \d+)"],
        "result_deadline": [r"report by (\w+ \d+)"], "unit_value_question": [r"\$(?P<value>\d+) for (?P<ad>\w+)"],
        "number_words": WORDS, "month_names": MONTHS,
        "creative_trigger": ["copy"], "test_trigger": [r"(?i)\btest\b"]}


def test_to_int():
    assert to_int("two", WORDS) == 2 and to_int("7", WORDS) == 7 and to_int("many", WORDS) is None


def test_parse_loose_date():
    assert parse_loose_date("January 31", date(2026, 1, 20), MONTHS) == date(2026, 1, 31)
    assert parse_loose_date("2026-02-03", date(2026, 1, 1), MONTHS) == date(2026, 2, 3)
    assert parse_loose_date("Jan 5", date(2026, 12, 20), MONTHS) == date(2027, 1, 5)


def test_first_match_and_any_match():
    assert first_match([r"(\d+)"], [("a", "x 5")]) == ("5", "a")
    assert any_match(["foo"], "a foo") and not any_match(["foo"], "")


def test_extract_terms():
    q = "Can both arms report by January 31? Test the copy at $20 per arm. Values: $22 for ad_9."
    lim = [("L1", "test slot is January 28. setup is $6. book 15 distinct, 18 assigned per arm per day. Allow two days")]
    t = extract_terms(q, "c1", lim, PATS, ["ad_9"], date(2026, 1, 20))
    assert t.per_arm_cost == 20 and t.setup_fee == 6 and t.per_arm_needed == 15 and t.per_arm_per_day == 18
    assert t.review_days == 2 and t.test_start == date(2026, 1, 28) and t.result_deadline == date(2026, 1, 31)
    assert t.unit_values == {"ad_9": 22.0} and t.wants_test and t.wants_creative
    assert t.sources["setup_fee"] == "L1"


def _pooled(**kw):
    base = dict(delivery_ids=["d"], spend=100.0, outcomes=10, outcome_status="confirmed", outcome_ids=["o"],
                excluded=[], sec_num=1, sec_den=20, sec_status="confirmed", sec_ids=["s"])
    base.update(kw)
    return Pooled(**base)


def test_pooled_rate():
    assert _pooled().rate == 5.0 and _pooled(sec_status="pending").rate is None


def test_worst_status():
    assert worst_status(["confirmed", "pending"]) == "pending"
    assert worst_status(["confirmed", "unavailable"]) == "unavailable"
    assert worst_status([]) == "unavailable"


def test_meets_limit_equality_passes():
    assert meets_limit(92.0, Op.GE, 92) is True
    assert meets_limit(6.01, Op.LE, 6) is False
    assert meets_limit(None, Op.LE, 6) is None


def test_primary_value_directions():
    p = _pooled()
    assert primary_value(MetricKind.COST, p, None, None) == (10.0, -10.0)
    assert primary_value(MetricKind.COUNT, p, None, None) == (10.0, 0.1)
    assert primary_value(MetricKind.VALUE, p, 20.0, 2.0) == (80.0, 0.8)
    assert primary_value(MetricKind.VALUE, p, None, None) == (None, None)
    assert primary_value(MetricKind.COST, _pooled(outcomes=0), None, None) == (None, None)


def test_fmt_primary():
    assert fmt_primary(MetricKind.COST, 3.5) == "$3.50 per qualifying outcome"
    assert fmt_primary(MetricKind.COUNT, None) == "no settled primary value"


def test_pool(store, request0, rules):
    s = store.scopes_by_request[request0.id][0]
    dels = store.deliveries_by_scope[s.id]
    p = pool(store, request0, dels, ["(?i)placeholder"], rules)
    assert p.spend == round(sum(d.spend for d in dels), 2)
    assert p.delivery_ids == [d.id for d in dels]


def test_extract_terms_named_groups():
    pats = {"unit_value_question": [r"(?P<ad>\w+) nets \$(?P<value>\d+)"]}
    t = extract_terms("v_1 nets $13 and v_2 nets $9", "r", [], pats, ["v_1", "v_2"], date(2026, 1, 1))
    assert t.unit_values == {"v_1": 13.0, "v_2": 9.0}


def test_expand_id_placeholder_handles_any_id_shape():
    from agent.question import expand_id_placeholder
    pats = {"unit_value_question": [r"\$(?P<value>\d+) for (?P<ad>{ad_id})"]}
    q = "$22 for cr-1a.b and $9 for v_1"
    t = extract_terms(q, "r", [], pats, ["cr-1a.b", "v_1", "v_10"], date(2026, 1, 1))
    assert t.unit_values == {"cr-1a.b": 22.0, "v_1": 9.0}
    assert expand_id_placeholder("x", ["a"]) == "x"
