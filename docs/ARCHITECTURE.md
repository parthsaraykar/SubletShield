# SubletShield — Architecture

Status legend used throughout: **[IMPLEMENTED]** exists in code and is exercised by tests in Phase 1;
**[PROPOSED]** designed but not built; **[CONTRACT ONLY]** interface defined, no real implementation.

## 1. System context

```mermaid
flowchart LR
    U[Student browser] -->|HTTPS, static assets| FE["Next.js static export<br/>Cloudflare Pages [PROPOSED hosting]<br/>[IMPLEMENTED locally]"]
    U -->|JSON over HTTPS, CORS allow-list| BE["FastAPI backend<br/>Render Free [PROPOSED hosting]<br/>[IMPLEMENTED locally]"]
    BE -->|SQL, service role| DB[("Supabase Postgres + pgvector<br/>[MIGRATIONS IMPLEMENTED,<br/>tested locally; hosted PROPOSED]")]
    BE -.->|REST, token| CF["Cloudflare Workers AI<br/>[PROPOSED, Phase 2]"]
    BE -.->|CKAN datastore API| BOS["data.boston.gov<br/>[PROBED; provider PROPOSED]"]
    BE -.->|xlsx snapshot loader| HUD["HUD SAFMR files<br/>[PROBED; loader PROPOSED]"]
    BE -.->|only if billing approved| GV["Google Vision Web Detection<br/>[PROPOSED, gated]"]
```

## 2. Investigation pipeline (data flow)

```mermaid
flowchart TD
    A["POST /api/v1/analyses<br/>{demo_scenario} XOR {listing}"] --> V["Secure validation<br/>Pydantic strict models, URL safety,<br/>body limit, rate limit [IMPLEMENTED]"]
    V --> R{"demo_scenario?"}
    R -->|yes| FP["Fixture ProviderSet<br/>scenario supplies its own inputs [IMPLEMENTED]"]
    R -->|no| LP["Live ProviderSet<br/>unconfigured sources fail closed [IMPLEMENTED]"]
    FP --> X
    LP --> X["Extraction<br/>structured fields [IMPLEMENTED]<br/>vision/text-model extraction [PROPOSED]"]
    X --> N["Address normalization [IMPLEMENTED]"]
    N --> P1 & P3 & P4 & P5
    subgraph parallel ["asyncio.gather, per-engine timeout"]
      P1["Engine 1 Property"]
      P3["Engine 3 Rent"]
      P4["Engine 4 Image"]
      P5["Engine 5 Conversation<br/>(deterministic rules)"]
    end
    P1 --> P2["Engine 2 Landlord<br/>(needs property record)"]
    P5 --> G["Guidance retrieval<br/>curated table [IMPLEMENTED]<br/>pgvector RAG [PROPOSED]"]
    P1 & P2 & P3 & P4 & G --> AG["Evidence aggregation:<br/>criticality, contradictions, completeness [IMPLEMENTED]"]
    AG --> RK["Deterministic risk rules<br/>LS/CA/CP, versioned [IMPLEMENTED]"]
    RK --> RB["Report builder (templates) [IMPLEMENTED]<br/>LLM explanation [PROPOSED]"]
    RB --> CV["AnalysisReport validator:<br/>citations resolve, fixture/live isolation,<br/>CHECKS_PASSED invariants [IMPLEMENTED]"]
    CV --> OUT[JSON report → frontend]
```

Phase 1 orchestration is plain asyncio (`backend/app/agents/pipeline.py`). Each stage is a function with typed
inputs/outputs so that Phase 2 can lift them 1:1 into LangGraph nodes when LLM/tool routing is added
(decision D-05).

## 3. Module boundaries (backend)

