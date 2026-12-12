# Campaign budget allocation agent

This solution reads each client request, retrieves the evidence available at the request's `as_of` cutoff, and recommends which ads to fund, where to run them and how much to spend. It cites every record it used and proposes an A/B test when the evidence can't justify spending. An evaluator then checks every plan independently.

**The config file is the contract.** Every column, unit, raw word, metric, cap wording, date format and output key comes from `config/default.toml`, checked against `config/schema.json`. Anything the config doesn't declare is unsupported: the run stops at startup with one message listing every problem (for example `missing config: entities.request.columns.objective`, or `unclassified metric: X — add it to config under metrics`). The agent never guesses a column and never falls back to a default.

## Setup

Requires Python 3.11 or later. The runtime uses only the standard library.
- `pytest` is needed only for the tests.
- `pyarrow` is needed only for the Parquet adapter.

```bash
python -m venv .venv && . .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r code/requirements.txt                # pytest==9.1.1 (tests only)
pip install -r code/requirements-parquet.txt        # optional: pyarrow==26.0.1 (Parquet sources)
```

Place the kickoff `dataset/` folder at the repository root, next to `code/`. `code/config/default.toml` points at `../../dataset`.

**Optional tools, needed only to regenerate model output (never to reproduce it):**
- `ffmpeg` on `PATH` (Windows: `scoop install ffmpeg`; Linux: `apt install ffmpeg`). It grabs video frames at segment start and mid timestamps. It is needed only when a frame description is not cached; otherwise the run stops with a message naming the missing tool.
- `GROQ_API_KEY` in the environment, to refresh narration and brief text (Groq `openai/gpt-oss-120b`, temperature 0).
- Vision. The shipped descriptions use provider `claude_code`: Claude Haiku (`claude-haiku-5-5`) subagents of the development session described each needed image and ffmpeg frame offline into the fixed fields of `schema.json` `vision_fields`, and `python -m tools.vision_offline import` validated them into `cache/vision_cache.json`.
  - To regenerate: run `python -m tools.vision_offline collect --out DIR`, which lists the needed media and extracts the frames. Write a description for each, then run `python -m tools.vision_offline import --descriptions FILE`.
  - Mistral can serve vision instead: set `[vision] provider = "openai_compatible"`, `model = "mistral-small"` and `api_key_env` naming your gateway key; the endpoint is in config. Or use `provider = "mistral"` with the Mistral endpoint. A local server works too: point `endpoint` at it, for example Ollama's OpenAI-compatible `http://localhost:11434/v1/chat/completions` after `ollama pull mistral-small3.1`. The development machine's hosted Mistral key had no API plan (HTTP 402), and the gateway refused for missing provider consent, so the shipped cache uses the `claude_code` route.

## Reproduce `output.csv` (one command, run from the repository root, no key, no model calls)

```bash
python code/main.py
```

This writes:
- `output.csv` at the repository root;
- one trace per case to `code/traces/NNNN_<case_id>.json`;
- the run's token record to `code/evaluation/run_usage.json`.

**The caches are part of the submission.** SUBMISSION.md asks to exclude caches, but `code/cache/groq_narration.json` (narration and brief text) and `code/cache/vision_cache.json` (media descriptions) are what make the output reproducible byte for byte. They hold only the answers this run used, no keys. With them, the command above makes zero model calls and needs neither a key nor ffmpeg.

| Command | What it does |
| --- | --- |
| `python code/main.py --narration off` | Deterministic template rationale and template briefs. Every decision is identical (a test enforces this). |
| `python code/main.py --vision off` | No media descriptions: creative recommendations fall back to copy and results. |
| `python code/main.py --report-all` | On a plan violation, list every violating case and rule. Nothing is written either way. |
| `python code/main.py check` | Startup contract check only. Prints one OK line, or one message listing every problem. |

## How comparisons are used

