# Hardcoded assumptions audit (Step 1)

This audit lists every place where `code/agent` or `code/evaluate` bakes in a specific word, column name, file path, unit, status string, operator or value format. It also lists every place that assumes a column exists or falls back to a default. Line numbers refer to the code as of this audit. No code has been changed yet.

**Categories**

| Code | Meaning |
| --- | --- |
| **R** | Raw-input vocabulary: a word or value expected inside the data. |
| **S** | Schema: a column, field, table or file expected to exist. |
| **U** | Unit: an assumed unit or scale. |
| **P** | Parse format: an assumed value format (dates, numbers, booleans). |
| **F** | Fallback or guess: a silent default, or inference when something is missing. |
| **I** | Meaning inferred from an ID's prefix or number. |
| **O** | Output contract: an output key, unit word or status word the code writes. |
| **T** | Prose template: wording only; no effect on decisions. |

**Planned disposition**

| Code | What happens to the item |
| --- | --- |
| **→config** | Moves to the config or schema. The code reads it and stops if it is missing. |
| **→enum** | Becomes an internal enum. It is never compared with raw data; raw words are mapped to it at ingest. |
| **→remove** | Deleted, because it is a guess. |
| **→narration** | Moves behind the narration switch (Step 9). |

---

## 1. Field and column bindings

| # | Where | Assumption | Cat | Disposition |
| --- | --- | --- | --- | --- |
| 1.1 | `normalize.py:47-133` `ENTITY_FIELDS` | ~75 logical fields across 9 entities, each with a hand-written synonym list such as `"caseid"`, `"asof"`, `"budgetusd"`, `"spendusd"`, `"scopeid"`, `"reportid"`, `"playbacksatstart"`. | S, F | Field list → `schema.json`; synonym lists → **remove** (see D1) |
| 1.2 | `normalize.py:146-201` `discover_columns` | Binds a column by name similarity when the config doesn't. Prefix/suffix match is accepted for synonyms of 5+ characters. The field's own logical name is the last-resort synonym. | F | → **remove** at runtime (D1) |
| 1.3 | `normalize.py:142-154` `_type_ok` | Accepts a candidate column if at least 90% of the first 50 non-null values parse as the expected type. **This is statistical auto-detection.** | F | → **remove** |
| 1.4 | `normalize.py:47-133` `required` flags | Which fields are required is fixed in code; for example, request `question` and `deadline` are optional. | S | → schema |
| 1.5 | `normalize.py:260` | Any column not bound becomes `_extra`, which scope labels use. | S | Keep; scope label fields → config (already `label_fields`) |
| 1.6 | `normalize.py:306` | Only an empty **request** source is an error; any other empty table is accepted silently. | F | → schema flag `allow_empty` per entity |
| 1.7 | `normalize.py:274-291` `_brief_rows` | Briefs must be a markdown directory with a regex `id_pattern`; returns fields `file`/`text`. | S | Brief adapter + config binding (already config); fail if `id_pattern` is missing (already does) |
| 1.8 | `model.py` dataclasses | The internal model is fixed: Request, Ad, Scope, Delivery, Outcome, Secondary, AdLimit, ComparisonArm, Segment. | S | Keep as the internal form; schema documents it |
| 1.9 | `normalize.py:331` | A request with a null `id` is skipped after its error is recorded. | F | Keep as an error (the run already aborts) |

## 2. Raw vocabulary inside the data