| Module | Responsibility | Depends on |
|---|---|---|
| `app/schemas` | Contracts + invariants (enums, listing, evidence, checks, report, API envelopes) | pydantic only |
| `app/providers/base.py` | Protocols: `PropertyRecordsSource`, `RentBenchmarkSource`, `ImageSearchSource`, `VisionProvider`, `TextGenerationProvider`, `EmbeddingProvider`, `ToolCallingProvider`; typed errors | schemas |
| `app/providers/fixtures.py` | Demonstration sources bound to one scenario; refuse foreign addresses | base, schemas |
| `app/providers/live.py` | Live sources (Phase 1: raise `SourceNotConfigured`) | base |
| `app/tools/address.py` | Deterministic address normalization | schemas |
| `app/tools/engines/*` | Five engines: pure async functions → typed `CheckResult` | providers (protocols), retrieval |
| `app/retrieval/guidance.py` | Verified guidance + citations | schemas |
| `app/risk/aggregate.py` | Criticality, contradictions, completeness | schemas |
| `app/risk/engine.py` | Versioned deterministic rules | schemas |
| `app/agents/pipeline.py` | Orchestration, timeouts, failure → UNKNOWN | everything above |
| `app/agents/report_builder.py` | Template-grounded text | schemas |
| `app/security/*` | URL safety, middleware, uploads policy, error envelope | — |
| `app/api/routes.py`, `app/main.py` | HTTP layer, ASGI stack | pipeline, registry |

Business logic never imports a vendor SDK; providers are swapped via `ProviderSet`.

## 4. Evidence architecture

Each `EvidenceItem` records independently: `claim` (what it bears on), `stance` (SUPPORTS / CONTRADICTS /
NEUTRAL), `relevance` (DIRECT / INDIRECT / CONTEXTUAL), `quality` (OFFICIAL_RECORD, PUBLISHED_BENCHMARK,
AUTHORITATIVE_GUIDANCE, DETERMINISTIC_RULE, SEARCH_SERVICE, USER_ATTESTATION, MODEL_INFERENCE), provenance
(`source_name`, `citation_id`, `retrieved_at`) and `is_fixture`.

Each `CheckResult` records independently: `status`, `availability` (why evidence is or is not present),
`critical` (policy), computed `risk_severity` (max indicator severity — not a probability), computed
`applicable`, `indicators`, `missing_information`, `limitations`, sanitized `error`.

Primary claim per check and qualities that may establish PASSED:

| Check | Primary claim | Qualities allowed for PASSED |
|---|---|---|
| PROPERTY | PROPERTY_EXISTS | OFFICIAL_RECORD |
| LANDLORD | AUTHORIZATION_INDEPENDENTLY_CONFIRMED | USER_ATTESTATION, OFFICIAL_RECORD |
| RENT | RENT_NOT_ANOMALOUSLY_LOW | PUBLISHED_BENCHMARK (and DIRECT relevance) |
| IMAGE | IMAGES_NOT_REUSED_ELSEWHERE | SEARCH_SERVICE (internet-scale only) |
| CONVERSATION | CONVERSATION_FREE_OF_SCAM_PATTERNS | DETERMINISTIC_RULE, MODEL_INFERENCE |

A name match produces evidence for `ROLE_CONSISTENT_WITH_RECORDS`, which is a *different* claim — it can never
make the landlord check PASSED (invariant I1, tested).

## 5. Initial risk decision matrix (ruleset `2026.12-p1.0`)

| Rule | Condition | Effect |
|---|---|---|
| LS-1 | any `direct_scam_indicator` (gift card / crypto / wire, money before viewing with irreversible method or no viewing, keys by mail) | LIKELY_SCAM |
| LS-2 | ≥ 2 checks HIGH_RISK | LIKELY_SCAM |
| LS-3 | image HIGH_RISK (photos at a conflicting address) + any other WARNING/HIGH_RISK | LIKELY_SCAM |
| CA-1 | any HIGH_RISK (e.g. rent < 50% of a DIRECT benchmark alone) | CAUTION |
| CA-2 | any WARNING | CAUTION |
| CA-3 | significant unresolved contradiction | CAUTION |
| CA-4 | any critical check ≠ PASSED | CAUTION |
| CA-5 | completeness < 0.6 | CAUTION |
| CP-1 | none of the above | CHECKS_PASSED |

All matching rules are reported; the most severe effect wins. Criticality: PROPERTY and LANDLORD always;
CONVERSATION whenever applicable. Engine thresholds: rent ratio < 0.50 HIGH_RISK, < 0.75 WARNING (DIRECT
benchmarks); INDIRECT benchmarks can only WARN (< 0.50) and never PASS. **All thresholds are uncalibrated
design choices** to be revisited with evaluation data (Phase 3).