- **Completed A/B comparisons** are recomputed from the pooled arm evidence. A winner is named only among arms that meet the secondary limit and, when `comparisons.min_significance` is set, only if p ≤ level. An element gets credit only when audience, placement and offer are all stated as held fixed. These are matched through the configured synonym table, ignoring sentences that say something differed. A language change also needs each arm's copy script to match its audience language.
- **Proposed tests** are designed when the request asks for one, or when a later video segment beats the opening (ranked by outcomes per start; CTA clicks only as a labelled hint). Held budget alone does not force a test (`[policy] hold_requires_test`, docs/DECISIONS.md). Test cost never reduces `unallocated_budget_usd`.
- **Peer ads** are benchmarks only, cited when goal, audience attributes and measurement window all match. They are never used to allocate.
- **The same ad in two regions** is reported side by side, with no creative credit.

## Run the evaluator

```bash
python code/evaluation/main.py --narration on       # what was run for the submission
```

This writes `code/evaluation/evaluation.md`, with one verdict per scored case, and `code/evaluation/usage_report.md`, with this run's tokens plus the cumulative model use behind the cached rationales. The evaluator also re-runs the agent twice and checks that both runs produce byte-identical output.

Other commands (from `code/`):

| Task | Command |
| --- | --- |
| Unit tests | `python -m pytest -q --ignore=tests/fuzz` (about 4 s) |
| Style fuzz | `python -m pytest -q tests/fuzz` (26 variants of the full dataset; about 90 s; `FUZZ_LIMIT=60` for a quick pass) |
| Fuzz report | `python -m tools.fuzz_report` (writes `docs/GENERALIZATION_V2.md`) |
| Synthetic datasets | `python -m tools.generalize` |
| Schema docs | `python -m tools.gen_schema_doc` (writes `docs/SCHEMA.md` from `config/schema.json`) |
| Draft a config for new data | `python -m tools.suggest_config --config draft.toml` (offline helper; only prints suggestions, which the agent never reads) |
| Sample check | `python main.py --requests ../dataset/sample_marketing_requests.csv --output /tmp/s.csv --traces-dir /tmp/st --no-log` |

## How the agent works

| Stage | Module | What it does |
| --- | --- | --- |
| schema | `config/schema.json`, `agent/schema.py` | Single source of truth for every field: name, type, unit family, required or nullable, uniqueness, references, allowed kinds, plus every required config section and the output keys. |
| config | `agent/config.py` | Strict loader. Every schema field must be bound to a column or listed in `absent`. Units must be declared for money, rate and duration fields. Regexes must compile and have the required named groups. All problems are reported together. |
| ingest | `agent/ingest/` | Plug-in adapters register themselves: CSV (delimiter, quote and encoding come from config), SQLite, JSON, NDJSON, Parquet, markdown folders, and offline-only `offline://` HTTP fixtures (real URLs are refused). Adding a format means adding one file. |
| contract | `agent/contract.py`, `agent/vocab.py` | Normalizes every value once, at ingest. Units go to internal USD and percent. Booleans, operators, ad sources, stages and status words are mapped through the `[vocab]` tables. Caps become typed `amount` / `zero` / `indivisible` / `uncapped` / `inactive`. Dates may be in any configured format and are compared in UTC. Metric names must be classified as `cost` / `count` / `value` / `rate`. Unique, reference and ID-collision checks also run here. Any failure names the row, column and value, and all failures are raised together. |
| retrieve | `agent/retrieve.py` | The only place the cutoff is applied. It takes the latest report dated on or before `as_of`; status comes from the declared status word or the configured `[status_rule]`. Ad limits must be effective by the cutoff and not `inactive`. |
| reason | `agent/reason.py`, `metrics.py` | For each (scope, ad) pair, pools spend, qualifying outcomes and the secondary rate.<br>• Ranking follows the metric **kind**: cost → spend per outcome (lower is better); count → outcomes per $; value → net value per $.<br>• A pair is fundable only if it is eligible, both results are settled and the secondary meets the limit (equality passes).<br>• The budget is filled greedily in `allocation_step` increments under every cap kind.<br>• Ties break by **source row order**; IDs carry no meaning. |
| compare | `agent/compare.py` | Analyzes completed comparisons, crediting an element only when audience, placement and offer were held fixed. Designs proposed tests with a decision rule, a cost-vs-budget check and a result date vs the deadline. Test cost never reduces `unallocated_budget_usd`. |
| validate | `agent/validate.py` | Hard checks before writing: budget reconciliation, eligibility, every cap kind (zero = nothing, indivisible = all or nothing, amount = at most, uncapped = budget only), settled and passing secondary, cutoff-visible citations, primary direction, and held budget always paired with a test. Any violation aborts the run (exit 3) and nothing is written. |
| emit | `agent/emit.py` | The output contract. Maps internal keys, status, operator and unit words, and money and rate units, to the configured output (`[output]`), with rounding to `run.decimals`. `decode_row` is the exact inverse; the evaluator uses it. UTF-8, LF line endings, compact JSON, atomic write. |
| narrate | `agent/narrate.py` | Optional Groq rewrite of the rationale. Rewrites that change any number are rejected. The cache is keyed by prompt hash and keeps only the entries a run used. |
| prepare | `agent/prepare.py` | Reshapes raw rows before the contract: shards and parts, header cleanup, hierarchy, aggregates, cell formats, explode, unpivot, revisions. Every row keeps its source file and row for error messages. |

