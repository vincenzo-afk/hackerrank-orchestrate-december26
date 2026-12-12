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
                   prior: Sequence[dict[str, Any]] = (), vision_pricing: dict[str, float] | None = None,
                   offline: Sequence[dict[str, Any]] = ()) -> str:
    """Token and cost report for the run that produced output.csv, then clearly separate history sections."""
    n = max(int(usage.get("requests", 0)), 1)
    vp = vision_pricing or {}
    rows = []

    def row(provider, model, u, pr):  # noqa: ANN001, ANN202
        tin, tout = int(u.get("input_tokens", 0)), int(u.get("output_tokens", 0))
        cost = tin / 1e6 * pr.get("input_usd_per_mtok", 0.0) + tout / 1e6 * pr.get("output_usd_per_mtok", 0.0)
        rows.append((provider, model, int(u.get("calls", 0)), int(u.get("cache_hits", 0)), tin, tout, cost))
    row(usage.get("provider", "none"), usage.get("model") or "none", usage, pricing)
    v = usage.get("vision") or {}
    if v:
        row(v.get("provider", "none"), v.get("model") or "none", v, vp)
    lines = ["# Token usage and cost", "",
             f"## This run (the full-dataset run that produced the submitted `output.csv`, {n} requests)", "",
             "| Provider | Model | Use | Live calls | Cache hits | Input tokens | Output tokens | Est. cost (USD) |",
             "| --- | --- | --- | --- | --- | --- | --- | --- |"]
    use = {0: "rationale rewrite + new-creative brief text", 1: "media descriptions (images, video frames)"}
    for i, (prov, model, calls, hits, tin, tout, cost) in enumerate(rows):
        lines.append(f"| {prov} | {model} | {use.get(i, '')} | {calls} | {hits} | {tin} | {tout} | {cost:.4f} |")
    t_in, t_out = sum(r[4] for r in rows), sum(r[5] for r in rows)
    t_cost = sum(r[6] for r in rows)
    lines += [f"| **Total** | | | **{sum(r[2] for r in rows)}** | {sum(r[3] for r in rows)} | **{t_in}** | **{t_out}** | "
              f"**{t_cost:.4f}** |", "",
              f"- Per request: {(t_in + t_out) / n:.1f} tokens from live calls (input {t_in / n:.1f}, output "
              f"{t_out / n:.1f}); estimated ${t_cost / n:.6f}.",
              f"- Price assumptions: Groq ${pricing.get('input_usd_per_mtok', 0)}/M input and "
              f"${pricing.get('output_usd_per_mtok', 0)}/M output (free tier: price assumed 0); vision "
              f"${vp.get('input_usd_per_mtok', 0)}/M input and ${vp.get('output_usd_per_mtok', 0)}/M output "
              "(descriptions produced offline in the development session: price assumed 0).",
              "- Live calls are requests sent during this run; cache hits are answers replayed from `code/cache/` "
              "(`groq_narration.json`, `vision_cache.json`), which is why a rerun makes zero calls.",
              f"- Narration rewrites rejected (new number or new causal claim): {usage.get('rejected', 0)}; failed "
              f"calls that fell back to the factual draft: {usage.get('failed', 0)}; rate-limit retries: "
              f"{usage.get('retries', 0)}."
              + (f" Vision descriptions unavailable: {v.get('unavailable', 0)}; invalid answers: "
                 f"{v.get('invalid', 0)}." if v else ""),
              "", "Scope of model use: models describe media and word the rationale and briefs only. Allocations, "
              "metrics, eligibility, comparisons, citations and validation are deterministic code."]
    if offline:
        lines += ["", "## Offline vision work behind `vision_cache.json` (not part of this run's calls)", "",
                  "| Step | Provider | Model | Descriptions | Tokens (reported) | Est. cost (USD) |",
                  "| --- | --- | --- | --- | --- | --- |"]
        for o in offline:
            lines.append(f"| {o['label']} | {o['provider']} | {o['model']} | {o['descriptions']} | "
                         f"{o.get('tokens', 'not reported')} | {o.get('cost_usd', 0):.4f} |")
    if prior:
        cin, cout = pricing.get("input_usd_per_mtok", 0.0), pricing.get("output_usd_per_mtok", 0.0)
        lines += ["", "## Cumulative history (earlier runs whose cached answers this output may reuse)", "",
                  "Kept separate so totals are not confused with this run.", "",
                  "| Run | Provider | Model | Calls | Input tokens | Output tokens | Est. cost (USD) |",
                  "| --- | --- | --- | --- | --- | --- | --- |"]
        for p in prior:
            pin, pout = int(p["input_tokens"]), int(p["output_tokens"])
            lines.append(f"| {p['label']} | {p['provider']} | {p['model']} | {p['calls']} | {pin} | {pout} | "
                         f"{pin / 1e6 * cin + pout / 1e6 * cout:.4f} |")
    return "\n".join(lines) + "\n"
