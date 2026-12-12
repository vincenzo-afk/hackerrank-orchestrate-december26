# Generalization checklist: gap audit

The audit was done on 2026-12-12, before the Phase 2–9 work, by reading the code and its tests. Rows changed by later phases say so in their **Status** cell, and each was checked against the code and a test after the phase landed. Data-quality checks are codes in `agent/integrity.profile`; `python code/main.py profile` prints them.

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
| Overlapping datasets and duplicates | PARTIAL → IMPLEMENTED (Phase 2) | Before: duplicate ids stop the run, and `dedupe = "identical"` and `version_column` exist. Same content under different ids was not detected. Added as checks `duplicate_delivery_content` (error) and `duplicate_snapshot_content` (warning) in `agent/integrity.py`; tests in `test_integrity_metric_engine.py`; fuzz `ineg_duplicate_delivery`. |
| Different schemas for the same information | IMPLEMENTED (declared) | `unpivot`, `explode`, `cell_formats`, `precomputed_rate`, `unit_column` options; variants `unpivot_secondary`, `precomputed_rate`. |
| Missing, extra and unexpected columns | IMPLEMENTED | `prepare.header_problems` and `near_miss`; variants `extra_columns`, `missing_optional_columns`. |
| Types and units | IMPLEMENTED (declared) | `schema.json` `field_types`/`unit_types`; `vocab.convert`; variants `money_in_cents`, `money_micros`, `segment_seconds`. |
| Dates, timestamps, timezones | IMPLEMENTED | `vocab.parse_date`, `parse_offset`, `ambiguous_formats`; variants `utc_offset_datetimes`, `unix_*`, `excel_serial_dates`; negative `neg_mixed_offsets`. |
| Currency normalization | IMPLEMENTED (declared rates) | `[fx]`; variant `fx_eur`. |
| Schema version and drift | PARTIAL | `schema_version` key checked in `config.load_config`. Drift is caught as header problems; no per-file version detection. |
| Confidence-scored mapping | N/A at runtime; IMPLEMENTED offline (Phase 9) | Only in `tools/suggest_config.py` (`score_column`, `relationships`). `--out` drafts start with `draft_unapproved = true`, which `load_config` refuses until a person deletes it; `tests/test_suggest_config.py`. |
| Clarify when ambiguous | IMPLEMENTED | Contract errors name the column and the fix (`contract.fix_hint`); `vocab.ambiguous_formats`. |
| No dataset names in code | IMPLEMENTED | `docs/HARDCODED_ASSUMPTIONS.md`; `tools/generalize.py` runs 3 synthetic datasets. |

## 2. Several datasets and collapsed data

| Capability | Status | Where |
| --- | --- | --- |
| Parent-child rows and hierarchy rebuild | IMPLEMENTED (declared) | `prepare.apply_hierarchy` (`parent_marker`, `depth_column`); negatives `neg_child_before_parent`, `neg_depth_jump`. |
| Total rows vs detail rows | IMPLEMENTED (declared) | `aggregate.marker` + `sum_check` (`prepare.sum_check_problems`); negative `neg_aggregate_mismatch`. |
| Same event from several sources, repeated records under other ids | MISSING → IMPLEMENTED (Phase 2) | Checks `duplicate_delivery_content` (error) and `duplicate_snapshot_content` (warning). |
| Mixed aggregation levels without a declared marker | N/A by rule | Inferring grain from numbers is forbidden. Grain is declared in `[semantics]` (Phase 3) and checked against what the engine supports. |
| Nested JSON, denormalized rows | IMPLEMENTED | `cell_formats`, `explode`; variants `json_array_explode`, `parallel_json_explode`, `kv_list_counts`. |
| Many-to-many (comparison arm ↔ delivery) | IMPLEMENTED | `model.ComparisonArm`; `retrieve.visible_arms`. |
| No double counting | PARTIAL → IMPLEMENTED (Phase 2/3) | Snapshots: only the latest per delivery is used (`retrieve.outcome_state`). Deliveries with duplicate content are now an error (check `duplicate_delivery_content`). |
| Source provenance | IMPLEMENTED | Every record keeps its id; every output cites ids (`validate.scope_problems`). Integrity findings name the entity, file and ids. |

## 3. Data quality

