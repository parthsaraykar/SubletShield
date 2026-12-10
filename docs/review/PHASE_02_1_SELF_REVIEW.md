# Phase 2.1 — Adversarial Self-Review (2026-12-10)

A fresh reviewer agent got the code and the claims to verify, but not the implementer's conclusions. It used mocked
transports only, with no real credentials or network access. Result: **no CRITICAL or HIGH findings**. The main
consent claim was verified by execution: AI fully configured, with consent absent, made 0 Cloudflare calls; with
consent there were 2 calls; demo scenarios made 0 calls. It reported 3 MEDIUM and 5 LOW findings. All were fixed or
documented, each with a regression test built from the reviewer's reproduction
(`tests/unit/test_phase21_review_regressions.py`; 12/12 failed before the fixes, logged in
`phase_02_1_logs/review_regressions_before.log`).

| # | Sev. | Finding | Fix | Test |
|---|---|---|---|---|
| M1 | MED | A hung explanation call turned a complete report into a 504. Retrieval and embeddings had no stage timeout. | Explanation runs under the AI stage deadline and falls back to `TEMPLATE (model timed out)`; retrieval has a 10 s timeout and records a limitation if it trips; settings reject any configuration where 2 × AI stage + retrieval ≥ overall deadline (defaults 30 / 10 / 90 s). | `test_hung_explanation_falls_back` |
| M2 | MED | The `experimental_freeform` validator accepted "This is not a scam.", "Pay the landlord with gift cards now.", "The checks were passed." (CAUTION), and swapped numbers. | The mode now **refuses to start unless `environment=development`**. Denials of risk and payment imperatives are rejected for every verdict; pass claims are rejected unless the verdict is CHECKS_PASSED. Numbers attached to the wrong quantity remain a documented limitation of the dev-only mode. | `test_freeform_rejects_contradictions` (7), `test_freeform_refused_outside_development` |
| M3 | MED | The hosted guard only looked at tables, but migration 0001 revokes privileges on **all** public objects. Applied migrations were never re-checked against their hashes. | The guard also covers views, materialized views, non-extension functions and foreign sequences. `--force` prints the exact revokes it will run. Applied-migration hashes are verified. | local dry run (21/21) |
| L1 | LOW | Query embeddings were sent without consent. The strings are fixed, but *which* ones get sent reveals the detected signals. | Embeddings are sent only with consent; otherwise Postgres FTS runs keyword-only. | consent test path |
| L2 | LOW | The sanitizer skipped dict keys, tuples, sets, bytes, long integers and digit lists, and exempted any all-integer list. | Keys redacted; tuples and sets normalised; bytes removed; integers of 7+ digits redacted; digit lists removed; only the `image` key may carry an integer array. | `test_sanitizer_covers_keys_tuples_ints` |
| L3 | LOW | Cancellation during `backend.reserve` leaked in-flight budget. A call cancelled while queued was charged in full. | Reserve is shielded: cancellation releases the in-flight hold and settles any late reservation at 0. A call that never started is charged 0. | `test_cancel_during_reserve_releases_in_flight`, `test_cancel_before_call_started_charges_nothing` |
| L4 | LOW | Lowering the daily limit only takes effect on the next UTC day. Overage is capped at the limit and isn't stored on the reservation row. | **Documented** (conservative: further calls are blocked). The audit-trail improvement is deferred. | — |
| L5 | LOW | `verify_production_env.py` passed through the full environment, so it could pick up real credentials. | The subprocess now gets a minimal environment with AI forced off. | production-env log |

## Verified sound by the reviewer
- **Consent:** enforced on every route. Tool calling is not wired into the app.
- **Explanations:** the template is the default. Constrained facts contain no interpolated user text, and the
  verdict fact is always first.
- **Quota:** atomic per-analysis reservation; settlement shielded against cancellation; a failed settle keeps the
  charge; no double settlement; overage charged to the reservation's day; no inference retries.
- **RAG wiring:** the graph uses the configured retriever. The trace holds only names, ids and latency.
- **Lifecycle:** shared clients are closed on shutdown, and the 504 response contains no partial report.
- **Database:** migrations 0004/0005 grant nothing to anon/authenticated.
- **Activation scripts:** the Llama licence needs a typed confirmation, and no secrets are printed.
- **Tests:** none were weakened.
