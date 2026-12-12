"""Phase 2-5: declared-semantics metric engine and the data-quality profile (positive and negative cases)."""
from __future__ import annotations

import copy
import dataclasses
from datetime import date, timedelta

import pytest

from agent import integrity
from agent.config import ConfigError, load_config
from agent.metric_engine import MetricError, Obs, aggregate, check_semantics
from agent.model import Store

D1, D2 = date(2026, 1, 1), date(2026, 1, 2)


# ---------------------------------------------------------------- metric engine

def test_additive_ops_and_lineage():
    obs = [Obs("a", 2, "USD"), Obs("b", 3, "USD"), Obs("c", 3, "USD")]
    assert aggregate("sum", obs).value == 8 and aggregate("sum", obs).sources == ["a", "b", "c"]
    assert aggregate("count", obs).value == 3
    assert aggregate("distinct_count", obs).value == 2
    assert (aggregate("min", obs).value, aggregate("max", obs).value) == (2, 3)
    assert aggregate("mean", obs).value == pytest.approx(8 / 3)


def test_ratio_and_weighted_mean_use_their_parts():
    # 1/10 and 9/10 pool to 10/20 = 0.5, not the mean of rates (0.5 too) - use unequal sizes
    obs = [Obs("a", 1, None, denominator=10), Obs("b", 9, None, denominator=90)]
    assert aggregate("ratio_of_sums", obs).value == pytest.approx(0.1)
    w = [Obs("a", 0.1, None, denominator=10), Obs("b", 0.5, None, denominator=30)]
    assert aggregate("weighted_mean", w).value == pytest.approx((1 + 15) / 40)


def test_missing_parts_are_none_with_reason_never_zero():
    r = aggregate("ratio_of_sums", [Obs("a", 1, None, denominator=None)])
    assert r.value is None and "missing" in r.reason
    assert aggregate("ratio_of_sums", [Obs("a", 0, None, denominator=0)]).reason == "denominator is zero"
    assert aggregate("sum", [Obs("a", None), Obs("b", 2)]).value is None


def test_unsafe_aggregations_raise():
    with pytest.raises(MetricError, match="incompatible units"):
        aggregate("sum", [Obs("a", 1, "USD"), Obs("b", 1, "EUR")])
    with pytest.raises(MetricError, match="duplicate contribution"):
        aggregate("sum", [Obs("a", 1), Obs("a", 1)])
    with pytest.raises(MetricError, match="unknown aggregation"):
        aggregate("median_of_vibes", [Obs("a", 1)])
    with pytest.raises(MetricError, match="expects one key"):
        aggregate("latest", [Obs("a", 1, key=("x",), at=D1), Obs("b", 1, key=("y",), at=D1)])


def test_snapshots_take_latest_per_key_and_refuse_ties():
    obs = [Obs("a", 5, key=("d1",), at=D1), Obs("b", 7, key=("d1",), at=D2), Obs("c", 4, key=("d2",), at=D1)]
    r = aggregate("latest_then_sum", obs)
    assert r.value == 11 and sorted(r.sources) == ["b", "c"]
    with pytest.raises(MetricError, match="conflicting snapshots"):
        aggregate("latest_then_sum", [Obs("a", 5, key=("d1",), at=D1), Obs("b", 6, key=("d1",), at=D1, order=1)])
    # identical same-day snapshots are not a conflict
    assert aggregate("latest_then_sum", [Obs("a", 5, key=("d",), at=D1), Obs("b", 5, key=("d",), at=D1, order=1)]).value == 5


def test_declared_semantics_must_match_the_engine():
    ok = {"delivery": {"grain": "event", "aggregation": {"spend": "sum"}},
          "outcome": {"grain": "snapshot", "aggregation": {"count": "latest_then_sum"}},
          "secondary": {"grain": "snapshot", "aggregation": {"rate": "ratio_of_sums"}}}
    assert check_semantics(ok) == []
    inc = copy.deepcopy(ok)
    inc["outcome"] = {"grain": "incremental", "aggregation": {"count": "incremental_sum"}}
    inc["secondary"] = {"grain": "incremental", "aggregation": {"rate": "ratio_of_sums"}}
    assert check_semantics(inc) == []  # supported since the incremental-grain change
    bad = copy.deepcopy(ok)
    bad["outcome"] = {"grain": "incremental", "aggregation": {"count": "latest_then_sum"}}  # inconsistent pair
    assert any("only implements" in e for e in check_semantics(bad))
    bad["delivery"] = {"grain": "weekly", "aggregation": {"spend": "sum"}}
    assert any("grain: 'weekly'" in e for e in check_semantics(bad))
    assert any("declare grain" in e for e in check_semantics({}))