| Capability | Status | Where |
| --- | --- | --- |
| Duplicate ids | IMPLEMENTED | `contract.build_store` uniqueness check. |
| Duplicate content under different ids | MISSING → IMPLEMENTED (Phase 2) | Checks `duplicate_delivery_content` (error) and `duplicate_snapshot_content` (warning). |
| Conflicting snapshots (same key and report date, different values) | MISSING → IMPLEMENTED (Phase 2) | Before: `retrieve.outcome_state` broke the tie silently by source order. Now check `snapshot_tie` reports it, with error severity by default (fuzz `ineg_snapshot_tie`). The reference data has 0. |
| Dangling references | IMPLEMENTED | Reference check in `contract.build_store`. |
| Unused parents (ads or scopes with no deliveries) | MISSING → IMPLEMENTED (Phase 2) | Check `unused_parent` (info). |
| Invalid, malformed, negative values | IMPLEMENTED | `vocab.parse_number`/`parse_count`; `contract._cross_field`; `test_parse_number_formats`. |
| Outliers | N/A | No outlier model is declared, and flagging values from numeric patterns alone is guessing. |
| Unit and currency consistency | IMPLEMENTED (declared) | `consistency` option; variant `consistency_columns`. |
| Out-of-order and late records | PARTIAL → IMPLEMENTED (Phase 2) | Selection uses `reported_on`, not file order. Check `out_of_order` now reports them (info); fuzz variant `reversed_report_rows` proves file order does not change decisions. |
| Repeated imports, idempotency | IMPLEMENTED | Duplicate ids stop the run; `write_atomic`; byte-identical reruns (`test_run_agent_deterministic`). |
| Source reliability scoring | N/A | The data carries no reliability information, and inventing weights would be guessing. |
| Freshness | PARTIAL → IMPLEMENTED (Phase 5) | Cutoff visibility in `retrieve.is_visible`. Check `stale_evidence` reports evidence older than `quality.stale_after_days`. |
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
| Independent check of the pooled numbers | PARTIAL → IMPLEMENTED (Phase 4) | `evaluate/checks.recompute` (evaluator). Now also check `pooling_mismatch` in `integrity._check_pool`, which recomputes every pool with `metric_engine` before decisions are made (`test_independent_recomputation_catches_a_wrong_pool`). |
| Several secondary constraints per request | MISSING (postponed) | The request schema has one `secondary_metric`; adding more changes the output contract. |
| Metric definition changes over time | PARTIAL | `exclusions` patterns on `definition` (`retrieve.outcome_state`). Check `definition_change` reports the 166 groups whose definition varies. |

## 5. Aggregation and pooling

| Capability | Status | Where |
| --- | --- | --- |
| Pool deliveries over dates and scopes | IMPLEMENTED | `metrics.pool`. |
| Latest snapshot, not summed | IMPLEMENTED | `retrieve.outcome_state`/`secondary_state`. |
| Rates pooled from parts | IMPLEMENTED | `Pooled.rate`. |
| Weighted average, distinct count, min/max | MISSING → IMPLEMENTED as ops (Phase 4) | `metric_engine`. The decision engine needs no new op, so none is wired into allocation. |
| Pending ≠ zero | IMPLEMENTED | `metrics.worst_status`; `metric_entry` gives null for pending. |
| Refuse unsafe combinations (mixed windows) | MISSING → IMPLEMENTED (Phase 5) | Check `mixed_windows` is an error (fuzz `ineg_mixed_windows`). The reference data has 0. |

## 6. Time

| Capability | Status | Where |
| --- | --- | --- |
| Report time vs cutoff | IMPLEMENTED | `retrieve.is_visible`. |
| Delayed outcomes (settles later) | IMPLEMENTED | `snapshot_status` `future_settle` → pending. |
| Delivery (event) date vs report date vs settle date | IMPLEMENTED | `Delivery.date`, `reported_on`, `settles_on` are separate fields. Ingestion time is not in the data (N/A). |
| Future-dated records | IMPLEMENTED (filtered) + Phase 2 report | `is_visible`; check `future_record` (info). |
| Overlapping or mismatched windows | PARTIAL → IMPLEMENTED (Phase 5) | Benchmarks reject a different window (`benchmark.peer_benchmarks`); pools now check too. |
| Historical vs current caps | IMPLEMENTED | `retrieve.active_limits` (`effective_on`); `test_active_limits_excludes_future`. |

