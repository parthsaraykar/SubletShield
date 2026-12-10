# Model Selection Report (Phase 1 — desk research only)

**No model has been called in Phase 1.** Everything below comes from official documentation read on 2026-12-10
(see `data/manifests/research/2026-12-10_official_docs_findings.md`). Task accuracy, structured-output reliability,
tool-calling accuracy, hallucination behaviour and latency are **unmeasured** and will be evaluated in Phase 2/3
using the protocol in `docs/EVALUATION_PLAN.md`.

## 1. Candidates verified on Cloudflare Workers AI

| Role | Model id | Verified capabilities | Verified price / neurons | Notes |
|---|---|---|---|---|
| Vision extraction | `@cf/meta/llama-3.2-11b-vision-instruct` | Text Generation + Vision; 128K context; "Zero data retention" tag; **no** Function-calling tag; **not** on JSON-mode list | $0.0485/M in, $0.676/M out; 4,410 / 61,493 neurons per M | Requires one-time Meta licence acceptance ("agree" request). Image via `messages` (top-level `image` deprecated) |
| Vision alternative | `@cf/qwen/qwen3.8-27b` | Vision + Function calling; 262,144 context | $0.45/M in, $3.20/M out | ~5× output cost of llama vision |
| Vision alternatives | `llama-4-scout-17b-16e-instruct`, `gemma-4-26b-a4b-it` (catalog names; full `@cf/...` ids to confirm) | Vision + Function calling (catalog tags) | not recorded | to compare in Phase 2 |
| Text reasoning / tools | `@cf/openai/gpt-oss-20b` | Function calling, Reasoning, Batch, Zero data retention; 128K; text only; accepts `response_format`, not on JSON-mode list | $0.20/M in, $0.30/M out; 18,182 / 27,273 neurons per M | licence not stated on Cloudflare page |
| Text alternative | `@cf/qwen/qwen3-30b-a3b-fp8` | Function calling, Reasoning | not recorded | |
| Embeddings | `@cf/baai/bge-small-en-v1.5` | "384-dimensional vector", max 512 input tokens | $0.0202/M; 1,841 neurons per M | dimension used in `knowledge_chunks.embedding vector(384)` |

**Not available:** Qwen2.5-VL-7B (brief candidate) is **not** in the Workers AI catalog; no small Qwen2.5
instruct chat model is listed.

## 2. Open-source vs open-weight
- "Open-weight with custom licence": Llama 3.2 (Meta Llama Community Licence, acceptance required on Workers AI);
  Qwen 3B-class weights are released under the Qwen licence per the Ollama library page.
- Apache-2.0 / MIT status of gpt-oss-20b and bge-small-en-v1.5 is **not stated on the Cloudflare pages** and is
  marked UNVERIFIED until checked against the model publishers' own licence files.

## 3. Structured output implications
Neither primary candidate is on the documented JSON-mode list. Design consequence: every model output will be
parsed and validated with Pydantic; invalid output → one bounded repair attempt → otherwise the check is UNKNOWN.
The LLM never sets the verdict (deterministic rules do), so a model failure can only reduce coverage.

## 4. Local models (Ollama)
Machine: Intel i5-8257U, 8 GiB RAM, no discrete GPU. Ollama library sizes: llama3.2:3b 2.0 GB, qwen2.5:3b 1.9 GB,
qwen2.5:7b 4.7 GB. No official RAM requirement found. **Estimate (not benchmarked):** ≤ 3B models may run on CPU
for development; 7B+ and all vision candidates are impractical. Per instructions no models were downloaded. The
deployed app must not depend on this machine.

## 5. Privacy
Cloudflare data-usage page: "Cloudflare does not use Customer Content processed by Workers AI to train AI models"
and processes it "only for as long as needed to provide the service". This is the provider's statement, not an
independently verified guarantee. SubletShield will still redact obvious PII (emails, phone numbers, ID-like
numbers) before external inference.

## 6. Provisional selection (to be confirmed by Phase 2 measurements)
- Vision: llama-3.2-11b-vision-instruct (lowest cost) vs llama-4-scout and gemma-4 on an extraction set.
- Text: gpt-oss-20b (function calling) vs qwen3-30b-a3b-fp8.
- Embeddings: bge-small-en-v1.5 (384-d) — small corpus, exact search.
Selection criteria and metrics: `docs/EVALUATION_PLAN.md` §5.

## Final selection after real activation (2026-12-10)
| Role | Model | Evidence |
|---|---|---|
| Text reasoning, native tool calling, grounded answers | `@cf/openai/gpt-oss-20b` | probes 6/6; supervisor made a tool call in 16 of 17 real requests; 8/8 validated grounded answers (eval) |
| Vision extraction + contextual conversation analysis | `@cf/google/gemma-4-26b-a4b-it` (Apache-2.0) | extraction 12/12 dev fields; held-out contextual analysis 12/12 completed and 4/4 scam chats with findings for 109 neurons, against gpt-oss 9/12, 1/4 and 604 neurons |
| Embeddings | `@cf/baai/bge-small-en-v1.5` | 384-d mean pooling; with the BGE query prefix |
Llama 3.2 11B Vision (the earlier choice) was dropped: its Meta licence needs an owner click-through, and Gemma 4 met the need
without it (D-41). Rates and capacity: INFERENCE_COST_ANALYSIS.md.