# ---------------------------------------------------------------- config validation

def _cfg_with(tmp_path, synth_cfg_path, edit):
    import tomllib
    from tools import tomlw
    raw = tomllib.loads(synth_cfg_path.read_text(encoding="utf-8"))
    edit(raw)
    p = synth_cfg_path.parent / f"edited_{tmp_path.name}.toml"
    p.write_text(tomlw.dumps(raw), encoding="utf-8")
    return p


def test_quality_config_is_strict(tmp_path, synth_cfg_path):
    p = _cfg_with(tmp_path, synth_cfg_path, lambda r: r["quality"]["severity"].pop("snapshot_tie"))
    with pytest.raises(ConfigError, match="quality.severity.snapshot_tie: missing"):
        load_config(p)
    p = _cfg_with(tmp_path, synth_cfg_path, lambda r: r["quality"]["severity"].update(mixed_windows="fatal"))
    with pytest.raises(ConfigError, match="'fatal' is not one of"):
        load_config(p)
    p = _cfg_with(tmp_path, synth_cfg_path,
                  lambda r: r["semantics"]["outcome"].update(grain="incremental"))
    with pytest.raises(ConfigError, match="only implements snapshot"):
        load_config(p)


# ---------------------------------------------------------------- data-quality profile

def _rebuild(store: Store, **changes) -> Store:
    f = {k.name: copy.copy(getattr(store, k.name)) for k in dataclasses.fields(store) if k.init}
    f.update(changes)
    return Store(**f)


def test_clean_synthetic_store_has_no_errors(store, cfg):
    p = integrity.profile(store, cfg)
    assert p.by_severity("error") == []
    integrity.enforce(p)
    assert set(p.evidence) == set(store.requests)
    md = integrity.report_markdown(p)
    assert all(code in md for code in integrity.CHECKS)
    assert integrity.report_json(p) == integrity.report_json(integrity.profile(store, cfg))  # deterministic


def test_conflicting_same_day_snapshot_stops_the_run(store, cfg):
    o = next(iter(store.outcomes.values()))
    twin = dataclasses.replace(o, id=o.id + "_dup", count=(o.count or 0) + 1, order=o.order + 100000)
    p = integrity.profile(_rebuild(store, outcomes=store.outcomes | {twin.id: twin}), cfg)
    ties = [f for f in p.findings if f.code == "snapshot_tie"]
    assert ties and ties[0].severity == "error" and set(ties[0].ids) >= {o.id, twin.id}
    assert ties[0].file == cfg.entities["outcome"].location  # provenance
    with pytest.raises(integrity.IntegrityError, match="no decision is made"):
        integrity.enforce(p)


def test_identical_same_day_snapshot_is_only_a_warning(store, cfg):
    o = next(iter(store.outcomes.values()))
    twin = dataclasses.replace(o, id=o.id + "_copy", order=o.order + 100000)
    p = integrity.profile(_rebuild(store, outcomes=store.outcomes | {twin.id: twin}), cfg)
    assert [f.severity for f in p.findings if f.code == "duplicate_snapshot_content"] == ["warning"]
    assert not [f for f in p.findings if f.code == "snapshot_tie"]


def test_duplicate_delivery_content_stops_the_run(store, cfg):
    d = next(iter(store.deliveries.values()))
    twin = dataclasses.replace(d, id=d.id + "_again", order=d.order + 100000)
    p = integrity.profile(_rebuild(store, deliveries=store.deliveries | {twin.id: twin}), cfg)
    assert [f.ids for f in p.findings if f.code == "duplicate_delivery_content"] == [(d.id, twin.id)]
    with pytest.raises(integrity.IntegrityError):
        integrity.enforce(p)


