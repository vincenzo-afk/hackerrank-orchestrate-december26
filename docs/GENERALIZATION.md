# Generalization proof (Phase 5)

> Superseded for v2 by [GENERALIZATION_V2.md](GENERALIZATION_V2.md). The three synthetic datasets below still pass 40/40, 80/80 and 25/25 under the strict v2 config, with every column bound explicitly.

The same `code/agent` and `code/evaluate` ran end to end on three synthetic datasets that differ from the kickoff data in every surface detail. Each dataset has its own generated `config.toml`. Nothing in `agent/` branches on a dataset.

Reproduce: `python code/tools/generalize.py --out synthetic_runs`. It generates all three datasets, runs the agent, runs the evaluator (including the two-run byte-identity check) and prints a summary.

## Results

| Dataset | Formats | Requests | Evaluator PASS | Byte-identical | Funded | Analyzed comparisons | Proposed tests | Explicit column bindings |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| alpha_json_camel | JSON + markdown | 40 | 40/40 | yes | 32 | 10 | 18 | 20 |
| beta_sqlite_upper_novel | SQLite + markdown | 80 | 80/80 | yes | 80 | 20 | 26 | 68 |
| gamma_mixed_http_title | CSV, JSON, SQLite, offline HTTP, markdown | 25 | 25/25 | yes | 25 | 6 | 8 | 19 |

For comparison, the kickoff dataset needs 0 explicit column bindings, because schema discovery resolves all nine tables.

## How the datasets differ from the kickoff data

| Dimension | alpha | beta | gamma |
| --- | --- | --- | --- |
| File names | `request_feed.json`, `delivery_feed.json`, … | `wh_request.sqlite3` with table `T_REQUEST`, … | `Requests Q4.csv`, `placements.json`, `offline://deliveries`, `quality.db:guardrails`, … |
| Column style | camelCase (`ticketId`, `asOfDate`, `guardrailPct`) | UPPER_SNAKE with prefix (`REQ_ID`, `DEL_SPEND`) | Title Case with spaces (`Reported On`) |
| IDs | `tkt_1`, `cr_3`, `flt_9` | `REQ_1`, `VAR_2`, `RUN_7` | `rq_1`, `v_2`, `d_4` |
| Row counts | 5 campaigns, 40 requests | 7 campaigns, 80 requests | 3 campaigns, 25 requests |
| Channels | tiktok_spark, pinterest_idea, snap_story | ctv_hulu, search_brand, dooh_screen, podcast_midroll | youtube_shorts, reddit_feed |
| Success events | kept_subscription, booked_consult | activated_card, funded_account | paid_trial_conversion |
| Secondary metrics | chargeback_rate, no_show_pct | fraud_flag_rate, kyc_fail_rate, dispute_rate | refund_within_14d_rate |
| Objective labels | lowest_cpa / most_wins / best_margin | CPA_MIN / VOLUME_MAX / NET_AFTER_INCENTIVE | "Cost Per Conversion" / … |
| Enum values | stage FINAL/FUNNEL, source OWNED/COMPETITOR, eligible yes/no | settled/pre, first_party/benchmark, 1/0 | conversion/micro, brand/rival, true/false |
| Brief ID label | "Program Ref" | "Account Code" | "Brand Key" |
| Test-price phrasing | "arm budget $20" | "$20 USD per arm" | "$20 each arm" |

Every dataset contains the same traps as the kickoff data, and each one must be handled correctly or the evaluator fails the case:
- inflated "Dashboard placeholder" outcome snapshots;
- reports dated after the cutoff;
- pending outcomes and pending secondary results;
- ineligible scopes;
- ad limits that take effect after the cutoff;
- completed comparisons;
- video segments.

## Novel request type (beta)

The novel type is **net value after a per-outcome incentive, with a different contribution per ad given only in the question text**, for example "VAR_1 nets $10 per activation, VAR_2 nets $13 per activation". The `outcome_value` column is blank and `incentive_cost` is set; the kickoff data never combines these. The agent computes outcomes × (ad value − incentive) − spend. Hand check for REQ_1: VAR_2 = 25 × (13 − 2) − 41 = **234**, which matches the reported value. It then ranks by net value per dollar. Sixteen beta requests are of this type, and all pass.

## What failed on the way, and how it was fixed

| Failure | Kind | Fix |
| --- | --- | --- |
| `ad_limit.scope: no column matches` on bare logical column names | code gap | Discovery now also accepts each field's own logical name as a last-resort synonym (general rule) |
| `ad.campaign`, `request.secondary_operator`, `request.secondary_limit`, `secondary.id` unresolved in alpha (`programRef`, `guardrailOp`, `guardrailPct`, `guardRowId`) | config | Bound explicitly in alpha's config. Discovery refused to guess, as designed |
| `config binds unknown fields ['impressions']` | config | Extra descriptive columns are not bound as logical fields |
| Objective labels containing spaces broke the generated TOML | generator bug | Writer now quotes keys. `load_config` now raises a clean `ConfigError` for invalid TOML |
| Novel request type funded nothing (primary value `null`) | **code gap** | Per-ad value patterns assumed group 1 = value. `question.py` now accepts named groups `(?P<value>…)`/`(?P<ad>…)` and falls back to positional groups |

After these fixes the kickoff dataset still reproduces 37/37 sample allocations, and 84 unit tests pass.
