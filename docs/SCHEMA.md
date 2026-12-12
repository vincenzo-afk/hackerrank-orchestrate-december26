# Input schema and config contract

Generated from `code/config/schema.json` by `python -m tools.gen_schema_doc`. Do not edit by hand; if this file and the code disagree, the schema wins.

Single source of truth for every field the agent reads and every config section it requires. The startup contract check, the ingest normalizer and docs/SCHEMA.md are all driven by this file. If code and schema disagree, the schema wins.

## Entities

### `request`

Required entity: **True**; may be empty: **False**.

| Field | Type | Unit family | Required | Nullable | Unique | References | Notes |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `id` | id |  | True | False | True |  |  |
| `campaign` | id |  | True | False | False | brief |  |
| `question` | text |  | False | True | False |  |  |
| `cutoff` | date |  | True | False | False |  |  |
| `deadline` | date |  | False | True | False |  |  |
| `budget` | money | money | True | False | False |  | min 0 |
| `objective` | metric |  | True | False | False |  | kinds ['cost', 'count', 'value'] |
| `success_event` | str |  | True | False | False |  |  |
| `outcome_value` | money | money | False | True | False |  |  |
| `incentive_cost` | money | money | False | True | False |  |  |
| `secondary_metric` | metric |  | True | False | False |  | kinds ['rate'] |
| `secondary_operator` | operator |  | True | False | False |  |  |
| `secondary_limit` | rate | rate | True | False | False |  |  |

### `brief`

Required entity: **False**; may be empty: **False**.

| Field | Type | Unit family | Required | Nullable | Unique | References | Notes |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `id` | id |  | True | False | True |  | extracted from the document text with options.id_pattern (named group 'id') |
| `text` | text |  | True | False | False |  |  |

### `ad`

Required entity: **True**; may be empty: **False**.

| Field | Type | Unit family | Required | Nullable | Unique | References | Notes |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `id` | id |  | True | False | True |  |  |
| `campaign` | id |  | True | False | False |  |  |
| `copy` | text |  | False | True | False |  |  |
| `cta` | str |  | False | True | False |  |  |
| `media` | str |  | False | True | False |  |  |
| `source` | vocab |  | True | False | False |  | vocab `ad_source` |
| `brand` | str |  | False | True | False |  |  |

### `scope`

Required entity: **True**; may be empty: **False**.

| Field | Type | Unit family | Required | Nullable | Unique | References | Notes |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `id` | id |  | True | False | True |  |  |
| `request` | id |  | True | True | False |  | empty means a peer/benchmark scope that is never fundable |
| `eligible` | bool |  | True | True | False |  | must be non-empty when request is set |
| `max_spend` | cap | money | True | True | False |  |  |

### `delivery`

Required entity: **True**; may be empty: **False**.

| Field | Type | Unit family | Required | Nullable | Unique | References | Notes |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `id` | id |  | True | False | True |  |  |
| `scope` | id |  | True | False | False | scope |  |
| `ad` | id |  | True | False | False | ad |  |
| `date` | date |  | False | True | False |  |  |
| `spend` | money | money | True | False | False |  | min 0 |

### `outcome`

Required entity: **True**; may be empty: **False**.

| Field | Type | Unit family | Required | Nullable | Unique | References | Notes |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `id` | id |  | True | False | True |  |  |
| `delivery` | id |  | True | False | False | delivery |  |
| `event` | str |  | True | False | False |  |  |
| `stage` | vocab |  | True | False | False |  | vocab `stage` |
| `count` | count |  | True | True | False |  |  |
| `status` | vocab |  | False | True | False |  | vocab `status` |
| `reported_on` | date |  | True | False | False |  |  |
| `settles_on` | date |  | False | True | False |  |  |
| `definition` | text |  | False | True | False |  |  |

### `secondary`

Required entity: **True**; may be empty: **False**.

| Field | Type | Unit family | Required | Nullable | Unique | References | Notes |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `id` | id |  | True | False | True |  |  |
| `delivery` | id |  | True | False | False | delivery |  |
| `metric` | metric |  | True | False | False |  | kinds ['rate'] |
| `numerator` | count |  | True | True | False |  |  |
| `denominator` | count |  | True | True | False |  |  |
| `window` | duration_days | duration_days | False | True | False |  |  |
| `status` | vocab |  | False | True | False |  | vocab `status` |
| `reported_on` | date |  | True | False | False |  |  |
| `settles_on` | date |  | False | True | False |  |  |