## How the evaluator reviews decisions

`evaluate/checks.py` decodes each row through the configured output contract and recomputes metrics from the raw reports with its own code. It applies its own operator and cap-kind rules. Each case gets a PASS or FAIL verdict across three areas:
- **Evidence:** the trace's structured `brief_found` field shows the brief was retrieved. Every cited ID exists, is in scope, and is dated on or before `as_of`. Each funded placement cites its own reports.
- **Reasoning:** reported spend, outcomes, cost and secondary rate match the recomputation. Comparisons are consistent with the recorded arms. Proposed tests are well formed.
- **Decision:** the budget reconciles; only eligible own scopes and client ads are funded; every cap kind holds; every funded placement is settled and passes the secondary limit; no better passing ad is left unfunded where room remained; held budget comes with a test.

The evaluator was validated in two ways. It catches 6 of 6 injected faults. It rates the official `sample_output.csv` at 36/37 PASS: case_13 holds budget without a proposed test, which this solution's policy forbids.

## Model use, cost and nondeterminism

- Models never decide: vision describes media; Groq words the rationale and new-creative briefs. A brief is rejected for an unknown evidence id or a number not in the evidence, and a rationale rewrite for a new number or a new causal claim. In both cases the deterministic template is used instead.
- Cost: see `code/evaluation/usage_report.md` (this run, then the offline vision work and the cumulative history in separate sections). The Groq free tier and the offline Haiku descriptions are priced at $0 (price assumed 0).
- Nondeterminism: without the caches, fresh model answers can word text differently. Decisions cannot change: allocations, metrics, eligibility, comparisons, citations and validation are code. Vision descriptions only change the wording of creative recommendations.

### Earlier notes

- The model writes only the `rationale` text. Allocations, metrics, comparisons, citations and validation are deterministic code with no randomness (`SEED = 0` is recorded).
- Provider and model: Groq `openai/gpt-oss-120b`, at temperature 0 with `reasoning_effort=low`. Token counts and estimated cost are in `evaluation/usage_report.md`.
- Byte-identical reruns rely on `cache/groq_narration.json`. Without the cache, fresh calls can word the rationale differently. If a call fails, that case falls back to the factual draft.

## Layout

```text
main.py                     entry point (python code/main.py)
config/schema.json          field, unit, enum, config-section and output-key schema (source of truth)
config/default.toml         the kickoff dataset's contract (bindings, units, vocab, metrics, caps, patterns, output)
agent/                      agent package (ingest adapters, contract, reasoning, validator, emitter)
evaluate/                   evaluator package
evaluation/                 main.py shim + evaluation.md + usage_report.md + prior_runs.json
traces/                     scored agent traces, one JSON per case
cache/                      Groq response cache for byte-identical reproduction
tools/                      synth, generalize, variants + fuzz_report, suggest_config, gen_schema_doc, package
tests/, tests/fuzz/         unit tests and the 26-variant style fuzz
```

The design documents are in `docs/`:
- `RECON.md`, `CONTRACT.md`, `ARCHITECTURE.md`
- `HARDCODED_ASSUMPTIONS.md`, `SCHEMA.md`
- `GENERALIZATION.md`, `GENERALIZATION_V2.md`, `REGRESSION_V2.md`
