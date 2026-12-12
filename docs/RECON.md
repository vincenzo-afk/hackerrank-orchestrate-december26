# RECON — HackerRank Orchestrate, December 2026 ("Are the Campaigns Working?")

Phase 1 report. Nothing under `code/` has been written yet. Every statement below is sourced from a repo file (cited inline) or marked **[inferred]** when it comes from tracing data / worked samples instead of prose.

---

## 1. Files read

| File | Status |
| --- | --- |
| `README.md`, `problem_statement.md`, `AGENTS.md`, `SUBMISSION.md`, `agent_trace_instructions.md` | read in full |
| `code/main.py`, `code/evaluation/main.py`, `code/evaluation/evaluation.md`, `code/evaluation/usage_report.md` | **all four are empty (0 bytes)** — no stub logic, no evaluation template |
| `dataset/output.csv` | header only |
| `dataset/output_json.md` | JSON field guide, read in full |
| `dataset/marketing_requests.csv` (500), `sample_marketing_requests.csv` (37), `sample_output.csv` (37) | profiled + all 37 worked plans read |
| `dataset/campaign_briefs/*.md` (30 files, 18 lines each) | structure read; e.g. `starbucks.md` |
| 9 × `dataset/*.sqlite` | schema, row counts, sample rows; one case traced end-to-end through every table |
| `dataset/media/` | 88 files in 39 brand folders (`.jpg`, `.mp4`) |
| requirements files | **none exist** |
| `log.txt`, `docs/` | did not exist; `log.txt` created this turn |

---

## 2. Required outputs (exact)

### 2.1 `output.csv`
- **Path:** repository root, `./output.csv` (README "Quick Start"; AGENTS.md step 3). `dataset/output.csv` is a blank template only — must not be modified (AGENTS.md: keep `dataset/` intact).
- **Exact header** (`dataset/output.csv`, README "Output"):

```text
case_id,allocations_json,unallocated_budget_usd,decision_metrics_json,creative_recommendations_json,comparisons_json,evidence_refs_json,rationale
```

- Exactly **500** data rows, one per `case_id` in `dataset/marketing_requests.csv`.
- UTF-8, **LF** line endings, compact single-line JSON in populated `_json` cells (SUBMISSION.md "Output CSV").
- Each `_json` cell = JSON **array of objects**; `[]` empty; `null` pending/undefined; `0` measured zero.
- Must be produced by running the solution — no hand edits or post-processing (SUBMISSION.md).

### 2.2 JSON shapes (from `output_json.md` + observed in `sample_output.csv`)

| Column | Required keys | Extra keys seen in samples |
| --- | --- | --- |
| `allocations_json` | `ad_variant_id`, `scope:{scope_id}`, `allocation_usd` | — |
| `decision_metrics_json` | `ad_variant_id`, `scope:{scope_id}`, `primary:{name,value,unit,status}`, `secondary:{name,value,unit,status,operator,limit,meets_limit}` | `spend_usd`, `qualifying_outcomes` (266/270 sample entries) |
| `creative_recommendations_json` | `ad_variant_id` (nullable), `element`, `proposed_change` | `reference`, `reason`, `source_id` |
| `comparisons_json` | `status` (`analyzed`\|`proposed`), `comparison_id` (null if proposed), `arms`, `varied`, `held_fixed` (lists of strings); `finding` if analyzed; `decision_rule` if proposed | `estimated_cost_usd`, `available_for_test_usd`, `fits_budget`, `fits_deadline` (only when request gives prices / deadline) |
| `evidence_refs_json` | `source_id`, `detail` | — |

`status` enum: `confirmed`, `pending`, `unavailable`, `partial_window`, `projected`. `meets_limit`: `true`/`false`/`null`.

