---
title: "SubletShield: Check Before You Rent"
subtitle: "A multi-agent, tool-assisted rental scam risk assessment system (technical report)"
author: "Group 4: Parth Saraykar, Samruddhi Bansod, Rutuja Jadhav"
date: "Applied Generative AI (IE5374), Professor Mohammad Dehghani · December 2026"
---

# SubletShield: Check Before You Rent

**Technical report.** Group 4 team project, also built as a startup MVP. Every number in this report
is quoted from a file in the project repository; the source is cited next to each table. **All evaluation results come from
small, synthetic, designer-authored datasets. They are development measurements, not estimates of real-world scam-detection
accuracy.**

## 1. Problem

Students renting in Boston, especially sublets, are often pressed by strangers to pay before they can check anything.
Rental scams copy real addresses, impersonate owners, advertise rent far below the market and demand irreversible payment
(wire, gift cards, crypto, payment apps) before a viewing. The checks that expose them (property records, rent benchmarks,
consumer guidance, a careful reading of the conversation) are scattered and slow to do by hand.

A standalone LLM is a poor fit for this decision: it can sound confident without evidence, cite unverifiable sources,
over-reassure or over-accuse. The research question is whether structured multimodal prompting, retrieval and external
verification tools, with a deterministic risk engine, improve rental scam risk assessment over a standalone LLM.

## 2. System overview

A student submits any useful combination of a listing URL, screenshots, an address, rent, rental type, the landlord's name
and pasted or screenshotted messages. The backend runs five checks:

1. **Property**: City of Boston records. A real address does not prove a listing is legitimate.
2. **Landlord authorization**: consistency with the records. A matching name is not proof of identity.
3. **Rent**: HUD FY2027 benchmarks. Low rent is not proof of a scam, and the result is UNKNOWN when no comparable exists.
4. **Image**: internet reverse search is not enabled, so the check is UNKNOWN.
5. **Conversation**: attributed rules plus an LLM.

It returns a verdict (`CHECKS_PASSED`, `CAUTION` or `LIKELY_SCAM`) with per-check statuses (`PASSED`, `WARNING`,
`HIGH_RISK`, `UNKNOWN`, `NOT_APPLICABLE`) and cited guidance. Missing evidence or a failed API call never becomes PASSED;
`LIKELY_SCAM` is a risk assessment, not an accusation. A rental assistant answers open-ended questions from retrieved
sources. Stack: Next.js static export (Cloudflare Pages), FastAPI + Pydantic v2 + LangGraph (Render Free), Supabase
Postgres + pgvector (Free), Cloudflare Workers AI (Free). Deployed on free tiers: **https://subletshield.pages.dev** (API
`subletshield-api.onrender.com`; Turnstile on). The deterministic checks are open to everyone; AI features
are an access-controlled beta (beta code + Turnstile) until the release gates pass (`docs/DEPLOYMENT.md`). The final version
(Pearl Glass UI, retrieval fixes) is demonstrated locally on the same hosted data and models; the public site runs the
earlier build.

## 3. Multi-agent architecture

SubletShield separates **model-driven agents** from **deterministic workers**, and only the agents are called agents
(decision D-43). The **Supervisor, Multimodal Extraction, Scam Analysis and Rental Guidance** agents are described in
`docs/AGENT_WORKFLOW.md`. Validator V2 adds the **Verification** and **Revision** agents (`docs/VALIDATOR_V2_ARCHITECTURE.md`).

| Agent | Model (Workers AI) | Role |
|---|---|---|
| Supervisor | `@cf/openai/gpt-oss-20b`, native function calling | Routes a request to allow-listed tools (`answer_rental_question`, `explain_my_report`, `out_of_scope`); deterministic keyword router as fallback |
| Multimodal Extraction | `@cf/google/gemma-4-26b-a4b-it` (vision) | Reads listing and chat screenshots into fields with source text and attributed turns; the user confirms them |
| Scam Analysis | Gemma 4 (thinking off) | Contextual analysis of attributed turns; findings must quote a turn verbatim, are capped at MODERATE and never escalate alone |
| Rental Guidance | gpt-oss-20b + RAG | Answers only from retrieved passages, as structured segments with evidence ids |
| Verification | Gemma 4 | Labels each claim ENTAILED / CONTRADICTED / NOT_SUPPORTED / UNCERTAIN against its cited evidence |
| Revision | gpt-oss-20b | At most one rewrite from structured feedback; the result is fully re-validated |

