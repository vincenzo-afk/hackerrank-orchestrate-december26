# ARCHITECTURE (v2: config is the contract)

Implements [CONTRACT.md](CONTRACT.md).
- **Runtime:** pure Python 3.11 or later, standard library only (`sqlite3`, `csv`, `json`, `re`, `dataclasses`, `tomllib`).
- **Optional dependencies:** `pyarrow==26.0.1` for the Parquet adapter; `pytest==9.1.1` for tests.
- **Model use:** narration of the `rationale` text only.

v1 discovered columns by synonyms and sample statistics, and broke ties by the digits inside IDs. v2 removes every guess:
- the schema (`code/config/schema.json`) declares every field;
- the config binds every field, declares every unit and raw word, and classifies every metric;
- a startup check stops the run with one message listing every problem.

[HARDCODED_ASSUMPTIONS.md](HARDCODED_ASSUMPTIONS.md) is the audit that drove this change. [SCHEMA.md](SCHEMA.md) is generated from the schema.

---

## 1. Module layout (`code/`)

```text
code/
├── main.py                    # python code/main.py [run|check] → agent.cli.main()
├── config/
│   ├── schema.json            # SOURCE OF TRUTH: fields, types, units, enums, config sections, output keys
│   └── default.toml           # the December dataset's contract
├── agent/
│   ├── schema.py              # schema.json accessors
│   ├── config.py              # strict loader; one ConfigError listing every missing/invalid key
│   ├── vocab.py               # enums (MetricKind, Op, Status, CapKind), Cap, word maps, number/date/unit/cap parsers
│   ├── ingest/                # self-registering adapters: csv, sqlite, json, ndjson, parquet, http(offline), markdown_dir
│   ├── contract.py            # startup contract check + normalization → Store; one ContractError listing every problem
│   ├── model.py               # frozen records, each carrying its source `order`; Store indexes in source order
│   ├── context.py             # RunContext: patterns, status rules, output operator words, allocation step
│   ├── retrieve.py            # cutoff filter (only here), status rules, active limits by cap kind
│   ├── metrics.py             # pooling; primary value by MetricKind; Op-based limit test
│   ├── question.py            # config regexes over free text ({ad_id} placeholder; number words and months from config)
│   ├── compare.py             # completed-comparison analysis; proposed-test design
│   ├── reason.py              # candidates, Blocker enum, cap-kind-aware allocation, plan assembly (internal form)
│   ├── validate.py            # hard constraints incl. every cap kind; raises PlanViolation
│   ├── emit.py                # output contract Codec (keys, words, units, decimals) + its inverse decode_row
│   ├── narrate.py             # Groq narrator with number guard and prompt-hash cache
│   ├── logtxt.py, cli.py
├── evaluate/                  # independent checks over decoded output; reports
├── tools/                     # synth, generalize, variants, fuzz_report, suggest_config, gen_schema_doc, tomlw, package
└── tests/, tests/fuzz/
```

## 2. Data flow and contracts

| Step | Input | Output | Fails with |
| --- | --- | --- | --- |
| `load_config` | TOML + `schema.json` | `Config` (bindings, units, vocab, status rules, metrics, caps, patterns, narration, output contract) | `ConfigError`, listing every missing or invalid key (`missing config: run.decimals`) |
| `read_source` | entity kind, location, options | raw rows with physical names, in source order | `SourceError` (unknown kind, missing option, unreadable file, real network URL) |
| `contract.build_store` | `Config` + raw rows | `Store` of typed records in internal units (USD, percent, days, ms), internal enum words and typed `Cap`s | `ContractError`, listing every problem: missing columns, unparseable values (row, column, value), unmapped words, unclassified metrics, duplicates, broken references, cross-entity ID collisions |
| `retrieve` → `reason` / `compare` | `Store`, request | `Plan` in internal form (internal keys, enum values, internal units) | — |
| `validate.enforce` | plans | — | `PlanViolation` (exit 3); nothing is written |
| `emit.render_csv` | plans + output contract | CSV in the configured output form | `OutputContractError` if an internal key has no mapping |
| evaluator | CSV → `decode_row` → internal form | independent verdicts | — |

## 3. Normalization rules (all from config)

