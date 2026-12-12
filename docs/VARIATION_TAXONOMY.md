# Variation taxonomy: every way the data could differ from the December layout

**Status:** design document for review. No code has been written for it yet.

## How to read this document

**Purpose.** This lists every axis on which a hidden dataset could differ from the December kickoff data. For each variant it says how the agent must respond.

**The two allowed outcomes.** Every variant must end in one of two ways:
- **(a) Same meaning.** The run produces output that, after decoding through the output contract and mapping renamed tokens back, is identical field by field to the December-shaped run.
- **(b) Actionable stop.** The run stops before any request is processed. The error message names the file, row, column and value, what was expected, and the config change that fixes it.

A third outcome, silently wrong output, is the failure we are defending against.

**Columns in each axis table:**

| Column | Meaning |
| --- | --- |
| **December** | What the kickoff data does on this axis. |
| **Hidden form** | The variant, including collapsed or hidden versions. |
| **Correct handling** | Always "declared in config, applied by code". Never inferred from values. |
| **Failure when it can't be handled** | The exact message shape for outcome (b). |
| **Test** | The fuzz variant ID (`F-…`) or unit test that proves the handling. |
| **Today** | ✅ handled and tested; ◐ partly handled; ✗ not handled. |

**Message format.** Every failure follows this pattern. `<file>` is the source path, `<entity>` the logical record type, `<n>` the 1-based data row (header excluded):

```text
<file>: <entity> row <n> column '<col>' (field <field>): <value!r> <what is wrong>; expected <format/unit/word list>.
Fix: <exact config key and the change to make>.
```

Problems are collected and reported in one message, ordered by file, then row, then column.

## Build status (December 2026 hardening round)

The taxonomy below was approved and built in the proposed order (8, 14, 1, 4, 5, 6, 7, 9, 10, 2, 3, 11, 12, 15, 13). The per-row **Today** marks show the state *before* this round; the evidence now lives in:

- **`docs/FUZZ_REPORT.md`**: one row per fuzz variant, with its taxonomy ID and the actual stop message for every negative variant.
- **`tests/fuzz/test_variants.py`**: 107 same-meaning variants and 62 actionable-stop variants, 169 in total.
- **`tests/test_taxonomy_units.py`**: constraints that bind, untraceable plans, problem ordering, reshaping and parsers.
- **`tests/test_perf.py`**: the scale tests (Axis 13).
- **`tests/test_determinism.py`**: the two determinism tests, plus a shipped-output reproduction.
- **`docs/SCHEMA.md`**: generated from `config/schema.json`. It covers every field's type, unit, range, allowed values, behavior when empty, default and binding, plus every entity option and the cross-field rules.

**Built differently than the rows below propose:**

