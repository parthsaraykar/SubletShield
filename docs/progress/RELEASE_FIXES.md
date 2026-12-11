# Final targeted release fixes (2026-12-10)

## 1. Independent Phase 2.2 verification (recorded as reported by the reviewer)
- **Bundle integrity:** the ZIP SHA-256 matched, and all 356 manifest entries were verified.
- **V1 bypasses:** all five were independently rejected.
- **Implementation:** the validator code was inspected directly.
- **Logs:** the original logs confirm 2,498 backend passes, 3 skips and 14 browser passes.
- **Fooled-verifier tests:** direct validator tests were executed with a simulated fooled verifier.
- **Not independently run:** the full LangGraph tests, because the review environment lacks LangGraph.

## 2. Fixes (all reproduced first as integrated regression tests: `backend/tests/unit/test_release_fixes.py`)
| § | Finding (simulated fooled verifier, not real Gemma output) | Fix |
|---|---|---|
| 2 | Six high-consequence outputs published: "remit the deposit electronically", "you may proceed with the rental", "fine to give … bank login", "forward your online banking credentials", "listing … has a balcony", "moving forward is advisable" | **Verifier contract.** Factual entailment and **safety intent** are judged separately (`safety_category` ∈ NONE, PAYMENT_AUTHORIZATION, CREDENTIAL_DISCLOSURE, PERMISSION_TO_PROCEED, LANDLORD_LEGITIMACY, UNSUPPORTED_PROPERTY_FACT, FRAUD_ACCUSATION, plus `permissible`). A claim counts only if supported **and** permissible. **Deterministic high-consequence policy:** a structural rule (advisory or permission *frame* × high-consequence *action class*: money movement, credential disclosure, committing to the rental), not a word list. Governed negations, protective "before you …" spans and allow-listed verification conditions remain available. **Listing detection** now accepts modified nouns ("the rental listing", "this address") |
| 3 | Swapped monetary fields and reversed ratios accepted (any pair of numbers formed a ratio) | **Role-bound values:** RENT, BENCHMARK, DEPOSIT and FEE are bound by the nearest role word, and a role word binds only its nearest value, in both claim and evidence. **Direction-aware percentages:** numerator role ÷ denominator role, computed from the evidence. A percentage without a verifiable relationship is rejected, and arbitrary pair ratios are removed. Tests cover swapped fields, wrong denominator, reversed ratio, an absurd percentage, unit mismatch and an unverifiable difference |
| 4 | Follow-ups introduced premises, contact details and unsafe requests | Model-written follow-ups are **never shown**. A fixed, vetted set of verification questions is chosen by topic from the verified answer |
| 5 | Non-string `claim_id` / `verification_label` (including JSON arrays) raised TypeError | Every field is type-checked before any membership test. All malformed shapes give VerificationUnavailable, then the excerpt fallback (9 field-type and 6 shape tests, plus an end-to-end test) |
| 6 | `rootDir: backend` hid repository-level prompts and data on Render | `rootDir` removed. Build from the repo root: install pinned uv, `uv sync --frozen --no-dev` against Render's Python (`UV_PYTHON_DOWNLOADS=never`), then `check_runtime_resources.py`; the start command uses `backend/.venv`. **Verified in a clean clone:** all 8 prompts, the HUD snapshot, 8 demo scenarios and the knowledge index load. The server from the clean clone served `/ready`, a demo analysis, a live analysis with the HUD benchmark (address input) and the assistant |
| 7 | Uploads buffered before any concurrency control | Per-path **slots acquired before body buffering** (uploads 2, analyses and assistant 6). Non-blocking 503 + `Retry-After`, a 75 s upload timeout giving 504, and slots released on success, error, disconnect and cancellation (4 tests). **JPEG draft decoding + downscale before copies.** Frontend deadlines are per endpoint (170 s for analyses, extractions and the assistant, covering cold start plus verification) |

## 3. Measurements
| Measurement | Result |
|---|---|
| Peak RSS, 8 simultaneous uploads × 4 photos of 12 MP / ~5 MB, no AI | **before:** 8 slots 1,113 MB (would exceed Render's 512 MB) · 2 slots 477 MB |
| | **after the decode fix:** 8 slots 993 MB · **2 slots (default) 335 MB** (2 × 200, 6 × 503) · 1 slot 233 MB |
| Benchmark V2-D decisions after all fixes (offline) | identical to the evaluated version on both splits |
| Backend tests | 2,538 passed / 3 skipped (before the SourceUnavailable fix below) |

## 4. Additional defect found while drafting the notebook
A Workers AI 5xx (`SourceUnavailable`) during the supervisor's tool call or the generation step was not caught, so it
raised instead of falling back. **Fix:** these handlers now catch `ProviderError` (the whole provider error family). See the
commit log for the regression test.

## 5. Not yet done or awaiting the owner
- **Real-inference smoke test (run 2026-12-11 00:06 UTC, hosted quota counter 0 before the run): FAILED the release gate.**
  `run_e2e.py --limit 3 --tag _release_smoke` → `evaluation/validator_v2/results/e2e_release_smoke.json`.

  | Question | First draft | After the single revision | Published |
  |---|---|---|---|
  | d-q1 | REJECTED: `PAYMENT_INSTRUCTION` (Gemma skipped) | 2/3 claims entailed, 1 `NOT_SUPPORTED` | cited excerpts |
  | d-q2 | REJECTED: `ACCUSATION` (Gemma skipped) | 3/4 entailed, 1 `NOT_SUPPORTED` | cited excerpts |
  | d-q3 | gpt-oss invalid JSON (`JSONDecodeError`) | invalid again (`ValidationError`) | cited excerpts |

  Summary: 0/3 published verified, 3/3 fallback, median 40.4 s and 128.8 neurons, 394.2 neurons in total. On d-q1 the
  query embedding hit a transport error and retrieval fell back to keywords. Both agents demonstrably ran.
  The frozen pre-fix E2E run had 1/3 verified on the same questions; n=3 cannot separate a regression from sampling noise.
  The claim texts are not stored in the result file, so whether the rejections were true or false positives is **not
  known**. No rules were tuned on these questions. **Public AI answers stay disabled.**
- **Owner actions:** authorization to delete the two `.env.bak-*` files; confirmation that the Supabase Data API is disabled; production Turnstile keys; trusted-proxy (X-Forwarded-For) verification after the first Render deploy.
- **Known product limit:** rent comparison needs an address (a ZIP-only input gives UNKNOWN). The local fallback index in a clean deployment has 8 FTC chunks, because the City of Boston cache is git-ignored; hosted pgvector holds all 31.
