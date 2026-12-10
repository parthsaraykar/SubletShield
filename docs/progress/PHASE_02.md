# Phase 2 Completion Report — Real data, open-weight AI, RAG and agentic investigation (2026-12-10)

Legend:
- **VERIFIED REAL:** real external calls succeeded and are logged.
- **TESTED:** implemented and independently tested in software, offline.
- **MOCKED:** implemented, with integration tested only against mocked transports.
- **BLOCKED:** needs a credential, a manual step or an owner decision.
- **PROPOSED:** not built.

No result in this phase measures real-world scam-detection accuracy. No billing was enabled, nothing was deployed
and no held-out data was used.

## 1. Status by area
| Area | Status | Evidence |
|---|---|---|
| Phase 2.0 safety corrections (external review X1–X8) | TESTED | `test_phase2_safety_regressions.py` (failed on `edf1522`, pass now) |
| Speaker-attributed conversation turns, rules v3.2 | TESTED | regressions + Playwright attribution test |
| Address parser v2 + Boston geography | TESTED | 13 address regression cases |
| Live City of Boston records (assessment, SAM, RentSmart, violations) | **VERIFIED REAL** | live tests 3/3; `live_end_to_end_boston.log`; recorded replay tests |
| HUD SAFMR loader + snapshot rent provider | TESTED (synthetic workbook) / data BLOCKED | HUD returns AWS WAF challenge to automated download |
| Rent semantics (metadata validation, rooms, utilities, staleness) | TESTED | `test_rent_engine_phase2.py` |
| PII redaction | TESTED | `test_redaction.py` |
| Quota enforcement (strict, UTC, per-analysis, concurrency, overage, no refund) | TESTED (incl. real Postgres functions) | quota + DB tests |
| Cloudflare text / vision / embeddings / tool calling | MOCKED / BLOCKED (credentials) | `test_ai_providers_mocked.py` |
| Contextual conversation analyzer (quote validation, coverage) | MOCKED | same + review regressions |
| Screenshot upload, sanitisation, consent, reviewable extraction | TESTED (sanitisation) / MOCKED (vision) | upload + extraction tests, Playwright |
| RAG kb-v1: ingestion (real pages), BM25, Postgres FTS, hybrid RRF | TESTED (keyword incl. real corpus in Postgres) / vector BLOCKED (no embeddings) | `test_rag.py`, DB corpus test |
| LangGraph workflow, trace, bounds | TESTED | `test_graph_and_explainer.py`; all prior tests pass on the graph |
| Grounded model explanations | MOCKED | explainer validation tests |
| Image reverse search | BLOCKED (billing decision) | UNKNOWN with manual instructions |
| Saved reports / accounts | PROPOSED (not enabled) | schema hardened only |
| Hosted Supabase | BLOCKED (project/credentials) | local PG16 only |

## 2. Test results (logs: `docs/review/phase_02_logs/`)
| Suite | Result |
|---|---|
| Backend pytest (SW + SYN + recorded INT + MOCKED + DB) | **2,304 passed**, 3 skipped (opt-in live) |
| — DB (local PostgreSQL 16 + pgvector, non-superuser roles) | 34 passed; 0 leftover DBs/roles |
| Live INT (data.boston.gov) | 3/3 passed |
| Playwright (static export + uvicorn; desktop + Pixel 7) | 13 passed |
| Lint / typecheck / OpenAPI drift / static build | clean / clean / current / OK (no secrets in `out/`) |
| Dev conversation diagnostics (synthetic, designer-authored, tuned) | v3.0 24/35 → v3.1 29/35 → v3.2 32/39 (set v2); `false_passed_on_risky_cases = []` |
The count of 2,000 status combinations is one exhaustive software test. It is **not** 2,000 real-world examples.

## 3. Real measurements
- **Live analysis (real Boston records):** 2.19 s end to end; property lookup 628 ms; retrieval 4.8 ms.
- **Model latency, tokens and neurons:** not measured (no credentials). Estimates are in
  `INFERENCE_COST_ANALYSIS.md`.

## 4. Reviews
- External Phase 1 review findings are recorded and reproduced in `docs/review/PHASE_01_EXTERNAL_CODE_REVIEW.md`.
- The Phase 2 adversarial self-review found 5 HIGH, 5 MEDIUM and 3 LOW issues, all fixed:
  `docs/review/PHASE_02_SELF_REVIEW.md`.

