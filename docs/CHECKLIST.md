# Generalization checklist: gap audit

The audit was done on 2026-12-12, before the Phase 2–9 work, by reading the code and its tests. Rows changed by later phases say so in their **Status** cell.

Status values:
- **IMPLEMENTED**: the code exists and a named test exercises it.
- **PARTIAL**: some of the capability exists, or it has no direct test.
- **MISSING**: nothing in the code does it.
- **N/A**: not applicable, either because of the HARD RULES or because the data has no such information.

The guiding rule is that the config is the contract. The runtime never guesses a mapping. A guess may only come from the offline drafting tool, and a human must approve it before it becomes config.

## 1. Dataset discovery and schema

| Capability | Status | Where (verified) |
| --- | --- | --- |
| Automatic file discovery | N/A at runtime | Rule 1: files are declared in `[entities.*].path`. Glob shards are supported (`prepare.read_entity`; variant `glob_shards`). Offline drafting is in `tools/suggest_config.py`. |
| Schema profiling of unknown data | PARTIAL → IMPLEMENTED (Phase 9) | Before: `tools/suggest_config.suggest` gave column guesses without confidence. After: a profile of types, nulls, distinct counts and candidate keys/units, with confidence scores (`tools/suggest_config.py`). |
| Dynamic column mapping | IMPLEMENTED (declared) | `[entities.*.columns]`; `contract._normalize_entity`. Variants `camel_case_columns`, `upper_snake_columns`, `reordered_columns`, `nfd_headers`. |
| Keys, foreign keys and relationships | IMPLEMENTED (declared) | `schema.json` `references`; reference check in `contract.build_store`; test `test_missing_column_and_duplicate_id`. |
| CSV, JSON, NDJSON, SQLite, Parquet, HTTP, markdown | IMPLEMENTED | `agent/ingest.py` registry; `test_ingest.py`; variants `json_format`, `ndjson_format`, `sqlite_format`, `parquet_format`. |
| Several files for one entity | IMPLEMENTED | `path` globs (shards), `parts` (one-to-one joins); `prepare._join_parts`; negatives `neg_parts_conflict`, `neg_shard_header`. |
| Overlapping datasets and duplicates | PARTIAL → IMPLEMENTED (Phase 2) | Before: duplicate ids stop the run, and `dedupe = "identical"` and `version_column` exist. Same content under different ids was not detected. Added in `agent/integrity.py`. |
| Different schemas for the same information | IMPLEMENTED (declared) | `unpivot`, `explode`, `cell_formats`, `precomputed_rate`, `unit_column` options; variants `unpivot_secondary`, `precomputed_rate`. |
| Missing, extra and unexpected columns | IMPLEMENTED | `prepare.header_problems` and `near_miss`; variants `extra_columns`, `missing_optional_columns`. |
| Types and units | IMPLEMENTED (declared) | `schema.json` `field_types`/`unit_types`; `vocab.convert`; variants `money_in_cents`, `money_micros`, `segment_seconds`. |
| Dates, timestamps, timezones | IMPLEMENTED | `vocab.parse_date`, `parse_offset`, `ambiguous_formats`; variants `utc_offset_datetimes`, `unix_*`, `excel_serial_dates`; negative `neg_mixed_offsets`. |
| Currency normalization | IMPLEMENTED (declared rates) | `[fx]`; variant `fx_eur`. |
| Schema version and drift | PARTIAL | `schema_version` key checked in `config.load_config`. Drift is caught as header problems; no per-file version detection. |
| Confidence-scored mapping | N/A at runtime; IMPLEMENTED offline (Phase 9) | Only in `tools/suggest_config.py`. |
| Clarify when ambiguous | IMPLEMENTED | Contract errors name the column and the fix (`contract.fix_hint`); `vocab.ambiguous_formats`. |
| No dataset names in code | IMPLEMENTED | `docs/HARDCODED_ASSUMPTIONS.md`; `tools/generalize.py` runs 3 synthetic datasets. |

## 2. Several datasets and collapsed data

