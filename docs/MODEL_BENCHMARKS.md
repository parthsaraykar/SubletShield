# Model Benchmarks — NOT YET MEASURED

**No real model inference has been performed in Phase 2** (no Cloudflare credentials). Every model-related test is a
contract test against a mocked HTTP transport. This file records the configuration that will be benchmarked and the
protocol, and must not be read as performance evidence.

## Configured models (verified availability on developers.cloudflare.com, 2026-12-10)
| Role | Model id | Request format used | Output parsing |
|---|---|---|---|
| Contextual conversation analysis, explanations | `@cf/openai/gpt-oss-20b` | `messages`, `max_tokens`, `temperature: 0`, `response_format {type: json_schema}` (documented field) | output shape **undocumented**: accepts `{"response": str}`, OpenAI `choices[0].message.content`, or Responses-style `output[].content[].text` (type `output_text`); anything else → SourceFailed |
| Screenshot reading | `@cf/meta/llama-3.2-11b-vision-instruct` | documented `prompt` + `image` (byte array; marked deprecated in favour of messages, whose image format is undocumented) | `response` (documented) |
| Embeddings | `@cf/baai/bge-small-en-v1.5` | `text` (≤ 100), `pooling: "mean"` | `data` validated to 384-d |
Prompts: `prompts/conversation_analysis_v1.md`, `prompts/screenshot_extraction_v1.md`, `prompts/report_explanation_v1.md`
(SHA-256 prefix recorded by `contextual.prompt_text()`).

## Validation layers already implemented (tested with mocks)
Schema validation with one repair attempt; exact-quote verification for findings; student-turn rejection; extraction
values must be supported by the model's reported source text; explanation evidence-id grounding, forbidden
guarantee/accusation language, no unseen dollar amounts.

## Benchmark protocol (to run once credentials exist; dev split only)
1. Llama licence acceptance by the account owner (one request `{"prompt":"agree"}`).
2. `uv run python ../evaluation/run_conversation_dev.py --with-model` → `evaluation/dev/results/rules_plus_model_*.json`.
3. Record per call: latency, reported vs estimated tokens, estimated neurons (`api_usage` when DB configured).
4. Measures: schema-valid-first-try rate, repair rate, rejected-quote count, findings agreement with dev labels,
   student-attribution errors, prompt-injection compliance; screenshot extraction field accuracy on a synthetic
   screenshot set (to be created).
5. Compare vision candidates (llama-3.2-11b-vision vs llama-4-scout / gemma-4 if verified) only on dev data.

## Dev diagnostics that DO exist (rules only, no model)
`evaluation/dev/results/rules_baseline_v3.0.json` (24/35 exact labels) and `rules_baseline_v3.1.json` (29/35) on a
35-case synthetic set written by the rule author — circular and tiny; recorded to document failure modes, not
accuracy.