| Kind | Rule |
| --- | --- |
| Units | Each money, rate or duration field declares its unit (`[entities.X.units]`). Values convert to the internal unit at ingest and back to `output.money_unit` / `output.rate_unit` at emit. Amounts inside ad-limit reason prose declare their own unit on the pattern. |
| Booleans, operators, ad source, stage, status | Raw words map through `[vocab.*]` to internal enums. An unmapped word stops the run and names the word and the table to add it to. |
| Metrics | Every objective and secondary metric name must appear in `[metrics]` with a kind (`cost`, `count`, `value`, `rate`). Ranking direction comes from the kind, never from the name. |
| Caps | A number becomes `amount`, or `zero` when it is 0. Text becomes `uncapped`, `zero`, `indivisible` or `amount` via `caps.text_patterns`. An empty cap follows `caps.null_policy`. A matching limit reason may retype the cap to `inactive` or `indivisible`. An unrecognized cap stops the run. |
| Status | A declared status word wins. Otherwise `[status_rule]` decides: null value, future settle date, no snapshot, zero denominator, or every snapshot excluded. |
| Dates | Parsed with `[dates].formats` (`iso8601` or strptime patterns). Datetimes with an offset are converted to UTC first. |
| IDs | Opaque strings, compared only for equality; free-text patterns use `{ad_id}` instead of assuming an ID shape. Every ordering and tie-break uses source order. |

## 4. Decision algorithm (reason / compare)

1. Candidates are (own scope × ad) pairs with at least one visible delivery, in source order.
2. Outcome snapshots whose measurement definition matches `patterns.exclude_definition` are excluded and cited.
3. Primary value by kind:
   - cost: spend ÷ outcomes, lower is better;
   - count: outcomes, ranked by outcomes per $;
   - value: outcomes × (unit value − incentive) − spend, ranked per $.

   The secondary metric is 100 × numerator ÷ denominator, tested with `Op.holds`, where equality passes for `le` and `ge`.
4. Blockers are a typed enum: ineligible scope, not a client ad, outcome pending or unavailable, primary undefined, secondary pending, unavailable or missing the limit, no spend room.
5. Allocation is greedy by rank (ties broken by ad, then scope source order), in `run.allocation_step` increments:
   - room = min(budget left, scope cap room left, every active limit's room);
   - an indivisible cap receives exactly its amount or nothing;
   - a zero cap receives nothing.
6. Completed comparisons are analyzed (element credit only when every `isolation_required` word is held fixed).
7. A test is proposed when budget is held, the question asks for one, or a later video segment out-engages the opening. Its feasibility is costed against `budget − allocated`.

## 5. Determinism

- No randomness.
- Plans are produced in request source order, and every index list is in source order.
- Floats are rounded to `run.decimals`; JSON is compact; the CSV is UTF-8 with LF line endings; no timestamps in outputs.
- The narration cache keeps exactly the responses a run used.
- The evaluator checks a SHA-256 match across two reruns.
- A test proves that narration on and off yield plans identical in every field except `rationale`.

## 6. Extensibility

| To add | What it takes |
| --- | --- |
| A source format | One file in `agent/ingest/` decorated with `@register("kind")`, picked up automatically. Parquet and NDJSON were added this way. |
| A dataset or style | A new TOML. 26 style variants of the kickoff data and 3 synthetic datasets run with config changes only ([GENERALIZATION_V2.md](GENERALIZATION_V2.md)). |
| A field | Add it to `schema.json` and bind it in config. The startup check, adapters and `docs/SCHEMA.md` follow automatically. |
| An output style | Remap `[output.keys]`, the words, and the money and rate units. The evaluator decodes through the same contract. |

## 7. v3 additions (variation taxonomy)

See [VARIATION_TAXONOMY.md](VARIATION_TAXONOMY.md) and [FUZZ_REPORT.md](FUZZ_REPORT.md).
- **Reshaping layer** (`agent/prepare.py`): shards and parts, header cleanup, hierarchy, aggregates, cell formats, explode, unpivot, revisions. Each row keeps its origin (file, data row) so every message points at the physical source.
- **Exhaustive startup check:** all problems are collected, deduplicated and sorted by file, row and column. Each message names the file, row, column, value and expected format, and gives the config fix. Knock-on problems from an unreadable entity are suppressed.
- **Constraints** (`[[constraints]]`): `min_spend`, `exclusive`, `requires`, `min_outcomes`, `max_test_budget`, `test_deadline`. Ratio metrics. Comparison significance.
- **Structured trace:** `trace["decisions"]` holds one record per fund, block, skip, hold, comparison and terms decision, with its evidence and rule. `validate.trace_problems` stops the run on any untraceable decision; the evaluator's `check_trace` checks the same independently.
- **Output shapes:** csv, json, jsonl and sqlite; per-request or per-allocation rows; funded-only rows; flattened keys.
- **Determinism tests:** `tests/test_determinism.py` (narration off twice; fresh cache in another working directory). Scale: `tests/test_perf.py` and `run.max_memory_mb`.