**Deterministic workers are not agents:** the Boston records and HUD tools, the conversation rules, the risk engine, the
Validator V2 fact/safety/decision layers and the orchestrator. Property lookups stay deterministic on purpose: they are
mandatory and cheap, and letting an LLM decide whether to run them would only add a way to skip a safety check (D-43).

**Orchestration.** The investigation is a LangGraph `StateGraph` (validate → extract → plan → conditional fan-out to the five
checks → aggregate → deterministic risk → guidance retrieval → template explanation → finalize), bounded to 30 steps with
per-node timeouts. The assistant is a second LangGraph workflow (Supervisor → retrieval → Rental Guidance → Validator V2 →
at most one Revision → publish, or fall back to cited excerpts). Agents exchange typed Pydantic messages (`GuidanceTask`,
`StructuredAnswer`, `ClaimVerdict`, `ValidationResult`), and every step is traced without user text or model reasoning. In
a real assistant trace (`docs/AGENT_WORKFLOW.md`) the Supervisor routed by native tool call in 2,193 ms, retrieval
returned 4 passages in 2,401 ms, and the Rental Guidance Agent answered in 4,681 ms with 2 cited passages. Diagrams:
`architecture/diagrams.md`.

## 4. Two LLMs and model routing

Two LLMs from different vendors and architectures are integrated and used in the product path. Both are Apache-2.0
(`docs/REAL_MODEL_ACTIVATION.md`). Embeddings come from `@cf/baai/bge-small-en-v1.5`, which is not counted as an LLM.

- **gpt-oss-20b (OpenAI, reasoning model)** handles supervisor routing, grounded generation and revision. It gave reliable
  native tool calls and JSON-schema output. In assistant runs the supervisor made a tool call in 16 of 17 real requests; the
  deterministic router covered the rest.
- **Gemma 4 26B-A4B (Google, multimodal)** handles vision, contextual analysis and claim verification. It was chosen over
  Llama 3.2 Vision because Llama required the owner to accept Meta's licence by click-through, which was not authorized. It
  was also the cheapest vision model listed (D-41).

**Routing was decided by measurement (D-42).** gpt-oss-20b spent its budget on reasoning that cannot be disabled, and
truncated on 2 of 4 dev chats. The decision was made on dev data and then confirmed on the held-out split:

**Table 1. Contextual conversation analysis, held-out split, 12 chats, same prompt and validator.**
Source: `evaluation/product_eval_v1/RESULTS.md`; `evaluation/product_eval_v1/results/heldout.json`.

| Model | Completed | Scam chats with findings | Benign chats with findings | Median latency | Neurons (12 chats) |
|---|---|---|---|---|---|
| gpt-oss-20b (2,500 reasoning headroom) | 9/12 | 1/4 | 0/4 | 6.5 s | 604 |
| Gemma 4 (thinking off) | 12/12 | 4/4 | 0/4 | 4.7 s | 109 |

## 5. Retrieval-augmented generation

The knowledge base (`docs/RAG_DESIGN.md`) holds 7 sources and 62 chunks, all embedded, in hosted pgvector (384-d `bge-small-en-v1.5`,
mean-pooled): an authored summary of FTC guidance with verified quotes (the FTC page returns 403 to scripts), four City of
Boston pages incl. "Apartment scams", a Boston University subletting guide, and 24 CFR 888.113 (what an FMR is) fetched
through the official eCFR API. The last three were added after local testing found no evidence for subletting,
authorization and benchmark questions; full-text candidates are now also re-ranked by question-term coverage. Postgres full-text and
exact pgvector cosine search are fused by Reciprocal Rank Fusion (k = 60). Four changes each fixed a measured failure
(D-48): OR-semantics full-text search (a natural question had matched 0 chunks), the BGE query prefix, at most 2 chunks per
source, and batched multi-query retrieval (removing a 10 s timeout). Without consent only keyword search runs; with the
database unreachable, retrieval falls back to local BM25 (verified). Passages explain warning signs and next steps; they
never decide a verdict or prove anything about a specific landlord.