## 7. Evidence and attribution

| Capability | Status | Where |
| --- | --- | --- |
| Missing, pending and unavailable evidence | IMPLEMENTED | Status rules in `[status_rule]`; blockers in `reason.Blocker`. |
| Completeness and freshness made explicit | PARTIAL → IMPLEMENTED (Phase 5) | Per-request evidence completeness (confirmed, pending, missing) and the age of the oldest snapshot used, in `evaluation/data_quality.json` (`evidence`) and summarized in `data_quality.md`. Not in the trace. |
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
| Conflict detection | MISSING → IMPLEMENTED (Phase 7) | `policy.lint` (duplicates, invalid amounts, requires-vs-exclusive conflicts, inconsistent `min_outcomes`) and `policy.lint_against_store` (unknown ids, reported as data-quality warning `constraint_unknown_id`; vacuous constraints such as `n = 0` or an ad requiring itself are valid no-ops); `tests/test_policy.py`. |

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
| Reordered rows in every entity | PARTIAL → IMPLEMENTED (Phase 8) | Before: only `shuffled_requests`. Added `reversed_report_rows`. |
| Duplicates, conflicting sources, mixed windows, dangling references | PARTIAL → IMPLEMENTED (Phase 8) | Integrity negatives `ineg_snapshot_tie`, `ineg_duplicate_delivery`, `ineg_mixed_windows` (contract accepts, profile stops); config negatives `neg_semantics_mismatch`, `neg_constraint_conflict`, `neg_quality_severity`. |
| Several-arm comparison | MISSING → IMPLEMENTED (Phase 8) | `tests/test_experiment_stats.py`. |

## Duplication and weaknesses found

- `evaluate/checks.recompute` and `metrics.pool` compute the same pooling on purpose: they are independent checks. Left as they are.
- `outcome_state` broke same-date ties by file order without saying so. This is now reported (Phase 2).
- The significance check used the minimum p-value over arms without correction. The CSV wording is unchanged; the corrected pairwise statistics are in the trace (Phase 6).
- `tools/variants.py` and `variants_more.py` share helpers by import, not by copying.

## Round 2: the six prioritized issues (2026-12-13)

| Issue | Status | Where |
| --- | --- | --- |
| 1. Incremental and cumulative data | IMPLEMENTED | `[semantics]` grain `incremental` (every visible report adds; any pending increment makes the delivery pending) or `cumulative` (latest running total). Implemented in `retrieve.outcome_state`/`secondary_state`, `metrics.pool`, the independent `evaluate/checks.recompute` and `integrity`; `tests/test_incremental_grain.py`. |
| 2. Multiple secondary constraints | IMPLEMENTED (backward compatible) | `[[constraints]]` kind `secondary_limit` (metric, op, limit, optional request). Blocks with `EXTRA_SECONDARY`; per-candidate results in the trace (`extra_secondary_limits`); re-checked by the evaluator (`_extra_rate`). Output columns unchanged. `tests/test_secondary_limits.py`; fuzz `satisfied_secondary_limit`, `neg_secondary_limit_op`. |
| 3. Duplicate-delivery identity | IMPLEMENTED | `quality.delivery_identity` declares which fields identify a run; include `id` to trust ids (repeats become info `repeated_delivery_values`). |
| 4. Source reconciliation | IMPLEMENTED for part files | `parts[].on_conflict = error | prefer_main | prefer_part`. Every resolved conflict is reported as `source_conflict_resolved`, with both values, files and rows. Fuzz `parts_conflict_prefer_main`, `test_declared_precedence_is_reported_with_both_values`. Shards and other overlaps still stop on duplicate ids. |
| 5. The 166 definition changes | INVESTIGATED | 61 differ only by definitions already excluded by `patterns.exclude_definition`. The other 105 change from no definition to "Final ..." / "Signed ..." restatements within one delivery. Now `definition_restatement` (info); any other change is `definition_change` (warning). |
| 6. The 105 declining series | INVESTIGATED | They are exactly the 105 restatement series above. Where the text states its arithmetic, the new count matches (90 − 7 = 83). Latest-wins is applied only when the later definition matches `quality.restatement_patterns` (`restated_snapshot`, info); an unexplained decrease is now an error (`snapshot_decrease`). |

