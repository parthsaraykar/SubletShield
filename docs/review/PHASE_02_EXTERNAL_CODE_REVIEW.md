# Phase 2 — Independent External Code Review (ChatGPT), recorded 2026-12-10

Bundle reviewed: Phase 2, commit `3567f62`. Verdict: **CONDITIONAL APPROVAL** (foundation, real Boston data,
deterministic risk engine and LangGraph architecture accepted; release-blocking defects listed below).
These are software-verification results, not measurements of scam-detection accuracy.

## Independent verification (as reported by the reviewer)
- All 241 manifest entries matched their SHA-256 checksums.
- 90 compatible backend tests passed in the reviewer's environment. One attempted test failed because LangGraph was
  not installed there.
- Original logs report 2,304 backend passes, 34 database tests, 13 browser passes and 3 live Boston integration
  tests. These were not re-run by the reviewer.

## Findings and Phase 2.1 handling
| # | Finding (reviewer) | Reproduced? | Correction | Regression test |
|---|---|---|---|---|
| A1 | **Consent:** `/api/v1/analyses` had no consent gate for remote conversation analysis or explanations (only screenshots did) | yes — AI configured → provider called without any consent field | `ListingInput.consent_external_ai` (default false); registry creates AI providers only with consent; engine reports CONSENT_NOT_GIVEN; frontend opt-in with provider disclosure | `test_ai_configured_but_no_consent_means_zero_external_requests`, e2e consent test |
| A2 | **Explanations:** validator accepted "nothing further to verify. Proceed with the transaction.", "swimming pool and a signed lease", "$12" vs "$1200" (`_amounts` used `rstrip("0")`) | yes, all three | template is authoritative and default; `constrained_selection` (model only orders deterministic sentences); `experimental_freeform` dev-only with Decimal amounts, number + content-word grounding, unsafe-advice checks — documented as a heuristic safety net, not semantic grounding | `test_reviewer_explanations_are_rejected` (3), `test_amount_normalisation_is_exact`, `test_model_explanations_disabled_by_default` |
| A3 | **RAG not wired:** graph used local retrieval; `PgHybridRetriever` only tested in isolation | yes | provider-selected retriever (local BM25 / Postgres FTS / FTS+pgvector RRF) with fallbacks; trace records retriever, methods, chunk ids, latency; passages feed experimental context | `test_graph_invokes_the_configured_retriever`; production-env run shows `retriever=postgres-hybrid methods=KEYWORD_FTS` |
| A4 | **psycopg** listed as a dev dependency but needed at runtime | yes | moved to runtime deps; production-only env built and verified | `docs/review/phase_02_1_logs/production_env_verification.log` |
| A5 | **Quota race:** per-analysis limit 100, two concurrent 60-unit calls both accepted (120) | yes | atomic per-analysis reservations (in-flight/reported/unknown), shielded settlement on cancellation, overage on reservation's UTC day, inference retries disabled | `test_concurrent_calls_cannot_oversubscribe_analysis_budget`, `test_cancelled_call_keeps_reservation` |
| A6 | Outbound sanitisation not centralised; nested fields | design gap | `sanitize_outbound` applied in `CloudflareClient.run` to every string | `test_outbound_privacy.py` (3) |
| A7 | Function calling unused by the graph | — | investigated; not introduced into routing (see DECISION_LOG D-36); real probe prepared | `probe_cloudflare.py` |
| A8 | Client lifecycle, timeouts | design gap | shared clients closed on shutdown; AI stage deadline; overall deadline → 504, no partial report | consent test exercises shared client; deadline code review |
Raw pre-fix outputs: `docs/review/phase_02_1_logs/audit_regressions_before.log` (8/8 failed before corrections).
