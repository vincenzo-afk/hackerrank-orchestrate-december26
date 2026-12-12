# Regression check: v1 (ID-ordered) vs v2 (config contract)

Both runs use the December kickoff data with narration off (template rationale), so only decision logic differs.
v1 is the last commit's code (`git archive HEAD code`); v2 is the hardened agent. Every field of every request
was compared; JSON arrays were also compared as sets to separate reorderings from content changes.

## Official samples

`sample_marketing_requests.csv` → **37 / 37** sample allocations match `dataset/sample_output.csv`
(same as v1). The evaluator still rates the official `sample_output.csv` 36 / 37 PASS (case_13 holds budget
without a proposed test, which this solution's policy forbids) and still catches 6 / 6 injected faults.

## 500 scored requests

| Field | Content changed | Order only |
| --- | --- | --- |
| allocations | 14 | 0 |
| decision metrics | 0 | 28 |
| creative recommendations | 12 | 0 |
| comparisons | 1 | 0 |
| evidence references | 12 | 16 |
| rationale (template) | 22 | — |
| unallocated budget | 0 | — |

Row order, unallocated budget, every primary/secondary value, every fundability decision and every evidence
cutoff are unchanged. 486 of 500 allocations are identical.

### Why 14 allocations changed: exact ties now break by source order

v1 broke ties between candidates with the same rank score by the digits inside the ad ID (`ad_63` before
`ad_64`). IDs are opaque in v2, so ties break by **source row order** (the decision taken in Step 1, D2). In
every changed case both ads have the same spend and the same qualifying outcomes, hence the same primary
value, and both meet the secondary limit; neither rule is better on the data (v1's pick had the better
secondary rate in 6 of 14).

| Case | v1 allocation | v2 allocation | Tied candidates (primary value, secondary) |
| --- | --- | --- | --- |
| case_61 | ad_63@scope_1087 $140 | ad_64@scope_1087 $140 | ad_63 8.14 (secondary 1.67%) vs ad_64 8.14 (secondary 2.27%) |
| case_64 | ad_131@scope_1089 $120 | ad_132@scope_1089 $120 | ad_131 8.17 (secondary 7.84%) vs ad_132 8.17 (secondary 6.35%) |
| case_157 | ad_97@scope_1141 $130 | ad_98@scope_1141 $130 | ad_97 4.5 (secondary 7.41%) vs ad_98 4.5 (secondary 7.02%) |
| case_188 | ad_33@scope_1156 $150 | ad_34@scope_1156 $118, ad_33@scope_1156 $32 | ad_33 4.21 (secondary 8%) vs ad_34 4.21 (secondary 7.55%) |
| case_237 | ad_21@scope_1181 $135 | ad_23@scope_1181 $135 | ad_21 5.14 (secondary 5%) vs ad_23 5.14 (secondary 4.55%) |
| case_242 | ad_97@scope_1188 $130 | ad_98@scope_1188 $130 | ad_97 4.27 (secondary 7.41%) vs ad_98 4.27 (secondary 7.02%) |
| case_257 | ad_63@scope_1192 $140 | ad_64@scope_1192 $140 | ad_63 7.75 (secondary 1.67%) vs ad_64 7.75 (secondary 2.27%) |
| case_267 | ad_46@scope_1194 $120 | ad_47@scope_1194 $120 | ad_46 3.88 (secondary 5%) vs ad_47 3.88 (secondary 6.12%) |
| case_276 | ad_46@scope_1204 $120 | ad_47@scope_1204 $120 | ad_46 4.45 (secondary 5%) vs ad_47 4.45 (secondary 6.12%) |
| case_303 | ad_33@scope_1225 $150 | ad_34@scope_1225 $150 | ad_33 4.42 (secondary 8%) vs ad_34 4.42 (secondary 7.55%) |
| case_452 | ad_71@scope_1296 $150 | ad_72@scope_1297 $150 | ad_71 5.09 (secondary 7.69%) vs ad_72 5.09 (secondary 8%) |
| case_572 | ad_131@scope_1337 $120 | ad_132@scope_1337 $120 | ad_131 8.48 (secondary 7.84%) vs ad_132 8.48 (secondary 6.35%) |
| case_595 | ad_71@scope_1355 $150 | ad_72@scope_1356 $150 | ad_71 5.2 (secondary 7.69%) vs ad_72 5.2 (secondary 8%) |
| case_614 | ad_21@scope_1373 $116, ad_23@scope_1373 $19 | ad_23@scope_1373 $135 | ad_21 5.35 (secondary 5%) vs ad_23 5.35 (secondary 4.55%) |

The creative recommendation and evidence references of these cases follow the funded ad; in case_237 the
proposed video-opening test now uses the funded ad's best segment.

### Rationale-only changes (8 cases)

case_117, case_169, case_178, case_289, case_297, case_450, case_538, case_611: the "Not … : no spend room" sentences now list unfunded candidates in source order instead
of ID order. No decision changed.
