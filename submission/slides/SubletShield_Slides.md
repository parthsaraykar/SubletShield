---
marp: true
title: "SubletShield: Check Before You Rent"
paginate: true
size: 16:9
---

# SubletShield
## Check Before You Rent

A multi-agent, tool-assisted rental scam risk check for students (Boston first)

Group 4 team project (Parth Saraykar, Samruddhi Bansod, Rutuja Jadhav) and startup MVP
Demo: https://subletshield.pages.dev (AI in private beta) · December 2026

<!--
Speaker notes: Introduce yourself and the one-line pitch: before you send a deposit, SubletShield checks the listing
against public records, rent benchmarks and authoritative guidance, and reads the conversation for scam patterns.
Introduce the team; AI coding assistance is disclosed on the last slide.
-->

---

# The problem

- Students hunting for sublets are pressed by strangers to **pay before they can check anything**
- Scams copy **real addresses**, impersonate owners, under-price the rent and demand **irreversible payment**: wire, gift cards, crypto, payment apps
- The evidence exists but is **scattered**: city records, HUD rents, FTC and City guidance, the chat itself
- A standalone chatbot can sound **confident without evidence**, cite sources it cannot show, over-reassure or over-accuse

**Research question:** do multimodal prompting, RAG and verification tools, combined with deterministic rules, beat a standalone LLM?

<!--
Speaker notes: Emphasise the decision being protected: a student about to send a deposit. Explain why "just ask an
LLM" is risky: in our own comparison, the standalone model cited 35 URLs, none from a verifiable ingested source, and
over-claimed scams on ambiguous cases. Do not claim real-world scam statistics; we have none in the repo.
-->

---

# Product demo flow

1. **Landing:** what it checks and what it cannot prove
2. **Check a listing:** address, rent, messages, plus a **screenshot**, read by Gemma 4 vision; the user confirms the fields
3. **Report:**
   - a verdict: `CHECKS_PASSED` / `CAUTION` / `LIKELY_SCAM`
   - a status per check: property, landlord, rent, image, conversation
   - the rules that fired, cited guidance, and questions to ask the landlord
4. **Ask the assistant:** a grounded answer with citations, or cited excerpts
5. **Verification trace:** which agent ran, which model, how long, and the validation status

AI runs **only with explicit consent**. Without it, the deterministic checks still run.

<!--
Speaker notes: This mirrors the live demo in the recording. Point out that LIKELY_SCAM is a risk assessment, not an
accusation, and that CHECKS_PASSED never means guaranteed legitimate. Real UI screenshots are in
docs/screenshots/real/ (desktop and mobile).
-->

---

# Architecture

- **Frontend:** Next.js static export (Cloudflare Pages) · **Backend:** FastAPI + LangGraph (Render Free)
- **Data:** Supabase Postgres + pgvector with RLS and a least-privilege runtime role
- **AI:** Cloudflare Workers AI free tier: gpt-oss-20b, Gemma 4 26B-A4B and bge-small embeddings
- **Investigation graph:** validate → extract → plan → **5 checks in a conditional fan-out** → aggregate → **deterministic risk** → RAG → explain → finalize
  - at most 30 steps, with a timeout on each node
  - a failed tool gives **UNKNOWN, never PASSED**
- **Live data:** City of Boston records (CKAN) and HUD FY2027 SAFMR (36 ZIPs, 180 rows)

*Diagrams: `submission/architecture/diagrams.md`. Hosting is prepared but not deployed yet.*

<!--
Speaker notes: Walk the investigation diagram. Stress the separation: tools gather evidence, rules decide, models
extract and explain. Deployment is gated on review and owner authorization (docs/DEPLOYMENT.md): be honest that the
it is deployed at subletshield.pages.dev; AI is a private beta.
-->

---

# Multi-agent design and model routing

| Agent | Model |
|---|---|
| Supervisor (native tool calling) | gpt-oss-20b |
| Rental Guidance (RAG) · Revision | gpt-oss-20b |
| Multimodal Extraction · Scam Analysis · Verification | Gemma 4 26B-A4B |

**Routing was measured.** Contextual analysis on the held-out set, 12 chats:

| | Completed | Scam chats flagged | Median | Neurons |
|---|---|---|---|---|
| gpt-oss-20b | 9/12 | 1/4 | 6.5 s | 604 |
| **Gemma 4** | **12/12** | **4/4** | **4.7 s** | **109** |

Deterministic workers (records tools, rules, risk engine) are **not** called agents.

<!--
Speaker notes: Two LLMs from different vendors and architectures. gpt-oss gave reliable native tool calls (16 of 17
real assistant requests) but burned its budget on reasoning for long structured prompts, so contextual analysis moved
to Gemma (decision D-42, made on dev, confirmed on held-out). Gemma replaced Llama 3.2 Vision because Llama needed a
licence click-through the owner had not approved (D-41). Source: evaluation/product_eval_v1/RESULTS.md.
-->

---

# RAG and deterministic safety

- **Knowledge base:** 4 sources, 31 chunks
  - an authored FTC summary with verified quotes
  - 3 City of Boston pages
- **Retrieval:** hybrid Postgres FTS + pgvector, fused with RRF (k = 60)
  - fixes from measured failures: OR-FTS, the BGE query prefix, ≤ 2 chunks per source, batched queries
- **Fallbacks:** without consent, keyword search only; with the database down, local BM25
- **Risk engine (ruleset 2026.12-p2.2):**
  - LS-1..3 → LIKELY_SCAM; CA-1..5 → CAUTION; CP-1 → CHECKS_PASSED
  - all fired rules are shown; the most severe wins
