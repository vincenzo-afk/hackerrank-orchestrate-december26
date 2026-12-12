"""Markdown writers for evaluation.md and usage_report.md."""
from __future__ import annotations

from collections import Counter
from typing import Any, Sequence

from .checks import CaseResult


def _cell(items: Sequence[str]) -> str:
    return "ok" if not items else "<br>".join(i.replace("|", "\\|") for i in items[:4]) + \
        (f"<br>(+{len(items) - 4} more)" if len(items) > 4 else "")


def evaluation_markdown(results: Sequence[CaseResult], run: dict[str, Any]) -> str:
    """Render the per-case verdict report."""
    n = len(results)
    passed = sum(r.verdict == "PASS" for r in results)
    fails = Counter()
    for r in results:
        for dim in ("evidence", "reasoning", "decision"):
            for msg in getattr(r, dim):
                fails[(dim, msg.split(":")[-1].strip()[:70] if ":" in msg else msg[:70])] += 1
    lines = [
        "# Evaluation report", "",
        f"- Requests evaluated: **{n}** (from `{run['requests_file']}`)",
        f"- Verdicts: **{passed} PASS / {n - passed} FAIL**",
        f"- Header matches contract: **{run['header_ok']}**",
        f"- One plan per request (coverage, no duplicates): **{run['coverage_ok']}**",
        f"- Byte-identical across two runs: **{run['deterministic']}** (sha256 `{run['sha256'][:16]}…`)",
        f"- Narrator: `{run['narrator']}`", "",
        "## What each verdict checks", "",
        "- **Evidence**: trace shows the brief and the request's own scopes were retrieved; the request is cited (an uncited brief is noted, not failed); "
        "cited; every cited ID exists, belongs to this request where scoped, and was reported on or before `as_of`; "
        "each funded placement cites its own outcome and secondary reports.",
        "- **Reasoning**: reported spend, qualifying outcomes, cost and secondary rate for funded placements match an "
        "independent recomputation from raw snapshots; analyzed comparisons exist, touch this request's deliveries "
        "and list the recorded arms; element credit only when audience, placement and offer were held fixed; proposed "
        "tests have a null ID, a decision rule naming the secondary metric, and consistent cost/budget fields; "
        "creative recommendations cite sources.",
        "- **Decision**: allocations reconcile to the budget; only eligible own scopes and client ads; scope caps and "
        "active ad limits respected; every funded placement has a settled primary outcome and a settled secondary "
        "result that meets the limit; no better passing ad left unfunded in a funded scope while room remained; held "
        "budget always comes with a proposed test.", "",
    ]
    if fails:
        lines += ["## Failure summary", "", "| Dimension | Issue | Cases |", "| --- | --- | --- |"]
        lines += [f"| {d} | {m} | {c} |" for (d, m), c in fails.most_common(30)]
        lines.append("")
    lines += ["## Per-case verdicts", "",
              "| case_id | Verdict | Evidence | Reasoning | Decision | Relevant steps |",
              "| --- | --- | --- | --- | --- | --- |"]
    for r in results:
        lines.append(f"| {r.case_id} | **{r.verdict}** | {_cell(r.evidence)} | {_cell(r.reasoning)} | "
                     f"{_cell(r.decision)} | {'<br>'.join(x.replace('|', '/') for x in r.notes)} |")
    return "\n".join(lines) + "\n"


def usage_markdown(usage: dict[str, Any], pricing: dict[str, float],
                   prior: Sequence[dict[str, Any]] = ()) -> str:
    """Render the token and cost report for the run that produced output.csv."""
    n = max(int(usage.get("requests", 0)), 1)
    tin, tout = int(usage.get("input_tokens", 0)), int(usage.get("output_tokens", 0))
    total = tin + tout
    cin, cout = pricing.get("input_usd_per_mtok", 0.0), pricing.get("output_usd_per_mtok", 0.0)
    cost = tin / 1e6 * cin + tout / 1e6 * cout
    provider = usage.get("provider", "none")
    model = usage.get("model") or "none"
    lines = [
        "# Token usage and cost", "",
        f"Run: the final full-dataset run that produced the submitted `output.csv` ({n} requests).", "",
        "| Provider | Model | Model calls | Cache hits | Input tokens | Output tokens | Total tokens | Est. cost (USD) |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
        f"| {provider} | {model} | {usage.get('calls', 0)} | {usage.get('cache_hits', 0)} | {tin} | {tout} | {total} | {cost:.4f} |",
        f"| **Total** | | **{usage.get('calls', 0)}** | {usage.get('cache_hits', 0)} | **{tin}** | **{tout}** | **{total}** | **{cost:.4f}** |",
        "",
        f"- Average tokens per request: **{total / n:.1f}** (input {tin / n:.1f}, output {tout / n:.1f})",
        f"- Estimated cost per request: **${cost / n:.6f}**",
        f"- Pricing assumption: ${cin}/M input tokens, ${cout}/M output tokens (configured estimate; check the "
        "provider's current price list).",
        f"- Narrator rewrites rejected for changing a number: {usage.get('rejected', 0)}; failed calls that fell back "
        f"to the factual draft: {usage.get('failed', 0)}; rate-limit retries: {usage.get('retries', 0)}.",
        "",
        "Scope of model use: the model only rewrites the `rationale` prose. Allocations, metrics, comparisons, "
        "citations and validation are deterministic code. Cached responses (by prompt hash) make reruns issue zero "
        "calls and reproduce the same bytes; tokens counted above are those of calls actually made in this run.",
    ]
    if prior:
        lines += ["", "## Earlier calls whose cached responses this output reuses", "",
                  "| Run | Provider | Model | Model calls | Input tokens | Output tokens | Est. cost (USD) |",
                  "| --- | --- | --- | --- | --- | --- | --- |"]
        all_in, all_out, all_calls = tin, tout, int(usage.get("calls", 0))
        for p in prior:
            pin, pout = int(p["input_tokens"]), int(p["output_tokens"])
            all_in, all_out, all_calls = all_in + pin, all_out + pout, all_calls + int(p["calls"])
            lines.append(f"| {p['label']} | {p['provider']} | {p['model']} | {p['calls']} | {pin} | {pout} | "
                         f"{pin / 1e6 * cin + pout / 1e6 * cout:.4f} |")
        all_cost = all_in / 1e6 * cin + all_out / 1e6 * cout
        lines += [f"| **Cumulative model use behind the submitted rationales** | | | **{all_calls}** | **{all_in}** | "
                  f"**{all_out}** | **{all_cost:.4f}** |"]
    return "\n".join(lines) + "\n"
