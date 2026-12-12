# Input schema and config contract

Generated from `code/config/schema.json` by `python -m tools.gen_schema_doc`. Do not edit by hand; if this file and the code disagree, the schema wins.

Single source of truth for every field the agent reads and every config section it requires. The startup contract check, the ingest normalizer and docs/SCHEMA.md are all driven by this file. If code and schema disagree, the schema wins.

Schema version: **3** (configs must declare `schema_version = 3`).

## Entities

Every field is bound in config at the location shown under *Binding*, or listed in `entities.<entity>.absent` when optional. *On empty* says what an empty cell means; every invalid value stops the run in the startup check with file, row, column, value and the expected format.

### `request`

Required entity: **True**; may be empty: **False**.

| Field | Type | Unit family | Required | Nullable | Unique | References | Range | Allowed values / format | On empty | Default | Binding | Notes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `id` | id |  | True | False | True |  |  |  | stop: empty value in a non-nullable field | none: must be bound | `entities.request.columns.id` |  |
| `campaign` | id |  | True | False | False | brief |  |  | stop: empty value in a non-nullable field | none: must be bound | `entities.request.columns.campaign` |  |
| `question` | text |  | False | True | False |  |  |  | null (documented meaning in note) | none: bind it or list 'question' in entities.request.absent (then it is null) | `entities.request.columns.question` |  |
| `cutoff` | date |  | True | False | False |  |  | `[dates].formats` | stop: empty value in a non-nullable field | none: must be bound | `entities.request.columns.cutoff` |  |
| `deadline` | date |  | False | True | False |  |  | `[dates].formats` | null (documented meaning in note) | none: bind it or list 'deadline' in entities.request.absent (then it is null) | `entities.request.columns.deadline` |  |
| `budget` | money | money | True | False | False |  | >= 0 | units: `entities.<e>.units` | stop: empty value in a non-nullable field | none: must be bound | `entities.request.columns.budget` |  |
| `objective` | metric |  | True | False | False |  |  | metric names in `[metrics]` of kind ['cost', 'count', 'value', 'ratio'] | stop: empty value in a non-nullable field | none: must be bound | `entities.request.columns.objective` |  |
| `success_event` | str |  | True | False | False |  |  |  | stop: empty value in a non-nullable field | none: must be bound | `entities.request.columns.success_event` |  |
| `outcome_value` | money | money | False | True | False |  | >= 0 | units: `entities.<e>.units` | null (documented meaning in note) | none: bind it or list 'outcome_value' in entities.request.absent (then it is null) | `entities.request.columns.outcome_value` |  |
| `incentive_cost` | money | money | False | True | False |  | >= 0 | units: `entities.<e>.units` | null (documented meaning in note) | none: bind it or list 'incentive_cost' in entities.request.absent (then it is null) | `entities.request.columns.incentive_cost` |  |
| `secondary_metric` | metric |  | True | False | False |  |  | metric names in `[metrics]` of kind ['rate'] | stop: empty value in a non-nullable field | none: must be bound | `entities.request.columns.secondary_metric` |  |
| `secondary_operator` | operator |  | True | False | False |  |  | `[vocab.operators]` words | stop: empty value in a non-nullable field | none: must be bound | `entities.request.columns.secondary_operator` |  |
| `secondary_limit` | rate | rate | True | False | False |  | >= 0 | units: `entities.<e>.units` | stop: empty value in a non-nullable field | none: must be bound | `entities.request.columns.secondary_limit` |  |

### `brief`

Required entity: **False**; may be empty: **False**.

| Field | Type | Unit family | Required | Nullable | Unique | References | Range | Allowed values / format | On empty | Default | Binding | Notes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `id` | id |  | True | False | True |  |  |  | stop: empty value in a non-nullable field | none: must be bound | `entities.brief.id_pattern / file text` | extracted from the document text with options.id_pattern (named group 'id') |
| `text` | text |  | True | False | False |  |  |  | stop: empty value in a non-nullable field | none: must be bound | `entities.brief.id_pattern / file text` |  |

### `ad`

Required entity: **True**; may be empty: **False**.

