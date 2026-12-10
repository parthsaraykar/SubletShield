# Phase 2.1 Completion Report — Audit corrections and real-AI readiness (2026-12-10)

Start `3567f62` → end: see `git log --oneline 3567f62..HEAD`. No billing, no deployment, no held-out experiments.
None of the results below measure real-world scam-detection accuracy.

## 1. Real-integration status
| Integration | Status |
|---|---|
| City of Boston records | **VERIFIED REAL**: opt-in live tests passed 3/3 again on 2026-12-10 |
| Cloudflare Workers AI (text, JSON, contextual, vision, embeddings, tool calling) | **BLOCKED (no credentials)**. Providers, probe script and benchmark runner are ready and mock-tested. No real call made. |
| Hosted Supabase | **BLOCKED (no project)**. Verifier is ready; dry run against a local DB passed 21/21 checks. Hosted RLS remains unverified. |
| HUD FY2027 SAFMR workbook | **BLOCKED (file not provided)**. Automated download is behind an AWS WAF challenge, which I won't bypass. |
| Real embeddings / pgvector semantic retrieval | **BLOCKED (needs AI + DB)**. The keyword path is verified locally and through Postgres in the graph. |
| Full local product demonstration (§16) | **NOT POSSIBLE YET**: it needs all of the above. |
I made no real inference calls, generated no embeddings and fabricated no verification.

## 2. Completion gates
| Gate | Result |
|---|---|
| Reproduce + fix independent audit defects | done: 8 audit regressions failed before the fixes and pass now |
| All existing + new regression tests | backend **2,331 passed** (3 opt-in live skipped), DB **34**, live Boston **3/3**, Playwright **14/14** |
| Production-only dependencies | verified: no-dev env 65 MB; startup 1.31 s; Postgres retrieval through the graph (137.5 ms); quota OK; **RSS 87.3 MB** |
| Consent enforcement | verified server-side: AI configured with no consent → 0 provider requests (test + reviewer execution) |
| Privacy-sensitive outbound requests | verified on captured mocked payloads (turns, nested context, tool args, embeddings, explanations, keys/tuples/ints) |
| Concurrent quota reservations | verified: per-analysis atomic, cancellation paths covered, global atomicity tested in DB |
| Actual RAG graph integration | verified: the graph invokes the configured retriever (spy test + production env through Postgres) |
| Real model probes | **blocked**: credentials |
| Real HUD ingestion | **blocked**: workbook |
| Fresh adversarial review | done: 0 critical, 0 high; 3 medium and 5 low, all fixed or documented |
| Frontend/backend/DB/browser tests | all green (logs in `docs/review/phase_02_1_logs/`) |
| Sanitized ZIP bundle + SHA-256 manifest | `docs/review/SubletShield_phase_02_1_review_bundle.zip` |

## 3. What changed (summary)
- **Consent:** `consent_external_ai`, default false. Without it, no conversation analysis, explanation or query
  embedding goes out. The frontend has an opt-in that names the provider, separate from screenshot consent.
- **Explanations:** deterministic text is authoritative and the default. `constrained_selection` lets the model only
  choose among verified sentences. Free text is dev-only and refused outside `environment=development`.
- **Quota:** atomic per-analysis reservations tracking in-flight, reported and unknown usage. Settlement and reserve
  are shielded against cancellation. Overage is charged to the reservation's UTC day (migration 0004). Inference
  retries are disabled.
- **Privacy:** one recursive outbound sanitiser at the only Cloudflare entry point.
- **RAG:** retriever chosen by configuration (local BM25 → Postgres FTS → FTS + pgvector RRF) with fallbacks. The
  trace records the retriever, methods, chunk ids and latency.
- **Reliability:** shared, closeable clients; AI stage, retrieval and overall deadlines (a timeout returns 504, never
  a partial report).
- **Dependencies:** psycopg moved to runtime.
- **Migration 0005:** explicit service_role policies, so the server no longer depends on BYPASSRLS. This was found by
  the verifier dry run.
- **Activation tooling:** `probe_cloudflare.py`, `verify_hosted_db.py`, `verify_production_env.py`, and the synthetic
  dev benchmark `evaluation/dev/ai_activation_v1` with its runner (mock-validated).
- **Function calling:** deliberately not added to routing (D-36); prepared as a real probe instead.

## 4. Remaining limitations
- **AI:** pattern-based redaction is imperfect. Experimental free-text validation is heuristic (numbers can be
  attached to the wrong quantity).
- **Quota:** a lowered daily limit takes effect at the next UTC day; overage is capped and not stored per reservation.
- **Data:** HUD data is not loaded and Zillow terms are unverified. Landlord authorization can never pass live.
- **Database:** hosted Supabase Auth/JWT has not been exercised.

## 5. Consolidated setup checklist (owner)
Secrets go only in `backend/.env` (git-ignored) or environment variables. I will never print them.
1. **Cloudflare (free plan):** follow `docs/REAL_MODEL_ACTIVATION.md` §1.
   - Copy the Account ID.
   - Create a token with Workers AI Read and Edit.
   - Add `SUBLETSHIELD_AI_ENABLED` (true), `SUBLETSHIELD_CLOUDFLARE_ACCOUNT_ID` and `SUBLETSHIELD_CLOUDFLARE_API_TOKEN`.
2. **Llama 3.2 vision licence:** your decision. If you approve, run `uv run python probe_cloudflare.py
   --accept-llama-license` and type the confirmation sentence.
3. **Supabase (free plan):** follow `docs/HOSTED_DATABASE_VERIFICATION.md`.
   - Use a dedicated project.
   - Add `SUBLETSHIELD_DATABASE_URL` to `backend/.env`.
   - Run `verify_hosted_db.py`, then `verify_hosted_db.py --apply-migrations`.
4. **HUD workbook:** download FY27 SAFMRs in a browser into `~/Downloads/`, then tell me. I will inspect the real
   layout, adjust the loader if needed, and ingest it.
5. **Then I will run:**
   - `probe_cloudflare.py [--vision]`;
   - `ingest_knowledge.py --database-url … --embed`;
   - `run_ai_activation_dev.py` (real mode);
   - the full local demonstration in §16;
   - recording everything in `REAL_MODEL_ACTIVATION.md` and `REAL_INFERENCE_BENCHMARKS.md`.

## 6. Recommendation
Provide items 1–4. A short Phase 2.1b will then finish the real activation, with measured latency, tokens and
neurons, and the full end-to-end demonstration. Phase 3 (held-out evaluation) should start only after that.

## Addendum: real infrastructure activation (2026-12-10)
Phase 2.1 was completed on real infrastructure. See `docs/progress/PHASE_02_1_ACTIVATION.md` (completion report) and
MASTER_PROGRESS_REPORT M29–M37.
