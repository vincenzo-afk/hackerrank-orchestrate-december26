# CONTRACT — Budget-allocation decision agent (data-agnostic)

This contract defines the problem without naming any dataset file, column, channel, metric or row count. A concrete dataset is bound to these concepts only through a configuration file (see ARCHITECTURE.md §4).

---

## 1. Entities

### 1.1 Request
One independent client decision. Logical fields:

| Role | Type | Meaning |
| --- | --- | --- |
| `request_id` | string, unique | Key of the decision; one output record per request. |
| `campaign_ref` | string | Links to exactly one brief. |
| `question` | free text | The client's ask; may carry extra parameters (test prices, fees, per-ad unit values, named markets, result deadlines). |
| `cutoff` | date | Evidence cutoff. Nothing reported after it may influence the decision. |
| `decision_deadline` | date, optional | When the decision / a test result must be usable. |
| `budget` | non-negative number, currency | Money to allocate now. |
| `objective` | enum: `minimize_cost_per_outcome` \| `maximize_outcomes` \| `maximize_net_value` (aliases mapped in config) | Defines the **primary metric** and its direction. |
| `success_event` | string | The qualifying outcome event to count. |
| `outcome_value`, `incentive_cost` | number, optional | Per-outcome value / cost for net-value objectives. |
| `secondary_metric` | string | Name of the protected rate. |
| `secondary_operator` | `<=` \| `>=` \| `<` \| `>` | Direction of the limit. |
| `secondary_limit` | number (percent) | Threshold. Equality passes for inclusive operators. |

### 1.2 Brief
Per-campaign narrative document: goal, audience, qualifying-outcome definition, total budget, testing allowance, deadline. Used for context and citation; it never overrides request-level numbers.

### 1.3 Scope
A bookable placement for a request: market/region, audience, platform/channel, device/OS, language, age band, plus `eligible` (bool) and an optional `max_spend`. Scopes with no request link are peer/benchmark scopes and are never fundable.

### 1.4 Historical performance store
Time-stamped records keyed by **delivery** (one ad run in one scope on a date with observed spend and engagement):

- **Outcome snapshots** — (delivery, event, stage ∈ {funnel, outcome}, count | null, reported_on, settles_on | null, measurement_definition | null).
- **Secondary snapshots** — (delivery, metric, numerator | null, denominator, window, reported_on, settles_on | null).
- **Ad limits** — (scope, ad, max_spend | null, remaining_capacity | null, effective_on, reported_on, reason).
- **Comparisons** — completed A/B tests: (comparison_id, arm_id, delivery_id, assignment, changed element, held-fixed description, reported_on).
- **Segment metrics** — timestamped engagement windows for video deliveries.

A snapshot is **visible** iff `reported_on <= cutoff`. For each (delivery, event|metric) the latest visible snapshot is authoritative. A value is **pending** if null or if `settles_on > cutoff`; **unavailable** if no visible snapshot exists or a denominator is zero.

### 1.5 Creative library
Ads: (ad_id, campaign_ref, copy, call-to-action, media path, source ∈ {client, peer}, brand). Media files (image/video) are addressed relative to the dataset root. Peer ads are inspiration only.

---

## 2. Derived metrics

For a (scope, ad) candidate, pooling its visible deliveries whose outcome definitions are comparable:

- `spend` = Σ delivery spend; `outcomes` = Σ count of `success_event` at stage outcome.
- `cost_per_outcome` = spend / outcomes (unavailable if outcomes = 0 or pending).
- `outcomes_per_dollar` = outcomes / spend.
- `net_value` = outcomes × unit_value − outcomes × incentive_cost − spend.
- `secondary_rate` = 100 × Σ numerator / Σ denominator.
- `meets_limit` = operator(rate, limit) if confirmed, else null.

Primary direction: lower is better for cost; higher is better for outcomes and net value.

---

## 3. Hard constraints (validator-enforced; a violating plan is never written)

1. **One record per request**, keys exactly equal to the request set, no duplicates.
2. **Eligibility**: every allocated (scope, ad) has scope linked to that request, `eligible = true`, ad is a client ad of the request's campaign, and the ad has visible delivery evidence in that scope.
3. **Budget**: Σ allocations ≤ budget; `unallocated = budget − Σ allocations` exactly; all amounts ≥ 0.
4. **Caps**: per scope Σ allocations ≤ scope max_spend; per (scope, ad) allocation ≤ every visible ad-limit cap.
5. **Secondary limit**: every funded candidate has a **confirmed** secondary value that meets the limit.
6. **Primary direction**: no funded candidate is strictly dominated — i.e. a scope's budget is never given to a worse-ranked candidate while a better eligible, passing candidate in the same scope still has cap room.
7. **Cutoff**: every cited record is visible at the cutoff.
8. **Citations**: every record cites ≥ 1 evidence ID; every cited ID exists in the stores; every funded candidate cites its outcome and secondary record IDs.
9. **Insufficient evidence ⇒ proposed test**: when no candidate can be funded, or the request asks for a test, emit a `proposed` comparison (arms, varied, held_fixed, decision_rule; plus cost/budget/deadline feasibility when prices or dates are given). Test cost never reduces `unallocated`.
10. **Determinism**: identical inputs + config ⇒ byte-identical output.

---

## 4. Output

A single CSV file (UTF-8, LF, header exactly as configured) with one row per request:

| Column role | Content |
| --- | --- |
| request id | the request key |
| allocations | JSON array of `{ad_variant_id, scope:{scope_id}, allocation_usd}` |
| unallocated budget | number |
| decision metrics | JSON array of `{ad_variant_id, scope, primary{name,value,unit,status}, secondary{name,value,unit,status,operator,limit,meets_limit}, spend_usd, qualifying_outcomes}` for every candidate that affected the decision |
| creative recommendations | JSON array of `{ad_variant_id|null, element, proposed_change, reference?, reason?, source_id?}` |
| comparisons | JSON array: `analyzed` (`comparison_id`, `arms`, `varied`, `held_fixed`, `finding`) or `proposed` (`comparison_id:null`, `arms`, `varied`, `held_fixed`, `decision_rule`, optional `estimated_cost_usd`, `available_for_test_usd`, `fits_budget`, `fits_deadline`) |
| evidence refs | JSON array of `{source_id, detail}` |
| rationale | short plain-text explanation |

JSON cells are compact, arrays of objects, `[]` when empty, `null` for pending/undefined, `0` for a measured zero.

Alongside the CSV: one machine-readable trace per request (retrieval steps, candidates, filters, decisions) and an evaluation report.