| Row | As built |
| --- | --- |
| 2.8 nested entity from another entity | Nested JSON arrays are exploded within the entity's own source (`cell_formats` + `explode`). There is no separate "derived" source kind. |
| 9.5 reporting period as a range | Period labels are supported as date formats (`iso_week`, `year_month`, `fiscal_quarter`, each resolving to the period's last day). A two-column range is bound by binding its end column. |
| 11.10 infeasible constraints | The planner never violates a constraint. Budget that cannot be placed is held, and the trace records a `skip`/`hold` decision naming the constraint. |
| 13.3 50,000 requests | Planning is linear and the startup check is linear (profiled; two O(n²) hot spots removed). `run.max_memory_mb` stops with a clear message instead of batching, and `run.progress_every` prints progress. The 50,000-request test is opt-in (`PERF=full`). |
| 22.1 shuffled rows | Request rows are shuffled in the fuzz suite, because requests never tie with each other. Shuffling evidence rows changes declared source-order tie-breaks by design, so it is not asserted identical. |

18.1 is built as a `terms` decision record in every trace, listing which free-text terms were found (with the record they came from) and which matched no pattern. Nothing in the taxonomy is left unbuilt.

---

## Axis 1: Column naming and structure

**December:** every source has a single header row, and column names are lowercase snake_case (`budget_usd`, `secondary_limit_pct`). Every field is bound by exact name in `[entities.<e>.columns]`.

| # | Hidden form | Correct handling | Failure when it can't be handled | Test | Today |
| --- | --- | --- | --- | --- | --- |
| 1.1 | Synonyms (`spend`, `allocation`, `cap_usd`, `dollar_budget` for budget) | Bind the field to the actual name in config. Synonyms are never searched at runtime. | `missing config: entities.request.columns.budget`, plus a hint listing the source columns and `tools/suggest_config.py` | F-1.1 | ✅ |
| 1.2 | Abbreviations (`cpo`, `ctr`, `roas`) as column names | Same as 1.1. Abbreviations used as metric names inside cells are Axis 6. | Same as 1.1 | F-1.2 | ✅ |
| 1.3 | Prefixes or suffixes (`metric_cost_per_outcome`, `cost_per_outcome_usd`) | Same as 1.1 | Same as 1.1 | F-1.3 | ✅ |
| 1.4 | Different casing (`BUDGET_USD`, `Budget_Usd`) | Binding is case-sensitive and exact. The config states the exact header. | `request: configured column 'budget_usd' not found; source has 'BUDGET_USD' (matching ignores case only if entities.request.header_case = "insensitive")` | F-1.4a/b | ◐ exact match works; case-insensitive option and hint missing |
| 1.5 | Separators: kebab, camel, dot (`budget-usd`, `budgetUsd`, `budget.usd`) | Exact binding. For JSON sources, a dot can also mean a nested path (see 2.1). The two readings are told apart by the config key: `columns` means a flat name, `paths` means a nested path. | Same as 1.4 | F-1.5a/b/c | ◐ flat names work; dot as a path is not supported |
| 1.6 | Numbered columns (`metric_1`, `value_1`, `metric_2`, …) | Wide-to-long reshape declared in config: `[entities.secondary.unpivot] name_columns = "metric_{i}"`, `value_columns = "value_{i}"`, `i = 1..N`. | `unpivot pattern 'metric_{i}' matched no columns`; or `metric_3 present but value_3 missing in row 12` | F-1.6 | ✗ |
| 1.7 | Unicode in headers (`budget_€`, `presupuesto_usd`, `予算`) | Exact binding, with both sides NFC-normalized before comparison. | Same as 1.4, with the codepoints shown when the strings only look alike | F-1.7 | ◐ NFC normalization missing |
| 1.8 | Leading or trailing whitespace in headers (`' budget_usd '`) | Header whitespace is never stripped implicitly. `header_strip = true` per entity strips it. | `configured column 'budget_usd' not found; source has ' budget_usd ' (set entities.request.header_strip = true)` | F-1.8 | ✗ |
| 1.9 | Units embedded in the header (`budget (usd)`, `limit [%]`) | Bind the exact header. The unit still comes from `[entities.<e>.units]`; header text is never parsed for units. | Same as 1.4 | F-1.9 | ✅ |
| 1.10 | Two header rows (row 1 is a group, row 2 the field) | `header_rows = 2` and `header_join = "."`, so columns become `group.field` and are bound like that. | `header_rows = 2 but row 2 has 9 cells and row 1 has 7` | F-1.10 | ✗ |
| 1.11 | No header row | `header = ["case_id", …]` supplied in config, with `header_rows = 0`. | `request row 4: 12 cells but config header has 13 names` | F-1.11 | ✗ |
| 1.12 | Completely different column order | Binding is by name; order is irrelevant. | — | F-reordered_columns | ✅ |
| 1.13 | Extra unknown columns | Ignored, apart from the scope's label columns. Never bound implicitly. | — | F-extra_columns | ✅ |
| 1.14 | Missing optional column | Listed under `absent`. The field becomes null, and its documented null rule applies. | `missing config: entities.ad.columns.brand (bind it, or list it in entities.ad.absent)` | F-missing_optional_columns | ✅ |
| 1.15 | Missing required column | Cannot be absent. The run stops. | `configured columns not found in source: budget→'budget_usd'` | unit test | ✅ |
| 1.16 *(added)* | Duplicate header names (two `date` columns) | Bind by position: `columns.date = "#5"`. Name binding to a duplicated header is refused. | `request: header 'date' appears twice (columns 4 and 9); bind by position '#4' or '#9'` | F-1.16 | ✗ (today `csv.DictReader` silently keeps the last one) |
| 1.17 *(added)* | Same field in two columns that disagree (`budget_usd` and `budget_cents`) | Bind exactly one. Optional `[entities.<e>.consistency]` rules check that the two agree. | `budget_usd=12.34 but budget_cents=1200 in row 7` (only when declared) | F-1.17 | ✗ |

---

## Axis 2: Values collapsed into single cells

**December:** one scalar per cell, one entity per row.

**Rule:** the cell format is declared per bound field with `[entities.<e>.cell_formats] <field> = "<format>"`. The default is `scalar` — the only default in the system, documented in the schema. The format is never guessed by looking at the value.

| # | Hidden form | Correct handling | Failure when it can't be handled | Test | Today |
| --- | --- | --- | --- | --- | --- |
| 2.1 | JSON object where December has a scalar (`{"amount": 65, "unit": "USD"}`) | `cell_formats.max_spend = {format = "json", path = "amount"}`, with an optional `unit_path`. | `ad_limit row 9 column 'cap' (field max_spend): '{"amt":65}' has no key 'amount'; expected JSON with key 'amount'` | F-2.1 | ✗ |
| 2.2 | Pipe-separated list (`ad_1\|ad_2`) where December has one row per ad | `format = "pipe_list"` plus `explode = true`, which turns one row into one row per item. Other fields are copied unchanged. | `… 'ad_1\|\|ad_2' has an empty item at position 2` | F-2.2 | ✗ |
| 2.3 | Semicolon list | `format = "list", separator = ";"` | Same as 2.2 | F-2.3 | ✗ |
| 2.4 | `key=value` list (`cost_per_outcome=6.79;ctr=1.2`) | `format = "kv_list", pair_sep = ";", kv_sep = "="`. Long-form explosion turns it into metric and value rows, so a metric name packed with its value becomes two fields. | `… 'cpo6.79' is not a key=value pair (expected 'name=value' separated by ';')` | F-2.4 | ✗ |
| 2.5 | Quoted comma list (`"ad_1","ad 2, special"`) | `format = "csv_list"`: parsed with the csv module, honoring quotes. | `… unterminated quote in list cell` | F-2.5 | ✗ |
| 2.6 | Nested JSON array (`[{"ad":"ad_1","spend":40}, …]`) | `format = "json"` with `explode_path = "$[*]"` and `fields = {ad = "ad", spend = "spend"}` | `… element 2 is missing key 'spend'` | F-2.6 | ✗ |
| 2.7 | Several ads in one row (`ads = "ad_1,ad_2"`, `spends = "40,60"`) | Parallel lists exploded together, declared with `explode_together = ["ads", "spends"]`. | `… 'ads' has 2 items but 'spends' has 3` | F-2.7 | ✗ |
| 2.8 | The whole plan or history for a case in one nested cell | The same explode machinery, recursively: an entity may be declared as derived from a nested field of another entity (`[entities.delivery] from = "request.history"`). | `… history path '$.deliveries' not found` | F-2.8 | ✗ |
| 2.9 *(added)* | Cell format declared, but the cell is a scalar in some rows | No coercion. The declared format must hold in every row. | `… 'ad_1' is not valid JSON (declared format json)` | F-2.9 | ✗ |
| 2.10 *(added)* | Cell contains a formula or a spreadsheet error (`=SUM(A1:A3)`, `#N/A`, `#DIV/0!`) | Treated as text, so it fails type parsing, unless it is declared as a missing sentinel (Axis 8). Never evaluated. | `… '=SUM(A1:A3)' is not a number in unit 'USD'` | F-2.10 | ◐ fails as not-a-number, but without the "looks like a formula" hint |

---

## Axis 3: Values spread across files

**December:** one source per entity. Joins go through fixed logical fields (`delivery.scope`, `outcome.delivery`, …) and their references are declared in the schema. Briefs are joined by the ID found by `id_pattern`.

| # | Hidden form | Correct handling | Failure when it can't be handled | Test | Today |
| --- | --- | --- | --- | --- | --- |
| 3.1 | One entity split across several files (request core in CSV, its question in JSON) | `[[entities.request.parts]]`, each part with its own source and key binding. Parts are joined one-to-one on the declared key. | `request part 'questions.json': key 'case_77' has no row in part 'requests.csv'` and the reverse direction, each listed | F-3.1 | ✗ |
| 3.2 | Join key named differently in each file (`case_id`, `ticket`, `reqId`) | Each part binds its own key column; no name matching. | Same as 3.1 | F-3.2 | ◐ per-entity binding works; multi-part entities missing |
| 3.3 | One-to-many and many-to-many joins (a scope-to-request link table) | The link table is declared as an entity (`[entities.scope_request]`), and the schema declares the cardinality. | `scope 'pl_3' linked to 2 requests but schema scope.request is many-to-one` | F-3.3 | ✗ |
| 3.4 | Different formats per file (CSV + SQLite + JSON + HTTP) | Each source has its own adapter. | — | generalize gamma, F-sqlite/json/parquet/ndjson | ✅ |
| 3.5 | Foreign key implied only by naming convention | Forbidden. Every reference is declared in the schema and bound in config. | `missing config: entities.delivery.columns.scope` | unit test | ✅ |
| 3.6 | Broken references (request without a brief, delivery pointing to a missing scope, evidence ref to nothing) | The startup check lists every broken reference. | `delivery row 40: scope 'scope_9' does not exist in scope` | F-3.6 | ✅ (sorting by file and row ✗) |
| 3.7 *(added)* | Same record present in two files with different values | Each record has exactly one declared source. A duplicate across parts is a conflict. | `request 'case_7' appears in parts A (row 3) and B (row 9) with different budget` | F-3.7 | ✗ |
| 3.8 *(added)* | One entity sharded across many files (`deliveries_2026-11.csv`, `…-12.csv`) | `path` accepts a glob, with an explicit, declared shard order (file-name order) that defines source order. | `glob 'deliveries_*.csv' matched no files`; `shard 2 header differs from shard 1` | F-3.8 | ✗ |
| 3.9 *(added)* | Compressed or archived source (`.csv.gz`, `.zip` member, `.xlsx` sheet) | `compression = "gzip"`, `member = "x.csv"`, `kind = "xlsx"` with `sheet = "Requests"`: each is one adapter or option. | `cannot decompress 'x.csv.gz' as gzip` | F-3.9 | ✗ |

---

## Axis 4: Units and scales

**December:** money in USD floats, rates in percent (0–100), integer counts, ISO dates, durations in ms and days. Units are declared per field and converted at ingest and emit.

| # | Hidden form | Correct handling | Failure when it can't be handled | Test | Today |
| --- | --- | --- | --- | --- | --- |
| 4.1 | Money in cents, thousands, millions or micros | `units.<field> = "USD_cents" \| "USD_thousands" \| "USD_millions" \| "USD_micros"` | `unknown unit 'USD_micro' for entities.delivery.units.spend; known: …` | F-money_in_cents, F-4.1b/c | ◐ cents and thousands only |
| 4.2 | Money as text with a symbol and separators (`$1,234.50`, `1.234,50 €`, `USD 1 234`) | `[numbers]`: decimal and thousands separators and strip symbols, overridable per entity or field. | `'12,34' is not a valid number with decimal '.' and thousands ','; did you mean 12.34 (decimal ',') or 1234 (thousands ',')? Fix: entities.request.numbers.decimal_separator` | F-fraction_and_formatted_money, F-4.2b | ◐ the parse works; the "did you mean" hint and per-field override are missing |
| 4.3 | Rates as percent, fraction, basis points, per-mille, or `"7.5%"` text | Declared unit. `%` is stripped only when listed in strip symbols. | `'150%' exceeds the rate range 0–100 percent` (Axis 6.7) | F-limit_in_basis_points, F-fraction…, F-4.3c | ✅ (range check ✗) |
| 4.4 | Counts as floats (`12.0`) or text with commas (`1,204`) | `parse_count`: a whole-number float is accepted; a fraction is an error. | `'12.5' is not a whole-number count` | F-4.4 | ✅ (hint ✗) |
| 4.5 | Durations in s, min, h, days, weeks, or ISO 8601 (`PT30S`, `P7D`) | `units.window = "s" \| "min" \| "h" \| "days" \| "weeks" \| "iso8601_duration"` | `'P7X' is not an ISO 8601 duration` | F-4.5a/b | ◐ ms, s, days and weeks only |
| 4.6 | Dates: ISO, US, EU, month name, with or without time or zone | `[dates].formats`, overridable per field. Several formats are allowed only when they cannot both match one string; ambiguous combinations such as `%m/%d` + `%d/%m` are refused at config load. | `'03/04/2026' matches both %m/%d/%Y and %d/%m/%Y; list only one`; `'Dec 32 2026' is not a date in formats [...]` | F-dmy_dates, F-utc_offset_datetimes, F-4.6c/d | ◐ ambiguity check ✗ |
| 4.7 | Unix timestamps (s or ms) | `format = "unix_s" \| "unix_ms"`. Never chosen by magnitude. | `'1765843200' is not a date in formats ['iso8601']; if these are Unix seconds set dates.formats = ["unix_s"]` | F-4.7a/b | ✗ |
| 4.8 | Excel serial dates (`46006`) | `format = "excel_1900"` (and `excel_1904`) | Same as 4.7 | F-4.8 | ✗ |
| 4.9 *(added)* | Currency other than USD (EUR budgets) | `units.budget = "EUR"` is refused unless `[fx]` declares a fixed rate table with its source and date. Never fetched, never guessed. | `unit 'EUR' needs [fx].EUR_USD (no exchange rate is assumed)` | F-4.9 | ✗ |
| 4.10 *(added)* | Mixed units in one column (some rows cents, some dollars) | Only if a declared unit column carries the unit per row (`unit_column = "currency_unit"`). Otherwise it cannot be detected, which is why magnitude inference is forbidden. | `row 9 unit_column value 'usd' not in units [...]` | F-4.10 | ✗ |
| 4.11 *(added)* | Locale digit grouping (`1,00,000` lakh), non-ASCII digits (`١٢٣`) | `numbers.grouping = "any"` and `numbers.digits = "unicode"`, both explicit. | `'1,00,000' has irregular grouping for thousands ','` | F-4.11 | ✗ |
| 4.12 *(added)* | Output unit differs from input unit | Emit converts back through `output.money_unit` and `output.rate_unit`. | — | `test_codec_round_trip_in_other_units` | ✅ |

---

## Axis 5: Booleans and enums

**December:** `eligible` is 0/1; `ad_source` is campaign or peer; `stage` is outcome or funnel; operators are `<=` and `>=`; there is no status column. Each vocabulary is a `[vocab.*]` table.

| # | Hidden form | Correct handling | Failure when it can't be handled | Test | Today |
| --- | --- | --- | --- | --- | --- |
| 5.1 | true/True/TRUE, 1/0, yes/no, Y/N, on/off, enabled/disabled, eligible/ineligible, active/inactive | `[vocab.boolean]`. Words are compared case-insensitively after whitespace collapse; this normalization is documented. | `unmapped boolean word 'maybe' in scope row 5 column 'eligible'; add it to vocab.boolean.true or vocab.boolean.false` | F-yes_no_booleans, F-eligible_words, F-5.1c (on/off) | ◐ the message lacks row and column (deduplicated per word) |
| 5.2 | Boolean as empty vs non-empty | `boolean_style = "presence"` per field. Must be explicit, because otherwise empty means missing. | — | F-5.2 | ✗ |
| 5.3 | Status: confirmed / settled / final / complete / approved / locked | `[vocab.status].confirmed` | Same as 5.1 | F-status_words, F-5.3b | ✅ |
| 5.4 | pending / awaiting / open / in-progress / processing | `[vocab.status].pending` | Same | F-5.4 | ✅ (words to add) |
| 5.5 | unavailable / missing / unknown / null / na / none | `[vocab.status].unavailable`. The same words used as cell sentinels belong to Axis 8; a word cannot be both a sentinel and a status in the same field, and config load rejects it. | `word 'none' is both a missing-value sentinel and status 'unavailable' for outcome.status` | F-5.5 | ◐ conflict check ✗ |
| 5.6 | excluded / filtered / skipped / removed | New internal status `excluded`: the snapshot is cited and never used. | — | F-5.6 | ✗ (today exclusion is only by measurement-definition regex) |
| 5.7 | proposed / draft / test-plan (comparison status in input data) | `[vocab.comparison_status]`. Input comparisons marked proposed are never analyzed as completed. | — | F-5.7 | ✗ |
| 5.8 | Operators: `≤`, "less than or equal", "at most", "no more than", "below", "under", "not exceeding", "maximum of", and the other direction | `[vocab.operators]`. Strict versus non-strict is part of the mapping; for example "below" is mapped to `le` today because you asked for that. | `unmapped operators word 'roughly' in request row 2 column 'secondary_operator'; add it to vocab.operators.<le\|ge\|lt\|gt>` | F-operator_words, F-5.8b/c | ✅ (row and column in the message ◐) |
| 5.9 *(added)* | Enum values with stray whitespace, NBSP, or different Unicode normalization | NFC normalization plus whitespace collapse before mapping (Axis 14). | — | F-5.9 | ◐ NFC and NBSP ✗ |
| 5.10 *(added)* | A word mapped to two internal values across tables (`open` meaning pending, and an "open" audience) | Maps are per vocabulary, so there is no clash. A clash within one table is refused. | `vocab.status: word 'open' maps to both pending and confirmed` | unit test | ✅ |

---

## Axis 6: Metric variety

**December:**
- 3 objectives (`cost`, `count`, `value`) and 61 secondary metrics (`rate`), classified in `[metrics]`;
- every secondary metric is computed as 100 × numerator ÷ denominator;
- direction comes from the request's operator.

| # | Hidden form | Correct handling | Failure when it can't be handled | Test | Today |
| --- | --- | --- | --- | --- | --- |
| 6.1 | More, fewer, or differently named metrics | Every name appearing in the data must be classified. | `unclassified metric: X — add it to config under metrics` | F-renamed_metrics, negative fuzz | ✅ |
| 6.2 | Cost (lower is better) | kind `cost` | — | existing | ✅ |
| 6.3 | Rate with a ceiling or floor (a guardrail) | kind `rate`; the direction comes from the request's operator. | — | existing | ✅ |
| 6.4 | Raw value or count (higher is better) | kinds `value` and `count` | — | existing | ✅ |
| 6.5 | Ratio with a declared direction (ROAS higher, CPC lower) as the primary | New kind `ratio` with `direction = "higher" \| "lower"` and declared numerator and denominator sources. The kind table becomes `{kind, direction}`. | `metrics.roas: kind 'ratio' needs direction` | F-6.5 | ✗ |
| 6.6 | Derived metric (computed from others) | `[metrics.X] derived = "spend / outcomes"`, limited to a declared, safe expression set (`+ - * /` over bound fields). No `eval`. | `metrics.X.derived references unknown field 'clicks'` | F-6.6 | ✗ |
| 6.7 | Values inconsistent with their kind: rate > 100 %, fractional count, negative cost, numerator > denominator | Startup range checks from schema `min` and `max` per kind, plus a cross-field rule that numerator ≤ denominator for rates. | `secondary row 7: numerator 31 > denominator 30 for rate metric 'return_rate'` | F-6.7a/b/c | ◐ negative budget only |
| 6.8 | Metric reported pre-computed (`rate = 7.4`) instead of as numerator and denominator | `secondary.value` field bound, with `units.value`. Then pooling across deliveries is impossible unless a weight (the denominator) is declared, so the schema forces `weight` or a single delivery. | `secondary.value is bound but secondary.weight is not; pooled rates need a weight` | F-6.8 | ✗ |
| 6.9 *(added)* | Same metric name with different kinds in two contexts (`return_rate` as both primary and guardrail) | One kind per name. Contexts that need different handling use different names via an alias table. | `metric 'x' is used as an objective but classified 'rate'` | unit test | ✅ |
| 6.10 *(added)* | Metric name with different case or whitespace in requests vs reports | Exact match after NFC and trim. No case folding unless `metrics_case = "insensitive"`. | `request row 4 secondary_metric 'Return_Rate' has no reports; reports use 'return_rate'` (a hint, still a stop) | F-6.10 | ✗ (today it silently becomes "unavailable" for every candidate) |

---

## Axis 7: IDs and references

**December:** prefixed string IDs (`ad_09`, `outcome-report_4980`). v2 treats them as opaque, breaks ties by source order and preserves them on output.

| # | Hidden form | Correct handling | Failure when it can't be handled | Test | Today |
| --- | --- | --- | --- | --- | --- |
| 7.1 | Integer IDs (`17`) | Kept as text exactly as written. A SQLite integer `17` becomes `"17"`, and a float `17.0` from a JSON or Parquet source becomes `"17"`. `0017` from CSV stays `0017`. | — | F-7.1 | ◐ the leading-zero case is untested |
| 7.2 | UUIDs, hashes, opaque blobs | Opaque | — | F-renamed_ids_and_events, F-7.2 | ✅ |
| 7.3 | URLs as IDs (`https://…/ad/9`) | Opaque. Never fetched. | — | F-7.3 | ✗ untested (the `{ad_id}` placeholder is escaped, so it should work) |
| 7.4 | IDs that encode order (`ad_2`, `ad_10`) versus IDs that don't | The order is never read. Ties break by source order. | — | F-renamed_ids…, REGRESSION_V2 | ✅ |
| 7.5 | Evidence references as bare UUIDs, or as keys into a lookup table | Citations use the record's own ID. A lookup-table entity is declared like any other entity. | `id collision: 'X' is used by both outcome and secondary` | unit | ✅ |
| 7.6 | Output must preserve the input ID format | IDs are copied byte for byte. Nothing in the emitter touches them. | — | fuzz decode | ✅ |
| 7.7 *(added)* | IDs with surrounding whitespace or NBSP | IDs are not trimmed implicitly (they are opaque); `id_strip = true` per entity. Untrimmed, references then fail loudly. | `delivery row 3: ad ' ad_9' does not exist (note leading space; set entities.delivery.id_strip = true)` | F-7.7 | ◐ the `id` type strips silently today, which contradicts the opaque rule |
| 7.8 *(added)* | Case-differing references (`AD_9` in deliveries, `ad_9` in ads) | Exact match only. | Broken-reference message with a "differs only in case" hint | F-7.8 | ◐ hint ✗ |

---

## Axis 8: Missing, null and sentinel values

**December:** missing is SQLite NULL or an empty CSV cell. Nullability is declared per field in the schema.

| # | Hidden form | Correct handling | Failure when it can't be handled | Test | Today |
| --- | --- | --- | --- | --- | --- |
| 8.1 | Empty string, NULL | Missing | — | existing | ✅ |
| 8.2 | `"null"`, `"N/A"`, `"NA"`, `"none"`, `"-"`, `"—"`, `"unknown"`, `"TBD"` | `[missing] global = [...]` plus per-field `missing.<entity>.<field> = [...]`. Nothing is a sentinel unless listed. | Unlisted, they fail type parsing: `'N/A' is not a number in unit 'USD'; if it means missing add it to missing.request.budget` | F-8.2a/b/c | ✗ |
| 8.3 | `"0"` meaning missing | Only if listed for that field. By default 0 is a real value. | — | F-8.3 | ✅ (0 is real) |
| 8.4 | `999999` and other numeric sentinels | Listed per field. Unlisted, it is a real value, so range checks (Axis 6.7) are the safety net. | `spend 999999 exceeds declared max 100000 for delivery.spend` | F-8.4 | ✗ |
| 8.5 | Missing in a required field | Stop. | `request row 3 column 'secondary_limit_pct' (field secondary_limit): empty value in a non-nullable field; this field has no default` | unit | ✅ |
| 8.6 | Missing in an optional field | The rule is documented per field in the schema (`on_null`). For example, outcome count null means `status_rule.null_value`, and a null scope cap means `caps.null_policy.scope`. | — | existing | ◐ the rules exist but are not all written in the schema |
| 8.7 *(added)* | Missing written differently in the same column across rows | All listed sentinels apply in every row. | — | F-8.2c | ✗ |

---

## Axis 9: Time and windows

**December:** the absolute `as_of` cutoff is an ISO date. Reports have a `reported_on` date, an optional `settles_on` date and a window in days. There are no timezones.

| # | Hidden form | Correct handling | Failure when it can't be handled | Test | Today |
| --- | --- | --- | --- | --- | --- |
| 9.1 | Absolute cutoff in another format | Axis 4.6 | — | F-dmy_dates | ✅ |
| 9.2 | Relative cutoff ("30 days before decision_deadline") | `cutoff = {relative_to = "deadline", offset_days = -30}`, structured only. No prose parsing. | `cutoff relative_to 'deadline' but deadline is empty in row 6` | F-9.2 | ✗ |
| 9.3 | Rolling windows, fiscal quarters (`FY26Q3`) | `format = "fiscal_quarter"` with a declared fiscal year start; the cutoff is the quarter's last day. | `'FY26Q5' is not a fiscal quarter` | F-9.3 | ✗ |
| 9.4 | "As of" stated only in question prose | **Not supported, by design.** Free text is not interpreted. The cutoff field must be bound. | `missing config: entities.request.columns.cutoff` | unit | ✅ |
| 9.5 | Reporting period as a range (`period_start`, `period_end`) or week or month labels | `reported_on` bound to the period end (`reported_on = {range_end = "period_end"}`). Week and month labels use declared formats (`%G-W%V`, `%Y-%m` → last day). | `'2026-W53' is not a valid ISO week` | F-9.5a/b | ✗ |
| 9.6 | Timezones present, absent, or mixed in one file | `dates.default_tz` (required when any value lacks an offset and any other has one). Everything is converted to UTC, and the number of converted values is logged per file. | `scope file mixes offset-aware and naive datetimes; set dates.default_tz` | F-utc_offset_datetimes, F-9.6 | ◐ naive values are treated as UTC silently |
| 9.7 *(added)* | Cutoff earlier than every report, or deadline before cutoff | Allowed, with no visible evidence, so budget is held and a test is proposed. A deadline before the cutoff is a data error. | `request row 4: decision_deadline 2026-12-01 is before as_of 2026-12-15` | F-9.7 | ✗ |
| 9.8 *(added)* | Daylight-saving and end-of-day boundaries (`23:30-05:00` is the next UTC day) | UTC rule as documented; the trace records the converted date. | — | F-utc_offset_datetimes | ✅ |

---

## Axis 10: A/B comparisons and evidence

**December:**
- arms are rows of `ab_tests`, with `changed_element` and `held_fixed` as prose;
- there are two arms;
- the winner is computed from pooled outcomes and is never read from the data.

| # | Hidden form | Correct handling | Failure when it can't be handled | Test | Today |
| --- | --- | --- | --- | --- | --- |
| 10.1 | Arms named control, treatment, A, B, variant_a, group_1 | Arm IDs are opaque; no arm name has meaning. | — | F-10.1 | ✅ untested |
| 10.2 | Three or more arms | Already n-ary. The winner is the best arm among those meeting the limit. | — | F-10.2 | ✅ untested |
| 10.3 | Varied element as one field, as several, or as a list | `comparison.changed` can be a list cell (Axis 2). The parse patterns stay in config. | `comparison 'exp_4' changed list is empty` | F-10.3 | ◐ |
| 10.4 | Statistical fields (p-value, confidence interval, sample size, lift) | Optional schema fields `p_value`, `ci_low`, `ci_high`, `sample_size`, plus config `comparisons.min_significance`. If declared, an arm that is not significant cannot be called a winner. They never override recomputed outcomes. | `p_value 1.4 out of range [0, 1]` | F-10.4 | ✗ |
| 10.5 | Evidence references as structured objects versus flat strings | Input-side references are entities; output-side references are configured by the output contract. | — | — | ✅ |
| 10.6 | Findings as prose or structured fields | Prose findings are never trusted for decisions. Structured fields, if bound, are cited, but the agent's recomputation decides. A mismatch is recorded in the trace. | — | F-10.6 | ✗ |
| 10.7 | An unparseable comparison shape (an arm with no delivery, a single-arm "comparison") | Stop. | `comparison 'exp_4': 1 arm found; a comparison needs at least 2 arms` | F-10.7 | ✗ (today it is analyzed silently) |
| 10.8 *(added)* | An arm's delivery belongs to another request's scope | Allowed. It is cited, but only own-scope deliveries are funded. | — | existing | ✅ |

---

## Axis 11: Constraints

**December:**
- total budget;
- a secondary limit per request;
- scope caps and ad limits (amount, zero, indivisible, uncapped, inactive);
- whole-dollar step.

| # | Hidden form | Correct handling | Failure when it can't be handled | Test | Today |
| --- | --- | --- | --- | --- | --- |
| 11.1 | Budget floor (minimum spend per funded ad, scope or request) | `[[constraints]] kind = "min_spend", scope = "ad" \| "scope" \| "request", amount` or a bound field. The planner funds at least the floor or nothing. | `unknown constraint: min_spen` (any unknown kind) | F-11.1 | ✗ |
| 11.2 | Budget ceilings | Existing caps | — | existing | ✅ |
| 11.3 | Spend granularity (multiples of $10) | `run.allocation_step` (per request: `constraints.step`) | `allocation_step must be > 0` | F-11.3 | ✅ global; per-request ✗ |
| 11.4 | Mutual exclusivity (A xor B) | `kind = "exclusive", members = [...]` or a group-ID field. The planner skips later members once one is funded. | Validator: `ads A and B are mutually exclusive but both funded` | F-11.4 | ✗ |
| 11.5 | Co-funding (A requires B) | `kind = "requires"`. The planner funds both or neither. | Validator message | F-11.5 | ✗ |
| 11.6 | Minimum evidence (N outcomes before funding) | `kind = "min_outcomes", n`. Adds a blocker. | — | F-11.6 | ✗ |
| 11.7 | Maximum test budget | `kind = "max_test_budget"`. The proposal shows `fits_budget` against `min(available, cap)`. | — | F-11.7 | ✗ |
| 11.8 | Test must finish before a date | Exists as `fits_deadline` from a question pattern; also `kind = "test_deadline"` bound to a field. | — | F-11.8 | ◐ |
| 11.9 | Unknown constraint kind | Stop. | `unknown constraint: X (known: min_spend, exclusive, requires, min_outcomes, max_test_budget, test_deadline)` | negative fuzz | ✗ |
| 11.10 *(added)* | Constraints that make the plan infeasible (a floor above budget) | Hold the budget, propose a test, and record the infeasibility in the trace. Never violate a constraint. | — | F-11.10 | ✗ |

---

## Axis 12: Output shape variation

**December:** one CSV row per request, 8 columns with JSON cells, and a required rationale.

| # | Hidden form | Correct handling | Failure when it can't be handled | Test | Today |
| --- | --- | --- | --- | --- | --- |
| 12.1 | Different column names and keys | `[output.columns]`, `[output.keys]` | `missing config: output.keys.allocation_usd` | existing | ✅ |
| 12.2 | JSON, JSONL, or SQLite output | `output.format = "csv" \| "json" \| "jsonl" \| "sqlite"`. Emitters register themselves like adapters, and the evaluator decodes through the same registry. | `unsupported output format 'xml' (registered: …)` | F-12.2a/b/c | ✗ |
| 12.3 | Rationale required, optional, or forbidden | `output.rationale = "required" \| "optional" \| "omit"` | — | F-12.3 | ✗ |
| 12.4 | Only funded requests, or one row per allocation | `output.granularity = "request" \| "allocation"` and `output.include = "all" \| "funded"`. The evaluator's coverage check follows the same declaration. | `granularity 'allocation' needs output.columns roles for ad, scope and amount` | F-12.4a/b | ✗ |
| 12.5 | Required output field not present in the internal plan | Refused at config load (schema lists what the plan provides). | `output.keys maps 'roi' which the plan does not produce` | unit | ◐ only at emit time |
| 12.6 *(added)* | Output encoding, delimiter or line ending specified | `output.encoding`, `output.delimiter`, `output.newline` | — | F-12.6 | ✗ (fixed: UTF-8, comma, LF) |
| 12.7 *(added)* | Flattened JSON (no nested scope object) | `output.flatten = true` with a declared key join | — | F-12.7 | ✗ |

---

## Axis 13: Scale and performance

**December:** 500 requests and about 10k records, all in memory; a run takes about 3 s.

| # | Hidden form | Correct handling | Failure when it can't be handled | Test | Today |
| --- | --- | --- | --- | --- | --- |
| 13.1 | 5 requests | Works. Ties and empty sets are handled. | — | `perf_5` | ✅ (synthetic 12) |
| 13.2 | 5,000 requests | Indexes are already per key. Target under 60 s, against the 5-minute budget. Progress logging every `run.progress_every` requests (to stderr, never to the output). | — | `perf_5000` | ✗ untested |
| 13.3 | 50,000 requests (adversarial) | Under 5 minutes. Memory bounded by declared `run.max_memory_mb`: requests are planned in `run.batch_size` batches, with evidence tables loaded once and indexed. The evidence store stays in memory; streaming every table is out of scope unless the evidence itself exceeds the limit, which would be a clear stop. | `evidence tables need ~2.1 GB, above run.max_memory_mb = 1024` | `perf_adversarial` (skipped by default) | ✗ |
| 13.4 *(added)* | Narration at scale | Groq rate limits, so narration may take hours. `narration.max_calls`; beyond that, the template text is used and counted. | — | unit | ✗ |
| 13.5 *(added)* | Pathological text (1 MB question cell, catastrophic regex backtracking) | `run.max_cell_bytes`, and patterns tested at config load against a backtracking probe. | `question in row 4 is 1.2 MB, above run.max_cell_bytes` | F-13.5 | ✗ |

---

## Axis 14: Encoding and text

**December:** UTF-8 without a BOM, LF line endings, comma delimiter, double quotes.

| # | Hidden form | Correct handling | Failure when it can't be handled | Test | Today |
| --- | --- | --- | --- | --- | --- |
| 14.1 | UTF-8 with BOM | `encoding = "utf-8-sig"` declared. The BOM is never left inside the first header name. | `request: header 'case_id' not found; first header is '﻿case_id' (file has a BOM; set encoding = "utf-8-sig")` | F-14.1 | ◐ the hint is missing |
| 14.2 | UTF-16 LE or BE, Latin-1, Windows-1252 | Declared `encoding`. | `cannot decode marketing_requests.csv as utf-8 at byte 1043 (0xE9); declared entities.request.encoding = "utf-8"` | F-14.2a/b/c | ◐ a Python traceback today, not a contract message |
| 14.3 | LF, CRLF, or CR line endings | The csv module handles all three. A conversion is logged. | — | F-crlf_line_endings, F-14.3 (CR) | ◐ CR untested |
| 14.4 | Delimiters: comma, semicolon, tab, pipe, unit separator `\x1f`, or fixed width | Declared `delimiter`. Fixed width needs `widths = [...]`. | `request row 1 has 1 column with delimiter ','; did you mean ';' (it appears 12 times in the header)?` (hint only) | F-semicolon, F-tab_single_quote, F-14.4 (pipe, `\x1f`, fixed width) | ◐ |
| 14.5 | Quotes: double, single, none, backslash-escaped, backtick | `quotechar`, `escapechar`, `quoting = "none"` | `row 8: unterminated quote` (the csv module error, converted to row and column) | F-quote_all_csv, F-14.5 | ◐ |
| 14.6 | Whitespace: leading, trailing, internal runs, tabs, NBSP, zero-width | Text fields keep content; enum, number and date parsing first applies NFC, NBSP→space, zero-width removal and trim. IDs: Axis 7.7. Header rules: Axis 1.8. | — | F-14.6 | ✗ |
| 14.7 | NFD versus NFC | NFC at ingest for enums, metrics and headers. Free text is NFC-normalized too, with no effect on decisions. | — | F-14.7 | ✗ |
| 14.8 | Embedded newlines, quotes, or delimiters inside text | Standard CSV quoting. | — | F-14.8 | ✅ untested |
| 14.9 | A file that won't decode as declared | Stop, naming the file and byte offset. | Message in 14.2 | negative fuzz | ✗ |
| 14.10 *(added)* | Text that looks like an instruction (prompt injection in a question sent to the narrator) | Narration sees only the factual draft, not raw question text, and the number guard applies. Flagged in the security notes. | — | unit | ✅ |
| 14.11 *(added)* | CSV formula injection in the output (`=HYPERLINK(…)` inside a copied ad line) | `output.escape_formulas = true` prefixes cells starting with `= + - @` with `'`. Off by default, to keep the bytes exact. | — | F-14.11 | ✗ |

---

## Axis 15: Hierarchical and aggregated data

**December:** flat tables, one row per entity, no aggregates.

| # | Hidden form | Correct handling | Failure when it can't be handled | Test | Today |
| --- | --- | --- | --- | --- | --- |
| 15.1 | A parent row followed by child rows (a scope row, then its ads) | `[entities.delivery.hierarchy] parent_marker = {column = "level", value = "scope"}`, with the children inheriting the declared parent fields. | `row 14 is a child but no parent row precedes it` | F-15.1 | ✗ |
| 15.2 | Aggregate rows mixed with detail rows (a campaign total alongside per-scope rows) | `aggregate_marker` declared. Aggregates are separated out, never counted as detail, and used only for checks. | — | F-15.2 | ✗ (today a total row would be double-counted silently if its IDs were valid) |
| 15.3 | A `hierarchy_depth` or indent column | Same as 15.1, with `depth_column`. | `depth jumps from 1 to 3 at row 9` | F-15.3 | ✗ |
| 15.4 | Parent totals must equal the sum of their children | `[[checks]] kind = "sum_matches", parent, child, field, tolerance` | `campaign_02 spend total 1,240.00 ≠ sum of scopes 1,238.50 (tolerance 0.01)` | F-15.4 | ✗ |

---

## Axes added beyond your list

### Axis 16: Duplicates, revisions and corrections

| # | Hidden form | Correct handling | Failure when it can't be handled | Test | Today |
| --- | --- | --- | --- | --- | --- |
| 16.1 | The same ID twice with identical rows | Refused as a duplicate, unless `dedupe = "identical"` is declared. | `duplicate id 'x' (rows 4 and 9)` | F-16.1 | ✅ refuse |
| 16.2 | Revisions (same ID, a later version column) | `version_column` declared. The latest version visible at the cutoff wins. | — | F-16.2 | ✗ |
| 16.3 | Retractions or corrections (`is_correction = 1` rows) | Declared marker. The correction replaces its target. | `correction row 7 targets unknown report 'r_99'` | F-16.3 | ✗ |

### Axis 17: Value ranges and cross-field consistency

| # | Hidden form | Correct handling | Failure when it can't be handled | Test | Today |
| --- | --- | --- | --- | --- | --- |
| 17.1 | Negative spend, a negative count, or end_ms < start_ms | Schema `min` and `max`, plus declared cross-field rules. | `segment row 3: end_ms 1000 < start_ms 2000` | F-17.1 | ◐ |
| 17.2 | An ad's campaign differs from the request's campaign in its own scope | Kept as a blocker (not a client ad of this campaign). Counted and reported as a warning in the trace. | — | existing | ✅ |
| 17.3 | A scope belonging to a request that doesn't exist | Allowed: samples share the store. Reported in the trace. | — | existing | ✅ |

### Axis 18: Free-text phrasing (questions, limit reasons, comparison prose)

| # | Hidden form | Correct handling | Failure when it can't be handled | Test | Today |
| --- | --- | --- | --- | --- | --- |
| 18.1 | New phrasing of test prices, indivisible bookings or unit values | Only via `[patterns]`. An unmatched phrase means the term is unknown: the feasibility field is omitted, and the trace records "no pattern matched". **Never** a stop, because absence is legitimate. | — | F-18.1 | ◐ the trace note is missing |
| 18.2 | Question in another language | Same as 18.1: language-specific patterns go in config. | — | F-18.2 | ✅ by design |

### Axis 19: Documents (briefs and media)

| # | Hidden form | Correct handling | Failure when it can't be handled | Test | Today |
| --- | --- | --- | --- | --- | --- |
| 19.1 | Briefs as JSON, HTML, or a CSV column instead of markdown files | Brief is an ordinary entity with `id` and `text` bound by any adapter. `id_pattern` applies only to the `markdown_dir` kind. | — | F-19.1 | ◐ brief is special-cased to `markdown_dir` |
| 19.2 | Media paths that are absolute, contain `..`, or are URLs | Never opened by the decision path. If opened, they are confined to `media_root`. | `media path escapes media_root` | F-19.2 | ✅ (never opened) |

### Axis 20: Degenerate datasets

| # | Hidden form | Correct handling | Failure when it can't be handled | Test | Today |
| --- | --- | --- | --- | --- | --- |
| 20.1 | Zero requests | Stop: an empty request source. | `request: source is empty` | unit | ✅ |
| 20.2 | A request with no scopes, no deliveries, or all results pending | Hold the budget and propose a test. The trace explains. | — | F-20.2 | ✅ |
| 20.3 | Every candidate tied | Source order. | — | F-20.3 | ✅ |

### Axis 21: Config and schema versioning

| # | Hidden form | Correct handling | Failure when it can't be handled | Test | Today |
| --- | --- | --- | --- | --- | --- |
| 21.1 | Config written for an older schema | `schema_version` required in config and matched against the schema. | `config targets schema_version 1; this agent implements 2 (see docs/SCHEMA.md changelog)` | unit | ✗ |

### Axis 22: Source-order stability

| # | Hidden form | Correct handling | Failure when it can't be handled | Test | Today |
| --- | --- | --- | --- | --- | --- |
| 22.1 | Rows shuffled between deliveries of the same data | Source order is the declared tie-break, so ties may resolve differently. Non-tied decisions must not change. | — | F-22.1 (asserts identical output on all non-tied cases, and lists the tied ones) | ✗ |
| 22.2 | SQLite without a stable rowid order (views, `WITHOUT ROWID`) | `order_by` column required in config for such sources. | `source 'v_deliveries' is a view; set entities.delivery.order_by` | F-22.2 | ✗ |

---

## Summary: fuzz plan and gaps

| Axis | Existing variants | Planned new variants | Main gaps to build |
| --- | --- | --- | --- |
| 1 Naming and structure | 5 | 9 | header_strip, header_rows, config-supplied header, duplicate headers, unpivot, NFC headers |
| 2 Collapsed cells | 0 | 10 | `cell_formats` with explode (json, list, kv, csv_list, parallel lists, nested entity) |
| 3 Spread across files | 4 | 6 | multi-part entities, link tables, globs and shards, gzip/zip/xlsx, file-and-row ordered messages |
| 4 Units | 4 | 9 | millions, micros, unix and excel dates, ISO durations, FX table, unit column, locale digits, ambiguity check, "did you mean" |
| 5 Booleans and enums | 4 | 7 | presence booleans, `excluded` status, input comparison status, NFC/NBSP, row and column in unmapped-word messages |
| 6 Metrics | 1 | 6 | `ratio` with direction, derived metrics, range checks, pre-computed rates with weight, name-mismatch stop |
| 7 IDs | 1 | 5 | `id_strip` explicit (remove the silent strip), leading zeros, URLs, case hint |
| 8 Missing and sentinels | 0 | 5 | `[missing]` sentinel tables, per-field `on_null` in the schema |
| 9 Time | 2 | 5 | relative cutoff, fiscal quarters, period ranges and labels, default_tz, deadline check |
| 10 Comparisons | 0 | 6 | n-arm and arm-name tests, stats fields, single-arm stop |
| 11 Constraints | 0 | 8 | the `[[constraints]]` registry, planner and validator enforcement, unknown-kind stop |
| 12 Output shape | 0 | 6 | output emitter registry (json, jsonl, sqlite), granularity, rationale mode |
| 13 Scale | 0 | 3 perf tests | batching, progress, memory guard, narration cap |
| 14 Encoding | 3 | 9 | decode errors as contract messages, BOM hint, CR, pipe, `\x1f`, fixed width, NFC, NBSP, formula escape |
| 15 Hierarchy and aggregates | 0 | 4 | parent and aggregate markers, sum checks |
| 16–22 Added axes | 1 | 10 | revisions, corrections, cross-field rules, brief as an ordinary entity, schema_version, shuffle test, view ordering |
| **Total** | **26** | **≥ 118** (positive and negative) | |

Every planned variant gets an expected outcome before it is written: **(a)** identical after decoding, or **(b)** a stop whose expected message substring is part of the test.

---

## Open questions for you before any code

1. **Scope of build.** Some items are large and change the agent's input model: Axes 2, 3.1–3.3, 11, 12 and 15. Together they are roughly a second refactor of the size of the last one. I propose building in this order: 8, 14, 1, 4, 5, 6, 7, 9, 10, 2, 3, 11, 12, 15, 13. That puts the cheap "silent wrong output" fixes first (the ✗/◐ items marked *silently*). Shall I do all of it, or stop at a line you choose?
2. **The output shape (Axis 12) is fixed by the contest's published contract.** Building JSONL, SQLite and per-allocation output adds tested machinery that the scored run never uses. Do you want it anyway?
3. **"Did you mean" hints** are generated from the failing value (for example, both decimal readings of `12,34`). They are suggestions in the message only and never applied. Is that the line you want?
4. **ID whitespace (7.7).** Today the `id` type trims whitespace silently, which contradicts "IDs are opaque". I propose making trimming opt-in (`id_strip`). This does not change the December run.
5. **Scale target (13).** The proposal is 5,000 requests in under 60 s and 50,000 under 5 minutes, with the evidence store kept in memory and a declared memory guard. Full streaming of every table would be a much larger change. Is the guard acceptable?
6. **Upload.** Uploading to HackerRank publishes the submission. Uploading needs either the HackerRank Orchestrate MCP connection (not present in this session's tool list) or you uploading manually from the challenge page. I'll build the three files. Please confirm the upload route when we get there; I won't send anything without that confirmation.
