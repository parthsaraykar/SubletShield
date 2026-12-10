# Agent Workflow: multi-agent architecture (implemented and verified 2026-12-10)

SubletShield uses **four model-driven agents** around **deterministic workers and rules**. The final verdict is always
computed by the versioned deterministic risk engine (ruleset `2026.12-p2.2`); no agent can change it or skip a
mandatory check. Deterministic tools are **not** described as AI agents (decision D-43).

## Agents and roles
| Agent | Model (Workers AI) | Responsibility | Typed input → output | Code |
|---|---|---|---|---|
| **Supervisor** | `@cf/openai/gpt-oss-20b`, native function calling | Classifies an open-ended request and routes it via allow-listed tools (`answer_rental_question`, `explain_my_report`, `out_of_scope`). Abuse pre-filter; deterministic keyword router when the model makes no valid call, is not consented or is unavailable | `AssistantRequest` → `GuidanceTask` + `AgentStep` | `app/agents/assistant.py` |
| **Rental Guidance** | `@cf/openai/gpt-oss-20b` + hosted pgvector/FTS RAG | Answers only from retrieved authoritative passages; explains report context without altering it. Validated, with one corrective retry; otherwise returns cited excerpts | `GuidanceTask` + passages → `AssistantAnswer` (answer, citations, scope, follow-ups, trace) | `app/agents/assistant.py`, `prompts/rental_guidance_v1.md` |
| **Multimodal Extraction** | `@cf/google/gemma-4-26b-a4b-it` (vision) | Reads listing and chat screenshots into fields with source text and attributed turns. Absent fields stay absent; injected instructions are ignored; the user must confirm | sanitized images → `ExtractionDraft` | `app/extraction.py`, `prompts/screenshot_extraction_v1.md` |
| **Scam Analysis** | `@cf/google/gemma-4-26b-a4b-it` (text, thinking off) | Contextual analysis of attributed turns: speakers, requests, refusals, negations. Findings must quote the turn verbatim; they are capped at MODERATE and never escalate alone | `ConversationTurn[]` → `ContextualAnalysis` | `app/providers/contextual.py` |

| Deterministic worker | What it does |
|---|---|
| Property investigation tools | City of Boston assessment + SAM records, housing-condition records, HUD FY2027 SAFMR benchmarks (live / snapshot / hosted) |
| Conversation rules (v3.2 + p2.2) | Attributed, context-aware warning-sign patterns |
| Risk engine | LS-1..3, CA-1..5, CP-1; the only source of the verdict |
| Orchestrator | LangGraph `StateGraph`: plan, conditional fan-out, deferred aggregate, bounded steps (30), per-node timeouts |

**Model routing:**
- **Vision:** only Gemma 4 sees images.
- **Contextual analysis:** Gemma 4. It was faster, cheaper and never truncated, measured on dev and confirmed on held-out (D-42).
- **Routing and grounded answers:** gpt-oss-20b, which gave reliable native tool calls and validated cited answers.
- **Embeddings** use `bge-small-en-v1.5` and are not counted as an LLM.

## Investigation graph (LangGraph)
```mermaid
flowchart TD
    S([START]) --> V[validate_submission]
    V --> X[extract: confirmed fields + attributed turns<br/>(screenshots read earlier by the Multimodal Extraction Agent)]
    X --> VX[validate_extraction]
    VX --> P[plan_investigation: mandatory checks always planned]
    P --> CP[check_property: Boston records tool]
    CP --> CL[check_landlord]
    P -->|rent given| CR[check_rent: HUD SAFMR tool]
    P -->|messages| CC[check_conversation: rules + Scam Analysis Agent - Gemma 4]
    P -->|images| CI[check_image]
    CL & CR & CC & CI --> AG[aggregate]
    AG --> R[assess_risk: deterministic rules]
    R --> G[retrieve_guidance: hosted FTS + pgvector RRF]
    G --> E[explain: deterministic template]
    E --> F[finalize]
```

## Assistant flow
```mermaid
sequenceDiagram
    participant U as Student (browser)
    participant API as FastAPI /api/v1/assistant
    participant SUP as Supervisor Agent (gpt-oss-20b, tools)
    participant RET as Retriever (Supabase FTS + pgvector)
    participant GA as Rental Guidance Agent (gpt-oss-20b)
    participant VAL as Validator (deterministic)
    U->>API: question (+ own report context, + consent)
    API->>SUP: AssistantRequest
    SUP-->>API: GuidanceTask (route, topic) via native tool call
    API->>RET: query (embedded only with consent)
    RET-->>API: passages
    API->>GA: question + passages + report facts
    GA-->>VAL: JSON answer + cited passage numbers
    VAL-->>API: pass / reject (one corrective retry, then cited excerpts)
    API-->>U: AssistantAnswer + agents_trace
```

## Observable execution evidence (real runs)
- **Investigation trace** (real E2E, `docs/review/phase_02_1_logs/real_e2e_scenarios.json`, scenario `suspicious_real_address`):
  `check_conversation` → `status=HIGH_RISK … rules=COMPLETED model=COMPLETED`; `check_property` → `WARNING` (real City Hall
  record, non-residential use); `retrieve_guidance` → `postgres-hybrid methods=HYBRID_RRF`.
- **Assistant trace** (real, `docs/screenshots/real/05-ask-mobile.png`):
  1. Supervisor (gpt-oss-20b), `route:answer_rental_question`, completed in 2,193 ms via a native tool call.
  2. Guidance retrieval (postgres-hybrid), 4 passages in 2,401 ms.
  3. Rental Guidance Agent (gpt-oss-20b), completed in 4,681 ms with 2 cited passages, validated.
- **Degradation verified on real infrastructure:** no consent (model NOT_REQUESTED), AI disabled (NOT_CONFIGURED),
  per-analysis budget exhausted (QUOTA_EXHAUSTED), and database unreachable (quota fails closed, local BM25 retrieval). In every case the
  deterministic rules still returned LIKELY_SCAM for the scam conversation.