### `ad_limit`

Required entity: **False**; may be empty: **True**.

| Field | Type | Unit family | Required | Nullable | Unique | References | Notes |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `id` | id |  | True | False | True |  |  |
| `scope` | id |  | True | False | False | scope |  |
| `ad` | id |  | True | False | False | ad |  |
| `max_spend` | cap | money | True | True | False |  |  |
| `capacity` | count |  | False | True | False |  | reported only; never converted into a spend cap |
| `effective_on` | date |  | False | True | False |  |  |
| `reported_on` | date |  | True | False | False |  |  |
| `reason` | text |  | False | True | False |  |  |

### `comparison`

Required entity: **False**; may be empty: **True**.

| Field | Type | Unit family | Required | Nullable | Unique | References | Notes |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `comparison` | id |  | True | False | False |  |  |
| `arm` | id |  | True | False | False |  |  |
| `delivery` | id |  | True | False | False | delivery |  |
| `assignment` | text |  | False | True | False |  |  |
| `changed` | text |  | False | True | False |  |  |
| `held_fixed` | text |  | False | True | False |  |  |
| `reported_on` | date |  | True | False | False |  |  |

### `segment`

Required entity: **False**; may be empty: **True**.

| Field | Type | Unit family | Required | Nullable | Unique | References | Notes |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `id` | id |  | True | False | True |  |  |
| `delivery` | id |  | True | False | False | delivery |  |
| `start_ms` | duration_ms | duration_ms | True | False | False |  |  |
| `end_ms` | duration_ms | duration_ms | True | False | False |  |  |
| `start_count` | count |  | True | False | False |  |  |
| `end_count` | count |  | True | False | False |  |  |
| `cta_clicks` | count |  | False | True | False |  |  |
| `reported_on` | date |  | True | False | False |  |  |

## Field types

| Type | Unit family | Meaning |
| --- | --- | --- |
| `id` |  | Opaque identifier. Compared only for equality; no meaning is read from its prefix or digits. |
| `str` |  | Short string, trimmed. |
| `text` |  | Free text, kept verbatim. |
| `date` |  | Calendar date; parsed with config [dates].formats; datetimes with an offset are converted to UTC first. |
| `money` | money | Monetary amount; converted at ingest to the internal unit. |
| `rate` | rate | A rate or share; converted at ingest to the internal unit. |
| `count` |  | Non-negative integer count. |
| `duration_ms` | duration_ms | Media timestamp; converted to milliseconds. |
| `duration_days` | duration_days | Window length; converted to days. |
| `bool` |  | Boolean; raw words mapped by config [vocab.boolean]. |
| `operator` |  | Comparison operator; raw words mapped by config [vocab.operators] to le/ge/lt/gt. |
| `vocab` |  | Closed vocabulary; raw words mapped by the named config [vocab.<name>] table. |
| `cap` | money | Spend cap; numbers become amount/zero, text is matched against config [caps.text_patterns], empty follows config [caps.null_policy]. |
| `metric` |  | Metric name; must be classified in config [metrics] with an allowed kind. |

## Units

| Family | Internal unit | Accepted units (factor to internal) |
| --- | --- | --- |
| money | USD | `USD` ×1, `USD_cents` ×0.01, `USD_thousands` ×1000 |
| rate | percent | `percent` ×1, `fraction` ×100, `basis_points` ×0.01, `per_mille` ×0.1 |
| duration_ms | ms | `ms` ×1, `s` ×1000 |
| duration_days | days | `days` ×1, `weeks` ×7 |

## Internal enums

- **metric_kind**: `cost` — lower is better; value = spend / qualifying outcomes; `count` — higher is better; ranked by outcomes per unit spend; `value` — higher is better; value = outcomes x (unit value - incentive) - spend; ranked per unit spend; `rate` — secondary guardrail; 100 x numerator / denominator, compared with the request operator and limit
- **operator**: `le` — <=; `ge` — >=; `lt` — <; `gt` — >
- **status**: `confirmed` — settled by the cutoff; `pending` — expected after the cutoff; `unavailable` — no usable value at the cutoff
- **cap_kind**: `amount` — spend up to the amount; `zero` — do not fund; `indivisible` — allocate exactly the amount or nothing; `uncapped` — limited only by budget and other caps; `inactive` — limit not in force at the cutoff; ignored
- **ad_source**: `client` — the client's own ad; fundable; `peer` — competitor or benchmark ad; never funded
- **stage**: `outcome` — qualifying outcome counts; `funnel` — intermediate funnel counts; never used as the primary
- **comparison_status**: `analyzed` — completed comparison; `proposed` — future test design

