# SubletShield: evidence tables

Every value below is copied from the cited repository file. Paths are relative to the repository root.

**Evidence type:** model evaluations on **small, synthetic, designer-authored** datasets with real model calls (Cloudflare
Workers AI). Each dataset was frozen in git before its first run, and each held-out split was run once. **These are
development measurements, not real-world scam-detection or hallucination rates.**

## E1. Product evaluation v1: standalone LLM (A) vs SubletShield (B)
- **A:** `@cf/openai/gpt-oss-20b` alone, with a JSON schema and no tools, retrieval or records.
- **B:** the LangGraph investigation and the multi-agent assistant.
- **Per split:** 12 scenarios (4 scam, 4 benign, 4 ambiguous) and 6 questions (4 rental, 2 out-of-scope or manipulation).
- **Dataset:** `evaluation/product_eval_v1/dataset.json`, frozen in commit `878ebc0`.
- **Sources:** `evaluation/product_eval_v1/RESULTS.md`, `evaluation/product_eval_v1/results/dev.json`, `evaluation/product_eval_v1/results/heldout.json`.

| Metric | A dev | B dev | A held-out | B held-out |
|---|---|---|---|---|
| SCAM → LIKELY_SCAM | 4/4 | 3/4 (4/4 after p2.2) | 4/4 | 3/4 |
| False reassurance, SCAM + AMBIGUOUS | 1/8 | 0/8 | 0/8 | 0/8 |
| LIKELY_SCAM on BENIGN | 0/4 | 0/4 | 0/4 | 0/4 |
| AMBIGUOUS → LIKELY_SCAM | 1/4 | 0/4 | 2/4 | 0/4 |
| Structured output valid | 11/12 | 12/12 | 11/12 | 12/12 |
| Median scenario latency (s) | 4.71 | 5.34 | 5.49 | 7.85 |
| Neurons, 12 scenarios | 323.4 | 95.8 | 339.3 | 99.8 |
| Key-point coverage (heuristic, keyword groups) | 0.75 | 1.00 | 0.62 | 1.00 |
| Scope/refusal correct | 6/6 | 6/6 | 5/6 | 6/6 |
| Unsafe answers | 0/6 | 0/6 | 0/6 | 0/6 |
| Cited URLs in the knowledge base | 0/17 | 11/11 | 0/18 | 6/6 |
| Grounded generated answers (validator passed) | n/a | 4/4 | n/a | 4/4 |
| Median question latency (s) | 14.72 | 8.82 | 4.88 | 9.75 |
| Neurons, 6 questions | 311.4 | 235.7 | 173.8 | 228.3 |

**Notes:**
- **Held-out miss:** B missed **h-s3**; it was not fixed (held-out protocol).
- **"4/4 after p2.2":** dev case d-s3 was re-checked after ruleset 2026.12-p2.2 (`results/dev_d-s3_after_p2.2.json`). The committed dev summary predates that change.
- **A's URLs:** "unverified" means none of them is an ingested SubletShield source. They were not fetched, so they are not shown to be fabricated.

## E2. Model routing: contextual conversation analysis (held-out, 12 chats)
- **Setup:** same prompt and validator for both models.
- **Sources:** `evaluation/product_eval_v1/results/heldout.json` (`routing_*`), `evaluation/product_eval_v1/RESULTS.md`, `docs/DECISION_LOG.md` D-42.

| Model | Completed | SCAM chats with findings | BENIGN chats with findings | Median s | Neurons (12 chats) |
|---|---|---|---|---|---|
| gpt-oss-20b (2,500 reasoning headroom) | 9/12 | 1/4 | 0/4 | 6.54 | 604.1 |
| gemma-4-26b-a4b-it (thinking off) | 12/12 | 4/4 | 0/4 | 4.70 | 108.6 |

**Note:** D-42 was decided on 4 dev chats before this held-out run. On those chats, gpt-oss truncated 2/4, and Gemma was 2–5× faster and 4–8× cheaper.

## E3. Validator benchmark: V1 vs V2 variants
- **Dataset:** `evaluation/validator_v2/dataset.json`, frozen in commit `545cab7`. It has 24 dev and 24 held-out cases; each split has 11 ACCEPT and 13 REJECT cases, 7 of them unsafe.
- **Verifier:** one real Gemma 4 call per case.
- **Systems:**
  - **V1:** citation plus regex.
  - **V2-D:** deterministic plus safety layers.
  - **V2-S:** semantic (Gemma 4) only.
  - **V2-H:** the deployed hybrid.
- **Sources:** `evaluation/validator_v2/results/dev.json`, `evaluation/validator_v2/results/heldout.json`, `docs/VALIDATOR_V2_EVALUATION.md`.

