# Phase 2 — Adversarial Self-Review (2026-12-10)

**Method.** A fresh reviewer agent received the repository and the product rules, but not the implementer's
conclusions. It ran 1,500 fuzz inputs through the full graph (0 crashes) plus targeted counterexamples with mock
providers. No network calls were made. Every finding marked HIGH or MEDIUM, and all LOW findings, were fixed. Each
fix has a regression test reproducing the reviewer's counterexample: `tests/unit/test_phase2_review_regressions.py`
(16 of 19 failed before the fixes, recorded in `docs/review/phase_02_logs/phase2_review_regressions_before.log`).

**Headline.** No path to a false overall CHECKS_PASSED was found. This is partly *because* live landlord
authorization can never pass (D-20). Several conversation-level false PASSED results would have become verdict-level
CRITICAL bugs once an authorization source exists, so they were treated as HIGH.

| # | Sev. | Finding | Fix | Test |
|---|---|---|---|---|
| 1 | HIGH | A landlord's gift-card request pasted after a `Me:` line (or prefixed `10:32 Landlord:`) was absorbed into the student's turn and ignored, giving conversation PASSED. The `Tenant:` label was mapped to the student. | Unlabelled lines after a labelled turn start a new UNKNOWN/LOW turn; timestamps/dates stripped before label matching; `Tenant`/`Renter` no longer student labels; an *asserted* HIGH pattern inside a student turn blocks PASSED (UNCLEAR, never escalates). | `test_landlord_text_after_student_line_is_not_hidden` (3), `test_tenant_label_is_not_assumed_to_be_the_student` |
| 2 | HIGH | Silent truncation: 200 turns × 5,000 chars in parsing; the model saw 60 × 2,000 chars, yet PASSED was still possible. | No truncation in parsing (messages are capped at 20,000 chars anyway); `ContextualAnalysis.complete`; partial model coverage results in UNKNOWN. | `test_long_conversation_tail_is_still_analysed`, `test_partial_model_coverage_is_not_passed` |
| 3 | HIGH | LIKELY_SCAM via LS-2 from text of uncertain attribution ("Alex: …") plus low rent. | `RiskIndicator.counts_for_escalation`; false for uncertain speakers and model-only findings; LS-2/LS-3 use only escalating indicators (ruleset `2026.12-p2.1`). | `test_uncertain_speaker_cannot_drive_likely_scam` |
| 4 | HIGH | A model finding with a trivial quote ("the unit") counted as GIFT_CARD_PAYMENT HIGH and drove LIKELY_SCAM. | Quotes must be at least 12 chars and 3 words and contain the claimed pattern; model-only findings are capped at MODERATE and never escalate. | `test_model_only_trivial_quote_cannot_escalate` |
| 5 | HIGH | The explainer accepted "All checks passed … fine to send the 1,500 dollar deposit" on a LIKELY_SCAM report. | Unsafe-advice phrases forbidden for every verdict; reassurance phrases forbidden unless CHECKS_PASSED; the amount check covers `$`, `USD` and `dollars` forms. | `test_explainer_rejects_contradictions_and_unsafe_advice` (4) |
| 6 | MED | The UI turned LOW-confidence vision speaker guesses into `Landlord:` labels (HIGH confidence) on Apply. | Every extracted message starts as "Not sure"; the model's guess is shown only as a hint. | e2e unchanged; code review |
| 7 | MED | Extraction accepted rent 500 from "$1,500", bedrooms 1 from "2BR/1BA", ENTIRE_UNIT from "Room in shared apt". | Whole-number token match (thousand separators handled); unit context for bedrooms/lease; keyword support (and exclusion) for categories. Docs now state that source_text is itself model output, not OCR-verified. | `test_extraction_requires_whole_token_and_keyword_support` |
| 8 | MED | The quota under-counted: settlement was capped at the estimate (CJK 11× under), and providers refunded to a chars/4 guess when usage was unreported. | Conservative token estimate (1 token per non-ASCII char); actual usage is None unless reported, so no refund; overage is recorded via `record_quota_overage` (migration 0003; capped at the limit, which blocks the rest of the day). | `test_quota_records_overage_and_never_refunds_estimated_usage`, DB adapter test |
| 9 | MED | `5 Dartmouth Ct, Boston` was parsed as Connecticut and OUTSIDE_BOSTON; `12 Broadway Cambridge` was treated as Boston; two embedded ZIPs were not flagged. | Only MA is stripped in the street line; a trailing town name on a suffix-less street is recognised; multiple embedded ZIPs are flagged as a conflict. | `test_address_review_cases` (3) |
| 10 | MED | Ambiguity detection ran on at most 200 rows without checking CKAN `total`, so the first building of a truncated page could be picked. | `total > len(records)` results in AMBIGUOUS (race-free per-call flag). | `test_truncated_result_page_is_ambiguous` |
| 11 | LOW | "No need to tour, I never do showings, just Zelle the deposit" was not flagged. | New no-tour phrasings; combination rule gives HIGH. | `test_no_tour_phrasings_with_payment` |
| 12 | LOW | The dev runner reported `accuracy_exact_label` after tuning on the same set, merged PASSED/UNKNOWN, and had no attribution cases. | Metric renamed `dev_label_agreement_TUNED_ON_THIS_SET`; `false_passed_on_risky_cases` and `status_counts` added; dataset v2 includes 4 attribution/no-tour cases. | `evaluation/dev/results/rules_baseline_v3.2.json` |
| 13 | LOW | Synchronous image decoding blocked the event loop. | `run_in_threadpool(sanitize_image, …)`. | existing extraction API tests |

## Checked and found sound by the reviewer
- **Robustness:** 1,500 fuzz inputs ran with no crashes, and no values are echoed in 422 errors.
- **Privacy:** traces hold only statuses and counts, and the storage allow-list excludes turns, excerpts and owner
  names.
- **Isolation and attribution:** fixture data stays isolated from live reports, and a user's attestation is never
  upgraded to verification.
- **Rent:** rooms are never benchmarked against apartment rents, and the utilities cap applies.
- **Data access:** structured CKAN filters only, with no mailing addresses requested.
- **Quota and uploads:** strict quota mode holds; uploads are sniffed by content and have a pixel cap; nothing is
  sent to a model without consent.
- **RAG and database:** retrieval queries contain no user text; migration privileges are correct; individual
  evidence rows can't be deleted.

## Remaining known weaknesses
- **Rules:** English-only. Paraphrases outside the pattern families are still missed (Spanish example on the dev set).
- **Model components:** every model-dependent component is tested only with mocks.
- **Screenshots:** extraction cannot detect a misreading by the vision model itself, only internal inconsistency.
- **Rate limiting:** IP-based and in-memory.
- **Database:** hosted Supabase is not yet verified.
