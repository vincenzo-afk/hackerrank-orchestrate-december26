# Token usage and cost

## This run (the full-dataset run that produced the submitted `output.csv`, 500 requests)

| Provider | Model | Use | Live calls | Cache hits | Input tokens | Output tokens | Est. cost (USD) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| groq | openai/gpt-oss-120b | rationale rewrite + new-creative brief text | 0 | 522 | 0 | 0 | 0.0000 |
| claude_code | claude-haiku-5-5 | media descriptions (images, video frames) | 0 | 385 | 0 | 0 | 0.0000 |
| **Total** | | | **0** | 907 | **0** | **0** | **0.0000** |

- Per request: 0.0 tokens from live calls (input 0.0, output 0.0); estimated $0.000000.
- Price assumptions: Groq $0.0/M input and $0.0/M output (free tier: price assumed 0); vision $0.0/M input and $0.0/M output (descriptions produced offline in the development session: price assumed 0).
- Live calls are requests sent during this run; cache hits are answers replayed from `code/cache/` (`groq_narration.json`, `vision_cache.json`), which is why a rerun makes zero calls.
- Narration rewrites rejected (new number or new causal claim): 11; failed calls that fell back to the factual draft: 0; rate-limit retries: 0. Vision descriptions unavailable: 0; invalid answers: 0.

Scope of model use: models describe media and word the rationale and briefs only. Allocations, metrics, eligibility, comparisons, citations and validation are deterministic code.

## Offline vision work behind `vision_cache.json` (not part of this run's calls)

| Step | Provider | Model | Descriptions | Tokens (reported) | Est. cost (USD) |
| --- | --- | --- | --- | --- | --- |
| Media descriptions for vision_cache.json: 4 Claude Haiku subagents of the Claude Code development session, each reading the exact images / ffmpeg frames listed by tools.vision_offline collect (38 images, 69 video frames); 2 checked by hand against the images | claude_code | claude-haiku-5-5 | 107 | 301533 total (input+output, as reported by the session; no split available) | 0.0000 |
| Extra media descriptions for the 37-request sample comparison (T8 step 2), kept in a scratch cache only: not shipped in vision_cache.json | claude_code | claude-haiku-5-5 | 42 | 133118 total (66429 + 66689 from 2 subagents; no input/output split available) | 0.0000 |

## Cumulative history (earlier runs whose cached answers this output may reuse)

Kept separate so totals are not confused with this run.

| Run | Provider | Model | Calls | Input tokens | Output tokens | Est. cost (USD) |
| --- | --- | --- | --- | --- | --- | --- |
| v1 full Groq run (commit 3aca271); its cached responses are reused for every unchanged rationale prompt | groq | openai/gpt-oss-120b | 500 | 96009 | 52415 | 0.0000 |
| v2 full Groq run on 2026-12-12 (this code; created the narration and brief cache entries the shipped output replays) | groq | openai/gpt-oss-120b | 166 | 51828 | 23745 | 0.0000 |
