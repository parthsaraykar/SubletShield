# CLAUDE.md — SubletShield project instructions

SubletShield ("Check Before You Rent") is an AI-assisted rental scam detection and property verification
platform for students, initially Boston. It is a Group 4 team Generative AI academic project (IE5374), but the goal is a real,
usable product. The project owner directs; Claude implements; ChatGPT independently reviews architecture, code, tests
and research methodology between phases.

## Working protocol
For each consequential task: inspect the repo/environment → identify requirements, constraints, assumptions →
decompose → consult official docs → compare ≥3 approaches where appropriate → pick the simplest reliable one →
define acceptance criteria → implement → run tests and inspect real output → challenge the implementation
(adversarial review) → fix → rerun → document verified results and limitations.

- Never assume code works because it looks right. Execute it.
- Never invent API endpoints, package capabilities, test results, research findings, references or metrics.
- Give concise evidence-backed rationales, not private reasoning transcripts.
- Work autonomously within the approved phase; ask only for credentials, permissions, destructive actions or
  essential product decisions. Do not proceed to the next phase without approval.
- Do not deploy, activate billing or request cloud credentials before the phase that needs them.
- Do not delete the user's existing files, databases, models or caches.
- Machine constraints: Intel i5 x86_64, 8 GB RAM, ~15 GB free disk. No local LLM downloads, no GPU/ML libraries,
  Chromium only for Playwright.

## Product rules (non-negotiable)
- Inputs: listing URL, screenshots, photos, conversation screenshots, pasted messages, address, rent, rental type,
  landlord/agent name, deposit/payment requests. Any useful combination.
- Five engines: (1) property verification (Boston public records; housing violations reported separately from fraud
  indicators; a real address does not prove a listing is legitimate), (2) landlord authorization consistency
  (owner/broker/manager/tenant/subletter; matching owner name ≠ identity or authorization; mismatch ≠ fraud),
  (3) rent price intelligence (rental type, location, bedrooms, duration, benchmark date; low rent ≠ proof;
  UNKNOWN when no suitable comparable), (4) image verification (local duplicate detection ≠ internet reverse search;
  never bypass site restrictions; UNKNOWN if unavailable/unbilled), (5) conversation analysis + RAG (context, not
  just keywords; cite authoritative consumer-protection guidance).
- Verdicts: CHECKS_PASSED | CAUTION | LIKELY_SCAM. Check statuses: PASSED | WARNING | HIGH_RISK | UNKNOWN |
  NOT_APPLICABLE (UNKNOWN and NOT_APPLICABLE are distinct).
- CHECKS_PASSED never implies guaranteed legitimacy. LIKELY_SCAM is a risk assessment, not an accusation.
- No invented fraud probabilities. The final verdict comes from transparent, deterministic, versioned rules. The LLM
  may extract, interpret and explain, but never overrides the risk engine.
- Missing evidence or failed API calls never become PASSED. A PASSED check needs relevant, direct evidence for that
  check's specific claim. Completeness never compensates for missing critical checks or scam indicators.
- Fixture scenarios are explicit, labelled demonstrations. Fixture evidence never enters live-mode results. Live
  mode fails closed. Never present fixture output as real inference or real verification.

## Architecture & stack (verify compatibility before adopting)
Pipeline: input → secure validation → multimodal extraction → structured output validation → address
normalization → investigation planning → orchestration (LangGraph from Phase 2) → five engines (parallel,
conditional) → RAG → evidence aggregation → conflict detection → deterministic risk → grounded report → citation
validation → user report.
- Frontend: Next.js + TypeScript + Tailwind + shadcn/ui, static export, mobile-first; Cloudflare Pages/Workers
  static assets.
- Backend: Python 3.12, FastAPI, Pydantic v2, HTTPX, LangGraph/LangChain only where useful; Render Free.
- DB: Supabase Postgres Free + pgvector (exact search until corpus size justifies ANN index); RLS everywhere with
  role-appropriate policies; service-role keys never reach the frontend.
- AI: Cloudflare Workers AI open-weight models behind provider interfaces (VisionProvider,
  TextGenerationProvider, EmbeddingProvider, ToolCallingProvider); fixture providers for tests; never require paid
  OpenAI/Anthropic APIs; never load large models into the Render backend; never fall back to a paid provider.
- Target $0/month: daily global quota, per-user limits, per-analysis token budget, max images, max agent
  iterations, bounded retries, concurrency limits, atomic quota reservations, caching, emergency inference
  shutdown. When quota is exhausted, deterministic checks continue and AI checks become UNKNOWN.

## Privacy & security
Anonymous analysis possible; raw screenshots/conversations not stored by default; saved reports need explicit
consent; research use needs separate consent; redact PII before external inference where practical; strip image
metadata; no sensitive data in logs; secrets server-side; deletion supported; no cross-user access; validate
uploads; defend against prompt injection, SSRF (reject private networks and unsafe redirects); strict CORS; request
limits; validate all model outputs; treat retrieved/uploaded content as untrusted. Do not claim privacy guarantees
that have not been verified. Maintain docs/THREAT_MODEL.md.

## Research
Question: does structured multimodal prompting + RAG + external verification tools improve rental scam risk
assessment over a standalone LLM? Experiments E1 (standalone multimodal LLM), E2 (structured prompting),
E3 (+RAG), E4 (full tool-assisted agent + deterministic risk), plus ablations. Target 50 legitimate / 50 scam /
50 ambiguous scenarios (targets, not collected data). Distinguish synthetic, documented real-world and consented
user data; prevent dev/test leakage; define metrics before running. Distinguish software tests, synthetic scenario
tests, real-data integration tests, model evaluations, held-out experiments and real-user evaluation. Never claim
scam-detection accuracy from fixture tests. Never fabricate results or references; mark unverified sources.

## Documentation duties
- docs/MASTER_PROGRESS_REPORT.md: chronological, append-only, updated after every meaningful task, decision, bug fix,
  experiment and review, with the 26 milestone fields (date/ID, objective, starting state, problem, requirements,
  alternatives, decision+rationale, implementation detail, architecture/algorithms, files, dependencies+versions,
  data sources, commands, errors, root cause, corrections, tests run, actual results, performance, cost/quota,
  security/privacy, screenshots/diagrams, academic significance, limitations, remaining work, git commit).
  Keep failed attempts and negative findings.
- research/PROJECT_REPORT.md is a living academic report; pending sections clearly marked.
- docs/: PRODUCT_REQUIREMENTS, ARCHITECTURE (Mermaid; proposed vs implemented), IMPLEMENTATION_ROADMAP,
  DATA_SOURCE_FEASIBILITY, FREE_TIER_FEASIBILITY, MODEL_SELECTION_REPORT, DATABASE_DESIGN, API_CONTRACTS,
  THREAT_MODEL, EVALUATION_PLAN, DECISION_LOG, progress/PHASE_NN.md, review/.
- Never commit credentials, private data, model weights, dependency caches or virtual environments.

## Local commands
See README.md "Local development" for exact commands (backend: `cd backend && uv run pytest`; frontend:
`cd frontend && npm run build`; e2e: `cd frontend && npm run test:e2e`).
