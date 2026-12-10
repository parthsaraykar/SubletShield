# Phase 2.1: Real infrastructure activation and product intelligence (completion report)

**Date:** 2026-12-10. **Starting commit:** `dbfc6c3`. **Gate:** stopped at the independent review gate. **Not
deployed publicly.** No billing, paid models or paid fallbacks were used.

## 1. What is now real (verified by execution)
| Component | Status | Evidence |
|---|---|---|
| Hosted Supabase (Postgres 17.12, pgvector 0.8.2), 7 migrations, RLS, least-privilege runtime role, real quota race | ✅ | HOSTED_DATABASE_VERIFICATION.md; `phase_02_1_logs/hosted_db_verification.json` |
| HUD FY2027 SAFMR (real workbook), 36 Boston ZIPs / 180 rows in hosted DB, 0 mismatches; effective date from the Federal Register | ✅ | DATA_SOURCE_FEASIBILITY.md §HUD real import |
| Workers AI: **gpt-oss-20b** + **Gemma 4 26B** (two LLMs), bge-small embeddings; real response shapes; measured neurons | ✅ | REAL_MODEL_ACTIVATION.md; `phase_02_1_logs/cloudflare_probes.json` |
| Hosted RAG (31 embedded chunks; hybrid FTS + pgvector RRF) connected to LangGraph and to the assistant | ✅ | RAG_DESIGN.md §Hosted activation |
| Multi-agent system: Supervisor (native tool calling), Multimodal Extraction, Scam Analysis, Rental Guidance | ✅ | AGENT_WORKFLOW.md; real traces |
| Open-ended rental assistant (`POST /api/v1/assistant`, UI under the report and on `/ask`) | ✅ | `test_assistant.py`; screenshots `docs/screenshots/real/04-*`, `05-*` |
| Screenshot → extraction → investigation → report → assistant, on real infrastructure, desktop and mobile | ✅ | `frontend/e2e-real/real.spec.ts` (5/5); `docs/screenshots/real/` |
| 9 investigation scenarios (suspicious, benign, ambiguous, missing info, injection, no consent, AI off, exhausted budget, DB down) + extraction + invalid upload + assistant | ✅ | `phase_02_1_logs/real_e2e_scenarios.json`; REAL_INFERENCE_BENCHMARKS.md §4 |
| A vs B evaluation (dev + frozen held-out) + model routing comparison | ✅ | `evaluation/product_eval_v1/RESULTS.md` |
| Production feasibility (production-only dependencies, real config): RSS 52 MB idle / 93 MB after real requests, against the 512 MB limit | ✅ (single process, not load-tested) | MASTER_PROGRESS_REPORT M36 |
| Data API disabled | 🟡 owner action | HOSTED_DATABASE_VERIFICATION.md §Data API |
| Public deployment | ⏸ awaiting owner authorization after review | — |

## 2. Bugs found only because real infrastructure was used (all fixed with regression tests unless noted)
1. **CRITICAL:** the hosted `reserve_quota` could not be resolved for float arguments, so AI could never have run in production (fail-closed).
2. **HIGH:** gpt-oss returns `content: null` when reasoning uses up the budget. The answer is never substituted with reasoning; effort is set to low with headroom.
3. **HIGH:** unit tests read the real `backend/.env` (hosted credentials). Tests are now isolated, and hosted tables were verified clean.
4. **HIGH (privacy):** httpx INFO logs wrote user-entered addresses and the account id into server logs. Fixed.
5. **HIGH:** the blanket function revoke in 0001 would have altered a Supabase platform function. It was rescoped.
6. **MEDIUM:** natural-language questions got empty FTS results (AND semantics), so migration 0007 adds OR-FTS.
7. **MEDIUM:** guidance retrieval hit its timeout in the scam case. Fixed with batched retrieval.
8. **MEDIUM:** gpt-oss contextual analysis truncated, so it is routed to Gemma 4 (D-42; confirmed on held-out).
9. **MEDIUM:** Gemma ignored `max_completion_tokens` alone, so `max_tokens` is sent too.
10. **MEDIUM (product):** bank-login requests were rated only MODERATE, leading to ruleset p2.2 (dev finding).
11. **Not fixed by design:** held-out miss h-s3 (would be tuning on held-out).

## 3. Model-driven vs deterministic (honest attribution)
- **Model-driven:**
  - extraction from screenshots (Gemma 4);
  - contextual conversation findings (Gemma 4; capped at MODERATE, never escalating alone);
  - request routing (gpt-oss tool calls);
  - grounded answers (gpt-oss, validated).
- **Deterministic:**
  - record lookups and HUD comparison;
  - conversation rules;
  - verdict, statuses and fired rules;
  - report explanations (template);
  - all safety validators.

## 4. Quota and cost
- **Daily total:** about 4,500 neurons on the hosted counter (cap 8,000; free tier 10,000).
- **Per operation:** an investigation costs ≈8 neurons and a question ≈44.
- **Capacity:** about 95 full sessions per day.

INFERENCE_COST_ANALYSIS.md has the full breakdown.

## 5. Owner actions needed
1. **Supabase Data API:** disable it, or un-expose `public` (Project Settings → Data API). The backend does not use it.
2. **Deployment authorization**, after the independent review: Cloudflare Pages for the frontend, Render Free for the backend.
   - **Render environment variables:** runtime `SUBLETSHIELD_DATABASE_URL`, Cloudflare credentials, `SUBLETSHIELD_AI_ENABLED=true` and `SUBLETSHIELD_CORS_ORIGINS`. **Never** set the admin URL on Render.
3. **Optional cleanup:**
   - remove the stray `db_pw` key from `backend/.env` (not read by the app);
   - delete the git-ignored `backend/.env.bak-*` backups once the new `.env` is confirmed. Both contain credentials.
4. **Academic deliverables:** Colab notebook, report PDF, slides, recording and submission ZIP (RUBRIC_EVIDENCE_MAP.md).

## 6. Independent review
- **Result:** a fresh adversarial reviewer found 0 CRITICAL, 2 HIGH, 5 MEDIUM and 6 LOW issues. **All HIGH and MEDIUM issues are fixed** with regression tests;
  M5 (quota draining) is mitigated with a per-client daily allowance, and the residual risk is documented.
- **Fixes include:** migration 0008 (quota functions SECURITY DEFINER; runtime role without quota-table access) and rotation of the runtime
  password using a SCRAM verifier.
- **Details:** `docs/review/PHASE_02_1_SELF_REVIEW.md` §"Activation review".

## 7. Final test status
- **Backend:** 2,392 passed / 3 skipped.
- **Database:** 36 local tests pass. The hosted verifier passes 28/28 after migration 0008.
- **Playwright:** 14/14 deterministic; 5/5 real-infrastructure (before the hardening). A real smoke test after the hardening passed: assistant grounded, analysis
  LIKELY_SCAM with the model completed.
