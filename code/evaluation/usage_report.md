# Token usage and cost

Run: the final full-dataset run that produced the submitted `output.csv` (500 requests).

| Provider | Model | Model calls | Cache hits | Input tokens | Output tokens | Total tokens | Est. cost (USD) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| groq | openai/gpt-oss-120b | 500 | 0 | 96009 | 52415 | 148424 | 0.0459 |
| **Total** | | **500** | 0 | **96009** | **52415** | **148424** | **0.0459** |

- Average tokens per request: **296.8** (input 192.0, output 104.8)
- Estimated cost per request: **$0.000092**
- Pricing assumption: $0.15/M input tokens, $0.6/M output tokens (configured estimate; check the provider's current price list).
- Narrator rewrites rejected for changing a number: 0; failed calls that fell back to the factual draft: 0; rate-limit retries: 470.

Scope of model use: the model only rewrites the `rationale` prose. Allocations, metrics, comparisons, citations and validation are deterministic code. Cached responses (by prompt hash) make reruns issue zero calls and reproduce the same bytes; tokens counted above are those of calls actually made in this run.
