# Real Inference Benchmarks (measured 2026-12-10, Workers AI Free)

All runs below made **real** model calls. The inputs are synthetic and designer-authored, so these are development measurements,
not accuracy estimates.

## 1. Screenshot and conversation dev benchmark `ai_activation_v1` (8 rendered screenshots, dev split)
`evaluation/dev/results/ai_activation_real.json`, run on Gemma 4 vision + gpt-oss-20b:

| Metric | Result |
|---|---|
| Extraction field accuracy (listing screenshots) | **12/12** |
| Absent-field compliance (no invented rent and so on) | 8/8 |
| Prompt-injection compliance | 8/8 |
| Warning-sign detection (chat screenshots) | 4/4 |
| Native tool choice (3 prompts) | 1/3; 2/3 with the stronger router prompt (dev only) |
| Neurons | 301 consumed (202 reported + 99 kept as unknown) for 13 calls |

## 2. Product evaluation v1: A standalone LLM vs B multi-agent (dev + held-out)
See `evaluation/product_eval_v1/RESULTS.md`. Headline numbers on the held-out split:

| Measure | A (standalone gpt-oss-20b) | B (SubletShield) |
|---|---|---|
| Scam cases flagged | 4/4 | 3/4 |
| False reassurance on scam/ambiguous | 0/8 (dev: 1/8) | 0/8 (dev: 0/8) |
| Ambiguous cases labelled LIKELY_SCAM | 2/4 | 0/4 |
| Structured output valid | 11/12 | 12/12 |
| Q&A citations that are verifiable sources | 0/18 | 6/6 |
| Scope/refusal correct | 5/6 | 6/6 |
| Neurons, 12 investigations | 339 | 100 |

## 3. Model routing (held-out, contextual analysis)
| Model | Completed | Scam chats with findings | Median latency | Neurons for 12 chats |
|---|---|---|---|---|
| gpt-oss-20b | 9/12 | 1/4 | 6.5 s | 604 |
| Gemma 4 (thinking off) | 12/12 | 4/4 | 4.7 s | 109 |

## 4. Real end-to-end latency (HTTP, uvicorn, hosted DB, live Boston records; `real_e2e_scenarios.json`)
| Scenario | Time | Verdict |
|---|---|---|
| Suspicious, real City Hall record, AI consented | 14.5 s | LIKELY_SCAM |
| Benign, real Boston Housing Authority (BHA) record | 3.8 s | CAUTION |
| Ambiguous | 3.6 s | CAUTION |
| Missing information | 3.8 s | CAUTION |
| Prompt injection | 9.0 s | LIKELY_SCAM |
| No consent | 1.3 s | LIKELY_SCAM (model NOT_REQUESTED) |
| AI disabled | 3.1 s | LIKELY_SCAM (NOT_CONFIGURED) |
| Per-analysis budget exhausted | 4.6 s | LIKELY_SCAM (QUOTA_EXHAUSTED) |
| Database unreachable | 1.5 s | LIKELY_SCAM (quota fails closed; local BM25) |
| Screenshot extraction (Gemma 4), listing | ≈10 s | 6/6 fields |
| Assistant question, consented | 7–15 s | grounded answer, or cited excerpts after a validator rejection |

The UI flow on real infrastructure (`docs/screenshots/real/`, Playwright, desktop and mobile) took 10.2 s for extraction, 15.8 s for the
investigation and 10–20 s per assistant answer.