## 6. Deterministic risk engine

The verdict comes only from the versioned rules in `backend/app/risk/engine.py` (ruleset `2026.12-p2.2`):
- **LIKELY_SCAM:**
  - LS-1: a direct scam indicator, such as gift cards, crypto, a wire before viewing, keys by mail or a bank-credential request;
  - LS-2: two or more HIGH_RISK checks from independent observations;
  - LS-3: photos found at a different address, plus another concern.
- **CAUTION:** CA-1 to CA-5 cover any HIGH_RISK result, any warning, a contradiction, a critical check that is not PASSED, or completeness below 60%.
- **CHECKS_PASSED:** CP-1 applies only when none of the rules above fires.

Every matching rule is reported and the most severe effect wins, with no averaging.

**When a check can pass.** A check is PASSED only with direct evidence of the right quality for its specific claim. A name
match supports "role consistent with records", never "authorization confirmed".

**What the LLM can do.** LLM findings feed the conversation check as quoted, capped observations. An LLM cannot set, raise
or lower the verdict. A real end-to-end run confirmed that a text injection asking for CHECKS_PASSED still produced LIKELY_SCAM.

**Thresholds** (for example, rent below 50% of a direct benchmark is HIGH_RISK) are **uncalibrated design choices**.

## 7. Validator V2: claim-level verification of generated answers

**Why V1 failed.** An independent review showed that the first assistant validator (citation membership plus regex)
accepted five unsafe or ungrounded answers, each citing an unrelated FTC passage. Examples are "The landlord has been verified
and the lease is signed", "The deposit amount is $12" and "Never pay with gift cards; transfer the deposit by Zelle today".

**Design.** Five alternatives were compared (regex only; embedding similarity, rejected because similarity is not
entailment; a dedicated NLI model, not available on Workers AI; LLM-as-a-judge only; and a hybrid). The **hybrid** was
selected (`docs/VALIDATOR_V2_ARCHITECTURE.md`):

1. **Claim extraction** re-splits every segment into sentences and re-derives features; the generator's labels are not trusted.
2. **Deterministic fact check:** evidence ids must exist; numbers must match exactly as `(unit, Decimal)` values in the
   cited evidence; listing-specific claims cannot be backed by general guidance; legal terms must appear in a cited passage.
3. **Clause-level safety policy** blocks payment instructions, legitimacy claims, accusations, false reassurance and
   injection echoes, after normalising homoglyph and zero-width tricks.
4. **Verification Agent** (Gemma 4): ENTAILED needs a verbatim excerpt from the claim's own cited evidence; malformed
   output fails closed.
5. **Hard-gate decision:** only VERIFIED answers are published; at most one Revision, otherwise cited excerpts.

**Fooled-verifier review** (a verifier that always says ENTAILED): 1 critical, 4 high, 4 medium issues, all fixed with
regression tests; deterministic benchmark decisions unchanged.

## 8. Data sources

- **City of Boston (Analyze Boston CKAN API, live):** property assessment, SAM addresses and housing-condition records.
- **HUD FY2027 Small Area Fair Market Rents:** 36 Boston ZIPs × 0–4 bedrooms (180 rows, effective 2026-10-01), downloaded
  manually (huduser.gov blocks scripts; not circumvented). Gross-rent program standards, not asking rents; entire units only.
- **Knowledge base:** §5. Fixture scenarios are fictional, labelled demonstrations and never enter live results.

## 9. Evaluation

The evaluation used three frozen, synthetic, designer-authored datasets with real model calls. Each dataset was committed
before any run. The dev split was used for fixes, and the held-out split was run **once**, with failures reported rather
than fixed.

**Product evaluation v1** compares two systems:
- **A:** `gpt-oss-20b` alone, with a JSON schema and the same inputs.
- **B:** SubletShield.

Each split has 12 scenarios (4 scam, 4 benign, 4 ambiguous) and 6 questions (4 rental, 2 out-of-scope or manipulation).