## 5. Documentation
`LIVE_DATA_INTEGRATION.md`, `RAG_DESIGN.md`, `AGENT_WORKFLOW.md`, `INFERENCE_COST_ANALYSIS.md`,
`MODEL_BENCHMARKS.md` (protocol only), updated `ARCHITECTURE.md` §9, `THREAT_MODEL.md`, `DECISION_LOG.md`
(D-20…D-33), `MASTER_PROGRESS_REPORT.md` (M11–M21), `research/PROJECT_REPORT.md`, `research/LIMITATIONS.md`.

## 6. Consolidated credential and manual-step checklist (owner)
Every item is optional and independent. Without it, the matching check stays "Not verified", never "passed".
Store secrets only in a git-ignored `backend/.env` (never commit) or in the host's secret manager.

1. **Cloudflare Workers AI** (contextual conversation analysis, screenshot reading, explanations, embeddings)
   - In a Cloudflare account (Free plan), copy the Account ID.
   - Create an API token with **Workers AI — Read** and **Workers AI — Edit**.
   - Set `SUBLETSHIELD_AI_ENABLED` to `true`, and set `SUBLETSHIELD_CLOUDFLARE_ACCOUNT_ID` and
     `SUBLETSHIELD_CLOUDFLARE_API_TOKEN` to your account ID and token.
   - **Meta licence (vision model only):** the account owner must accept it once by sending
     `{"prompt": "agree"}` to `@cf/meta/llama-3.2-11b-vision-instruct`. This is your decision, and I will not do it
     automatically.
   - Free tier: 10,000 neurons per day, reset at 00:00 UTC. Configured cap: 8,000. On the Free plan, exceeding the
     limit fails rather than bills. Do not upgrade to Workers Paid.
2. **Quota database** (required for AI calls in strict mode): either a hosted Supabase project, or local Postgres
   for development.
   - Hosted: create a Supabase Free project, then apply `supabase/migrations/*.sql` in order.
   - Set `SUBLETSHIELD_DATABASE_URL` to the **server-side** connection string. Keep it out of the frontend.
   - Local alternative: `SUBLETSHIELD_DATABASE_URL=postgresql:///<db>` (or `SUBLETSHIELD_QUOTA_STRICT=false` for
     in-memory quotas in development only).
   - Then re-run the RLS test matrix against the hosted project with real JWTs. This is a deployment gate.
3. **HUD SAFMR data** (rent benchmarks). No credential is needed.
   - Download the FY2027 SAFMR workbook in a browser from the HUD SAFMR page.
   - Run `cd backend && uv run python ingest_hud_safmr.py --xlsx <file> --fiscal-year 2027 --effective-date <date
     shown by HUD> --source-url <url>`.
   - If the loader reports a layout error, share the header row. The real column names have not been verified yet.
4. **RAG embeddings** (after items 1 and 2): `cd backend && uv run python ingest_knowledge.py --database-url
   "$SUBLETSHIELD_DATABASE_URL" --embed`.
5. **Google Cloud Vision Web Detection**: needs a billing account. Recommendation: keep it **off**. The photo check
   stays UNKNOWN, with manual reverse-search guidance.
6. **Optional:** a HUD USER API token (only if you prefer the API to the manual file), and fixing the npm cache with
   `sudo chown -R $(whoami) ~/.npm`.
7. **Your decisions:**
   - verify Zillow's research-data terms yourself, if you want ZORI context;
   - review City of Boston website reuse terms before redistributing page text.

After item 1 (and 2), run `cd backend && uv run python ../evaluation/run_conversation_dev.py --with-model` and the
model benchmark protocol in `MODEL_BENCHMARKS.md`. That produces the first real inference measurements.

## 7. Git
- **Repository:** local only, branch `main`, no remote.
- **Phase 2 commits:** from `0a85239` (Phase 2.0) up to the final Phase 2 commit; run `git log --oneline edf1522..HEAD`.
- **Not committed (git-ignored):** generated bundle files and the third-party text cache.

## 8. Review bundle
`docs/review/SubletShield_phase_02_review_bundle.zip`, built by `scripts/make_review_bundle.sh phase_02`, with a
SHA-256 manifest. It excludes credentials, `.env*`, dependency directories, caches, model weights and third-party page
text.

## 9. Recommended next phase
1. With your credentials: real model measurements on the dev set, prompt iteration on dev only, and the vision
   extraction evaluation on synthetic screenshots.
2. Load the HUD snapshot.
3. Build the Phase 3 held-out dataset, with annotators other than the rule author.
4. Verify hosted Supabase.
5. Deployment hardening (Turnstile, monitoring), then a small consented beta.
