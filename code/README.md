# Campaign budget allocation agent

This solution reads each client request, retrieves the evidence available at the request's `as_of` cutoff, and recommends which ads to fund, where to run them and how much to spend. It cites every record it used and proposes an A/B test when the evidence can't justify spending. An evaluator then checks every plan independently.

## Setup

Requires Python 3.11 or later. The runtime uses only the standard library; `pytest` is needed only for the tests.

```bash
python -m venv .venv && . .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r code/requirements.txt                # pytest==9.1.1, tests only
```

Place the kickoff `dataset/` folder at the repository root, next to `code/`. `code/configs/default.toml` points at `../../dataset`.

## Reproduce `output.csv` (one command, run from the repository root)

```bash
python code/main.py
```

This writes `output.csv` at the repository root, one trace per case to `code/traces/<case_id>.json`, and the run's token record to `code/evaluation/run_usage.json`. The submitted file was produced with the Groq narrator:

```bash
export GROQ_API_KEY=...            # PowerShell: $env:GROQ_API_KEY = "..."
python code/main.py --narrator groq
```

With the shipped response cache (`code/cache/groq_narration.json`), the Groq command reproduces the submitted bytes without making any model calls; no key is needed while every response is cached. If the cache is missing, the plain `python code/main.py` command uses the deterministic template narrator. Every number, allocation and citation is the same in both modes; only the `rationale` wording differs.

## Run the evaluator

```bash
python code/evaluation/main.py                     # or: python code/evaluate/main.py
python code/evaluation/main.py --narrator groq     # what was run for the submission
```

This writes `code/evaluation/evaluation.md`, with one verdict per scored case, and `code/evaluation/usage_report.md`. The evaluator also re-runs the agent twice and checks that both runs produce byte-identical output.

Other commands:
- Tests: `cd code && python -m pytest -q`
- Generalization proof: `python code/tools/generalize.py`
- Sample check: `python code/main.py --requests sample_marketing_requests.csv --output /tmp/s.csv --no-log`

## How the agent works

| Stage | Module | What it does |
| --- | --- | --- |
| config | `agent/config.py` | Loads a TOML file that maps the dataset's columns to the roles the agent uses. Dataset wording (exclusion phrases, test-price phrasing) lives in its `[patterns]` section, never in code. |
| ingest | `agent/ingest/` | Reads CSV, SQLite, JSON, markdown folders, and offline-only `offline://` HTTP fixtures. Real network URLs are refused. |
| normalize | `agent/normalize.py` | Finds which column holds each field, by name and data type, unless the config names it. A missing or ambiguous column, or any row that fails typing, stops the run; rows are never dropped silently. |
| retrieve | `agent/retrieve.py` | The only place the cutoff is applied. For each delivery it takes the latest report dated on or before `as_of`. A null count or later settle date means pending. Ad limits must be effective by the cutoff. |
| reason | `agent/reason.py`, `metrics.py` | For each (eligible scope, client ad) pair, pools spend, qualifying outcomes and the secondary rate. Outcome reports whose measurement definition isn't the client's qualifying outcome are excluded and cited. A pair is fundable only if the primary outcome and the secondary result are settled and the secondary meets the limit (equality passes). Pairs are ranked by the objective (cost per outcome, outcomes per $, or net value per $) and funded greedily in whole dollars under the scope cap and ad limits. Single-block bookings are all or nothing. |
| compare | `agent/compare.py` | **Completed comparisons:** for each A/B test touching the request's deliveries, recomputes both arms' primary and secondary results at the cutoff. It credits the changed element only if audience, placement and offer were held fixed; otherwise it compares the full ads. **Proposed tests:** used when budget is held, when the question asks for a test, or when a later video segment out-engages the opening. A proposal gives arms, what varies, what stays fixed, and a decision rule on the primary and secondary metrics. When prices or dates are given, it adds estimated cost against the budget left after rollout, and the result date against the deadline. Test cost never reduces `unallocated_budget_usd`. |
| validate | `agent/validate.py` | Hard checks before writing: budget reconciliation, eligibility, caps, settled and passing secondary, cutoff-visible citations, the primary direction, and that held budget comes with a test. Any violation aborts the run (exit 3) and nothing is written. |
| emit | `agent/emit.py` | Writes UTF-8 with LF line endings and compact JSON, using an atomic write. |
| narrate | `agent/narrate.py` | Optional Groq rewrite of the rationale. Rewrites that change any number are rejected. Responses are cached by prompt hash. |
| log | `agent/logtxt.py` | Appends a run entry to `log.txt` in the AGENTS.md format. Pass `--no-log` to skip it. |

## How the evaluator reviews decisions

`evaluate/checks.py` recomputes metrics from the raw reports with its own code. It shares only data loading with the agent. Each case gets a PASS or FAIL verdict across three areas:
- **Evidence:** the trace shows the brief and the request's own scopes were retrieved. Every cited ID exists, is in scope, and is dated on or before `as_of`. Each funded placement cites its own outcome and secondary reports.
- **Reasoning:** reported spend, outcomes, cost and secondary rate match the recomputation. Analyzed comparisons exist, touch this request and list the recorded arms. Element credit appears only when audience, placement and offer were held fixed. Proposed tests have a null ID, a decision rule stating the limit, and consistent cost and budget fields.
- **Decision:** the budget reconciles; only eligible own scopes and client ads are funded; caps and active ad limits hold; every funded placement has a settled outcome and passes the secondary limit; no better passing ad is left unfunded where room remained; held budget comes with a test.

The evaluator was validated in two ways. It caught all 6 deliberately injected faults. On the official `sample_output.csv` it gives 36/37 PASS. The one failure, case_13, holds budget without proposing a test, which this solution's policy forbids.

## Model use, cost and nondeterminism

- The model only writes the `rationale` text. Allocations, metrics, comparisons, citations and validation are deterministic code with no randomness (`SEED = 0` is recorded for the record).
- Provider and model: Groq `openai/gpt-oss-120b`, at temperature 0 with `reasoning_effort=low`. Tokens and estimated cost are in `evaluation/usage_report.md`.
- Byte-identical reruns rely on `cache/groq_narration.json`. Without the cache, fresh model calls can word the rationale differently. If a call failed during a run, that case falls back to the factual draft, and a later run would retry it. The usage report counts failures and rejections.
- The template narrator is fully deterministic.

## Layout

```text
main.py                 entry point (python code/main.py)
agent/                  agent package
evaluate/               evaluator package
evaluation/             main.py shim + evaluation.md + usage_report.md
configs/default.toml    kickoff dataset binding + patterns + narrator
traces/                 scored agent traces, one JSON per case
cache/                  Groq response cache for byte-identical reproduction
tools/synth.py, tools/generalize.py   synthetic datasets + generalization proof
tests/                  unit tests (pytest)
```

The design documents are `docs/RECON.md`, `docs/CONTRACT.md`, `docs/ARCHITECTURE.md` and `docs/GENERALIZATION.md`, included under `docs/` in this archive.
