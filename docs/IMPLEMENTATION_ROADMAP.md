# Implementation Roadmap

Each phase ends with an independent review before the next begins.

## Phase 1 — Foundation [COMPLETE, pending review]
Contracts, five engines over provider protocols, deterministic risk engine, FastAPI, fixture scenarios, Next.js
static vertical slice, Supabase migrations with RLS tests, Playwright e2e, feasibility probes, documentation.

## Phase 2 — Real integrations (proposed)
1. Live property provider: CKAN `datastore_search_sql` on the FY2026 assessment resource with SAM-based address
   normalization; RentSmart/violations by parcel; caching in `properties_cache`; integration tests (INT) against a
   small recorded set + a nightly live smoke test.
2. Rent benchmarks: HUD FY2027 SAFMR xlsx loader (Boston ZIPs) with provenance → `rent_benchmarks`; optional ZORI
   as INDIRECT after terms review.
3. Cloudflare Workers AI providers (vision extraction from screenshots, text interpretation, embeddings) behind
   the existing protocols; quota reservation wired to `reserve_quota`; PII redaction; output validation + one repair.
4. LangGraph orchestration replacing `asyncio.gather` (same node boundaries), conditional routing, iteration caps.
5. RAG: ingest verified guidance into `knowledge_chunks`; exact search; citation validation of generated text.
6. Multipart image upload with magic-byte validation and EXIF stripping.
7. Optional Supabase Auth, saved reports with consent, deletion, feedback.
8. Hosted Supabase project + rerun of RLS matrix with real JWTs. Deployment to Cloudflare Pages + Render (requires
   owner approval and credentials).
Credentials needed then: Cloudflare account id + Workers AI token; Supabase project URL + keys; (optional) HUD token;
(optional, billing decision) Google Cloud Vision.

## Phase 3 — Evaluation
Dataset construction per `EVALUATION_PLAN.md`, annotation, frozen test split, E1–E4 + ablations, analysis, report.

## Phase 4 — Hardening and beta
Turnstile/abuse controls, monitoring, accessibility audit, legal/ethics review of report language, small consented
student beta.

## Startup-first realignment (owner direction, 2026-12-10)
SubletShield is one production codebase. It is both a startup MVP and the individual GenAI course project, with the final
submission due **2026-12-12 23:59 ET**. The large E1–E4 research programme is replaced by a concise product evaluation
(A standalone LLM vs B multi-agent; `evaluation/product_eval_v1/`).
1. ✅ Real infrastructure: hosted Supabase (least privilege), HUD FY2027, Workers AI (gpt-oss-20b + Gemma 4), hosted pgvector RAG.
2. ✅ Multi-agent: Supervisor, Multimodal Extraction, Scam Analysis, Rental Guidance; native function calling for routing.
3. ✅ Open-ended rental assistant with grounded citations; UI under each report and on `/ask`.
4. ✅ Real E2E scenarios and UI screenshots; dev and held-out evaluation; production memory check.
5. ⏸ **Independent review gate** (ChatGPT), then free deployment (Cloudflare Pages, Render Free) **only after owner authorization**.
6. ⏳ Academic deliverables: Colab notebook, 3–5 page PDF, 8–12 slides, recording, `submission/` ZIP (see RUBRIC_EVIDENCE_MAP.md).
**Startup roadmap after submission:** fix held-out miss patterns on a new dev set; real-user feedback (with consent) to
build the first non-synthetic evaluation; independent landlord-authorization checks (the main limit on CHECKS_PASSED);
photo reverse-search (needs a billed provider: owner decision); Massachusetts beyond Boston; saved reports with Supabase Auth.