| Field | Type | Unit family | Required | Nullable | Unique | References | Range | Allowed values / format | On empty | Default | Binding | Notes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `id` | id |  | True | False | True |  |  |  | stop: empty value in a non-nullable field | none: must be bound | `entities.ad.columns.id` |  |
| `campaign` | id |  | True | False | False |  |  |  | stop: empty value in a non-nullable field | none: must be bound | `entities.ad.columns.campaign` |  |
| `copy` | text |  | False | True | False |  |  |  | null (documented meaning in note) | none: bind it or list 'copy' in entities.ad.absent (then it is null) | `entities.ad.columns.copy` |  |
| `cta` | str |  | False | True | False |  |  |  | null (documented meaning in note) | none: bind it or list 'cta' in entities.ad.absent (then it is null) | `entities.ad.columns.cta` |  |
| `media` | str |  | False | True | False |  |  |  | null (documented meaning in note) | none: bind it or list 'media' in entities.ad.absent (then it is null) | `entities.ad.columns.media` |  |
| `source` | vocab |  | True | False | False |  |  | words in `[vocab.ad_source]` → `client`, `peer` | stop: empty value in a non-nullable field | none: must be bound | `entities.ad.columns.source` |  |
| `brand` | str |  | False | True | False |  |  |  | null (documented meaning in note) | none: bind it or list 'brand' in entities.ad.absent (then it is null) | `entities.ad.columns.brand` |  |

### `scope`

Required entity: **True**; may be empty: **False**.

| Field | Type | Unit family | Required | Nullable | Unique | References | Range | Allowed values / format | On empty | Default | Binding | Notes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `id` | id |  | True | False | True |  |  |  | stop: empty value in a non-nullable field | none: must be bound | `entities.scope.columns.id` |  |
| `request` | id |  | True | True | False |  |  |  | null (documented meaning in note) | none: must be bound | `entities.scope.columns.request` | empty means a peer/benchmark scope that is never fundable |
| `eligible` | bool |  | True | True | False |  |  | `[vocab.boolean]` words | null (documented meaning in note) | none: must be bound | `entities.scope.columns.eligible` | must be non-empty when request is set |
| `max_spend` | cap | money | True | True | False |  |  | number or `[caps.text_patterns]` | caps.null_policy.scope | none: must be bound | `entities.scope.columns.max_spend` |  |

### `delivery`

Required entity: **True**; may be empty: **False**.

| Field | Type | Unit family | Required | Nullable | Unique | References | Range | Allowed values / format | On empty | Default | Binding | Notes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `id` | id |  | True | False | True |  |  |  | stop: empty value in a non-nullable field | none: must be bound | `entities.delivery.columns.id` |  |
| `scope` | id |  | True | False | False | scope |  |  | stop: empty value in a non-nullable field | none: must be bound | `entities.delivery.columns.scope` |  |
| `ad` | id |  | True | False | False | ad |  |  | stop: empty value in a non-nullable field | none: must be bound | `entities.delivery.columns.ad` |  |
| `date` | date |  | False | True | False |  |  | `[dates].formats` | null (documented meaning in note) | none: bind it or list 'date' in entities.delivery.absent (then it is null) | `entities.delivery.columns.date` |  |
| `spend` | money | money | True | False | False |  | >= 0 | units: `entities.<e>.units` | stop: empty value in a non-nullable field | none: must be bound | `entities.delivery.columns.spend` |  |

### `outcome`

Required entity: **True**; may be empty: **False**.

