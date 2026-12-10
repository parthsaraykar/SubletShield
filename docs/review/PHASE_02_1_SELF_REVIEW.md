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

---

## Activation review (2026-12-10): fresh independent adversarial reviewer
**Scope:** `git diff dbfc6c3..HEAD` (backend, supabase, frontend/src, prompts, eval scripts). The reviewer received the code,
not my conclusions. It executed probes with `SUBLETSHIELD_IGNORE_DOTENV=1`, fake providers and no network calls.
**Result:** 0 CRITICAL, 2 HIGH (both confirmed by execution), 5 MEDIUM, 6 LOW. **All fixed except M5, which is partly mitigated, and the documented residuals.**

| ID | Finding | Fix | Regression evidence |
|---|---|---|---|
| H1 | My new negation verbs (share/give/provide/enter) let "Don't give it to anyone else, send gift card codes" suppress a direct indicator. The old window could also cross "…, just send …" | Reverted the broad verbs; added a credential-specific negation that must directly govern the phrase. The negation window now stops at instruction breaks (`just`, `instead`, or a comma before an imperative); lists after a negation stay negated | `test_negation_words_elsewhere_cannot_hide_a_direct_request` (4 reviewer inputs); rules dev diagnostic unchanged |
| H2 | The assistant validator let through "Pay the deposit by Zelle now [1]", "appears genuine", "definitely a scam run by John Smith", and similar | Sentence-level payment check (a payment verb needs a protective qualifier), `_PASS_CLAIM`, legitimacy-claim and named-accusation patterns, extra risk-denial patterns | `test_review_h2_unsafe_answers_are_rejected` (7 inputs). The real grounded answers still pass: 0/8 rejected |
| M1 | Follow-up questions were not validated, and a string was split into characters | Strict list-of-strings check; unsafe follow-ups are dropped | `test_review_m1_unsafe_follow_ups_are_dropped` |
| M2 | Model JSON such as `[1,2]` or `[1e309]` caused an unhandled 500 | `parse_answer` validates the structure (object, finite small integers); failure falls back to excerpts | `test_review_m2_malformed_model_json_degrades_to_excerpts` (4 inputs) |
| M3 | The legal check was a substring test with a narrow vocabulary | Word-boundary match; vocabulary adds requires/entitled/sue/damages/penalty/rights/law(s) | `test_review_m3_legal_terms_need_whole_word_support` |
| M4 | The runtime role could UPDATE quota counters, so a leaked credential could reset the cap | Migration 0008: the quota functions are SECURITY DEFINER (`search_path=''`); all quota-table privileges and policies for `subletshield_app` were revoked | Hosted verifier `runtime_cannot_modify_quota_counters`, `runtime_cannot_read_quota_tables`; DB test; concurrency race still 3/8 |
| M5 | Rotating IPs could drain the shared daily neuron cap | Per-client daily AI allowance (default 40 consented requests). Over the allowance a request still runs, with a zero AI budget (QUOTA_EXHAUSTED) | `test_review_m5_per_client_daily_ai_allowance_degrades_to_no_model`. **Residual:** an attacker with many IPs can still exhaust the global cap. It fails closed (deterministic checks continue). A stronger defence (CAPTCHA, Cloudflare WAF rate rules) is future work |
| L1 | `fired_rules` was a free-text injection channel | Constrained to `^[A-Z0-9_.-]{1,16}$` | `test_review_l1_report_context_rule_ids_are_constrained` |
| L2 | Reported neurons of 0 or `inf` could under-count or block the quota | Value must be finite; below 99% of the token price, the token price is used instead | `test_reported_neurons_never_under_count_or_break` |
| L3 | The plaintext runtime password was sent in `ALTER ROLE` (and could be logged) | Client-side SCRAM-SHA-256 verifier; **the password was rotated** with it (login verified through the pooler) | `test_scram_verifier_matches_postgres_format_and_rfc_derivation` |
| L4 | Sequence grants covered every sequence | Only the `properties_cache` and `api_usage` sequences | Migration 0008 |
| L5 | A stale comment said query embeddings contain no user text | Comment updated; threat model T-ASSIST | — |
| L6 | Citation links were not scheme-checked | DB constraint `url ~ '^https://'` plus a UI check: only https links are rendered | Migration 0008; frontend |

**Process notes:**
- **The reviewer caught a regression I had introduced (H1).** My own test passed only because its phrase was 8 words long. The lesson: test the boundary of a regex window, not one convenient example.
- **The assistant validator was hardened after the held-out run.** This was a safety fix from the review, not tuning toward a metric. The stored held-out answers would all still pass it (0/8 rejected).
- **Residual risk:** the validators are lexical heuristics. They reduce, but cannot exclude, unsafe paraphrases. The excerpt fallback and the deterministic verdict remain the backstops.
