# Risks and hardening findings (T7)

Each item was checked by reading the code and by running it. Audit tool: `python -m tools.risk_audit [--requests ...] [--output ...]`.

| # | Area | Check | Finding | Action |
| --- | --- | --- | --- | --- |
| 1 | retrieve.py cutoff | Only records reported on or before `as_of` are used | `is_visible` gates every outcome, secondary, segment, arm and limit lookup. Outcome measurement definitions come from the latest visible snapshot only. Ad limits also need `effective_on <= as_of`. | No change needed |
| 2 | retrieve.py terms | Free-text terms read from ad-limit reasons | `visible_limit_texts` uses reasons reported by `as_of` even if the limit's cap takes effect later. Prices and dates published by the cutoff are known facts. Caps still need the effective date. | Documented, not changed |
| 3 | retrieve.py nulls | Pending or unavailable become null; a confirmed zero stays 0 | `snapshot_status` returns pending for a future settle date and the configured null rule for a null count. Values are `None` unless confirmed. A confirmed count of 0 is kept as 0. | No change needed |
| 4 | reason.py primary status | A confirmed count whose primary value is undefined (cost per outcome with 0 outcomes) | It was reported as `status: confirmed` with `value: null` in 25 metric entries. This contradicts the field guide ("unavailable ... when a denominator is zero"). | **Fixed**: it now uses `status_rule.zero_denominator` (`unavailable`) |
| 5 | metrics.py operators | `<=`, `<`, `>=`, `>`, with equality passing for `<=` and `>=` | `Op.holds` and `meets_limit` handle all four operators. Equality passes for le and ge only. Covered by existing tests. Direction: cost lower is better, count and value higher. | No change needed |
| 6 | compare.py isolation | Credit must not depend on exact wording | It previously required the literal words audience, placement and offer in the parsed "shared ..." list. | **Fixed**: `patterns.isolation_required` is a synonym table, read from parsed and raw held-fixed sentences, ignoring sentences that say a dimension differed (`isolation_negations`). Tests cover three wordings and one negation. The evaluator has its own implementation. |
| 7 | compare.py significance | p-value path | With `comparisons.min_significance` set: p ≤ level names a winner; p > level or a missing p names none. | Tests added (3) |
| 8 | compare.py language | Language credit | It credited a language change without checking the audience language. In case_638 the English control ran to an `mr-IN` audience. | **Fixed**: credit needs each arm's copy script to match its audience language (`[language]`) |
| 9 | reason.py greedy | Greedy vs exhaustive optimum (every ordered subset, n ≤ 6, same caps and constraints) | 37 sample cases: no gap. Full 500: 10 gaps, all with indivisible caps, e.g. case_54: greedy funds $71 at the better rate and blocks a $150 indivisible block (7.6 vs 11.1 outcomes). | **Fixed**: exhaustive search when an indivisible cap is present and there are at most `policy.exhaustive_max_candidates` fundable candidates. Re-audit: 0 gaps. |
| 10 | reason.py value | Funding a value objective at a loss | case_470 funded $135 at net value −$0.24 per $. | **Fixed**: blocker `VALUE_NOT_POSITIVE` (`policy.min_net_value_per_usd = 0`). case_470 now holds. |
| 11 | validate.py | Exit 3 and nothing written on any violation | Confirmed. | **Added** `--report-all`, which lists every violation of every case and the affected case ids. **Added** an in-scope citation check: every cited id must belong to the request's scopes, campaign, a comparison touching its deliveries, or a matched peer benchmark. |
| 12 | Rounding | `budget == sum(allocations) + unallocated` exactly | Decimal check over all 500 rows: 0 mismatches. Allocations are whole multiples of `run.allocation_step`. | No change needed |
| 13 | Narration claims | The Groq rewrite may not add claims | It previously checked numbers only. | **Fixed**: a rewrite is also rejected if it adds any `narration.forbidden_new_claims` word or phrase absent from the draft ("because of", "outperforms", "proves", ...). Test added. |
| 14 | Cross-region same ad | Same ad in two eligible scopes | 74 cases. | The rationale facts report both values side by side and state that the difference is not credited to a creative element. |

## Known risks not fixed

- **Vision access.** The configured vision model (Mistral via UnoRouter) needs a one-time provider consent on the account. Until a cached description exists, runs with `vision.enabled = true` stop with a clear `VisionError`; they never skip silently.
- **Peer benchmarks are never usable in this dataset.** Peer outcome events never match the client's success event. The code path is tested on synthetic data only.
- **Exhaustive search limit.** Cases with more than 6 fundable candidates and indivisible caps still use greedy. None exist in the December data (`skipped_more_than_6_fundable = 0`).