| Field | Type | Unit family | Required | Nullable | Unique | References | Range | Allowed values / format | On empty | Default | Binding | Notes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `id` | id |  | True | False | True |  |  |  | stop: empty value in a non-nullable field | none: must be bound | `entities.outcome.columns.id` |  |
| `delivery` | id |  | True | False | False | delivery |  |  | stop: empty value in a non-nullable field | none: must be bound | `entities.outcome.columns.delivery` |  |
| `event` | str |  | True | False | False |  |  |  | stop: empty value in a non-nullable field | none: must be bound | `entities.outcome.columns.event` |  |
| `stage` | vocab |  | True | False | False |  |  | words in `[vocab.stage]` → `outcome`, `funnel` | stop: empty value in a non-nullable field | none: must be bound | `entities.outcome.columns.stage` |  |
| `count` | count |  | True | True | False |  |  |  | status_rule.null_value | none: must be bound | `entities.outcome.columns.count` |  |
| `status` | vocab |  | False | True | False |  |  | words in `[vocab.status]` → `confirmed`, `pending`, `unavailable`, `excluded` | null (documented meaning in note) | none: bind it or list 'status' in entities.outcome.absent (then it is null) | `entities.outcome.columns.status` |  |
| `reported_on` | date |  | True | False | False |  |  | `[dates].formats` | stop: empty value in a non-nullable field | none: must be bound | `entities.outcome.columns.reported_on` |  |
| `settles_on` | date |  | False | True | False |  |  | `[dates].formats` | null (documented meaning in note) | none: bind it or list 'settles_on' in entities.outcome.absent (then it is null) | `entities.outcome.columns.settles_on` |  |
| `definition` | text |  | False | True | False |  |  |  | null (documented meaning in note) | none: bind it or list 'definition' in entities.outcome.absent (then it is null) | `entities.outcome.columns.definition` |  |

### `secondary`

Required entity: **True**; may be empty: **False**.

| Field | Type | Unit family | Required | Nullable | Unique | References | Range | Allowed values / format | On empty | Default | Binding | Notes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `id` | id |  | True | False | True |  |  |  | stop: empty value in a non-nullable field | none: must be bound | `entities.secondary.columns.id` |  |
| `delivery` | id |  | True | False | False | delivery |  |  | stop: empty value in a non-nullable field | none: must be bound | `entities.secondary.columns.delivery` |  |
| `metric` | metric |  | True | False | False |  |  | metric names in `[metrics]` of kind ['rate'] | stop: empty value in a non-nullable field | none: must be bound | `entities.secondary.columns.metric` |  |
| `numerator` | count |  | False | True | False |  |  |  | status_rule.null_value | none: bind it, or bind value and list 'numerator' in entities.secondary.absent | `entities.secondary.columns.numerator` | bind numerator, or bind value (a pre-computed rate) and list numerator in absent |
| `denominator` | count |  | True | True | False |  |  |  | null (documented meaning in note) | none: must be bound | `entities.secondary.columns.denominator` |  |
| `window` | duration_days | duration_days | False | True | False |  |  | units: `entities.<e>.units` | null (documented meaning in note) | none: bind it or list 'window' in entities.secondary.absent (then it is null) | `entities.secondary.columns.window` |  |
| `status` | vocab |  | False | True | False |  |  | words in `[vocab.status]` → `confirmed`, `pending`, `unavailable`, `excluded` | null (documented meaning in note) | none: bind it or list 'status' in entities.secondary.absent (then it is null) | `entities.secondary.columns.status` |  |
| `reported_on` | date |  | True | False | False |  |  | `[dates].formats` | stop: empty value in a non-nullable field | none: must be bound | `entities.secondary.columns.reported_on` |  |
| `settles_on` | date |  | False | True | False |  |  | `[dates].formats` | null (documented meaning in note) | none: bind it or list 'settles_on' in entities.secondary.absent (then it is null) | `entities.secondary.columns.settles_on` |  |
| `value` | rate | rate | False | True | False |  | >= 0 <= 100 | units: `entities.<e>.units` | null (documented meaning in note) | none: bind it or list 'value' in entities.secondary.absent (then it is null) | `entities.secondary.columns.value` | pre-computed rate; used only when numerator is absent; requires denominator as its weight (numerator = value x denominator / 100) |

### `ad_limit`

Required entity: **False**; may be empty: **True**.