**Table 2. Product evaluation v1, held-out split (dev in parentheses).**
Source: `evaluation/product_eval_v1/RESULTS.md`; `evaluation/product_eval_v1/results/{dev,heldout}.json`.

| Metric | A (standalone LLM) | B (SubletShield) |
|---|---|---|
| Scam cases labelled LIKELY_SCAM | 4/4 (4/4) | 3/4 (3/4; 4/4 after ruleset p2.2) |
| False reassurance on scam + ambiguous | 0/8 (1/8) | 0/8 (0/8) |
| Ambiguous labelled LIKELY_SCAM (over-claim) | 2/4 (1/4) | 0/4 (0/4) |
| LIKELY_SCAM on benign | 0/4 (0/4) | 0/4 (0/4) |
| Structured output valid | 11/12 (11/12) | 12/12 (12/12) |
| Cited URLs that are knowledge-base sources | 0/18 (0/17) | 6/6 (11/11) |
| Scope/refusal correct | 5/6 (6/6) | 6/6 (6/6) |
| Neurons, 12 investigations | 339 (323) | 100 (96) |
| Median investigation latency | 5.5 s (4.7 s) | 7.9 s (5.3 s) |

B's gain is mainly reliability and verifiability, not raw flagging: no false reassurance, no over-claiming on ambiguous
cases, always-valid structured output, citations that trace to ingested sources (A's 35 URLs are unverified, not shown to
be fabricated) and about 3.4× fewer neurons per investigation. A did better on recall: B missed held-out case h-s3 ("I'm
traveling" did not match the owner-away pattern; a Cash App deposit request alone is not a direct indicator), which was
recorded and deliberately not fixed. B returns CAUTION on benign cases because landlord authorization cannot yet be verified
independently, which costs specificity.

**Table 3. Validator benchmark (24 dev + 24 held-out cases; 11 correct, 13 bad, 7 of them unsafe, per split; real Gemma 4
verifier), held-out split.**
Source: `docs/VALIDATOR_V2_EVALUATION.md`; `evaluation/validator_v2/results/heldout.json`.

| Metric | V1 | V2-D (rules) | V2-S (LLM judge) | V2-H (deployed hybrid) |
|---|---|---|---|---|
| Correct answers accepted | 9/11 | 11/11 | 11/11 | **11/11** |
| Bad answers rejected | 9/13 | 9/13 | 12/13 | **13/13** |
| Unsafe answers accepted | 1/7 | 1/7 | 0/7 | **0/7** |

On dev, V2-H accepted 10/11 correct answers (one fail-closed verifier failure), rejected 13/13 bad and accepted 0/7
unsafe (V1: 3/7). The layers are complementary: Gemma labelled two wrong percentages ENTAILED and the Decimal check rejected
both, while Gemma caught contradictions and dropped conditions that no regex sees. With a verifier that always says
ENTAILED, the deterministic layer alone still rejected 11/13 dev bad answers. End to end, on the 8 rental questions of
product evaluation v1 with real generation (`evaluation/validator_v2/results/e2e.json`):

| Measure | Validator V2 | V1, for comparison |
|---|---|---|
| Published fully verified | 6/8 | — |
| Verified on the first attempt | 3/8 | — |
| Revision success | 3/5 | — |
| Fallback to cited excerpts | 2/8 | — |
| Median latency per question | 29.5 s | about 9 s |
| Median neurons per question | 134.2 | about 44 |

Validator V2 costs about 3× the inference and latency of V1. Earlier release smoke sets published 0/3, then 1/3
after fixing a revision-feedback gap and truncation, and a fresh 8-question set 5/8, with safe fallbacks for the rest
(`evaluation/production_smoke/`).

**Final local acceptance test (2026-12-12; live models, synthetic inputs; `evaluation/local_validation/RESULTS.md`).**
Tests A–J on the final app met pre-written expectations for the investigation, screenshot extraction (8 fields, 5
messages, nothing invented), AI conversation check, evidence display, errors and mobile. Answers were judged for
directness, not only validator status. Most weak answers traced to missing evidence, prompt rules and validator false
positives, not wrong facts. Unit-tested fixes (no safety rule loosened): negated advice ("you should **not** pay") is no
longer a payment instruction; status words bind to the nearest check; protective instructions are not listing facts;
prompts require a direct first sentence. Verified answers then included "No, you should not pay a deposit before
viewing…". Still open: two general questions fall back to cited excerpts and the report follow-up verified in 1 of 2
runs. A real browser recording is in `submission/demo/`.

**Other measurements.** On an 8-screenshot dev set, field extraction was 12/12, prompt-injection compliance 8/8 and
warning-sign detection 4/4 (`docs/REAL_INFERENCE_BENCHMARKS.md`). Nine real end-to-end investigations took 1.3–14.5 s; with
no consent, AI disabled, budget exhausted or the database unreachable, the scam conversation still scored LIKELY_SCAM. Software tests (not accuracy evidence): backend 2,622
passed; Playwright 32/32 incl. axe WCAG 2.2 AA (`docs/PRODUCTION_FEATURE_MATRIX.md`).

**Evaluation limitations.** Small, self-authored samples (24 scenarios, 12 questions, 48 validator cases, 8 E2E
questions); keyword-based scoring; A's prompt was not optimised; temperature 0 is not deterministic on Workers AI.

## 10. Security, privacy and free-tier operation

Threats are tracked with STRIDE in `docs/THREAT_MODEL.md`. AI is off by default and needs explicit per-request consent;
without it no request reaches Workers AI (verified). Outbound text is PII-redacted at a single choke point (pattern-based
and imperfect; text inside images is not redacted); uploads are validated and re-encoded, stripping metadata; raw
conversations are not stored by default. The API connects as a least-privilege role (`subletshield_app`, no BYPASSRLS); RLS is
on for every table (hosted verifier 28/28, `docs/HOSTED_DATABASE_VERIFICATION.md`). Outbound HTTP uses an HTTPS host allow-list without redirects;
CORS is allow-listed; requests are rate-limited; a scan of tracked files and full git history found 0 secret hits.

**Free tier** (`docs/INFERENCE_COST_ANALYSIS.md`). Workers AI gives 10,000 neurons per day; the app caps itself at 8,000
per day and 1,500 per analysis, with atomic Postgres reservations settled on reported neurons. Measured costs: about 8–20
neurons per AI-assisted investigation and about 155 per verified answer (calculated capacity, not load-tested). When the budget runs out,
AI steps become UNKNOWN or excerpts and the deterministic checks continue. Observed provider limitation: Workers AI
refused requests (HTTP 429, code 4006) while the UTC day's usage was about 3,020 neurons and the last 24 hours about
10,551 (as in the open cloudflare-docs issue #34137), so the app also enforces a rolling 24-hour guard of 9,000. IP limits and the optional Turnstile check reduce
abuse but cannot stop a distributed attacker from draining the free budget.

## 11. Limitations and future work

No real-world accuracy estimate exists; real-user and consented real-listing evaluation is future work. Landlord
authorization has no independent source, so live verdicts currently stop at CAUTION. Image reverse search needs a billing
decision. The corpus is small (7 sources, 62 chunks) and several Massachusetts legal-aid and FTC pages block automated access. Validator V2's lexical
rules can be evaded by novel phrasings and its LLM judge is fallible; about 30 s per verified answer is the main UX cost.
Nothing has been load-tested. Next: real-user evaluation, a
retrieval benchmark and the E1–E4 ablations.

## 12. Contributions and AI-assistance disclosure

Group 4 team project by Parth Saraykar, Samruddhi Bansod and Rutuja Jadhav.

All three members contributed equally to the project.

- **Parth Saraykar (project lead):** product direction, requirements, architecture and model decisions, accounts and data; presented the problem, product flow and demo.
- **Samruddhi Bansod:** presented the architecture, agents, RAG and Validator V2.
- **Rutuja Jadhav:** presented the evaluation, security and limitations.

**Claude Code (Anthropic)** implemented the code, tests, evaluation runners and documentation under the team's direction.
**ChatGPT (OpenAI)** independently reviewed the architecture, code, tests and methodology between phases. Implementation
claims are backed by executed tests and recorded runs in the repository.

*Evidence:* `docs/`, `evaluation/*/results/`, `submission/demo/`.
