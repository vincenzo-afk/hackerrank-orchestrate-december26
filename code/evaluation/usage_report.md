# Token usage and cost

Run: the final full-dataset run that produced the submitted `output.csv` (500 requests).

| Provider | Model | Model calls | Cache hits | Input tokens | Output tokens | Total tokens | Est. cost (USD) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| groq | openai/gpt-oss-120b | 22 | 478 | 4125 | 2242 | 6367 | 0.0020 |
| **Total** | | **22** | 478 | **4125** | **2242** | **6367** | **0.0020** |

- Average tokens per request: **12.7** (input 8.2, output 4.5)
- Estimated cost per request: **$0.000004**
- Pricing assumption: $0.15/M input tokens, $0.6/M output tokens (configured estimate; check the provider's current price list).
- Narrator rewrites rejected for changing a number: 0; failed calls that fell back to the factual draft: 0; rate-limit retries: 0.

Scope of model use: the model only rewrites the `rationale` prose. Allocations, metrics, comparisons, citations and validation are deterministic code. Cached responses (by prompt hash) make reruns issue zero calls and reproduce the same bytes; tokens counted above are those of calls actually made in this run.

## Earlier calls whose cached responses this output reuses

| Run | Provider | Model | Model calls | Input tokens | Output tokens | Est. cost (USD) |
| --- | --- | --- | --- | --- | --- | --- |
| v1 full Groq run (commit 3aca271); its cached responses are reused for every unchanged rationale prompt | groq | openai/gpt-oss-120b | 500 | 96009 | 52415 | 0.0459 |
| **Cumulative model use behind the submitted rationales** | | | **522** | **100134** | **54657** | **0.0478** |