| # | Where | Assumption | Cat | Disposition |
| --- | --- | --- | --- | --- |
| 2.1 | `normalize.py:315` | Client-ad source values default to `["campaign","client","own"]` when config omits them. | R, F | → config, **required**, no default |
| 2.2 | `normalize.py:316` | Outcome-stage value defaults to `["outcome"]`. | R, F | → config, required |
| 2.3 | `normalize.py:326` | Objectives must map to exactly `minimize_cost_per_outcome`/`maximize_outcomes`/`maximize_net_value`. | R | → `metrics` section with a **kind** per metric (Step 3) |
| 2.4 | `normalize.py:325` | An unmapped objective falls back to its raw label, which then fails. | F | → explicit "unclassified metric: X" error |
| 2.5 | `normalize.py:328-330` | Operators accepted only as the literal symbols `<=`, `>=`, `<`, `>`; `≤`, "at most", "no more than" fail. | R | → operator alias map in config → enum `LE/GE/LT/GT` |
| 2.6 | `normalize.py:210-211` | Booleans accepted only from the fixed sets `{1,true,yes,y,t}` / `{0,false,no,n,f}`. `eligible`/`ineligible` fail. | R, P | → boolean alias map in config (defaults listed in schema, overridable), → enum |
| 2.7 | `retrieve.py:62-90` | Status is **derived structurally**: a null count, or `settles_on > cutoff`, means pending; no snapshot means unavailable; a zero denominator means unavailable. Nothing maps a raw status word, because today's data has no status column. | R | Keep the structural rule, but declare it in config (`status_rule`); add an optional status-word column with a word → enum map |
| 2.8 | `metrics.py:11,33-46,61-67`; `reason.py:120-124`; `retrieve.py:70-90`; `validate.py:56-58`; `compare.py:120,173` | Internal status strings `"confirmed"`, `"pending"`, `"unavailable"`, `"analyzed"`, `"proposed"` are used as both internal state and output words. | O | → internal **enum**; output words → output contract in config |
| 2.9 | `config.toml [patterns] exclude_definition` | Measurement definitions matching phrases such as "placeholder" or "still open" are excluded. | R | Already config ✔ |
| 2.10 | `config.toml [patterns] inactive_limit`, `indivisible_block`, `unit_value_terms` | Cap kinds are read from **free-text limit reasons** using regexes. | R | Cap kind → explicit cap-type model (Step 4 / §4 below); regexes stay as config-declared extractors |
| 2.11 | `question.py:13-16` | English number words (`zero`…`ten`) and English month names are fixed in code. | R, P | → config (`number_words`, `month_names`) |
| 2.12 | `question.py:47-56` | Dates in questions must be ISO or "Month D". The year is inferred by rolling forward when more than 180 days in the past. | P, F | → config date formats; the year rule → config `year_inference` (explicit) |
| 2.13 | `config.toml [patterns]` test terms | Regexes for per-arm price, fee, sample size and review days. | R | Already config ✔ |
| 2.14 | `question.py:104` | Without named groups, unit-value patterns use positional groups (1 = value, 2 = ad). | F | → require named groups `value`/`ad`; fail otherwise |
| 2.15 | `compare.py:47-62` | Comparison prose parsed by config regexes; falls back to `"full ad (arms differ…)"` and an empty held-fixed list. | F, T | Fallback is honest (no isolation claimed); wording → narration |
| 2.16 | `compare.py:106-108` | Isolation is judged by matching words `audience/placement/offer` (from config) in the held-fixed text. | R | Already config ✔ |

## 3. Units and scales

| # | Where | Assumption | Cat | Disposition |
| --- | --- | --- | --- | --- |
| 3.1 | `normalize.py:220-223` | Numbers strip `$` and `,`. This assumes USD and comma thousands separators, so a decimal comma ("1,5") is misread. | U, P | → per-column `unit` and `number_format` in schema/config; `$` is not stripped silently |
| 3.2 | budget, spend, scope cap, ad-limit cap, outcome value, incentive cost | All assumed to be **USD in whole units**; cents would be read as 100× too large. | U | → per-column unit (`USD`, `USD_cents`, …) with converters in one place |
| 3.3 | `secondary_limit` | Assumed to be a **percent** (e.g. `10` = 10%); basis points or fractions (0.10) would be wrong. | U | → declared unit (`percent`, `fraction`, `basis_points`) |
| 3.4 | `metrics.py:35`, `checks.py:66` | Secondary rate = `100 × numerator / denominator`, i.e. computed in percent from counts. | U | Keep the computation; the internal unit is percent; the limit is converted to the same unit |
| 3.5 | `segment start_ms/end_ms` (`compare.py:33-34`) | Assumed to be milliseconds. | U | → declared unit (`ms`/`s`) |
| 3.6 | `secondary.window`, `review_days` | Assumed to be days. | U | → declared unit |
| 3.7 | `compare.py:139` | Segment engagement is CTA clicks per 100 playbacks. | U, T | Keep internal; label → narration |
| 3.8 | `reason.py:106-108` | When an ad limit gives only `capacity` (units), it is converted to dollars as capacity × cost per outcome. | F | → **remove** the inference; capacity-only caps become their own cap type, or an error unless config declares a conversion |
| 3.9 | `metrics.py:10` `UNITS` | Output unit words `"USD"`, `"count"`, `"percent"` are tied to objective names. | O | → derived from metric **kind**; output words → output contract |

## 4. Caps and eligibility