| Capability | Status | Where |
| --- | --- | --- |
| Parent-child rows and hierarchy rebuild | IMPLEMENTED (declared) | `prepare.apply_hierarchy` (`parent_marker`, `depth_column`); negatives `neg_child_before_parent`, `neg_depth_jump`. |
| Total rows vs detail rows | IMPLEMENTED (declared) | `aggregate.marker` + `sum_check` (`prepare.sum_check_problems`); negative `neg_aggregate_mismatch`. |
| Same event from several sources, repeated records under other ids | MISSING → IMPLEMENTED (Phase 2) | `integrity.duplicate_content`. |
| Mixed aggregation levels without a declared marker | N/A by rule | Inferring grain from numbers is forbidden. Grain is declared in `[semantics]` (Phase 3) and checked against what the engine supports. |
| Nested JSON, denormalized rows | IMPLEMENTED | `cell_formats`, `explode`; variants `json_array_explode`, `parallel_json_explode`, `kv_list_counts`. |
| Many-to-many (comparison arm ↔ delivery) | IMPLEMENTED | `model.ComparisonArm`; `retrieve.visible_arms`. |
| No double counting | PARTIAL → IMPLEMENTED (Phase 2/3) | Snapshots: only the latest per delivery is used (`retrieve.outcome_state`). Deliveries with duplicate content are now an error (`integrity`). |
| Source provenance | IMPLEMENTED | Every record keeps its id; every output cites ids (`validate.scope_problems`). Integrity findings name the entity, file and ids. |

## 3. Data quality

| Capability | Status | Where |
| --- | --- | --- |
| Duplicate ids | IMPLEMENTED | `contract.build_store` uniqueness check. |
| Duplicate content under different ids | MISSING → IMPLEMENTED (Phase 2) | `integrity.duplicate_content`. |
| Conflicting snapshots (same key and report date, different values) | MISSING → IMPLEMENTED (Phase 2) | Before: `retrieve.outcome_state` broke the tie silently by source order. Now `integrity.snapshot_ties` reports it, with error severity by default. The reference data has 0. |
| Dangling references | IMPLEMENTED | Reference check in `contract.build_store`. |
| Unused parents (ads or scopes with no deliveries) | MISSING → IMPLEMENTED (Phase 2) | `integrity.unused_parents` (info). |
| Invalid, malformed, negative values | IMPLEMENTED | `vocab.parse_number`/`parse_count`; `contract._cross_field`; `test_parse_number_formats`. |
| Outliers | N/A | No outlier model is declared, and flagging values from numeric patterns alone is guessing. |
| Unit and currency consistency | IMPLEMENTED (declared) | `consistency` option; variant `consistency_columns`. |
| Out-of-order and late records | PARTIAL → IMPLEMENTED (Phase 2) | Selection uses `reported_on`, not file order. `integrity.out_of_order` now reports them (info). |
| Repeated imports, idempotency | IMPLEMENTED | Duplicate ids stop the run; `write_atomic`; byte-identical reruns (`test_run_agent_deterministic`). |
| Source reliability scoring | N/A | The data carries no reliability information, and inventing weights would be guessing. |
| Freshness | PARTIAL → IMPLEMENTED (Phase 5) | Cutoff visibility in `retrieve.is_visible`. `integrity.staleness` reports evidence older than `quality.stale_after_days`. |
| Stopping on critical problems | IMPLEMENTED (contract) + Phase 2 | `ContractError`; integrity findings at error severity stop the run (`cli.run_agent`). |

## 4. Metrics

| Capability | Status | Where |
| --- | --- | --- |
| Metric registry from config | IMPLEMENTED | `[metrics]` kinds (`vocab.MetricKind`); `RunContext.metric_spec`. |
| Direction (minimize or maximize) | IMPLEMENTED | `metrics.lower_is_better`; `test_primary_value_directions`. |
| Ratio from numerator and denominator | IMPLEMENTED | `metrics.Pooled.rate` sums the parts, then divides; `test_pooled_rate`. |
| Cost, value, net value, ratio objectives | IMPLEMENTED | `metrics.primary_value`; variant `ratio_objective`. |
| Unknown metric | IMPLEMENTED | An unclassified metric stops the run (`test_unclassified_metric_and_unmapped_words_listed_together`). |
| Declared aggregation per field (sum, latest, ratio, …) | MISSING → IMPLEMENTED (Phase 4) | `agent/metric_engine.py` (the ops) and `[semantics]` (declarations). An undeclared or unsupported op stops the run. |
| Independent check of the pooled numbers | PARTIAL → IMPLEMENTED (Phase 4) | `evaluate/checks.recompute` (evaluator). Now also `integrity.verify_pooling`, which recomputes every pool with `metric_engine` before decisions are made. |
| Several secondary constraints per request | MISSING (postponed) | The request schema has one `secondary_metric`; adding more changes the output contract. |
| Metric definition changes over time | PARTIAL | `exclusions` patterns on `definition` (`retrieve.outcome_state`). `integrity.definition_changes` reports the 166 groups whose definition varies. |