## Round 2: additional items

| Area | Status | What exists |
| --- | --- | --- |
| Reproducibility (7) | IMPLEMENTED | `agent/manifest.py`: deterministic `run_id`; config, input, cache and code hashes; schema, policy and semantics versions; output and trace hashes. `evaluation/run_manifest.json` is written on every run; `python code/main.py verify` re-runs and names every difference, including nondeterminism. |
| Decision robustness (5) | PARTIAL → IMPLEMENTED (round 3) | Exact ties: declared `policy.tie_break` and a `tie` trace decision. The reference has 31 tie requests, and 14 would change under `id_order`. Under `id_order`, reversed ad file order changes no decision (`test_id_order_tie_break_is_independent_of_file_order`). Blockers and skip reasons were already traced. Round 3: sensitivity report and single-source dependence IMPLEMENTED (see below). |
| Diagnostics (9) | PARTIAL → IMPLEMENTED (round 3) | Data-quality findings carry stable codes, severity, file and ids. Config, contract (data), integrity and plan errors are separate exception types with separate exit codes. Round 3: every refusal also has a structured form with a code and source reference (`--diagnostics-json`, see below). |
| Advanced validation (3) | PARTIAL | numerator > denominator, negative money, aggregate sums, unknown words, ranges via units. Missing periods, volume jumps, rounding drift: MISSING. |
| Security (8) | PARTIAL → IMPLEMENTED (round 3) | Stdlib only (no dependency to scan); SQLite identifiers are validated against the database and escaped (round 3); cell size limit (`run.max_cell_bytes`); memory guard; packaging secret scan; API keys only from the environment. Round 3: configured data paths must stay inside `data_root` after symlinks and globs are resolved; unsafe zip member names are refused. |
| Schema evolution (1), cross-dataset (2), metric versioning (4), new synthetic business domains (10) | MISSING → IMPLEMENTED (round 3, below) | Contract drift is caught as header and type problems at load. There is no comparison against a previous dataset version, no streaming ingestion, and the largest tested size is 50,000 adversarial rows (`test_perf_adversarial_50000`). |

## Postponed on purpose, and known limits

- **Extra secondary limits in the output.** `secondary_limit` constraints are enforced and traced, but `decision_metrics_json` still reports only the request's own secondary metric (output contract unchanged).
- **Primary-metric significance.** Outcomes per dollar is not a proportion, and no distribution is declared for it, so `experiment_stats` tests only the binomial secondary metric. The primary comparison stays the recomputed rule.
- **Whether a randomized split was clean.** Arms that share a scope are listed as `shared_scopes` without a verdict, because the assignment method is only given in free text.
- **Pre-aggregated totals as a grain.** Declaring grain `aggregate` still stops the run. The `aggregate` entity option separates total rows instead.
- **Tie-break.** Round 3 finalized the contract: `file_order | id_order`, declared explicitly, with no default. The reference declares `file_order` (the former `source_order`, same behaviour), so the published output does not change; 14 reference decisions depend on it.
- **Streaming and parallel ingestion.** Not implemented. Sources are read into memory; the memory guard (`run.max_*`) stops the run before it gets too large. Measured scale is in round 3.
- **Outliers, source reliability, attribution models, forecasting, diminishing returns, audio.** N/A by the HARD RULES (no declared model or validated tool).
- **Relationship discovery in `suggest_config`.** It uses value containment, which is evidence, not proof. Every suggestion still needs review.

## Round 3: immediate-action checklist (2026-12-13)

Each row was checked by running it. "Test" names the regression test that guards it.