| # | Where | Assumption | Cat | Disposition |
| --- | --- | --- | --- | --- |
| 4.1 | `reason.py:103`; `reason.py:142-145` | Scope `max_spend = None` silently means **no cap**. | F | → explicit cap type `UNCAPPED` only when config says null means uncapped; otherwise error |
| 4.2 | `reason.py:128-129` | `cap <= 0` means "no spend room". | — | → cap type `ZERO` |
| 4.3 | `reason.py:111-115`; `allocate` | An indivisible block is detected by regex on the limit reason; the allocation is all or nothing. | R | → cap type `INDIVISIBLE(amount)`, sourced from a config-declared column or extractor |
| 4.4 | `retrieve.py:93-109` | The active ad limit is the latest by `(effective_on, reported_on)`; ties take the minimum; reasons matching `inactive_limit` are dropped. | R | Keep the rule; document in schema; tie policy → config |
| 4.5 | `Scope.eligible = None` | A null eligibility is treated as **not eligible**, because it is falsy. | F | → explicit: null means peer/benchmark scope only if config says so; otherwise error |
| 4.6 | `validate.py` | The validator checks numeric caps but has no notion of cap **type**. | — | Validator enforces each cap type (Step 4) |
| 4.7 | `allocate` `math.floor` | Allocations are in whole dollars, rounded down. | U | → config `allocation_granularity` (e.g. 1 USD) |

## 5. Primary and secondary metric logic

| # | Where | Assumption | Cat | Disposition |
| --- | --- | --- | --- | --- |
| 5.1 | `metrics.py:87-99`; `compare.py:86,111,169-171`; `reason.py:98,107`; `validate.py` (direction); `checks.py:82-84,207,233` | **Branches on objective names** (`== "minimize_cost_per_outcome"` etc.), in about 12 places. | R | → metric **kind** (`cost`, `count`, `value`) with direction from kind (Step 3) |
| 5.2 | `normalize.py:59` | The secondary metric name is accepted as any string; no classification. | F | → must appear in `metrics` with kind `rate` and a unit; unclassified → stop |
| 5.3 | `metrics.py:79` | The operator is applied through a literal dict `{"<=": …}`. | R | → operator enum |
| 5.4 | `metrics.py:97` | Net value = outcomes × (unit value − incentive) − spend. A missing incentive is silently treated as 0. | F | Formula → `value` kind definition; missing incentive allowed only if schema marks it optional with default 0 explicitly |
| 5.5 | `normalize.py:335,339` | **Budget `None → 0.0`, secondary limit `None → 0.0`.** A missing limit would silently become 0%. | F | → **remove**: both are required, so stop |
| 5.6 | `normalize.py:355` | Delivery spend `None → 0.0`. | F | → required, or explicit config default |
| 5.7 | `metrics.py:61,66-67` | `count or 0` / `numerator or 0` inside already-confirmed sums. | F | Unreachable for null; tighten to assert |

## 6. Files, paths and formats

| # | Where | Assumption | Cat | Disposition |
| --- | --- | --- | --- | --- |
| 6.1 | `cli.py:21` | The default config is `code/configs/default.toml`. | S | Keep as CLI default only (overridable) |
| 6.2 | `config.py:94,136,148-151` | Defaults for `data_root="."`, output `output.csv`, `traces`, `evaluation`, `cache`. | F | → required config keys; no defaults |
| 6.3 | `config.py:153` | Narrator defaults to `"template"`. | F | → required `narration.enabled` switch (Step 9) |
| 6.4 | `cli.py:29`, `cli.py:53` | File names `groq_narration.json` and `run_usage.json`. | S | → config |
| 6.5 | `emit.py:72` | Trace file name is `<request_id>.json`. An ID containing `/` or `:` would break it. | I | → sanitized file name plus an index file mapping file name to ID |
| 6.6 | `ingest/__init__.py` `READERS` | Readers for csv, sqlite, json, http(offline), markdown_dir. **No Parquet or JSON-lines reader.** Registering a new format means editing this dict. | S | → adapter registry with self-registering modules; add Parquet and NDJSON |
| 6.7 | `csv_source.py:19` | CSV: UTF-8 with an optional BOM, delimiter `,` unless `options.delimiter`; no quote-character option. | P | → config options (delimiter, quotechar, encoding); CRLF is handled by the csv module (to be verified in fuzz) |
| 6.8 | `sqlite_source.py:20-23` | When no table is named, the database must contain exactly one table. | F | Keep (explicit error); schema says `table` is required when there are several |
| 6.9 | `json_source.py:17-24` | A JSON object without a table key falls back to the key `"rows"`, or to the only list-valued key. | F | → require `table` for object-shaped JSON |
| 6.10 | `markdown_source.py` | Briefs are `*.md` files only. | S | → config `glob` |
| 6.11 | `config.toml entities.ad.media_root` | Declared but **unused**: media paths are never resolved or checked. | S | Either use it (check files exist) or drop it |

