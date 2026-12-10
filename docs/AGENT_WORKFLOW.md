# Agent Workflow (LangGraph, Phase 2.5)

A **fixed, controlled workflow** (`backend/app/agents/graph.py`, LangGraph 1.3.1). Routing is decided
deterministically from validated inputs; no model chooses which code runs. It is not an autonomous agent.

```mermaid
flowchart TD
    S([START]) --> V[validate_submission]
    V --> X[extract: structured fields + attributed turns]
    X --> VX[validate_extraction: geography / ZIP conflict]
    VX --> P[plan_investigation]
    P -->|always| CP[check_property]
    CP --> CL[check_landlord]
    P -->|rent given| CR[check_rent]
    P -->|messages / payments| CC[check_conversation: rules + contextual model]
    P -->|images or demo| CI[check_image]
    CL & CR & CC & CI --> AG[aggregate - deferred join; fills skipped checks via engines' no-I/O paths]
    AG --> R[assess_risk: deterministic rules p2.0]
    R --> G[retrieve_guidance: RAG]
    G --> E[explain: template or validated model text]
    E --> F[finalize: AnalysisReport validation]
    F --> Z([END])
```

| Property | Implementation |
|---|---|
| State contract | `InvestigationState` TypedDict; `trace` uses an append reducer |
| Parallelism | conditional fan-out; `aggregate` is a deferred node (verified: runs once with unequal branch lengths) |
| Bounds | `recursion_limit = MAX_GRAPH_STEPS (30)`; exceeding raises `GraphRecursionError` (tested) |
| Tool contract | each check node: typed input (ExtractedListing + provider protocol), typed output (CheckResult), per-node timeout via `_guard`, failure → UNKNOWN with sanitized error, status COMPLETED / SKIPPED (unavailable) / FAILED |
| Model tool selection | `CloudflareToolCallingProvider` exists (allow-listed tool names, nothing executed) but is **not used for routing**: deterministic planning has no demonstrated deficiency that a model would fix |
| Trace | `execution_trace[]` in every report: node, status, duration, short detail; no user text, no reasoning (tested) |

Example real trace (live run, `docs/review/phase_02_logs/live_end_to_end_boston.log`):
`validate_submission 0.0ms → extract 3.6 → validate_extraction 0.0 → plan_investigation 0.0 → check_conversation 2.0
→ check_property 628.0 → check_rent 0.1 (now reported SKIPPED: not configured) → check_landlord 0.1 → aggregate 0.3
→ assess_risk 0.1 → retrieve_guidance 4.8 → explain 0.0 → finalize`.