| Item | Status | Where / evidence |
| --- | --- | --- |
| SQLite identifier escaping and validation | IMPLEMENTED | `ingest/base.quote_ident` doubles embedded quotes and refuses empty names and NUL. Table names must exist in `sqlite_master` and `order_by` must be a column from `table_info`. The output writer escapes header names too. Test: `tests/test_security.py` (a hostile table name is read, not executed; injected `order_by` is refused). |
| Path traversal and symlink escape | IMPLEMENTED | `config._contained`: entity paths, part paths, `*_dir` options and every glob match must have a real path (symlinks followed) inside the real path of `data_root`. Otherwise the config load fails, naming the key and both paths. URLs (`://`) are not paths and are exempt. Test: relative `../`, absolute and glob escapes. The symlink test is SKIPPED on this Windows account (no symlink privilege); it runs where symlinks can be created. |
| Archive extraction | IMPLEMENTED | The agent never extracts archives to disk. It reads one declared zip member in memory, and a member that is absolute or contains `..` is refused. `tools/package.verify` reports unsafe member names in `code.zip`. Tests in `tests/test_security.py`. |
| Tie-break contract | IMPLEMENTED | `policy.tie_break = file_order | id_order`. It is required and has no default: a missing or unknown value fails the config load with a `CFG_TIE_BREAK` code, and the old `source_order` fails with a rename hint. The reference declares `file_order`; output unchanged. Test: `test_tie_break_must_be_declared_explicitly`. |
| Structured diagnostics | IMPLEMENTED | `agent/diagnostics.py`: every refusal becomes records `{code, severity, message, config_key, file, row, column, ids}`. Codes: `CFG_*`, `SRC_*`, `CONTRACT_*`, `DQ_<check>`, `PLAN_VIOLATION`. Written with `--diagnostics-json PATH`; the stderr text is unchanged. Classification of contract messages is pattern-based (`CONTRACT_OTHER` when nothing matches). Test: `tests/test_diagnostics.py`. |
| Decision sensitivity | IMPLEMENTED (report only) | `tools/sensitivity.py` re-plans each request in memory with the tie-break flipped and with each cited outcome or secondary record removed, and reports rank margins. Reference: 2 of 500 requests are stable under every perturbation; 14 change with the tie-break; 498 have a funded line that rests on a single report; 0 reorder because a value changed; 30 have a rank margin below 0.01. Base plans equal the run's allocations. `evaluation/sensitivity.md`; test: `tests/test_sensitivity.py`. |
| Cross-dataset consistency | IMPLEMENTED | New integrity checks: `report_before_delivery` (warning), `campaign_mismatch` (warning), `rate_over_one` (error), `limit_without_delivery` (info). Each severity is declared in `[quality.severity]`. Reference: 0 findings. Test: `tests/test_cross_entity.py`. |
| Schema evolution | IMPLEMENTED | `agent/compat.py`: the manifest stores each entity's columns, bound columns, inferred bound-column types and row count. `python code/main.py compat` and `verify` classify drift. Added or unbound columns are compatible; a removed bound column (with a rename hint), a type change, or an entity added or removed is breaking. Test: `tests/test_compat.py`, which renames a real CSV header. |
| Metric-definition versioning | IMPLEMENTED | Each metric's definition (spec plus declared semantics) is fingerprinted, and an optional `metrics.<name>.version` may be declared. A changed definition with the same version is breaking; a version bump is compatible. Unknown metric keys fail the config load. |
| Three unrelated business domains | IMPLEMENTED | `tools/domains.py`: clinic appointment reminders (json), B2B SaaS trials (sqlite), municipal utility paperless enrollment (csv). Each has its own vocabulary, column names, ids and metrics. Agent exit 0, evaluator PASS 30/30, 45/45 and 35/35, deterministic. The agent source hash is identical before and after. `evaluation/domains.md`; test: `tests/test_domains.py`. |
| Larger than 50,000 records; memory, time and scalability | IMPLEMENTED (measured) | `tools/scale_bench.py`, `evaluation/scale_benchmark.md`, Python 3.14 on Windows 10 on one laptop. Records loaded: 46,629, 186,519 and 559,560. Full runs took 5.1 s, 18.6 s and 57.4 s (about 4.8 ms per request). Time grows linearly (0.95 time/records ratio). Peak Python memory during load and profile was 72, 287 and 855 MB, linear at about 1.5 KB per record (tracemalloc, not RSS). Opt-in regression: `PERF=1 pytest -k 50k` asserts more than 50,000 records load and finish within 120 s. Limits: no streaming or parallelism; memory grows linearly, and the `run.max_*` memory guard is the stop. |
| Regression tests for each issue found | IMPLEMENTED | `test_security.py`, `test_policy.py` (explicit tie-break), `test_diagnostics.py`, `test_sensitivity.py`, `test_cross_entity.py`, `test_compat.py`, `test_domains.py`, `test_perf.py::test_perf_over_50k_records`. |