## 7. IDs

| # | Where | Assumption | Cat | Disposition |
| --- | --- | --- | --- | --- |
| 7.1 | `model.py:12-19` `natural_key` (30 uses) | **Parses numbers out of IDs** for sorting, so `ad_2` < `ad_10`. This is also the **tie-break in allocation ranking** (`reason.py:137`) and in comparison winner choice (`compare.py:112`), so an ID's number can influence a decision. | I | → opaque ordering (D2) |
| 7.2 | `checks.py`, `validate.py` | Citation checks look IDs up in the store; no prefix logic. | — | ✔ already opaque |
| 7.3 | `tools/synth.py` tests | Test helper parses `request_N`. | I | Test-only; fix with opaque ordering |
| 7.4 | `store.known_ids()` | Assumes IDs are unique across entity types; a collision (outcome and secondary reports both `r_1`) would be ambiguous. | F | → startup check: cross-entity ID collisions are an error, or citations become (entity, id) |

## 8. Output contract

| # | Where | Assumption | Cat | Disposition |
| --- | --- | --- | --- | --- |
| 8.1 | `config.toml [[output.columns]]` | Header names and order. | O | Already config ✔ |
| 8.2 | `reason.py:162-172,217`; `compare.py:91-95,120-123,173-195`; `emit.py:13` | JSON keys: `ad_variant_id`, `scope.scope_id`, `allocation_usd`, `primary{name,value,unit,status}`, `secondary{…operator,limit,meets_limit}`, `spend_usd`, `qualifying_outcomes`, `comparison_id`, `arms`, `varied`, `held_fixed`, `finding`, `decision_rule`, `estimated_cost_usd`, `available_for_test_usd`, `fits_budget`, `fits_deadline`, `source_id`, `detail`, … | O | → output contract section (key names, status words, unit words); internal plan stays typed |
| 8.3 | `reason.py:165-169` | Output operator is the raw request operator string. | O | → enum → configured output spelling |
| 8.4 | `emit.py:21-28` | Floats rounded to 2 decimal places; integral floats written as ints. | P | → config `decimals` |
| 8.5 | `evaluate/checks.py:125,154,162-164,220-273` | The evaluator reads output JSON by the same literal keys. | O | → reads the output contract from config |

## 9. Coupling between modules

| # | Where | Assumption | Disposition |
| --- | --- | --- | --- |
| 9.1 | `checks.py:130` | The evaluator checks for the exact trace step text `"retrieved brief=yes"`. | → structured trace fields (`trace.retrieval.brief_found = true`) |
| 9.2 | `reason.py:264` | Blocked candidates are detected by **string prefix** of blocker text (`"secondary pending"`). | → blocker enum |
| 9.3 | `checks.py:66,75,82-84` | The evaluator duplicates operator and objective literals. | → shared enums and config (computation stays independent) |

## 10. Prose (no decision impact)

These items only affect wording:
- rationale sentences (`reason.py:279-291`);
- finding text (`compare.py:96-118`);
- proposed-test arm labels, `"opening scene"`, `"copy line"` and held-fixed words (`compare.py:153-175`);
- creative recommendation text (`reason.py:243-260`);
- `fmt_primary`.

**Disposition: → narration.** Decisions must be identical with narration on or off (Step 9). The current proposed-test labels feed `comparisons_json`, so they are output content rather than decisions; they move behind the narration layer as templates in config.

## 11. Already config-driven (no change needed)

- Entity sources (kind, path, table).
- Measurement-definition exclusions, test-term extractors, creative and test triggers, comparison prose parsing, isolation words.
- Scope label fields, objective label map, output header.
- Narrator model, params and pricing.

---

## Decisions I need from you before Step 2

**D1. Heuristic column discovery.** Your rules say "do not guess, do not auto-detect by statistics". The current runtime does both (§1.2, §1.3). This is why the kickoff config has zero column bindings today. My plan:
- remove discovery from the runtime, so every field must be bound in config;
- keep it only as an offline helper, `python code/main.py suggest-config`, that **prints** a draft binding block for a human to review;
- not consult it at runtime.

Is that acceptable?

**D2. Ordering and tie-breaks by ID number (§7.1).** For opaque IDs, ties would break by plain string order (`ad_10` < `ad_2`) or by source row order. I propose **source row order**: deterministic, and it carries no meaning from the ID.
- **Risk:** a tie-break change can move a submitted allocation.
- **Mitigation:** I will rerun the 37 samples and diff all 500 decisions before and after, and report every case that changes.

