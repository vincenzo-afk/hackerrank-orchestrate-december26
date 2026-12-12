# Decisions

## D1. Holding budget does not by itself require a proposed test (`[policy] hold_requires_test = false`)

**Question.** Must every plan that holds the whole budget also propose an A/B test?

**What the problem statement says** (`problem_statement.md`):

- Line 7: "Leave unsupported spending unallocated and explain what would change the plan."
- Line 32: "When more evidence would change the decision, recommend a future A/B test. State what you'd compare, what you'd hold fixed, and which result on the primary and secondary metrics would change the plan."
- Line 40: "If you recommend a follow-up test, say what you'd change, what you'd keep fixed, and what result would change your decision."

**What the official sample does.** In `dataset/sample_output.csv`, case_13 allocates nothing, leaves $200 unallocated and has `comparisons_json = []`. Its rationale is: "Hold the spend. The settled Northeast option misses the no-show limit. Revisit ad_56 once its Jan 20 report lands if it meets the 15% cap." The evidence that would change the plan is a pending report that is already scheduled, not a new test.

**Decision.** A held budget must be explained (the rationale says what blocks each candidate and what would change the plan), but a test is proposed only:
- when the request asks for one (`patterns.test_trigger`), or
- when a creative idea exists that only a test can settle (a later video segment beats the opening).

The previous rule, "every full hold proposes a test", forced tests that the statement does not ask for. It was also the only reason this evaluator rated the official sample at 36/37.

**Implementation, kept consistent in three places:**
- `code/config/default.toml` `[policy] hold_requires_test = false`; the schema requires the key, so it cannot be left undeclared.
- `code/agent/reason.py`: `need_test = wants_test or segment idea or (full hold and hold_requires_test)`. The trace rule text names the policy.
- `code/agent/validate.py` and `code/evaluate/checks.py` flag "budget held without a proposed test" only when `hold_requires_test = true`.

**Check.** On `dataset/sample_output.csv`, every case, case_13 included, now passes the evaluator's evidence, reasoning and decision checks. (The sample has no agent traces, so its trace check fails by construction.) Setting `hold_requires_test = true` restores the stricter rule everywhere.

## D2. Peer results are benchmarks only

A peer delivery is cited only when all three of these match the client placement:
- the outcome event (goal);
- every attribute in `[benchmarks] match_attributes` (audience);
- the secondary-report window and the outcome measurement definition (measurement window).

It is labelled "Peer benchmark only, not a basis for allocation" and never enters ranking or funding. In the December data no peer passes: peer outcome events never equal the client's success event, and some windows differ. The rationale states the first non-audience reason.

## D3. Language credit needs matching scripts

A comparison whose changed element is the language (`[language] element_patterns`) credits the language only if every arm's ad-copy script, read from Unicode character names, belongs to its audience language setting (`[language] scripts`). Otherwise the arms are compared as full ads, and the finding names the mismatched delivery.

## D4. Models describe, code decides

Vision output (`[vision]`) describes media only. Groq writes the rationale wording and new-creative briefs only. The following always come from deterministic code:
- allocations and metrics;
- eligibility and comparisons;
- which recommendation to make (keep or edit, element, source id).

A low-confidence or unavailable vision description never grounds a claim.
