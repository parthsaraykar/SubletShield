# SubletShield architecture diagrams

These diagrams are consistent with `docs/ARCHITECTURE.md`, `docs/AGENT_WORKFLOW.md`, `docs/VALIDATOR_V2_ARCHITECTURE.md` and
`docs/DEPLOYMENT.md`. Rounded boxes and "Agent" labels mark model-driven agents. Square boxes are deterministic code.
Hosting is **prepared, not deployed** (deployment is gated on review and owner authorization).

## 1. System and deployment

```mermaid
flowchart LR
    U[Student browser] -->|HTTPS static assets| FE["Next.js static export<br/>Cloudflare Pages (free)<br/>prepared, not deployed"]
    U -->|JSON over HTTPS<br/>CORS allow-list, rate limits,<br/>optional Turnstile| BE["FastAPI backend + LangGraph<br/>Render Free (512 MB)<br/>prepared, not deployed"]
    BE -->|runtime role subletshield_app<br/>no BYPASSRLS| DB[("Supabase Postgres 17 + pgvector<br/>RLS on every table<br/>quota counters, HUD benchmarks,<br/>kb-v1: 4 sources / 31 chunks")]
    BE -->|consent-gated, PII-redacted,<br/>atomic quota reservation| AI["Cloudflare Workers AI (free)<br/>gpt-oss-20b | Gemma 4 26B-A4B |<br/>bge-small-en-v1.5 embeddings"]
    BE -->|HTTPS allow-list, no redirects| BOS["data.boston.gov CKAN<br/>assessment, SAM, housing records"]
    BE --> SNAP["HUD FY2027 SAFMR<br/>committed snapshot + hosted table"]
    BE -.->|not enabled: billing| GV["Image reverse search<br/>check returns UNKNOWN"]
```

## 2. Investigation workflow (LangGraph `StateGraph`, `backend/app/agents/graph.py`)

```mermaid
flowchart TD
    S([START]) --> V[validate_submission<br/>FIXTURE xor LIVE mode]
    V --> X[extract<br/>confirmed fields + attributed turns]
    MX(["Multimodal Extraction Agent<br/>Gemma 4 vision"]) -.->|screenshots read earlier,<br/>user confirms fields| X
    X --> VX[validate_extraction]
    VX --> P[plan_investigation<br/>mandatory checks always planned]
    P --> CP[check_property<br/>Boston records tool]
    CP --> CL[check_landlord]
    P -->|rent given| CR[check_rent<br/>HUD SAFMR tool]
    P -->|messages| CC[check_conversation<br/>rules v3.2 + p2.2]
    SA(["Scam Analysis Agent<br/>Gemma 4, thinking off"]) -.->|quoted findings,<br/>capped at MODERATE| CC
    P -->|images| CI[check_image]
    CL & CR & CC & CI --> AG[aggregate<br/>criticality, contradictions, completeness]
    AG --> R[assess_risk<br/>deterministic ruleset 2026.12-p2.2<br/>the only source of the verdict]
    R --> G[retrieve_guidance<br/>FTS + pgvector RRF, or local BM25]
    G --> E[explain<br/>deterministic template]
    E --> F[finalize<br/>report validator: citations resolve,<br/>fixture/live isolation]
    F --> END([report + execution_trace])
```
Bounded to 30 graph steps, with a timeout per node. A failed or timed-out tool becomes UNKNOWN, never PASSED.

## 3. Rental assistant with Validator V2 (`backend/app/agents/assistant.py`, `guidance_graph.py`, `validation/`)

```mermaid
flowchart TD
    Q[Question + optional own report context<br/>+ consent flag] --> C{consent and<br/>AI available?}
    C -->|no| DR[Deterministic keyword router] --> RX[Retriever] --> EX[Cited excerpts only<br/>no model call]
    C -->|yes| SUP(["Supervisor Agent<br/>gpt-oss-20b, native tool call"])
    SUP -->|out_of_scope| OOS[Scope refusal]
    SUP -->|answer_rental_question /<br/>explain_my_report| RET[Retriever<br/>Supabase FTS + pgvector RRF]
    RET --> GEN(["Rental Guidance Agent<br/>gpt-oss-20b<br/>structured segments + evidence ids"])
    GEN --> CE[Claim extraction<br/>re-split sentences, re-derive features]
    CE --> FC[Deterministic fact check<br/>evidence ids, Decimal numbers,<br/>scope, attribution, legal terms]
    FC --> SC[Clause-level safety policy<br/>payment, legitimacy, accusation,<br/>reassurance, injection]
    SC -->|violations: skip semantic call| DEC
    SC -->|clean| VER(["Verification Agent<br/>Gemma 4 26B, batched claims"])
    VER --> DEC{Decision engine<br/>hard gates, no averaging}
    DEC -->|VERIFIED| PUB[Render verified segments<br/>+ final text gate + follow-up filter]
    DEC -->|not verified and revisions < 1| REV(["Revision Agent<br/>gpt-oss-20b, structured feedback"])
    REV --> CE
    DEC -->|otherwise, or verifier failure| FB[Fallback: cited excerpts]
    PUB & FB & EX & OOS --> OUT[AssistantAnswer + agents_trace<br/>never changes a report verdict]
```

Agents exchange typed Pydantic messages (`GuidanceTask`, `StructuredAnswer`, `Claim`, `Evidence`, `ClaimVerdict`,
`ValidationResult`). The trace records agent names, model ids, counts, labels, codes and timings. It never records the
question, the answer text or model reasoning.
