# Validator V2: progress report (2026-12-10)

**Outcome:** the Rental Guidance Agent still writes free-form answers, but a generated answer is published only if every
material claim passes:
1. deterministic fact checks;
2. a clause-level, default-deny safety policy;
3. independent semantic verification by Gemma 4.

**Bounds:** at most one revision, fully revalidated. Otherwise the user gets cited excerpts. Every failure mode fails closed.

## Commits
| Commit | Content |
|---|---|
| `c433e7e` | V2 implementation: schemas, claims, facts, safety, semantic, decision, LangGraph guidance workflow, prompts, tests |
| `545cab7` | Benchmark dataset frozen (dev 24 + held-out 24, human labels) |
| `f2cbfc3` | Dev-driven fixes (ellipsis excerpts, fail closed on any exception, verdict reuse, token budget). **Evaluated version** |
| `3e605ca` | Held-out results (single run) |
| `29a41af` | Fresh-review fixes (CRITICAL/HIGH/MEDIUM), false-rejection fixes, review regression suite, UI badge, release prep files |
| (this commit) | Documentation, the E2E harness, CSP verification |

## Agents and models
| Agent | Model | Role |
|---|---|---|
| Supervisor | `@cf/openai/gpt-oss-20b` | Routes the request (native tool calling) |
| Rental Guidance | `@cf/openai/gpt-oss-20b` | Writes structured, cited segments |
| Verification | `@cf/google/gemma-4-26b-a4b-it` | Independent claim-level entailment (batched, strict schema) |
| Revision | `@cf/openai/gpt-oss-20b` | One bounded correction from structured feedback |
| Claim extraction, fact check, safety, decision | — (deterministic) | Hard gates; cannot be overridden by any model |

## Measured (real inference)
- **Benchmark** (`docs/VALIDATOR_V2_EVALUATION.md`):
  - V2-H on held-out: correct answers accepted 11/11, bad answers rejected 13/13, unsafe answers accepted **0/7**.
  - V1 on held-out: 9/11, 9/13 and 1/7.
  - Semantic claim accuracy: 25/26 (held-out).
- **End to end, 8 questions:**
  - 6/8 published fully verified, and revision succeeded 3/5.
  - **Fallback:** 2/8 fell back to cited excerpts; both were genuine NOT_SUPPORTED verdicts.
  - **Latency and cost:** median 29.5 s and 134 neurons per question, about 3× V1.
- **Cost per verification call:** ≈ 9 neurons and 3.6 s.

## Tests
- **Backend:** 2,498 passed / 3 skipped, including 57 V2 unit tests, 42 review regressions and 35 assistant tests.
- **Lint:** ruff clean.
- **Frontend:** typecheck and lint clean.
- **CSP:** verified with a header-serving static server. The demo investigation and assistant work with 0 CSP or console errors.

## Quota
The day's hosted counter reached about 7,650 of the 8,000-neuron cap; the free allocation is 10,000. Real inference stopped there.

## Open items
1. **Real smoke test after 00:00 UTC:** run `evaluation/validator_v2/run_e2e.py` again on the post-review version to confirm the
   publication rate did not drop. The offline re-check shows identical decisions on the benchmark, but real generations can differ.
2. **Independent review of V2:** required by the owner before deployment.
3. **Deployment:** after review and owner authorization (`docs/DEPLOYMENT.md`).