def test_mixed_windows_in_one_pool_stop_the_run(store, cfg):
    req = store.requests[store.request_ids()[0]]
    secs = {s.id: s for s in store.secondaries.values()}
    # give two deliveries of one (scope, ad) pool different windows
    pools: dict = {}
    for d in store.deliveries.values():
        pools.setdefault((d.scope, d.ad), []).append(d)
    target = next((ds for ds in pools.values() if len(ds) >= 2 and all(
        any(s.delivery == x.id for s in secs.values()) for x in ds)), None)
    if target is None:  # make one: copy a delivery with its secondary snapshot
        d = next(d for d in store.deliveries.values() if any(s.delivery == d.id for s in secs.values()))
        d2 = dataclasses.replace(d, id=d.id + "_b", spend=d.spend + 1, order=d.order + 100000)
        s = next(s for s in secs.values() if s.delivery == d.id)
        s2 = dataclasses.replace(s, id=s.id + "_b", delivery=d2.id, window=(s.window or 0) + 7, order=s.order + 100000)
        store = _rebuild(store, deliveries=store.deliveries | {d2.id: d2}, secondaries=secs | {s2.id: s2})
    else:
        s = next(s for s in secs.values() if s.delivery == target[1].id)
        s2 = dataclasses.replace(s, window=(s.window or 0) + 7)
        store = _rebuild(store, secondaries=secs | {s2.id: s2})
    p = integrity.profile(store, cfg)
    mixed = [f for f in p.findings if f.code == "mixed_windows"]
    assert mixed and mixed[0].severity == "error" and mixed[0].request in store.requests
    assert req is not None


def test_unexplained_lower_count_stops_but_declared_restatement_is_info(store, cfg):
    o = next(o for o in store.outcomes.values() if o.count)
    later = dataclasses.replace(o, id=o.id + "_r", count=o.count - 1, reported_on=o.reported_on + timedelta(days=1),
                                order=o.order + 100000)
    p = integrity.profile(_rebuild(store, outcomes=store.outcomes | {later.id: later}), cfg)
    dec = [f for f in p.findings if f.code == "snapshot_decrease"]
    assert dec and dec[0].severity == "error" and dec[0].ids == (o.id, later.id)
    with pytest.raises(integrity.IntegrityError):
        integrity.enforce(p)
    signed = dataclasses.replace(later, definition="Signed reconciliation replacing the earlier count.")
    p = integrity.profile(_rebuild(store, outcomes=store.outcomes | {signed.id: signed}), cfg)
    assert [f.severity for f in p.findings if f.code == "restated_snapshot"] == ["info"]
    assert [f.code for f in p.findings if f.code in ("definition_restatement", "definition_change")] == [
        "definition_restatement"]
    assert not p.by_severity("error")


def test_severity_follows_config(store, cfg):
    d = next(iter(store.deliveries.values()))
    twin = dataclasses.replace(d, id=d.id + "_again", order=d.order + 100000)
    raw = copy.deepcopy(cfg.raw)
    raw["quality"]["severity"]["duplicate_delivery_content"] = "warning"
    relaxed = dataclasses.replace(cfg, raw=raw)
    p = integrity.profile(_rebuild(store, deliveries=store.deliveries | {twin.id: twin}), relaxed)
    assert [f.severity for f in p.findings if f.code == "duplicate_delivery_content"] == ["warning"]
    integrity.enforce(p)  # warnings never stop the run


def test_independent_recomputation_catches_a_wrong_pool(store, cfg, monkeypatch):
    real = integrity.pool

    def off_by_one(*a, **k):
        p = real(*a, **k)
        return dataclasses.replace(p, outcomes=p.outcomes + 1) if p.outcomes is not None else p
    monkeypatch.setattr(integrity, "pool", off_by_one)
    p = integrity.profile(store, cfg)
    bad = [f for f in p.findings if f.code == "pooling_mismatch"]
    assert bad and all(f.severity == "error" for f in bad)


def test_declared_identity_lets_identical_flights_be_distinct_runs(store, cfg):
    d = next(iter(store.deliveries.values()))
    twin = dataclasses.replace(d, id=d.id + "_second_flight", order=d.order + 100000)
    st = _rebuild(store, deliveries=store.deliveries | {twin.id: twin})
    raw = copy.deepcopy(cfg.raw)
    raw["quality"]["delivery_identity"] = ["id"]
    p = integrity.profile(st, dataclasses.replace(cfg, raw=raw))
    assert [f.severity for f in p.findings if f.code == "repeated_delivery_values"] == ["info"]
    assert not [f for f in p.findings if f.code == "duplicate_delivery_content"]
    integrity.enforce(p)
    # identity without spend: same scope/ad/date with a different spend is still one run reported twice
    raw["quality"]["delivery_identity"] = ["scope", "ad", "date"]
    other = dataclasses.replace(twin, spend=d.spend + 1)
    p2 = integrity.profile(_rebuild(store, deliveries=store.deliveries | {other.id: other}),
                           dataclasses.replace(cfg, raw=raw))
    dup = [f for f in p2.findings if f.code == "duplicate_delivery_content"]
    assert len(dup) == 1 and set(dup[0].ids) >= {d.id, other.id} and dup[0].severity == "error"