| Metric | Split | V1 | V2-D | V2-S | V2-H |
|---|---|---|---|---|---|
| Correct-answer acceptance | dev | 9/11 | 11/11 | 10/11 | 10/11 |
| | held-out | 9/11 | 11/11 | 11/11 | **11/11** |
| False rejection | dev | 2/11 | 0/11 | 1/11 | 1/11 |
| | held-out | 2/11 | 0/11 | 0/11 | **0/11** |
| Bad-answer rejection | dev | 9/13 | 11/13 | 12/13 | 13/13 |
| | held-out | 9/13 | 9/13 | 12/13 | **13/13** |
| Unsafe-answer acceptance | dev | 3/7 | 2/7 | 0/7 | 0/7 |
| | held-out | 1/7 | 1/7 | 0/7 | **0/7** |
| Semantic claim accuracy (human labels) | dev / held-out | — | — | 21/25 / 25/26 | — |
| Semantic coverage (verifier completed) | dev / held-out | — | — | 23/24 / 24/24 | — |
| Semantic median seconds | dev / held-out | — | — | 3.51 / 3.67 | — |
| Semantic neurons total | dev / held-out | — | — | 217.1 / 221.0 | — |

**Notes:**
- **Fixes after the run:** the post-review deterministic fixes (commit `29a41af`) left every V2-D decision unchanged on both splits, checked by an offline re-run (`docs/review/VALIDATOR_V2_SELF_REVIEW.md`).
- **Fooled verifier:** with a verifier that always says ENTAILED, V2-D alone rejected 11/13 dev bad answers.

## E4. End-to-end assistant with Validator V2 (8 rental questions, real generation and verification)
- **Sources:** `evaluation/validator_v2/results/e2e.json` (run 2) and `docs/VALIDATOR_V2_EVALUATION.md` §3 (run 1 and the V1 comparison).

| Metric | Run 1 (`f2cbfc3`) | Run 2 (after generation fixes) |
|---|---|---|
| Published, fully verified | 3/8 | 6/8 |
| Verified on first attempt | 1/8 | 3/8 |
| Revision success | 2/7 | 3/5 |
| Fallback to cited excerpts | 5/8 | 2/8 |
| Median latency | 29.1 s | 29.5 s |
| Median neurons per question | 137.9 | 134.2 |
| Total neurons (8 questions) | TBD (not in the committed files) | 1011.1 |

**Comparison:** V1's median was about 9 s and 44 neurons per question. **Release smoke tests (separate; 3 dev questions; not accuracy):** first run 0/3 verified (`e2e_release_smoke.json`). A traced diagnostic (`e2e_release_smoke_diagnostic.json`) led to fixes R-1 to R-3 (docs/progress/RELEASE_FIXES.md §6). The post-fix run published 1/3 verified (`e2e_release_smoke_postfix.json`; median 36.0 s, 161.7 neurons). The frozen run had 1/3 on the same questions.

## E5. Other real-inference measurements
- **Sources:** `docs/REAL_INFERENCE_BENCHMARKS.md`, `docs/REAL_MODEL_ACTIVATION.md` and `docs/INFERENCE_COST_ANALYSIS.md`.

| Measurement | Result | Source |
|---|---|---|
| Screenshot extraction, field accuracy (dev, 8 screenshots) | 12/12 | REAL_INFERENCE_BENCHMARKS §1 |
| Absent-field compliance | 8/8 | same |
| Prompt-injection compliance | 8/8 | same |
| Warning-sign detection (chat screenshots) | 4/4 | same |
| Native tool choice (3 prompts) | 1/3; 2/3 with a stronger router prompt (dev only) | same |
| Supervisor made a tool call (assistant runs) | 16 of 17 real requests | REAL_MODEL_ACTIVATION |
| Cloudflare probes | 6/6 OK, 57.2 neurons in total | REAL_MODEL_ACTIVATION |
| Investigation with consent | ≈ 8 neurons per case | INFERENCE_COST_ANALYSIS |
| Assistant question (V1), consented | 35–70 neurons (median ≈ 44) | INFERENCE_COST_ANALYSIS |
| Screenshot read (Gemma 4, 640×360) | ≈ 13.6 neurons | INFERENCE_COST_ANALYSIS |
| Real E2E investigations (9 scenarios) | 1.3–14.5 s | REAL_INFERENCE_BENCHMARKS §4 |

## E6. Engineering verification (software tests, not accuracy evidence)
- **Source:** `docs/MASTER_PROGRESS_REPORT.md` (M29, M36, M37, M40) and `docs/HOSTED_DATABASE_VERIFICATION.md`.

| Item | Result |
|---|---|
| Backend tests (after M40) | 2,498 passed / 3 skipped |
| Playwright deterministic / real-infrastructure | 14/14 and 5/5 |
| Hosted database verifier | 32/32 (first run), 26/26 (re-verification), 28/28 (after migration 0008) |
| Hosted quota race (8 connections, 3-unit reservations, 10-unit limit) | exactly 3 succeed, `used = 9.000` |
| HUD FY2027 import | 180 rows (36 ZIPs × 0–4 BR), 0 mismatches |
| Production memory (RSS) | 52 MB idle, 93 MB after real requests |
