# Decision sensitivity

Allocations are re-made in memory under small perturbations; output.csv is unchanged.

- requests: 500
- stable under every perturbation: 2
- change if policy.tie_break is flipped: 14
- a funded line rests on one report (removing it blocks the line): 498
- removing one cited report changes a value enough to reorder funding: 0
- rank margin between last funded and best skipped below 0.01: 30
- base plans (vision off) identical to the full run's allocations: True

Requests that change under a perturbation other than sole-evidence removal:

| request | funded lines | rank margin | changes under |
|---|---|---|---|
| case_61 | 1 | 0.0 | tie_break (policy.tie_break = id_order) |
| case_64 | 1 | 0.0 | tie_break (policy.tie_break = id_order) |
| case_157 | 1 | 0.0 | tie_break (policy.tie_break = id_order) |
| case_188 | 2 | None | tie_break (policy.tie_break = id_order) |
| case_237 | 1 | 0.0 | tie_break (policy.tie_break = id_order) |
| case_242 | 1 | 0.0 | tie_break (policy.tie_break = id_order) |
| case_257 | 1 | 0.0 | tie_break (policy.tie_break = id_order) |
| case_267 | 1 | 0.0 | tie_break (policy.tie_break = id_order) |
| case_276 | 1 | 0.0 | tie_break (policy.tie_break = id_order) |
| case_303 | 1 | 0.0 | tie_break (policy.tie_break = id_order) |
| case_452 | 1 | 0.0 | tie_break (policy.tie_break = id_order) |
| case_572 | 1 | 0.0 | tie_break (policy.tie_break = id_order) |
| case_595 | 1 | 0.0 | tie_break (policy.tie_break = id_order) |
| case_614 | 1 | 0.0 | tie_break (policy.tie_break = id_order) |
