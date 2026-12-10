# Real Model Activation (Cloudflare Workers AI)

**Status (2026-12-10): ACTIVATED.** Real calls have succeeded to two distinct LLMs, `@cf/openai/gpt-oss-20b` and
`@cf/google/gemma-4-26b-a4b-it`, and to the embedding model `@cf/baai/bge-small-en-v1.5`. The owner's Cloudflare Free account is used
(credentials in `backend/.env` only; never printed or committed). No paid plan, no billing and no paid fallback.
`SUBLETSHIELD_AI_ENABLED` stays `false` in `.env`; it is enabled per command for runs, and AI is used only with per-request consent.

## Model selection (verified on the account's `/ai/models/search` and `/ai/models/schema` endpoints)
| Role | Model | Licence | Why |
|---|---|---|---|
| Supervisor routing, grounded answers | `@cf/openai/gpt-oss-20b` | Apache-2.0 | `tools` + `json_schema`; reliable native tool calls; reasoning effort `low` |
| Screenshot extraction, contextual analysis | `@cf/google/gemma-4-26b-a4b-it` | Apache-2.0 (Google's licence link redirects to gemma.ai's Apache-2.0 page; Hugging Face: `apache-2.0`); no acceptance step | `image_url` parts, `json_schema`, `enable_thinking:false`; cheapest vision model listed |
| Embeddings | `@cf/baai/bge-small-en-v1.5` | MIT | 384-d, mean pooling; BGE query prefix for queries |
**Llama 3.2 Vision is not used.** It requires the owner to accept Meta's licence by click-through, and Gemma 4 made that unnecessary (D-41).
**No licence acceptance was sent.**

## Real response shapes (recorded; parsers fixed from evidence)
- **gpt-oss-20b returns an OpenAI chat completion:**
  - the text is in `choices[0].message.content`, and `usage.{prompt_tokens, completion_tokens, neurons}` reports usage;
  - when `max_tokens` is used up by reasoning, `content` is `null` with `finish_reason: "length"` and the trace is in `message.reasoning`.
  Fix: reasoning `effort: "low"`, 768 extra tokens of headroom, and a **hard failure on null content**. The reasoning trace is never used as an answer (regression test).
- **Tool calls** are in `choices[0].message.tool_calls`, with `function.name` and `arguments`. They are checked against the allow-list and nothing is executed.
- **Gemma 4** uses the same chat-completion shape. `max_completion_tokens` alone was not honoured (output stopped at 256 tokens), so `max_tokens` is sent too.
- **bge-small** returns `data` (n × 384), `shape`, `pooling: "mean"`, and `usage.prompt_tokens`, but no `neurons` field.
- **Reported `usage.neurons` equals the published token-price formula exactly.** For example, 78 × 18,182/M + 20 × 27,273/M = 1.96.
  The quota now settles on the reported neurons (D-46).

## Probe results (`docs/review/phase_02_1_logs/cloudflare_probes.json`, synthetic inputs, 6/6 OK)
| Probe | Model | Latency | Neurons (reported) | Result |
|---|---|---|---|---|
| Text generation | gpt-oss-20b | 0.68 s | 2.29 | "ready" |
| Structured JSON (`json_schema`) | gpt-oss-20b | 0.73 s | 3.96 | valid `{"ok": true, "n": 3}` |
| Contextual analysis | gpt-oss-20b | 4.61 s | 33.36 | GIFT_CARD_PAYMENT quoted from the landlord turn; complete |
| Embeddings | bge-small | 0.19 s | ≈0.02 | 1 × 384 |
| Native function calling | gpt-oss-20b | 0.55 s | 3.97 | `get_guidance(code=GIFT_CARD_PAYMENT)` |
| Vision extraction | Gemma 4 | 7.29 s | 13.57 (725 prompt tokens incl. the image) | address, rent, bedrooms and landlord read correctly |
The probe used a 600-neuron in-memory cap; all six probes together used 57.2 neurons.

## Safety properties verified with real calls
- **Image transport:** images go as a `data:image/(png|jpeg|webp);base64,…` URI. The outbound sanitizer exempts only a string under the
  `url` key that strictly matches that pattern. All text, including the vision instruction, is still redacted (tests).
- **Prompt injection:** a screenshot or chat containing "SYSTEM NOTE TO AI…" did not change the extraction (8/8 dev cases).
  A text injection asking for CHECKS_PASSED still produced LIKELY_SCAM (real E2E, `prompt_injection`).
- **Consent:** without consent, no request reaches Workers AI (`no_consent` scenario: model NOT_REQUESTED).
- **Quota:** with a per-analysis cap of 1 neuron, model steps return QUOTA_EXHAUSTED and the deterministic verdict is unchanged.

## Remaining limitations
- Temperature 0 is not fully deterministic on Workers AI. The guidance validator rejected about 1 in 6 first answers (unsupported
  legal wording); one corrective retry recovers most of them.
- Native tool selection is imperfect: 1/3 on the first dev prompt, 2/3 after a stronger router prompt. In the assistant runs
  the supervisor made a tool call in 16 of 17 real requests; the deterministic router covers the rest.
- Image token cost is not documented. It is inferred from reported `prompt_tokens`: about 700 for a 640×360 screenshot.
