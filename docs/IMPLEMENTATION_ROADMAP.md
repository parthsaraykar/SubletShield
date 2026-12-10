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