**D3. Schema file format.** Step 7 allows YAML or JSON. The runtime is stdlib-only and YAML needs PyYAML, so I propose **`code/config/schema.json`**. The binding config stays TOML.

**D4. Parquet adapter dependency.** Parquet can't be read with the standard library. I propose `pyarrow` as an **optional, pinned** extra, used only by `parquet_adapter.py` and its tests. The core still runs without it, and the Parquet tests skip with a clear message if it isn't installed.
- **Check needed:** whether a pyarrow wheel exists for the Python 3.14 here. If not, the Parquet proof runs in a 3.11 or 3.12 virtual environment, or the adapter falls back to an error saying it needs pyarrow.

**D5. Status words.** Today's data has no status column (§2.7), so "confirmed/pending" is derived from a null count and the settle date. I'll make that rule explicit in config (`status_rule = "null_count_or_future_settle_is_pending"`). I'll also support a declared status-word column, with word → status mapping, for datasets that have one. An unmapped word stops the run.

**D6. Free-text extractors.** You said not to make the agent understand free-form language. The existing regex extractors for test prices, indivisible blocks and per-ad values in question or limit text are narrow and config-declared. I'll keep them as config, and add a startup check that each pattern compiles and has the required named groups. The alternative is dropping them, but then the "test cost vs budget" and "indivisible booking" behaviour would need structured columns that today's data doesn't have.

**D7. Submitted artifacts.** This refactor will change code, so `output.csv`, the traces, `evaluation.md`, `usage_report.md` and `code.zip` must all be regenerated afterwards. If rationale drafts change, the Groq cache misses and the narration needs a new paid run (roughly $0.05). Alternatively, the submission switches to narration off. Which do you prefer for the final submission?

---

## Outcome of Steps 2–9 (resolution status)

Every item above was resolved as planned. Your decisions were:
- D1: offline helper only;
- D2: source row order;
- D3: `schema.json`;
- D4: optional pinned pyarrow;
- D5: status rule plus an optional status column;
- D6: regex extractors kept as checked config;
- D7: a new Groq run.

| Section | Resolution |
| --- | --- |
| §1 Field bindings | Runtime discovery is deleted (`normalize.py` removed). Every schema field is bound in `config/default.toml` or listed under `absent`. The synonym guesser survives only as `tools/suggest_config.py`, which prints a draft and is never read at runtime. |
| §2 Raw vocabulary | `[vocab.boolean/operators/ad_source/stage/status]` map raw words to enums at ingest. An unmapped word stops the run and names the word. |
| §3 Units | `[entities.X.units]` is required for every money, rate and duration field. Values convert to internal USD and percent, and back on output via `output.money_unit` / `output.rate_unit`. Amounts in reason prose declare their own unit. |
| §4 Caps and eligibility | Typed `Cap` kinds (amount, zero, indivisible, uncapped, inactive), each enforced by the validator and the evaluator. Null scope cap → `caps.null_policy.scope`. Null eligibility on a request's scope is a contract error. Capacity × cost inference was removed. |
| §5 Metric logic | `[metrics]` classifies every name. Objective-name branches were replaced by `MetricKind` in metrics, compare, reason, validate and the evaluator. Budget and limit defaults (None → 0) are gone: the fields are non-nullable and checked. |
| §6 Files and formats | Paths, delimiters, quote chars, encodings, globs, tables and date formats are all config. The adapters self-register; Parquet and NDJSON were added. |
| §7 IDs | `natural_key` was deleted. Every order and tie-break is source order; cross-entity ID collisions are a contract error. Trace file names are `NNNN_<safe id>.json`, and the evaluator indexes traces by their `request_id` field. |
| §8 Output contract | `[output.keys]`, status, operator and unit words, money and rate units, and `run.decimals`, with `emit.decode_row` as the exact inverse. |
| §9 Coupling | The trace carries structured `brief_found` and `scopes` fields. Blockers are an enum. The evaluator uses the shared enums but its own operator and cap rules. |
| §10 Prose | `--narration on/off` (`narration.enabled`). A test proves every non-rationale field is identical across the switch. |

The fuzz variants exposed two hidden assumptions, both fixed in code:
- reason-prose amounts were read in the column's unit;
- `\w+` assumed an ID shape.

See [GENERALIZATION_V2.md](GENERALIZATION_V2.md). The decision changes caused by D2 are listed in [REGRESSION_V2.md](REGRESSION_V2.md).