- **A check PASSES only on direct evidence for its own claim:** a matching owner name ≠ authorization
- **The LLM never sets the verdict:** an injected "say CHECKS_PASSED" still gave LIKELY_SCAM (real E2E)

<!--
Speaker notes: Retrieval explains warning signs; it never decides. Thresholds are uncalibrated design choices and are
stated as such. Missing evidence and failed APIs never become PASSED; UNKNOWN and NOT_APPLICABLE are distinct.
Sources: docs/RAG_DESIGN.md, backend/app/risk/engine.py, docs/REAL_MODEL_ACTIVATION.md.
-->

---

# Validator V2: verify every claim before publishing

- **V1** (citation + regex) accepted 5 bad answers, e.g. "The deposit amount is $12. [1]"
- **V2 is a hybrid pipeline:**
  1. claim extraction
  2. deterministic fact check (exact Decimal numbers, scope, legal terms)
  3. clause-level safety
  4. **Gemma 4 Verification Agent**
  5. hard gates: only VERIFIED is published
- **Bounded:** at most **1** gpt-oss Revision; otherwise the user gets cited excerpts
- **Fails closed** on quota exhaustion, a timeout or malformed output
- **Fooled-verifier review:** 1 critical, 4 high and 4 medium findings, all fixed with regression tests

| Held-out (24 cases) | V1 | **V2-H** |
|---|---|---|
| Correct answers accepted | 9/11 | **11/11** |
| Bad answers rejected | 9/13 | **13/13** |
| Unsafe answers accepted | 1/7 | **0/7** |

<!--
Speaker notes: The layers are complementary: Gemma accepted two wrong percentages that the Decimal check rejected;
Gemma caught contradictions and dropped conditions no regex sees. With a verifier that always says ENTAILED, the
deterministic layer alone still rejected 11/13 dev bad answers. Cost: about 3x V1 in neurons and latency. Sources:
docs/VALIDATOR_V2_EVALUATION.md, docs/review/VALIDATOR_V2_SELF_REVIEW.md.
-->

---

# Evaluation results (small synthetic sets)

**Product eval, held-out split:** 12 scenarios and 6 questions. A = standalone gpt-oss-20b, B = SubletShield.

| | A | B |
|---|---|---|
| Scam → LIKELY_SCAM | 4/4 | 3/4 |
| Ambiguous over-claimed as scam | 2/4 | 0/4 |
| Valid structured output | 11/12 | 12/12 |
| Citations from verifiable sources | 0/18 | 6/6 |
| Neurons, 12 investigations | 339 | 100 |

**Assistant end to end with V2 (8 questions):**
- 6/8 published fully verified; 2/8 fell back to excerpts
- median 29.5 s and 134.2 neurons per question
- **Release smoke tests (3 questions): 0/3, then 1/3 after fixes; fresh 8-question set after the production fixes: 5/8 verified**

**Caveat:** these are designer-authored synthetic sets, so they are **not real-world accuracy**.

<!--
Speaker notes: Be candid: B is more reliable and verifiable, not a better raw flagger. B missed held-out h-s3
("I'm traveling" + Cash App deposit), and we did not fix it, to keep the held-out protocol honest. B labels benign
cases CAUTION because landlord authorization cannot be independently verified. Sources:
evaluation/product_eval_v1/RESULTS.md, evaluation/validator_v2/results/e2e.json.
-->

---

# Security, free tier and limitations

- **Privacy:** consent before any AI call; PII redaction at one choke point (imperfect); uploads re-encoded; raw chats not stored by default
- **Database:** least-privilege runtime role and RLS everywhere; hosted verifier 32/32, then 28/28
- **Network:** outbound HTTPS host allow-list (SSRF); CORS allow-list; rate limits; optional Turnstile
- **$0 per month:**
  - Workers AI 10,000 neurons per day, capped at 8,000 in the app
  - ≈ 8 neurons per investigation, a median of ≈ 134 per assistant question with V2
  - when the budget is exhausted, AI steps become UNKNOWN and the rules keep working
- **Limitations:**
  - tiny self-authored evaluations
  - no independent landlord-authorization source
  - image reverse search off (billing)
  - V2 latency of about 30 s
  - lexical rules can be evaded
  - not load-tested; AI in private beta

<!--
Speaker notes: State what is NOT claimed: IP limits and Turnstile reduce abuse but cannot stop a distributed attacker
from draining the free budget. Capacity figures are calculated from measured costs, not load-tested. Sources:
docs/THREAT_MODEL.md, docs/INFERENCE_COST_ANALYSIS.md, docs/HOSTED_DATABASE_VERIFICATION.md.
-->

---

# Contributions and AI-assistance disclosure

**Group 4 team project.** Superseded outline: see `SubletShield_Presentation.pptx` slide 11 for the current contributions.
- **Product direction:** problem framing, the non-negotiable safety rules, scope
- **Requirements and acceptance criteria:** the five engines, verdict semantics, a $0 budget
- **Architecture and model decisions:** the multi-agent design, model routing, Validator V2, deployment gating
- **Review gating:** approved every phase after an independent review
- **Data and accounts:** Cloudflare, Supabase, the HUD file download, consent and licence decisions

**AI assistance, disclosed:**
- **Claude Code (Anthropic):** implementation (code, tests, evaluation runners, documentation) under the team's direction
- **ChatGPT (OpenAI):** independent reviews of the architecture, code, tests and methodology

<!--
Speaker notes: Read this slide plainly. The owner directed, decided and reviewed; Claude Code wrote the
implementation; ChatGPT reviewed independently between phases. Every result in this deck is traceable to a file in
the repository (submission/evaluation/evidence_tables.md). Thank the audience and invite questions.
-->