| Field | Type | Unit family | Required | Nullable | Unique | References | Range | Allowed values / format | On empty | Default | Binding | Notes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `id` | id |  | True | False | True |  |  |  | stop: empty value in a non-nullable field | none: must be bound | `entities.ad_limit.columns.id` |  |
| `scope` | id |  | True | False | False | scope |  |  | stop: empty value in a non-nullable field | none: must be bound | `entities.ad_limit.columns.scope` |  |
| `ad` | id |  | True | False | False | ad |  |  | stop: empty value in a non-nullable field | none: must be bound | `entities.ad_limit.columns.ad` |  |
| `max_spend` | cap | money | True | True | False |  |  | number or `[caps.text_patterns]` | caps.null_policy.ad_limit | none: must be bound | `entities.ad_limit.columns.max_spend` |  |
| `capacity` | count |  | False | True | False |  |  |  | null (documented meaning in note) | none: bind it or list 'capacity' in entities.ad_limit.absent (then it is null) | `entities.ad_limit.columns.capacity` | reported only; never converted into a spend cap |
| `effective_on` | date |  | False | True | False |  |  | `[dates].formats` | null (documented meaning in note) | none: bind it or list 'effective_on' in entities.ad_limit.absent (then it is null) | `entities.ad_limit.columns.effective_on` |  |
| `reported_on` | date |  | True | False | False |  |  | `[dates].formats` | stop: empty value in a non-nullable field | none: must be bound | `entities.ad_limit.columns.reported_on` |  |
| `reason` | text |  | False | True | False |  |  |  | null (documented meaning in note) | none: bind it or list 'reason' in entities.ad_limit.absent (then it is null) | `entities.ad_limit.columns.reason` |  |

### `comparison`

Required entity: **False**; may be empty: **True**.

| Field | Type | Unit family | Required | Nullable | Unique | References | Range | Allowed values / format | On empty | Default | Binding | Notes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `comparison` | id |  | True | False | False |  |  |  | stop: empty value in a non-nullable field | none: must be bound | `entities.comparison.columns.comparison` |  |
| `arm` | id |  | True | False | False |  |  |  | stop: empty value in a non-nullable field | none: must be bound | `entities.comparison.columns.arm` |  |
| `delivery` | id |  | True | False | False | delivery |  |  | stop: empty value in a non-nullable field | none: must be bound | `entities.comparison.columns.delivery` |  |
| `assignment` | text |  | False | True | False |  |  |  | null (documented meaning in note) | none: bind it or list 'assignment' in entities.comparison.absent (then it is null) | `entities.comparison.columns.assignment` |  |
| `changed` | text |  | False | True | False |  |  |  | null (documented meaning in note) | none: bind it or list 'changed' in entities.comparison.absent (then it is null) | `entities.comparison.columns.changed` |  |
| `held_fixed` | text |  | False | True | False |  |  |  | null (documented meaning in note) | none: bind it or list 'held_fixed' in entities.comparison.absent (then it is null) | `entities.comparison.columns.held_fixed` |  |
| `reported_on` | date |  | True | False | False |  |  | `[dates].formats` | stop: empty value in a non-nullable field | none: must be bound | `entities.comparison.columns.reported_on` |  |
| `status` | vocab |  | False | True | False |  |  | words in `[vocab.comparison_input_status]` → `completed`, `proposed` | null (documented meaning in note) | none: bind it or list 'status' in entities.comparison.absent (then it is null) | `entities.comparison.columns.status` | proposed comparisons are cited and never analyzed |
| `p_value` | number |  | False | True | False |  | >= 0 <= 1 |  | null (documented meaning in note) | none: bind it or list 'p_value' in entities.comparison.absent (then it is null) | `entities.comparison.columns.p_value` | with comparisons.min_significance, an arm can only be named the winner if p_value <= min_significance |
| `sample_size` | count |  | False | True | False |  |  |  | null (documented meaning in note) | none: bind it or list 'sample_size' in entities.comparison.absent (then it is null) | `entities.comparison.columns.sample_size` |  |
| `finding` | text |  | False | True | False |  |  |  | null (documented meaning in note) | none: bind it or list 'finding' in entities.comparison.absent (then it is null) | `entities.comparison.columns.finding` | stated finding; cited, never used to decide (the agent recomputes) |

### `segment`

Required entity: **False**; may be empty: **True**.