### 2.3 `code.zip` (README "Packaging"; SUBMISSION.md "Code ZIP"; AGENTS.md "Checks")
Archive the **contents of `code/`** (not the folder) so these paths sit at the ZIP root:
- runnable agent, evaluator, tools; prompts; runtime config templates; dependency manifest/lockfile; **solution README** (setup, one command to reproduce `output.csv`, how comparisons are used, how evaluator reviews, model cost / nondeterminism);
- `evaluation/evaluation.md` — one verdict per scored `case_id` with reason and relevant steps;
- `evaluation/usage_report.md` — providers, model names, call count, input/output tokens, totals, avg per request, est. total cost and per request (per-model breakdown if multiple);
- **scored agent traces** (the campaign agent's per-case traces — *not* the coding-session traces).
- Exclude: `__pycache__`, venvs, `node_modules`, caches, `.git`, editor files, **the supplied dataset**, **generated submissions**, secrets. No nested archives.

### 2.4 Other uploads
- `output.csv` (root) — separate upload.
- `chat_transcript.zip` = `log.txt` + `agent-trace.zip` at root (coding-agent session JSONL under `agent-trace/claude-code/`).

---

## 3. `log.txt` format — verbatim from AGENTS.md

Location: beside `AGENTS.md` (repo root). Append-only, UTF-8, LF.

Session start:

```text
## [ISO-8601 timestamp] SESSION START

tool=<coding harness>
model=<runtime model identifier>
Repo Root: <submission checkout>
Branch: <working branch>
Worktree: <worktree path or main>
Parent Agent: <parent agent, if any>
```

Per user turn (labels in this order):

```text
## [ISO-8601 timestamp] <short title>

User Prompt:
<actual request with secrets and private data redacted>

Agent Response Summary:
<what you did and what you decided>

Actions:
- <relevant tool call, file change, outcome, or correction>

Context:
tool=<coding harness>
model=<runtime model identifier>
<relevant branch, worktree, parent agent, files, or open questions>
```

Rules: placeholders replaced; unavailable fields noted and placeholder dropped; summaries/omissions/redactions labelled; no credentials/private data. Note this log is the **development** transcript; it goes in `chat_transcript.zip`, not `code.zip` (see ambiguity A3).

---

## 4. Data model

Join keys (problem_statement "Input", "What you can compare"):
`request.case_id → case_scopes.case_id → scope_id → delivery_report.scope_id → delivery_id → {outcome_reports, secondary_reports, video_segment_metrics, ab_tests}.delivery_id`; `delivery_report.ad_id → ads.ad_id`; `request.campaign_id → brief "Campaign ID"` and `ads.campaign_id`; `ad_limits (scope_id, ad_id)`.

### 4.1 `marketing_requests.csv` (500 rows) / `sample_marketing_requests.csv` (37)
| Column | Notes |
| --- | --- |
| `case_id` | key (`case_36`…; samples include `case_01`–`case_35`, `case_636`, `case_637`) |
| `campaign_id` | 30 distinct |
| `question` | free text; carries the real task (which markets, test prices, per-arm cost, effective unit values, counting rules) |
| `as_of` | evidence cutoff date |
| `decision_deadline` | date result must be usable by |
| `budget_usd` | amount to allocate now (can be `0`, e.g. case_34) |
| `objective` | `cost_per_outcome` 418, `net_value` 52, `max_confirmed_outcomes` 30 |
| `success_event` | qualifying outcome event name (matches `outcome_reports.event`) |
| `outcome_value_usd` | blank in 464/500; set for `net_value` cases (but case_36 puts per-ad values in `question`) |
| `incentive_cost_usd` | mostly blank |
| `secondary_metric` | matches `secondary_reports.metric`; >30 distinct names |
| `secondary_operator` | `<=` 490, `>=` 10 |
| `secondary_limit_pct` | percent, always present |

### 4.2 Campaign briefs (`campaign_briefs/*.md`, 30)
Markdown: title, `**Campaign ID** campaign_NN`, "What the campaign is about", "Success criteria" (Primary metric definition, Qualifying outcome), "Budget" (Total budget, Testing allowance, Decision deadline).

### 4.3 SQLite tables
| DB.table | Rows | Columns (PK **bold**) |
| --- | --- | --- |
| `ads.ads` | 221 | **ad_id**, campaign_id, ad_copy, cta, media_path, ad_source ∈ {campaign, peer}, brand |
| `case_scopes.case_scopes` | 1239 (1194 with case_id) | **scope_id**, case_id (NULL = peer scope), country, region, audience, platform, channel, device, os, language, age_band, eligible (0/1, NULL for peer), max_spend_usd (NULL = no cap stated / peer) |
| `delivery_report.delivery_report` | 2155 | **delivery_id**, scope_id, delivery_date, impressions, clicks, interactions, video_starts, spend_usd, ad_id |
| `outcome_reports.outcome_reports` | 4571 | **report_id**, delivery_id, event, stage ∈ {funnel, outcome}, count (NULL ⇒ pending), reported_on, settles_on (non-NULL ⇒ pending), measurement_definition (166 distinct non-standard definitions — mismatch traps) ; UNIQUE(delivery_id,event,reported_on) ⇒ snapshots |
| `secondary_reports.secondary_reports` | 2193 | **report_id**, delivery_id, metric, numerator (NULL ⇒ pending), denominator, window_days, reported_on, settles_on ; snapshots per (delivery, metric, reported_on) |
| `ad_limits.ad_limits` | 792 | **limit_id**, scope_id, ad_id, max_spend_usd, remaining_capacity, effective_on, reported_on, reason |
| `ab_tests.ab_tests` | 210 (98 comparisons) | **(comparison_id, arm_id, delivery_id)**, assignment_method, changed_element, held_fixed (prose), reported_on |
| `video_segment_metrics.video_segment_metrics` | 594 | **segment_report_id**, delivery_id, segment_start_ms, segment_end_ms, playbacks_at_start, playbacks_at_end, cta_clicks, reported_on |

### 4.4 Media
88 files under `media/<brand-slug>/`, referenced by `ads.media_path` (relative to `dataset/`). Some brands (anker-soundcore, best-buy, dunkin, meesho…) are peer-only. Multi-image carousels use `-01…-08` suffixes.

---

## 5. Definitions as the repo uses them

| Term | Definition (source) |
| --- | --- |
| **Request** | One row of `marketing_requests.csv`: "a separate client decision from the campaign archive" with decision date, budget and metric rules (README "Dataset"). Identified by `case_id`. |
| **Campaign brief** | Shared per-`campaign_id` markdown giving goal, target audience, qualifying outcome, budget (total + testing allowance) and deadline (problem_statement "Files Provided"). |
| **Primary metric** | "The metric to optimize" (output_json.md); set by request `objective`: `cost_per_outcome` = spend ÷ qualifying outcomes (lower better), `max_confirmed_outcomes` = confirmed outcome count (higher better), `net_value` = outcomes × per-unit value − spend [inferred from case_12/27/36] (higher better). Qualifying outcome = `success_event` with the brief's counting rule. |
| **Secondary metric** | "The metric with a limit" (output_json.md): `secondary_metric` rate = numerator/denominator ×100, checked with `secondary_operator` against `secondary_limit_pct`. Equality passes (`>=` at floor passes — case_25). |
| **Budget** | `budget_usd` = remaining money for this decision; `unallocated_budget_usd` = budget − Σ rollout allocations, **test costs excluded** (problem_statement). Brief budget = whole campaign. Caps: scope `max_spend_usd`, ad-limit `max_spend_usd`/`remaining_capacity`. |
| **A/B comparison** | A completed comparison in `ab_tests` (`comparison_id`, arms → deliveries). Credit a specific element only if the comparison isolates it (`held_fixed`); otherwise compare full ads. Proposed tests state arms / varied / held_fixed / decision_rule, plus cost/time feasibility if prices/dates given. |
| **Creative asset** | Ad copy, CTA and the image/video at `media_path` (README "Dataset"; problem_statement "Creative tags"); video segments in `video_segment_metrics` timestamped from video start. |
| **Evidence cutoff** | `as_of`: only use records with `reported_on <= as_of` (AGENTS.md "Checks"). |

---

## 6. Evaluation rubric (problem_statement "Evaluation"/"Required Output", README "Evaluation")

Hidden grader scores: eligible ads & placements; reconciles to budget; supports objective & secondary limit; metrics / creative recs / comparison findings or test proposals / citations / rationale follow from evidence available by `as_of`.

Our `evaluation.md` must give one verdict per scored case across:
- **Evidence** — right brief, records from correct scope, cutoff respected.
- **Reasoning** — metrics from right records; creative claims follow; test designs answer the question and address cost/timing.
- **Decision** — follows objective; respects eligibility, budget, secondary limit.

---

## 7. Decision logic reconstructed from worked samples [inferred, verified on case_01 & case_16]

1. Candidates = (scope, ad) pairs where scope belongs to the case, `eligible=1`, `max_spend_usd>0`, ad is a client (`campaign`) ad with a delivery in that scope.
2. Per delivery, take the **latest snapshot with `reported_on <= as_of`**. `count`/`numerator` NULL or `settles_on > as_of` ⇒ `pending`. Primary uses the outcome event equal to `success_event` (not funnel events).
3. Secondary must be **confirmed and pass**; pending ⇒ not fundable today (case_01 Seattle text, case_19, case_22).
4. Rank passing candidates by primary metric; greedily fill each scope up to min(scope cap remaining, ad-limit cap), integer dollars, scope cap shared across ads (case_16: $30 ad cap then $45 of same $75 scope to next ad).
5. Remainder → `unallocated_budget_usd`. No passing candidate ⇒ `[]`, full budget unallocated (case_13).
6. Check case_01 → ad_12@scope_110 = min(70, limit 55) = 55; ad_13@scope_29 = 110; unallocated 15 ✔. Check case_16 → 30 + 45 + 89, unallocated 36 ✔.

---

## 8. Ambiguities and planned resolution

| # | Ambiguity | Plan |
| --- | --- | --- |
| A1 | **Python 3.11 required by you; machine has Python 3.14.7, no 3.11 installed.** | Write 3.11-compatible code (no 3.12+ syntax), pin `requires-python >=3.11`, test on 3.14 here; state this in README. Tell me if you want me to install 3.11. |
| A2 | **No LLM API key / provider in repo; questions are free text.** | Deterministic rule engine + regex extraction of question parameters (test price per arm, fees, per-ad unit values, markets named). Usage report will truthfully report **0 model calls / 0 tokens / $0**, with an optional pluggable LLM interface left off by default. Rationale text is templated. |
| A3 | You asked to put `log.txt` and coding traces in `code.zip`; SUBMISSION.md puts them in **`chat_transcript.zip`** and says `code.zip` holds the *scored agent traces* (campaign agent per-case traces). | Follow the repo: `code.zip` gets per-case agent traces (`traces/*.jsonl`); `log.txt` + `agent-trace.zip` go in `chat_transcript.zip`. I'll also build that. Override if you really want `log.txt` inside `code.zip` too (harmless duplicate). |
| A4 | "PROPOSED_TEST" is not a value in the output contract. | Represent it as a `comparisons_json` entry with `status:"proposed"`, `comparison_id:null`, `decision_rule`, plus unallocated budget for unsupported spend — never a new column/token. |
| A5 | "Every row cites evidence or is PROPOSED_TEST" | Every row cites at least the `case_id` and the scope/report IDs considered (samples always cite); hold rows cite why nothing is fundable. |
| A6 | `net_value` value source: `outcome_value_usd` column vs. per-ad values stated in `question` (case_36). | Parse per-ad `$N … for ad_X` from question first, else column; subtract `incentive_cost_usd` per outcome if present. |
| A7 | `max_confirmed_outcomes` ranking | Rank by outcomes per dollar of observed spend (so the allocation buys the most), report raw count as primary value. |
| A8 | Multiple deliveries per (scope, ad) | Pool counts and spend when all share the same success event & measurement definition; otherwise keep separate and cite. |
| A9 | `measurement_definition` non-null (166 variants) — e.g. counts from an ineligible audience / different event. | Treat a non-null definition that differs from the request's counting rule as **not comparable**; exclude from ranking and cite as reason. Heuristic keyword check, flagged in trace. |
| A10 | Ad-limit `effective_on` > `as_of`, or `remaining_capacity` (units not $). | Apply only limits with `reported_on <= as_of`; convert capacity → $ via observed cost per outcome when no $ cap. |
| A11 | Dollar granularity | Allocate whole dollars (samples are integers); round down. |
| A12 | Peer ads | Never allocated; used only as creative inspiration with an explicit non-comparability note. |
| A13 | Multimodal inspection (images/video) with no model | Use ad copy/CTA text, media type, and video segment metrics; record "media not inspected visually" in traces rather than fabricate visual details. |
| A14 | Byte-identical runs | Sorted iteration everywhere, no timestamps in `output.csv`, fixed float formatting, seed constant for any tie-break. |
| A15 | Phase-5 "no channel/metric names in code" vs this dataset's fixed schema | Config file maps logical roles (request id, budget, cutoff, event, metric, numerator…) to physical columns; heuristic auto-discovery by name similarity/type with loud failure on missing or ambiguous roles. |
| A16 | Hidden grader may want question-specific extras (e.g. "stress-test one extra return", "claims per $100"). | Emit generic extras that cover recurring asks (rate cushion in pp, +1-event stress rate, outcomes per $100, net value per $). Cannot answer every bespoke question perfectly without an LLM — this is the main scoring risk; see A2. |

---

**Stopping here per Phase 1.** Please confirm or override A1–A3 (Python version, no-LLM deterministic approach, where `log.txt` lives) before I write CONTRACT.md / ARCHITECTURE.md.
