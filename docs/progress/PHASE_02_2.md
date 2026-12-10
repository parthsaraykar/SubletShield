# Phase 2.2: Release preparation + Validator V2 (2026-12-10)

Start with:
1. `docs/progress/VALIDATOR_V2.md`: progress report (commits, agents, measured results, open items).
2. `docs/VALIDATOR_V2_ARCHITECTURE.md`: V1 root causes, the five alternatives compared, the design, contracts and decision rules.
3. `docs/VALIDATOR_V2_EVALUATION.md`: benchmark (frozen dev and held-out splits, real Gemma calls), E2E, cost and limitations.
4. `docs/review/VALIDATOR_V2_SELF_REVIEW.md`: fresh adversarial review (fooled-verifier threat model) and corrections.
5. `docs/DEPLOYMENT.md`: account checklist (GitHub, Render, Cloudflare Pages, Turnstile, Supabase) and release safeguards.
6. `docs/MASTER_PROGRESS_REPORT.md`: M38–M40.

Code: `backend/app/agents/validation/`, `backend/app/agents/guidance_graph.py`, `prompts/rental_guidance_v2.md`,
`prompts/claim_verification_v1.md`, `prompts/answer_revision_v1.md`, `backend/app/security/turnstile.py`,
`frontend/src/lib/turnstile.ts`, `render.yaml`, `frontend/scripts/write-headers.mjs`.
Evidence: `evaluation/validator_v2/` (dataset, runners, results), `docs/review/phase_02_1_logs/`.
Status: NOT deployed. It is waiting for the independent review of Validator V2 and the owner's authorization.