| Field | Type | Unit family | Required | Nullable | Unique | References | Range | Allowed values / format | On empty | Default | Binding | Notes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `id` | id |  | True | False | True |  |  |  | stop: empty value in a non-nullable field | none: must be bound | `entities.segment.columns.id` |  |
| `delivery` | id |  | True | False | False | delivery |  |  | stop: empty value in a non-nullable field | none: must be bound | `entities.segment.columns.delivery` |  |
| `start_ms` | duration_ms | duration_ms | True | False | False |  |  | units: `entities.<e>.units` | stop: empty value in a non-nullable field | none: must be bound | `entities.segment.columns.start_ms` |  |
| `end_ms` | duration_ms | duration_ms | True | False | False |  |  | units: `entities.<e>.units` | stop: empty value in a non-nullable field | none: must be bound | `entities.segment.columns.end_ms` |  |
| `start_count` | count |  | True | False | False |  |  |  | stop: empty value in a non-nullable field | none: must be bound | `entities.segment.columns.start_count` |  |
| `end_count` | count |  | True | False | False |  |  |  | stop: empty value in a non-nullable field | none: must be bound | `entities.segment.columns.end_count` |  |
| `cta_clicks` | count |  | False | True | False |  |  |  | null (documented meaning in note) | none: bind it or list 'cta_clicks' in entities.segment.absent (then it is null) | `entities.segment.columns.cta_clicks` |  |
| `reported_on` | date |  | True | False | False |  |  | `[dates].formats` | stop: empty value in a non-nullable field | none: must be bound | `entities.segment.columns.reported_on` |  |
| `outcomes` | count |  | False | True | False |  |  |  | null: that segment has no outcome count (click hint used for the case) | absent: list 'outcomes' in entities.segment.absent (then segments are ranked by the CTA-click hint) | `entities.segment.columns.outcomes` | qualifying outcomes attributed to viewers who reached this segment |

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
| `number` |  | Plain number with no unit; numbers format applies. |

## Units

| Family | Internal unit | Accepted units (factor to internal) |
| --- | --- | --- |
| money | USD | `USD` ×1, `USD_cents` ×0.01, `USD_thousands` ×1000, `USD_millions` ×1e+06, `USD_micros` ×1e-06 |
| rate | percent | `percent` ×1, `fraction` ×100, `basis_points` ×0.01, `per_mille` ×0.1 |
| duration_ms | ms | `ms` ×1, `s` ×1000, `min` ×60000, `h` ×3.6e+06, `iso8601_duration` ×1000 |
| duration_days | days | `days` ×1, `weeks` ×7, `h` ×0.0416667, `s` ×1.15741e-05, `iso8601_duration` ×1.15741e-05 |

## Cross-field rules

| Entity | Rule | Why |
| --- | --- | --- |
| secondary | numerator <= denominator | a rate is a share of its denominator |
| segment | start_ms <= end_ms | a segment cannot end before it starts |
| segment | end_count <= start_count | playbacks cannot grow within a segment |
| request | cutoff <= deadline | a decision deadline before the evidence cutoff is a data error |
| comparison | >= 2 arms per comparison | a comparison needs at least two arms |
| metric names | request.secondary_metric has reports under exactly that name | a name that differs only in case or spacing would silently make every candidate unavailable |

## Missing values and text clean-up

Cells equal (after clean-up) to a word listed in [missing].values, or in entities.<e>.missing.<field>, are null. Nothing else is ever treated as missing; a sentinel that is also a vocab word for the same field is refused at config load.

Before parsing any non-text field (ids excepted), values are NFC-normalized, every Unicode space (NBSP included) becomes ' ', zero-width characters are removed, and the result is trimmed. Free text (type text) is kept verbatim. IDs are opaque and kept exactly, unless entities.<e>.id_strip = true.

## Entity options

Declared per entity under `[entities.<entity>]`. An unknown option stops at config load.

