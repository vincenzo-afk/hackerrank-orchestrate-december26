# ARCHITECTURE

Implements [CONTRACT.md](CONTRACT.md). Pure Python ≥3.11, standard library only at runtime (`sqlite3`, `csv`, `json`, `re`, `dataclasses`, `tomllib`); `pytest` pinned for tests. No network, no model calls.

---

## 1. Module layout (`code/`)

```text
code/
├── main.py                    # thin entry: python code/main.py  → cli.main()
├── README.md
├── requirements.txt           # pinned (pytest==8.3.4); runtime is stdlib-only
├── pyproject.toml             # requires-python >=3.11
├── configs/
│   └── default.toml           # binds the supplied dataset to logical roles
├── agent/
│   ├── config.py              # load + validate TOML config → Config dataclass
│   ├── ingest/
│   │   ├── base.py            # Source protocol: tables() -> dict[str, list[dict]]
│   │   ├── csv_source.py
│   │   ├── sqlite_source.py
│   │   ├── json_source.py
│   │   ├── http_source.py     # offline stub: serves fixtures dir, raises on real URL
│   │   └── markdown_source.py # briefs: front-matter-ish key extraction
│   ├── normalize.py           # role mapping + schema discovery → typed records
│   ├── model.py               # dataclasses: Request, Scope, Delivery, Snapshot, Ad, AdLimit, Comparison, Segment, Store
│   ├── retrieve.py            # cutoff-aware queries over Store (per request)
│   ├── compare.py             # analyze completed comparisons; design proposed tests
│   ├── reason.py              # candidate metrics, ranking, allocation, creative recs, rationale
│   ├── question.py            # regex extraction of parameters from free-text question
│   ├── validate.py            # hard-constraint checks (CONTRACT §3); raises PlanViolation
│   ├── emit.py                # deterministic CSV + JSON trace writers
│   ├── logtxt.py              # append AGENTS.md-format entries to log.txt
│   └── cli.py                 # argparse: run | evaluate | validate-config
├── evaluate/
│   ├── checks.py              # independent re-derivation of each constraint
│   ├── report.py              # evaluation.md + usage_report.md writers
│   └── main.py                # python -m evaluate.main --config ...
├── evaluation/                # generated: evaluation.md, usage_report.md
├── traces/                    # generated: <request_id>.json per scored request
└── tests/                     # one test module per agent module; synthetic fixtures
```

(The empty starter `code/evaluation/main.py` becomes a shim calling `evaluate.main`.)

---

## 2. Data contracts between modules

| Producer → Consumer | Contract |
| --- | --- |
| `config` → all | `Config`: `sources` (name → {kind, path/url, table}), `roles` (logical entity → {logical field → physical column or list of candidates}), `objectives` (raw value → canonical enum), `output` (path, header list, column-role order), `paths` (traces, evaluation, log). |
| `ingest` → `normalize` | `RawTable = list[dict[str, Any]]` keyed by physical column names, row order preserved; plus source metadata (kind, location). |
| `normalize` → `retrieve` | `Store` of typed, frozen dataclasses with dict indexes (by request, scope, delivery, ad). Unknown extra columns preserved in `extra: dict`. |
| `retrieve` → `reason`/`compare` | `Evidence` bundle per request: request, brief, scopes (own + peer), candidate deliveries, latest-visible snapshots, limits, comparisons, segments, ads — each item carrying its source ID. |
| `reason`/`compare` → `validate` | `Plan` dataclass (allocations, unallocated, metrics, creatives, comparisons, refs, rationale) + `Trace` (ordered step list). |
| `validate` → `emit` | Same `Plan`, only if no violation; otherwise `PlanViolation` with request id and rule. |
| `emit` → `evaluate` | CSV + traces on disk; evaluator re-reads raw sources itself (does not trust agent objects). |

---

## 3. Control flow

```text
cli run --config C
  1 load Config                       (fail: unknown keys, missing sources)
  2 ingest every source               (fail: unreadable, empty, unsupported kind)
  3 normalize: resolve roles          (fail: missing/ambiguous required column,
                                       row that cannot be typed → error with row no.)
  4 for request in sorted(requests):
       e = retrieve(store, request)   # cutoff filter applied here only
       cands = reason.candidates(e)   # metrics per (scope, ad), comparability filter
       analyzed = compare.analyze(e)  # completed comparisons touching candidates
       alloc = reason.allocate(cands, request)
       proposed = compare.propose(e, alloc, params) if needed
       plan = reason.assemble(...)
       validate.check(plan, e)        # raise → whole run aborts, nothing written
       collect plan, trace
  5 validate.check_run(plans, requests)  # coverage, header
  6 emit CSV (atomic: temp file + rename) and traces
  7 append log.txt run entry (optional flag)
```