## 5. Aggregation and pooling

| Capability | Status | Where |
| --- | --- | --- |
| Pool deliveries over dates and scopes | IMPLEMENTED | `metrics.pool`. |
| Latest snapshot, not summed | IMPLEMENTED | `retrieve.outcome_state`/`secondary_state`. |
| Rates pooled from parts | IMPLEMENTED | `Pooled.rate`. |
| Weighted average, distinct count, min/max | MISSING → IMPLEMENTED as ops (Phase 4) | `metric_engine`. The decision engine needs no new op, so none is wired into allocation. |
| Pending ≠ zero | IMPLEMENTED | `metrics.worst_status`; `metric_entry` gives null for pending. |
| Refuse unsafe combinations (mixed windows) | MISSING → IMPLEMENTED (Phase 5) | `integrity.mixed_windows` is an error. The reference data has 0. |

## 6. Time

| Capability | Status | Where |
| --- | --- | --- |
| Report time vs cutoff | IMPLEMENTED | `retrieve.is_visible`. |
| Delayed outcomes (settles later) | IMPLEMENTED | `snapshot_status` `future_settle` → pending. |
| Delivery (event) date vs report date vs settle date | IMPLEMENTED | `Delivery.date`, `reported_on`, `settles_on` are separate fields. Ingestion time is not in the data (N/A). |
| Future-dated records | IMPLEMENTED (filtered) + Phase 2 report | `is_visible`; `integrity.future_records` (info). |
| Overlapping or mismatched windows | PARTIAL → IMPLEMENTED (Phase 5) | Benchmarks reject a different window (`benchmark.peer_benchmarks`); pools now check too. |
| Historical vs current caps | IMPLEMENTED | `retrieve.active_limits` (`effective_on`); `test_active_limits_excludes_future`. |

## 7. Evidence and attribution

| Capability | Status | Where |
| --- | --- | --- |
| Missing, pending and unavailable evidence | IMPLEMENTED | Status rules in `[status_rule]`; blockers in `reason.Blocker`. |
| Completeness and freshness made explicit | PARTIAL → IMPLEMENTED (Phase 5) | Per-request summary of evidence completeness and age in the trace (`integrity.evidence_summary`). |
| Attribution models (first/last touch, linear, …) | N/A | Rule 6: the data has no touch paths. Outcomes are already attributed per delivery by the source. |
| Cross-source checks | IMPLEMENTED | `consistency`, `parts` conflicts, `sum_check`. |

## 8. Allocation

| Capability | Status | Where |
| --- | --- | --- |
| Global optimum under caps | IMPLEMENTED | `reason._best_ordering` (exhaustive when an indivisible cap is present and there are ≤ `policy.exhaustive_max_candidates`); `test_allocation_optimum.py`; `tools/risk_audit.py`. |
| Scope and ad caps, indivisible, zero budget | IMPLEMENTED | `vocab.Cap`/`CapKind`; `test_cap_room`, `test_allocate_respects_caps`. |
| Minimum spend, mutual exclusion, required pairs, minimum outcomes | IMPLEMENTED | `[[constraints]]`; `test_min_spend_floor_binds`, `test_exclusive_and_requires_bind`. |
| Infeasibility and leftover budget explained | IMPLEMENTED | Hold decision plus blockers in the trace; `validate.check_plan`. |
| Diminishing returns, saturation, risk-aware, forecasts | N/A (Rule 6) | No spend-response data. |
| Independent check of the allocation | IMPLEMENTED | `validate.check_plan`, `evaluate/checks.check_case`. |

## 9. Forecasting

All N/A by Rule 6. Outputs report historical results, and rationales avoid causal or future claims (`narrate.new_claims`).

## 10–11. Statistics and experiments