| Option | Meaning |
| --- | --- |
| `kind` | adapter: csv | sqlite | json | ndjson | parquet | http | markdown_dir |
| `path` | file path relative to data_root; may contain * or ? (shards, read in file-name order; headers must match) |
| `table` | table (sqlite) or top-level key (json) |
| `delimiter, quotechar, encoding` | csv: required; nothing is sniffed |
| `escapechar` | csv: optional escape character |
| `quoting` | csv: 'none' disables quote handling |
| `widths` | csv: fixed-width column widths (then delimiter/quotechar are ignored) |
| `header_rows` | csv: 0, 1 (default) or 2; with 2 the rows are joined by header_join (default '.') |
| `header` | csv: column names when header_rows = 0 |
| `header_strip` | strip whitespace from header names (default false) |
| `header_case` | 'exact' (default) or 'insensitive' header matching |
| `compression, member` | 'none' (default), 'gzip' or 'zip' (member names the file inside) |
| `order_by` | sqlite: column defining source order; required for views and WITHOUT ROWID tables |
| `label_columns` | unbound columns joined into a readable scope label |
| `id_strip` | trim whitespace from id fields (default false: ids are opaque) |
| `missing` | {field = [words]} per-field missing-value words, on top of [missing].values |
| `numbers` | {decimal_separator, thousands_separator, strip_symbols, grouping, digits} entity override of [numbers] |
| `date_formats` | {field = [formats]} per-field override of [dates].formats |
| `unit_column` | {field = column}: the unit is read per row from column (values must be unit names of the field's family) |
| `consistency` | [{a, a_unit, b, b_unit, tolerance}]: two physical money columns that must agree |
| `cell_formats` | {column = {format = json|list|pipe_list|csv_list|kv_list, ...}} cell parsing (default scalar) |
| `explode` | [columns]: list cells exploded into one row per item (together, item counts must match) |
| `unpivot` | {columns = {out_column = 'pattern_{i}'}, from, to, required = [out_columns]}: numbered column groups to rows; an all-empty group is absent, a present group needs its required columns |
| `parts` | [[parts]] {kind, path, key, on_conflict, ...}: more files joined one-to-one to the main source on key (main key column: key); on_conflict = error (default) | prefer_main | prefer_part, every resolved conflict is reported as source_conflict_resolved |
| `hierarchy` | {parent_marker = {column, value}, inherit = [...]} or {depth_column, leaf_depth, inherit} |
| `aggregate` | {marker = {column, value}, sum_check = {key, column, tolerance}}: total rows separated out and checked |
| `dedupe` | 'identical': exact duplicate rows of one id are dropped |
| `version_column` | column holding a revision number; the highest revision of each id wins |
| `correction` | {column, value, target}: correction rows replace the non-empty cells of the row whose id = target |
| `cutoff_relative` | request only: {to = 'deadline', offset_days = n} when no cutoff column exists |
| `glob, id_pattern` | markdown_dir: file glob and regex with named group 'id' |
| `boolean_presence` | [fields]: boolean fields where any non-empty cell is true and an empty cell is false (must be declared; otherwise empty means missing) |
| `attribute_columns` | optional list of unbound source columns read as named scope attributes (peer benchmark matching, language check); a missing column stops the run |

## Internal enums

- **metric_kind**: `cost` — lower is better; value = spend / qualifying outcomes; `count` — higher is better; ranked by outcomes per unit spend; `value` — higher is better; value = outcomes x (unit value - incentive) - spend; ranked per unit spend; `rate` — secondary guardrail; 100 x numerator / denominator, compared with the request operator and limit; `ratio` — declared numerator / denominator over pooled spend, outcomes or value, with a declared direction (higher or lower is better); may be a primary objective
- **operator**: `le` — <=; `ge` — >=; `lt` — <; `gt` — >
- **status**: `confirmed` — settled by the cutoff; `pending` — expected after the cutoff; `unavailable` — no usable value at the cutoff; `excluded` — explicitly excluded snapshot: cited, never used
- **cap_kind**: `amount` — spend up to the amount; `zero` — do not fund; `indivisible` — allocate exactly the amount or nothing; `uncapped` — limited only by budget and other caps; `inactive` — limit not in force at the cutoff; ignored
- **ad_source**: `client` — the client's own ad; fundable; `peer` — competitor or benchmark ad; never funded
- **stage**: `outcome` — qualifying outcome counts; `funnel` — intermediate funnel counts; never used as the primary
- **comparison_status**: `analyzed` — completed comparison; `proposed` — future test design
- **comparison_input_status**: `completed` — finished comparison; analyzed; `proposed` — a planned comparison in the input; cited, never analyzed
- **constraint_kind**: `min_spend` — a funded ad gets at least amount, or nothing; `exclusive` — at most one of members is funded; `requires` — ad is funded only if every ad in needs is funded; `min_outcomes` — an ad needs at least n confirmed qualifying outcomes to be funded; `max_test_budget` — a proposed test may cost at most amount; `test_deadline` — a proposed test must deliver a result by the request deadline; `secondary_limit` — an additional guardrail: an ad is fundable only if its pooled rate of metric meets op limit (percent); pending or missing evidence blocks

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
| `metrics` | table metric name -> metric_kind, or {kind = 'ratio', direction = 'higher'|'lower', derived = '<a> / <b>'} with a, b in spend, outcomes, value; a table form may add version = '<id>' (metric-definition version: the run manifest fingerprints each definition and verify/compat flag a changed definition whose version was not bumped) | True |  |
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
| `schema_version` | int | True | must equal this schema's schema_version |
| `missing.values` | list of words | False | global missing-value words (default: none) |
| `numbers.grouping` | 'thousands' | 'any' | False | default 'thousands' |
| `numbers.digits` | 'ascii' | 'unicode' | False | default 'ascii' |
| `dates.default_tz` | 'UTC' or offset '+hh:mm' | False | required when a file mixes offset-aware and naive datetimes |
| `dates.fiscal_year_start` | month 1-12 | False | required when 'fiscal_quarter' is a date format |
| `fx` | table '<UNIT>_USD' -> rate, plus source and as_of | False | needed for any money unit that is not a USD unit; never fetched |
| `constraints` | array of tables {kind, ...} | False | kinds: min_spend, exclusive, requires, min_outcomes, max_test_budget, test_deadline |
| `comparisons.min_significance` | number in (0,1] | False | needs comparison.p_value bound |
| `run.max_cell_bytes` | int | False | default 1000000; larger cells stop the run |
| `run.max_memory_mb` | int | False | estimated evidence size above this stops the run |
| `run.progress_every` | int | False | progress line to stderr every n requests (0 = off) |
| `narration.max_calls` | int | False | model calls beyond this use the template text (counted) |
| `output.format` | csv | json | jsonl | sqlite | False | default csv |
| `output.rationale` | required | optional | omit | False | default required |
| `output.granularity` | request | allocation | False | default request |
| `output.include` | all | funded | False | default all |
| `output.encoding` | str | False | default utf-8 |
| `output.delimiter` | str | False | csv only; default ',' |
| `output.newline` | '\n' | '\r\n' | False | default LF |
| `output.escape_formulas` | bool | False | prefix cells starting with = + - @ with '; default false |
| `output.flatten` | bool | False | flatten nested objects to '<key>.<subkey>' (e.g. 'scope.scope_id'); default false |
| `narration.endpoint` | url | True |  |
| `narration.api_key_env` | environment variable name (the key itself is never in config) | True |  |
| `narration.system_prompt` | string | True |  |
| `narration.forbidden_new_claims` | list of words/phrases a rewrite may not add | True |  |
| `vision.enabled` | bool | True |  |
| `vision.provider` | 'mistral' | 'openai_compatible' (chat completions with image_url) | 'claude_code' (offline descriptions, cache only) | True |  |
| `vision.endpoint` | url | True |  |
| `vision.api_key_env` | environment variable name | True |  |
| `vision.model` | pinned model id | True |  |
| `vision.prompt_version` | string; part of the cache key | True |  |
| `vision.prompt` | system prompt naming exactly the vision_fields keys | True |  |
| `vision.user_prompt` | string | True |  |
| `vision.max_tokens` | int | True |  |
| `vision.confidence_words` | list: low, medium, high | True |  |
| `vision.usable_confidence` | subset of confidence_words that may ground a claim | True |  |
| `vision.frame_tool` | executable used to grab video frames (ffmpeg); required only on a cache miss | True |  |
| `vision.video_suffixes` | list of file suffixes treated as video | True |  |
| `vision.cache_file` | file name inside run.cache_dir | True |  |
| `vision.pricing` | {input_usd_per_mtok, output_usd_per_mtok} | True |  |
| `brief.enabled` | bool | True |  |
| `brief.prompt_version` | string | True |  |
| `brief.system_prompt` | string | True |  |
| `brief.max_tokens` | int | True |  |
| `policy.hold_requires_test` | bool: true = every held budget needs a proposed test | True |  |
| `benchmarks.enabled` | bool | True |  |
| `benchmarks.match_attributes` | list of entities.scope.attribute_columns that must be equal for a peer benchmark | True |  |
| `language.scope_attribute` | scope attribute holding the audience language tag | True |  |
| `language.element_patterns` | regexes that mark a comparison's varied element as language | True |  |
| `language.scripts` | table language-tag prefix -> list of Unicode script name prefixes | True |  |
| `policy.min_net_value_per_usd` | number (USD of net value per USD spent) | True |  |
| `policy.exhaustive_max_candidates` | int (0 disables the exhaustive search) | True |  |
| `quality.stale_after_days` | int days (0 = off): age of the latest visible outcome snapshot reported as stale_evidence | True |  |
| `quality.delivery_identity` | non-empty list of delivery fields (id, scope, ad, date, spend) that identify one run; include id to trust ids | True |  |
| `quality.restatement_patterns` | list of regex: a later outcome snapshot whose definition matches declares it replaces the earlier one | True |  |
| `quality.severity` | table: every check in agent/integrity.CHECKS -> error | warning | info (error stops the run) | True |  |
| `experiments.alpha` | number in (0, 1): family-wise significance level after Holm correction (trace statistics only) | True |  |
| `experiments.confidence` | number in (0, 1): confidence level of the arm and difference intervals | True |  |
| `experiments.power` | number in (0, 1): target power for the minimum detectable effect | True |  |
| `experiments.min_practical_difference_pp` | number >= 0: smallest secondary-rate difference (percentage points) that matters to the business | True |  |
| `experiments.min_trials` | int >= 1: an arm with fewer trials (denominator) is insufficient evidence | True |  |
| `policy.version` | non-empty string, written to every trace as policy_version | True |  |
| `policy.tie_break` | file_order | id_order (no default; must be declared): order among candidates with exactly equal rank scores. file_order = ad then scope position in their source files; id_order = ad id then scope id. Every tie is written to the trace as a 'tie' decision. | True |  |
| `policy.priority` | list of rule ids; must equal agent/policy.ENGINE_ORDER (the engine's fixed order) | True |  |
| `semantics` | table per entity {grain, aggregation = {field = op}}; must equal what the decision engine implements (agent/metric_engine.ENGINE) | True |  |
| `vision.media_separator` | string separating the files of a multi-card (carousel) ad | True |  |

## Output contract

Column roles: `request_id`, `allocations`, `unallocated`, `decision_metrics`, `creative_recommendations`, `comparisons`, `evidence_refs`, `rationale`.

Internal keys mapped by `[output.keys]`: `ad_variant_id`, `scope`, `scope_id`, `allocation_usd`, `primary`, `secondary`, `name`, `value`, `unit`, `status`, `operator`, `limit`, `meets_limit`, `spend_usd`, `qualifying_outcomes`, `element`, `proposed_change`, `reference`, `reason`, `source_id`, `comparison_id`, `arms`, `varied`, `held_fixed`, `finding`, `decision_rule`, `arm_results`, `isolates_element`, `estimated_cost_usd`, `available_for_test_usd`, `fits_budget`, `budget_gap_usd`, `sample_size_per_arm`, `delivery_days`, `review_days`, `test_start`, `estimated_result_date`, `fits_deadline`, `detail`, `arm_id`, `ad_variant_ids`, `delivery_ids`, `primary_value`, `primary_status`, `secondary_value`, `secondary_status`, `action`, `evidence_ids`.

Money keys: `allocation_usd`, `spend_usd`, `estimated_cost_usd`, `available_for_test_usd`, `budget_gap_usd`. Rate keys: `limit`, `secondary_value`.

Values under money_keys, the top-level unallocated cell, and any {value, unit} pair whose internal unit family is money are converted from internal USD to output.money_unit; rate_keys and {value, unit=rate} pairs to output.rate_unit. With output.granularity = "allocation", one record per allocation uses roles request_id, ad_variant_id, scope_id, allocation, unallocated and rationale; a request with no allocation gets one record with empty ad and scope and allocation 0. The per-request JSON fields then live only in the trace files, which the evaluator reads.