## 6. Security boundaries

```mermaid
flowchart LR
    subgraph Untrusted
      B[Browser / user input / pasted messages / URLs / future images]
    end
    subgraph Backend["Backend trust boundary"]
      M["CORS → SecurityMiddleware<br/>(rate limit, body limit, headers, request id)"] --> VAL["Strict schema validation<br/>(extra=forbid, lengths, URL safety)"]
      VAL --> CORE["Pipeline (text treated as data;<br/>deterministic verdict)"]
    end
    subgraph Data["Data trust boundary"]
      DB[("Postgres: RLS + explicit GRANTs")]
    end
    subgraph External["External services (Phase 2+)"]
      AI[Workers AI] 
      PUB[Public data APIs]
    end
    B --> M
    CORE -->|service role, server-side only| DB
    CORE -.->|redacted inputs, quota-gated| AI
    CORE -.->|read-only, allow-listed hosts| PUB
```

See `docs/THREAT_MODEL.md` for threats and mitigations.

## 7. Deployment architecture [PROPOSED — nothing deployed in Phase 1]

```mermaid
flowchart LR
    GH[GitHub repo] -->|Actions: tests, build| CFP[Cloudflare Pages<br/>static out/]
    GH -->|deploy hook| RND[Render Free web service<br/>uvicorn, 512 MB, sleeps after 15 min]
    RND --> SB[(Supabase Free<br/>500 MB, pauses after 7 days idle)]
    RND --> CFAI[Workers AI Free<br/>10,000 neurons/day]
```

Operational consequences (verified limits, see `FREE_TIER_FEASIBILITY.md`): ~1 minute cold start after
inactivity (the frontend copy and 90 s client timeout account for this); Supabase pausing requires a keep-alive
or acceptance of pauses during beta; Workers AI quota exhaustion must degrade to deterministic checks only.

## 8. Frontend

Next.js 16 App Router, TypeScript, Tailwind v4, shadcn/ui (radix-nova), `output: "export"` with trailing
slashes. Pages: `/` (landing), `/analyze/` (demo scenarios + limited-preview live form + report view). Types are
generated from the committed OpenAPI file (`docs/api/openapi.json` → `frontend/src/lib/api-types.ts`), with a
backend drift test. The UI renders only what the backend returns; loading state reflects the in-flight request
only (no simulated progress).

## 9. Phase 2 status update (2026-12-10)

| Component | Phase 1 | Phase 2 |
|---|---|---|
| Orchestration | asyncio | **LangGraph fixed workflow** [IMPLEMENTED] — `docs/AGENT_WORKFLOW.md` |
| Property records | fixture only | **Live Analyze Boston provider** [IMPLEMENTED, VERIFIED REAL] — `docs/LIVE_DATA_INTEGRATION.md` |
| Rent benchmarks | fixture only | HUD SAFMR snapshot loader + provider [IMPLEMENTED; data BLOCKED by HUD WAF → manual download] |
| Conversation | regex baseline | attributed turns + rules v3.1 + contextual model analyzer [IMPLEMENTED; model MOCKED] |
| Screenshots | contract | upload, sanitisation, consent, reviewable extraction [IMPLEMENTED; vision MOCKED] |
| AI providers | contracts | Cloudflare text/vision/embeddings/tool-calling [IMPLEMENTED; MOCKED — no credentials] |
| RAG | curated table | kb-v1 corpus, BM25 + Postgres hybrid (FTS + pgvector, RRF) [IMPLEMENTED; embeddings not generated] |
| Quota | SQL functions | InferenceBudget wired to providers, UTC day, strict mode [IMPLEMENTED] |
| Explanations | templates | optional validated model text with template fallback [IMPLEMENTED; model MOCKED] |
| Image search | UNKNOWN | UNKNOWN (interface now takes image bytes) [BLOCKED: billing decision] |
| Landlord authorization | attestation could pass | only SubletShield-run INDEPENDENT_VERIFICATION can pass [no live source → UNKNOWN] |
| Deployment | proposed | proposed (not deployed) |

Risk ruleset is now `2026.12-p2.0` (indicator observation bases; LS-2/LS-3 require independent observations).