| Capability | Status | Where |
| --- | --- | --- |
| Two or more arms | IMPLEMENTED | `compare.analyze_comparisons` handles N arms; a single arm stops the run (`neg_single_arm`). |
| Reported p-value vs configured alpha | IMPLEMENTED | `comparisons.min_significance`; `test_significant_comparison_names_a_winner`. |
| Pairwise tests, multiple-comparison correction, CIs, power, MDE, practical significance | MISSING → IMPLEMENTED (Phase 6) | `agent/experiment_stats.py`. Written to the trace only; the CSV is unchanged. |
| Isolation, language and placement mismatch | IMPLEMENTED | `compare.isolation`, `benchmark.arm_language_check`. |
| Test cost and deadline feasibility | IMPLEMENTED | `compare.propose_test`; constraints `max_test_budget`, `test_deadline`. |

## 12. Creative

| Capability | Status | Where |
| --- | --- | --- |
| Image, video frames, segments, CTA, product | IMPLEMENTED | `vision.py`, `creative.py`, `compare.find_segment_idea`. |
| Missing or corrupt media | IMPLEMENTED | `VisionError` (fails loudly); `test_video_without_frame_tool_fails_loudly`. |
| Audio, transcription, accessibility, policy compliance | N/A (Rule 7) | No validated model. |

## 13. Request understanding

| Capability | Status | Where |
| --- | --- | --- |
| Budget, metrics, deadline, test and creative asks | IMPLEMENTED | Structured columns plus `question.extract_terms` with configured patterns; `docs/COVERAGE.md`. |
| Negation | PARTIAL | `patterns.isolation_negations` only. |
| Ambiguous or unsupported requests | PARTIAL | Unparseable fields stop the run; free-text ambiguity is not detected. |

## 14. Policy

| Capability | Status | Where |
| --- | --- | --- |
| Configurable eligibility, caps, constraints, hold policy | IMPLEMENTED | `[caps]`, `[[constraints]]`, `[policy]`. |
| One evaluation interface with provenance | PARTIAL → IMPLEMENTED (Phase 7) | `agent/policy.py` lists every rule with its source and checks conflicts. Evaluation stays in `reason.build_candidates` (behavior unchanged). |
| Policy versioning | MISSING → IMPLEMENTED (Phase 7) | `policy.version` is written to every trace. |
| Conflict detection | MISSING → IMPLEMENTED (Phase 7) | `policy.lint`. |

## 15–16. Robustness and verification

| Capability | Status | Where |
| --- | --- | --- |
| Empty, large and wide data; memory guard | IMPLEMENTED | `test_perf_*`, `test_memory_guard_stops`. |
| Atomic writes, deterministic reruns | IMPLEMENTED | `emit.write_atomic`; `test_narration_off_twice_is_identical`. |
| Validator and evaluator independent of the planner | IMPLEMENTED | `agent/validate.py`, `evaluate/checks.py`. |
| Hallucinated or out-of-scope citations | IMPLEMENTED | `validate.scope_problems`, `trace_problems`. |

## 17. Tests

| Capability | Status | Where |
| --- | --- | --- |
| Renamed columns, formats, units, ids, encodings | IMPLEMENTED | 107 equivalence variants and 62 negatives (`tools/variants*.py`, `tests/fuzz`). |
| Reordered rows in every entity | PARTIAL → IMPLEMENTED (Phase 8) | Before: only `shuffled_requests`. Added `shuffled_all_rows`. |
| Duplicates, conflicting sources, mixed windows, dangling references | PARTIAL → IMPLEMENTED (Phase 8) | Negatives `neg_snapshot_tie`, `neg_duplicate_delivery_content`, `neg_mixed_windows`. |
| Several-arm comparison | MISSING → IMPLEMENTED (Phase 8) | `tests/test_experiment_stats.py`. |

## Duplication and weaknesses found

- `evaluate/checks.recompute` and `metrics.pool` compute the same pooling on purpose: they are independent checks. Left as they are.
- `outcome_state` broke same-date ties by file order without saying so. This is now reported (Phase 2).
- The significance check used the minimum p-value over arms without correction. The CSV wording is unchanged; the corrected pairwise statistics are in the trace (Phase 6).
- `tools/variants.py` and `variants_more.py` share helpers by import, not by copying.