## Config sections

| Path | Type | Required | Note |
| --- | --- | --- | --- |
| `data_root` | path | True |  |
| `run.output_path` | path | True |  |
| `run.traces_dir` | path | True |  |
| `run.evaluation_dir` | path | True |  |
| `run.cache_dir` | path | True |  |
| `run.log_path` | path or empty string | True | empty string disables log.txt entries |
| `run.allocation_step` | money (internal USD) | True |  |
| `run.decimals` | int | True |  |
| `dates.formats` | list of strptime formats or 'iso8601' | True |  |
| `numbers.decimal_separator` | string | True |  |
| `numbers.thousands_separator` | string | True |  |
| `numbers.strip_symbols` | list of strings | True |  |
| `vocab.boolean` | table true/false -> list of raw words | True |  |
| `vocab.operators` | table le/ge/lt/gt -> list of raw words | True |  |
| `vocab.ad_source` | table client/peer -> list of raw words | True |  |
| `vocab.stage` | table outcome/funnel -> list of raw words | True |  |
| `vocab.status` | table confirmed/pending/unavailable -> list of raw words | when any status field is bound |  |
| `status_rule.null_value` | status enum | True |  |
| `status_rule.future_settle` | status enum | True |  |
| `status_rule.no_snapshot` | status enum | True |  |
| `status_rule.zero_denominator` | status enum | True |  |
| `status_rule.excluded_only` | status enum | True | status when every snapshot was excluded by patterns.exclude_definition |
| `metrics` | table metric name -> metric_kind | True |  |
| `caps.null_policy.scope` | cap_kind (uncapped|zero) or 'error' | True |  |
| `caps.null_policy.ad_limit` | cap_kind (uncapped|zero) or 'error' | True |  |
| `caps.text_patterns` | list of {kind, pattern}; amount/indivisible patterns need a named group 'amount' | True |  |
| `caps.reason_patterns` | list of {kind, pattern} applied to ad_limit.reason (indivisible needs 'amount') | True |  |
| `patterns` | named regex lists (see default.toml) | True |  |
| `narration.enabled` | bool | True |  |
| `narration.provider` | 'template' or 'groq' | True |  |
| `narration.model` | string | when provider is groq |  |
| `narration.params` | table of extra request fields | False |  |
| `narration.pricing` | table input_usd_per_mtok/output_usd_per_mtok | False |  |
| `output.columns` | list of {role, name} | True |  |
| `output.keys` | table internal key -> output key | True |  |
| `output.status_words` | table status/comparison_status enum -> output word | True |  |
| `output.operator_words` | table operator enum -> output word | True |  |
| `output.unit_words` | table money/rate/count -> output word | True |  |
| `output.money_unit` | unit of the money unit_type | True |  |
| `output.rate_unit` | unit of the rate unit_type | True |  |

## Output contract

Column roles: `request_id`, `allocations`, `unallocated`, `decision_metrics`, `creative_recommendations`, `comparisons`, `evidence_refs`, `rationale`.

Internal keys mapped by `[output.keys]`: `ad_variant_id`, `scope`, `scope_id`, `allocation_usd`, `primary`, `secondary`, `name`, `value`, `unit`, `status`, `operator`, `limit`, `meets_limit`, `spend_usd`, `qualifying_outcomes`, `element`, `proposed_change`, `reference`, `reason`, `source_id`, `comparison_id`, `arms`, `varied`, `held_fixed`, `finding`, `decision_rule`, `arm_results`, `isolates_element`, `estimated_cost_usd`, `available_for_test_usd`, `fits_budget`, `budget_gap_usd`, `sample_size_per_arm`, `delivery_days`, `review_days`, `test_start`, `estimated_result_date`, `fits_deadline`, `detail`, `arm_id`, `ad_variant_ids`, `delivery_ids`, `primary_value`, `primary_status`, `secondary_value`, `secondary_status`.

Money keys: `allocation_usd`, `spend_usd`, `estimated_cost_usd`, `available_for_test_usd`, `budget_gap_usd`. Rate keys: `limit`, `secondary_value`.

Values under money_keys, the top-level unallocated cell, and any {value, unit} pair whose internal unit family is money are converted from internal USD to output.money_unit; rate_keys and {value, unit=rate} pairs to output.rate_unit.
