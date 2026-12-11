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

## 6. Release smoke-test failure analysis and targeted corrections (2026-12-11)

### 6.1 Evidence
- **Original smoke test** (00:06 UTC, `e2e_release_smoke.json`): 0/3 verified. The file kept traces but no texts.
- **Diagnostic rerun** on the same 3 dev questions (`diag_smoke.py`, `e2e_release_smoke_diagnostic.json`): it captured every raw model response (finish reason, token usage, content) and every validator result. Outcome: d-q1 verification unavailable, d-q2 partially supported, d-q3 **verified**. The variation at `temperature: 0` shows outcomes are not deterministic run to run.

### 6.2 What failed, where, and why
| Question | Stage that failed | Actual error | Category | Cause |
|---|---|---|---|---|
| d-q1 (deposit before viewing) | `safety_check` (draft 1) | `PAYMENT_INSTRUCTION` on "Paying a deposit before seeing the apartment can expose you to scams" and "If you do decide to pay a deposit…" | validation | The second is a correct rejection (conditional permission to pay). The first is a **probable false positive** (a warning phrased with a gerund subject). The rule is left unchanged, as no weakening of safety checks is authorized. |
| d-q1 | `verification` (after revision) | original run: 1 claim `NOT_SUPPORTED`; diagnostic: Gemma `ReadTimeout` at 30.5 s (`VERIFICATION_UNAVAILABLE`) | validation / upstream latency | **R-1 (below).** The timeout is an upstream latency event; it failed closed as designed. |
| d-q2 (who owns a building) | `safety_check` (draft 1) | `ACCUSATION` on "…a matching name alone does not guarantee the person you're dealing with is the true owner, as scammers can copy public records" | validation | Generic caution. Probably a **false positive**, but it is a policy decision for the owner; the rule is unchanged. |
| d-q2 | `verification` (after revision) | 1 claim `NOT_SUPPORTED`: "The assessment record lists the owner's name **and contact information**" (Gemma: the evidence does not say contact information is listed) | validation, **true catch** | A model overstatement, caught. **R-1:** the revision never saw this problem. |
| d-q3 (gift-card hold) | `rental_guidance`, then `revision` | `JSONDecodeError`, then `ValidationError` | inference / configuration | **R-2/R-3.** In the diagnostic, the same question's draft used **1,780 of 1,868** completion tokens (95%; about 6,300 characters of reasoning). An answer cut off at the limit produces partial JSON, which `_extract_text` passed on as content, so it surfaced as a JSON parse error. |

**Quota:** not a cause; the hosted counter was 0 at the start. **Timeouts:** one Gemma read timeout, in the diagnostic only. **Configuration:** the generation token limit (R-2).

### 6.3 Root cause (primary)
In mode H, `validate()` skipped semantic verification whenever a deterministic or safety rule fired. The single
allowed revision was therefore told only about the rule violation. Unsupported claims in the same draft were found
only after the revision budget was spent. This explains both original d-q1 and d-q2 failures, and the diagnostic
d-q2 failure.

### 6.4 Targeted corrections (commit `7b696ae`; tests `tests/unit/test_release_smoke_fixes.py`, 9 tests)
- **R-1:** `validate(…, verify_despite_violations=True)` on the graph's first pass only. Claims without a violation of
  their own are still verified, so the revision gets the complete problem list.
  - Status is unchanged: any deterministic or safety violation is still `REJECTED`.
  - Claims that are themselves blocked are not sent to the verifier.
  - A verifier outage in this mode keeps `REJECTED` (the revision still happens).
  - The default is off, so the frozen-benchmark path is unchanged: a V2-D replay found 0/48 decisions differ.
- **R-2:** generation `max_tokens` raised from 1,100 to 1,800, with the 768 reasoning headroom unchanged. Billing still settles on reported usage.
- **R-3:** `finish_reason=length` with partial content raises a named `SourceFailed("…truncated…")`, shown in the trace, instead of a misleading JSON error. It fails closed.
- **Not changed:** safety rules, thresholds, prompts, the verifier, the revision limit (1), timeouts, and the frozen dataset and results.

### 6.5 Post-fix bounded smoke test (`e2e_release_smoke_postfix.json`, 3 dev questions, 442.9 neurons)
| Question | Path | Published |
|---|---|---|
| d-q1 | draft rejected (`PAYMENT_INSTRUCTION`, `UNSUPPORTED_LEGITIMACY`); **Gemma checked the 2 clean claims on the first pass (R-1)**; the revision passed all layers, 4/4 entailed | **verified** |
| d-q2 | draft rejected (`ACCUSATION`, `LEGAL_UNSUPPORTED`); the revision again contained an `ACCUSATION` match | cited excerpts |
| d-q3 | draft rejected (`PAYMENT_INSTRUCTION`, `SCOPE_MISMATCH`, `REPORT_UNAVAILABLE`, 1 `NOT_SUPPORTED`); the revision still had a listing-specific claim with no report (`SCOPE_MISMATCH`) | cited excerpts |

**Summary:** 1/3 published verified (0/3 before the fixes; 1/3 in the frozen run on these questions). Median 36.0 s, 161.7 neurons. Every real stage ran: the gpt-oss supervisor, generation and revision; Gemma verification; deterministic and safety layers. No truncation occurred.

**Interpretation:** R-1 worked as intended on real calls. The remaining fallbacks are revisions that **still violated a rule**, which is the rules doing their job, so they are not fixed by relaxing them. With n=3 this is not an accuracy measurement.

**Release gate:** public AI stays **disabled** pending the owner's decision. The candidate `ACCUSATION` false positive (§6.2) is a policy question for the owner.

### 6.6 Production proxy check and fix R-4 (2026-12-11)
- **Finding (production):** parallel bursts of 60 no-AI requests from one machine passed a 20/min limit 59/60 and 49/60
  times. The middleware keyed on the rightmost `X-Forwarded-For` entry. On Render that entry is a Cloudflare edge IP and
  varies per connection, consistent with a third-party write-up (rohitpaulk.com/articles/render-rails-remote-ip) that is
  not official Render documentation.
- **Fix R-4 (`f16aaa1`):** an opt-in `SUBLETSHIELD_TRUSTED_CLIENT_IP_HEADER` (Render: `cf-connecting-ip`) is the client
  key when present and single-valued; the XFF logic is unchanged as the fallback. Tests are in `test_security_utils.py`.
- **Verified in production after the fix:** the same burst gave **20 × 200 and 40 × 429**. Requests carrying a forged
  `CF-Connecting-IP` were refused by Cloudflare's edge (403 `server: cloudflare`) before reaching the app.
- **Not verified:** direct-to-origin access bypassing Cloudflare.
