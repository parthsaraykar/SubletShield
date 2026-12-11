# Rubric → evidence map (final academic submission, due 2026-12-12 23:59 ET)

Every claim below points to an artifact in the repository. Status: ✅ done and verified · 🟡 partial · ⏳ not yet produced.

| Requirement | Status | Evidence |
|---|---|---|
| Functional multi-agent system | ✅ | `docs/AGENT_WORKFLOW.md` (roles, diagrams, real traces); `backend/app/agents/assistant.py` (Supervisor + Rental Guidance); `backend/app/extraction.py` (Multimodal Extraction); `backend/app/providers/contextual.py` (Scam Analysis); `backend/app/agents/graph.py` (LangGraph orchestration); traces in `docs/review/phase_02_1_logs/real_e2e_scenarios.json`, `docs/screenshots/real/05-ask-*.png` |
| ≥ 2 genuinely integrated LLMs (embedding excluded) | ✅ | `@cf/openai/gpt-oss-20b` + `@cf/google/gemma-4-26b-a4b-it`, real calls: `docs/review/phase_02_1_logs/cloudflare_probes.json`, `docs/REAL_MODEL_ACTIVATION.md`; both are used in the product path (server log in the real Playwright run) |
| Explicit model routing / selection rationale | ✅ | DECISION_LOG D-41, D-42; routing comparison (dev + held-out) in `evaluation/product_eval_v1/RESULTS.md`; `docs/MODEL_SELECTION_REPORT.md` |
| Interactive UI | ✅ | Next.js static app: `/`, `/analyze`, `/ask`; screenshots in `docs/screenshots/real/` (desktop + mobile); Playwright 14/14 deterministic + 5/5 real |
| Agent role descriptions + architecture diagrams | ✅ | `docs/AGENT_WORKFLOW.md`, `docs/ARCHITECTURE.md` (Mermaid) |
| Tool / function calling | ✅ | Native tool calling in the Supervisor (`ROUTE_TOOLS`); probe in `cloudflare_probes.json`; deterministic tool workers (Boston records, HUD) |
| RAG | ✅ | `docs/RAG_DESIGN.md` §Hosted activation; hosted pgvector with 31 chunks; grounded answers with validated citations |
| Answer verification (multi-agent: Verification + Revision agents) | ✅ | `docs/VALIDATOR_V2_ARCHITECTURE.md`, `docs/VALIDATOR_V2_EVALUATION.md` (V1 vs V2-D/S/H on frozen held-out set, real Gemma calls), `docs/review/VALIDATOR_V2_SELF_REVIEW.md`. Release smoke tests, reported separately: 0/3, then 1/3 after fixes R-1 to R-3 (`evaluation/validator_v2/results/e2e_release_smoke*.json`; diagnosis in `docs/progress/RELEASE_FIXES.md` §6; M43, M45) |
| Model comparison | ✅ | A (standalone gpt-oss) vs B (system); gpt-oss vs Gemma routing: `evaluation/product_eval_v1/RESULTS.md` |
| Evaluation with real sample sizes and limitations | ✅ | `evaluation/product_eval_v1/` (frozen dataset, results, limitations); `docs/REAL_INFERENCE_BENCHMARKS.md` |
| Engineering progress / technical documentation | ✅ | `docs/MASTER_PROGRESS_REPORT.md` (M01–M47), `docs/progress/PHASE_02_1_ACTIVATION.md`, `docs/DECISION_LOG.md` |
| Security and privacy | ✅ | `docs/THREAT_MODEL.md`, `docs/HOSTED_DATABASE_VERIFICATION.md`, review in `docs/review/` |
| Executable Colab notebook | ✅ (offline) / ⏳ (link) | `submission/notebook/SubletShield_Demo.ipynb`: runs from the sanitized archive `submission/source/SubletShield-source.zip` without GitHub access; 15/15 code cells in a clean Python 3.12 environment (`..._executed_offline.ipynb`). Real-inference cells need Colab Secrets. Colab link: owner |
| 3–5 page PDF report | ✅ | `submission/SubletShield_Report.pdf` (5 pages, author Parth Saraykar) |
| 8–12 slides + contributions slide | ✅ | `submission/SubletShield_Presentation.pptx` + `.pdf` (10 slides, validated, speaker notes) · script `submission/slides/presentation_script.md`; Single author: the owner. AI assistance (Claude Code for implementation; ChatGPT for independent review) must be disclosed. No team members are invented. |
| Recorded presentation (≤ 10 min) | ⏳ | Owner records it |
| Public demo URL | ✅ | https://subletshield.pages.dev (free tier; API https://subletshield-api.onrender.com). Deterministic features verified in production (`docs/PRODUCTION_FEATURE_MATRIX.md`); AI is an access-controlled beta (beta code + Turnstile), verified on real infrastructure with the same code; production AI run = owner action (`docs/PRODUCTION_FUNCTIONAL_VERIFICATION.md` §5) |
| Shared Colab link, single submission ZIP | ⏳ | `submission/` directory, kept separate from the engineering repository |

| Production functionality verification | ✅ / 🟡 | `docs/PRODUCTION_FEATURE_MATRIX.md` (26 features, 4 evidence levels), `docs/PRODUCTION_FUNCTIONAL_VERIFICATION.md`, `docs/PRODUCTION_PERFORMANCE.md`, `evaluation/production_smoke/` (expectations written before running; production and real-infrastructure results) |
| Frontend inventory for redesign | ✅ | `docs/FRONTEND_INVENTORY.md` |
| Submission package | 🟡 | `submission/SubletShield_Submission.zip` (candidate; Colab and recording links PENDING) |
