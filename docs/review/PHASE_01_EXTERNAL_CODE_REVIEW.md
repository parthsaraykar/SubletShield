# Phase 1 — Independent External Code Review (ChatGPT), recorded 2026-12-10

Reviewer: ChatGPT, inspecting the Phase 1 ZIP bundle (commit `edf1522`). Verdict: **Phase 1 conditionally approved.**
The findings below are recorded as relayed by the project owner. They are software-verification results, **not**
measurements of scam-detection accuracy.

## Independent verification results (as reported by the reviewer)
- All 161 manifest-listed files matched their SHA-256 checksums.
- 144 backend tests that could run in the reviewer's environment passed.
- One OpenAPI comparison failed **solely** because of HTTP 413/422 description text that differs between runtime
  environments.
- All 2,000 risk-status combinations were independently checked.
- The original database suite and Playwright browser suite could not be re-run in the review environment; the
  original logs report 2,190 backend and 10 browser tests passing (not independently confirmed).

## Findings reproduced locally before correction (2026-12-10, commit `edf1522`)
Raw output: recorded in `docs/review/phase_02_logs/phase2_regressions_before.log`.

| # | Finding | Reproduction on `edf1522` | Phase 2.0 correction | Regression test |
|---|---|---|---|---|
| X1 | **CRITICAL — false reassurance.** Matching live property record + matching owner name + user attestation + "Please send me the codes on the back of the card before I can reserve the apartment for you." | `CHECKS_PASSED` with PROPERTY/LANDLORD/CONVERSATION = PASSED | (a) USER_ATTESTATION can no longer establish landlord PASSED — only INDEPENDENT_VERIFICATION from a SubletShield-run source; user steps preserved as NEUTRAL context. (b) card-code patterns added. (c) rules alone can no longer establish conversation PASSED | `test_external_review_false_reassurance_scenario` |
| X2 | Conversation attribution: "Student: Can I pay with gift cards? / Landlord: Absolutely not, please come view the property first." | `LIKELY_SCAM` (GIFT_CARD_PAYMENT, HIGH) | structured turns with speaker role + attribution confidence; student turns never produce indicators; QUESTION/HYPOTHETICAL/refusal contexts; uncertain speakers never produce direct indicators | `test_student_question_is_not_attributed_to_landlord`, `test_unlabelled_text_with_unknown_speaker_gets_no_direct_indicator` |
| X3 | Absence of regex matches treated as a safe conversation | conversation PASSED from rules only | PASSED requires DETERMINISTIC_RULE **and** MODEL_INFERENCE supporting evidence (claim renamed `CONVERSATION_NO_WARNING_SIGNS_DETECTED`); otherwise UNKNOWN with explicit availability | `test_rules_alone_never_establish_conversation_passed` |
| X4 | Address parser removed place names: `25 Boston Street → 25 ST`, `12 Beacon Hill Avenue → 12 AV`, `100 Cambridge Street, Cambridge → 100 CAMBRIDGE ST` treated as Boston | exactly as reported | component parser (street / unit / municipality / state / ZIP), geography classification BOSTON / OUTSIDE_BOSTON / AMBIGUOUS / UNKNOWN using the probed Boston ZIP distribution, ZIP-conflict detection | `test_address_parser_keeps_place_names_in_street` (5), `test_conflicting_zip_is_flagged`, `test_unsupported_geography_is_not_looked_up`, `test_property_engine_reports_unsupported_geography` |
| X5 | Provider contracts lacked AMBIGUOUS / UNSUPPORTED_GEOGRAPHY; first record could be chosen | design gap | `LookupStatus` extended; engine refuses ambiguous matches; building vs unit `match_level`; provenance | see Phase 2.1 tests |
| X6 | Rent benchmarks trusted provider's relevance label | design gap | engine validates ZIP, rental type, bedrooms, effective date and source kind, recomputes relevance; utilities gap caps result at WARNING | `test_engines.py` rent tests, Phase 2.2 tests |
| X7 | LS-2/LS-3 counted engines as independent by category; ordinary bank transfers / remote landlords / mailed keys could be direct indicators | design gap | indicator `basis` observation ids; LS-2/LS-3 require disjoint bases; BANK_TRANSFER and KEYS_BY_MAIL MODERATE unless combined with payment/no-viewing context from the landlord; ruleset `2026.12-p2.0` | `test_risk_engine.py`, conversation tests |
| X8 | OpenAPI 413/422 descriptions runtime-dependent | `http.HTTPStatus` phrases differ across Python versions | explicit response descriptions in `routes.py` | `test_contract_drift.py` |
