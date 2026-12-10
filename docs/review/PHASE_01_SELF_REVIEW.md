# Phase 1 — Adversarial Self-Review (2026-12-10)

**Method.** After the vertical slice was complete, an independent reviewer agent was given the repository and
the product rules — but **not** the implementer's conclusions — and asked to break the system: construct inputs
that yield false CHECKS_PASSED, bypass the conversation rules, smuggle fixture data into LIVE results, crash the API,
bypass URL validation and find RLS gaps. It ran reproductions ([EXEC]) and code reading ([REASON]); it fuzzed
3,000 random LIVE inputs and 1,500 fixture variants (0 exceptions). The implementer also reviewed the UI screenshots.
Every CRITICAL, HIGH and MEDIUM finding was fixed; each fix has a regression test reproducing the original
counterexample (`backend/tests/unit/test_adversarial_regressions.py`, DB tests, limiter tests).

## Findings

| ID | Sev. | Finding | Fix | Regression evidence |
|---|---|---|---|---|
| C1 | **CRITICAL** | Negation/obfuscation bypasses: "Don't worry, just send me Apple gift cards", "not a scam lol, pay with gift cards", `gift-cards`, Cyrillic `gіft`, full-width text, `gift\ncards`, `bit coin`, "bank transfer first, then I'll show you" — all produced conversation PASSED and a demo with these messages reached **CHECKS_PASSED** [EXEC] | Conversation engine v2: NFKC + homoglyph folding + zero-width removal + hyphen/whitespace normalisation; negation only when a negator governs an acceptance verb; "not a scam" reassurances excluded from cautionary context; negated/cautionary HIGH mentions become `UNCLEAR_PAYMENT_MENTION` → status UNKNOWN (never PASSED); new patterns: bank transfer, "first … then show", abroad | `test_bypass_texts_are_high_risk` (11 cases), `test_bypass_texts_never_checks_passed_in_pipeline`, `test_negated_mentions_downgrade_to_unknown_not_passed` |
| H1 | **HIGH** | Conversation PASSED with no conversation: `payment_requests=[{}]` → PASSED; demo → CHECKS_PASSED with "no known scam patterns" [EXEC] | PASSED requires ≥ 40 chars of text regardless of payments; `toured_in_person=false` + irreversible payment ⇒ PAYMENT_BEFORE_VIEWING | `test_payment_request_without_text_is_not_passed`, `test_not_toured_plus_irreversible_payment_is_payment_before_viewing` |
| H2 | **HIGH** | False direct indicators → LIKELY_SCAM on benign text ("send photos before the viewing", "e-mail you when the keys…", "posted the ad… keys", "Some scammers ask for gift cards; I only accept checks", "The FTC warns about wire transfer…") [EXEC] | PAYMENT_BEFORE_VIEWING requires a money object; KEYS_BY_MAIL excludes e-mail/posted and needs keys as object; cautionary clauses (scam\*, warn\*, FTC, beware) downgrade; text hits are *direct* only when asserted in a payment context | `test_benign_or_cautionary_texts_are_not_likely_scam` (5 cases) |
| M1 | MEDIUM | URL validator bypass via full-width dots (`127．0.0.1`, `169.254.169．254`, `metadata.google．internal`) — IDNA maps them to internal hosts [EXEC] | Hosts must be plain ASCII `[a-z0-9.-]` (or IPv6 literal chars); rejects non-ASCII, percent-encoded and `..` hosts | `test_non_ascii_or_encoded_hosts_rejected` (6 cases) |
| M2 | MEDIUM | Landlord PASSED by user attestation said "nothing in public records contradicts…" even when no record was consulted; UI said only the conversation check runs [EXEC] | Summary states "Based on your statement…" and whether records were compared; UI preview copy corrected | `test_landlord_pass_by_attestation_is_labelled_and_live_never_claims_records` |
| M3 | MEDIUM | Hard-coded CHECKS_PASSED explanation claimed the conversation was checked when it was NOT_APPLICABLE [EXEC] | Explanation assembled from actual statuses; lists unchecked items | `test_checks_passed_explanation_reflects_not_applicable_conversation` |
| M4 | MEDIUM | Verbatim message excerpts would be persisted inside saved reports, contradicting the privacy design | Excerpts moved out of evidence summaries into `evidence.data.excerpt` / `signal.excerpt`; `AnalysisReport.for_storage()` strips them | `test_storage_form_strips_conversation_excerpts` |
| M5 | MEDIUM | Clients could INSERT their own analyses/results/evidence → forged verdicts, `expires_at=9999`, research consent without profile consent [REASON] | Reports, results and evidence are written only by the backend (service_role); `expires_at ≤ created_at + 365 days`; research-use consent requires profile research consent (RLS WITH CHECK) | `test_clients_cannot_write_reports_results_or_evidence`, `test_research_consent_requires_profile_consent`, `test_client_privileges_match_allowlist`, expiry CHECK case |
| M6 | MEDIUM | Rate-limit key used leftmost (spoofable) X-Forwarded-For; limiter memory unbounded with CPU-heavy pruning [REASON] | Rightmost XFF hop (only when `trust_forwarded_for`); amortised eviction of stale keys + LRU cap | `test_forwarded_for_uses_rightmost_address`, `test_rate_limiter_memory_is_bounded` |
| L1 | LOW | Property engine accepted any FOUND record without checking it is the same building | `same_location` cross-check → UNKNOWN on mismatch; limitation when ZIP missing | existing scenario suite (all records consistent) |
| L2 | LOW | Fixture rent source had no scenario guard | ZIP guard added | `test_scenario_expected_outcome` |
| L3 | LOW | 422 responses echo user-chosen *key names* of unknown fields | **Accepted**: names, not values; noted in threat model | — |
| L4 | LOW | `.env.example` contained a dead `SUBLETSHIELD_MODE` setting | Replaced with real settings | — |
| L5 | LOW | Future migrations could inherit Supabase default grants | Privilege allow-list test fails on any unexpected client grant | `test_client_privileges_match_allowlist` |
| S1 | LOW (UI, own review) | HIGH indicators rendered in amber like MODERATE; "via zelle" casing; fired-rules section did not explain precedence | Severity-coloured indicators; title-cased method; precedence sentence | screenshots |
| S2 | LOW (own) | `/ready` reported analyzer "deterministic-rules-v1" after the v2 rewrite | Label derived from `conversation.ANALYZER` | `docs/review/phase_01_logs/api_smoke.log` (original output kept, annotated) |

## Perspective summaries
- **Engineering:** contracts and invariants held under 4,500 fuzzed inputs; the weakest component was the
  hand-written regex layer — expected for a baseline and the main argument for measured LLM interpretation in E3/E4.
- **AI / research:** the conversation baseline is now explicitly conservative (unclear → UNKNOWN). This trades
  coverage for safety; E4 must report UNKNOWN rates alongside accuracy.
- **Security:** no CRITICAL security defects; SSRF validation gained ASCII-host enforcement, but DNS/redirect
  validation remains a prerequisite for any fetcher. DB write paths for reports are now server-only.
- **Product:** honesty of report text matters as much as the verdict (M2, M3). The limited-preview label now states
  exactly what runs.
- **Privacy:** storage form strips excerpts; nothing is stored in Phase 1 anyway.

## Remaining known weaknesses (not fixed in Phase 1)
- Regex baseline remains bypassable by paraphrase (verified: "Just send me the codes on the back of the card for the deposit." produces no signal); this is a
  documented limitation and a research target, not a solved problem.
- No speaker attribution: a student's own sentence can trigger a signal.
- Hosted Supabase RLS unverified; IP-based rate limiting is weak against distributed abuse.