Evaluator: `evaluate --config C` → reload sources, re-derive every check per row, rerun the agent twice in-process to temp dirs and compare bytes, write reports.

---

## 4. Schema discovery

1. Config gives each logical field either an explicit column or nothing.
2. If nothing, heuristics score candidate columns: normalized name match against a synonym list (case/underscore/space-insensitive), type compatibility (date parse, numeric, id pattern `prefix_N`), and foreign-key overlap (e.g. a column whose values are ⊆ known delivery IDs).
3. Exactly one best candidate above threshold → bind and record in trace; zero or a tie → `SchemaError` naming the field and candidates. Required vs optional fields are declared per entity.
4. Every row of every bound table must normalize; failures are collected and raised together (no silent drops). Rows excluded *by logic* (e.g. after cutoff) are counted in traces.

Metric names, events, channels and objectives are never matched by literal string in code — they come from request rows or config maps.

---

## 5. Decision algorithm (reason / compare)

1. Candidates = own-scope × client-ad pairs with ≥1 visible delivery.
2. Comparability: drop outcome snapshots whose `measurement_definition` is non-null (configurable predicate list), cite as excluded.
3. Metrics per CONTRACT §2; statuses from snapshot state.
4. Fundable = eligible ∧ cap>0 ∧ primary confirmed ∧ secondary confirmed ∧ meets_limit.
5. Rank by primary in objective direction (cost asc; outcomes-per-dollar desc; net-value-per-dollar desc); tie-break by `(ad_id, scope_id)` natural sort.
6. Greedy: walk ranked list; give `floor(min(budget_left, scope_room, ad_cap))`. Stop at budget exhaustion.
7. Comparisons: for each completed comparison whose deliveries touch the request's scopes, compute both arms' metrics at cutoff and write a finding; claim element credit only if held_fixed covers audience, placement, offer.
8. Proposed test emitted when: no fundable candidate, a pending candidate could beat the winner, the question mentions test/experiment, or video segment data shows a later segment with higher CTA rate (→ reorder opening, with timestamp). Feasibility uses question-extracted per-arm price/fees vs `budget − allocated`; timing uses window days vs deadline.

---

## 6. Determinism plan

- No randomness in decision logic; a fixed `SEED = 0` is set for any library that might use it (none at runtime) and recorded in traces.
- All iterations over dicts/sets go through `sorted(..., key=natural_key)`.
- Floats rounded with `round(x, 2)` and serialized via `json.dumps(separators=(",",":"), ensure_ascii=False, sort_keys=False)` with fixed key order from dataclass fields.
- CSV writer: `lineterminator="\n"`, UTF-8 without BOM, `QUOTE_MINIMAL`.
- No wall-clock timestamps in output.csv or traces (timestamps only in log.txt and usage report header).
- Pinned deps in `requirements.txt`; stdlib-only runtime removes version drift.
- Evaluator asserts byte-identical output across two runs (SHA-256).

---

## 7. Failure modes

| Failure | Behaviour |
| --- | --- |
| Missing source / unreadable file / HTTP URL that is not an offline fixture | `SourceError`, exit 2 |
| Required role unresolved or ambiguous | `SchemaError` listing candidates, exit 2 |
| Row fails typing / FK reference to missing entity | `DataError` aggregated with row locations, exit 2 |
| Duplicate request IDs | `DataError` |
| Unknown objective value or operator | `DataError` (add to config map to fix) |
| Plan violates a hard constraint | `PlanViolation`, exit 3, no CSV written |
| Question parameter regex finds conflicting values | parameter marked ambiguous, ignored, noted in trace |
| Media file missing | recorded in trace; creative rec cites copy only |

---

## 8. Extensibility

- **New source kind:** implement `Source` protocol, register in `ingest/__init__.py` mapping.
- **New dataset:** new TOML in `configs/`; zero code changes expected (Phase 5 proves this).
- **New objective:** add canonical enum + scoring function in a registry dict in `reason.py`; map raw names in config.
- **New request type:** question patterns live in `question.py` registry; proposed-test triggers are a list of predicate functions.
- **Optional LLM layer:** `reason` exposes a `Narrator` protocol (default: template); an LLM implementation could rewrite rationale only, never numbers, and would be counted by the usage report.
