# SubletShield: Tool-Augmented, Evidence-Grounded Rental Scam Risk Assessment — Living Project Report

> Living document. Sections marked **[PENDING]** have no results yet. No section reports scam-detection accuracy:
> none has been measured. Engineering facts cite `docs/` files that hold the supporting evidence.

## Abstract [DRAFT]
Rental listing scams target students who must commit deposits quickly and remotely. SubletShield screens a listing
through five verification engines and combines their evidence with deterministic, versioned rules into one of three
verdicts. Each check records evidence relevance, quality and provenance. Missing or failed evidence is never treated
as a pass. The research question is whether structured multimodal prompting, retrieval-augmented generation and
external verification tools improve risk assessment over a standalone LLM (experiments E1–E4). Phase 1 delivered the
foundation: typed contracts with enforced invariants, the risk engine, a working web vertical slice on fictional
demonstration data, a secured database schema and feasibility evidence for the real data sources. [Results PENDING.]

## 1. Introduction and motivation [DRAFT]
Scams commonly reuse real addresses and photos, impersonate owners named in public records, undercut market rent
and push irreversible payments before a viewing (FTC guidance, `ftc_rental_scams`). A useful tool must check facts
against authoritative sources and communicate uncertainty honestly. A false "looks safe" is the most harmful error.

## 2. Research questions
RQ (primary) and hypotheses H1–H3: `docs/EVALUATION_PLAN.md` §1.

## 3. Related work [PENDING]
See `research/LITERATURE_REVIEW.md`. No references are cited until verified.

## 4. GenAI background [PENDING]
Multimodal LLMs, structured output, RAG, function calling and agents. To be written with verified sources.

## 5. System architecture
Pipeline, module boundaries, evidence model and security boundaries: `docs/ARCHITECTURE.md` (Mermaid diagrams;
each component marked implemented or proposed).
Central design choices:
1. The LLM may extract and explain but never decides (D-03).
2. A PASSED check needs direct evidence for that check's own claim (D-04, I1).
3. A name matching public records is consistency, not authorization (D-06).
4. Completeness counts only applicable checks and cannot compensate for a failed critical check (D-07, D-08).

## 6. Data sources
`docs/DATA_SOURCE_FEASIBILITY.md`. Notable verified findings:
- **RentSmart:** a code-enforcement feed, not rent data.
- **Boston assessment data:** needs address normalisation; exact-match lookups failed.
- **Zillow ZORI:** too coarse to compare a room's or single unit's rent.
- **HUD SAFMR files:** a credential-free benchmark for entire units.

## 7. Data preprocessing [IMPLEMENTED]
Address normalisation into the assessment dataset's format (`backend/app/tools/address.py`). Text normalisation
for conversation analysis: NFKC, homoglyph folding and hyphen/whitespace collapsing. HUD snapshot loading is PENDING.

## 8. Model selection [MEASURED 2026-12-10 — see docs/REAL_MODEL_ACTIVATION.md, DECISION_LOG D-41/D-42]
Desk research: `docs/MODEL_SELECTION_REPORT.md`. Qwen2.5-VL is not available on Workers AI. Neither primary
candidate is on the JSON-mode list, so every model output will be validated against a schema.

## 9. Multimodal extraction, prompt engineering [IMPLEMENTED — real Gemma 4 vision; dev 12/12 fields, 8/8 injection]
Screenshots are sanitized and need explicit consent before they are sent to a vision model. The documented
`prompt` + `image` input is used. Versioned prompts live in `prompts/`. Every extracted field must cite the visible
source text, and unsupported values are discarded. Chat speakers read from screenshots stay low-confidence until
the user confirms them. Drafts are never auto-submitted. Contextual conversation analysis receives redacted,
attributed turns as untrusted JSON data. It must return schema-valid findings (one repair attempt allowed), and any
quote not found verbatim in the turn is rejected. No real model calls have been made (no credentials).

## 10. Agents and function calling [IMPLEMENTED]
A fixed LangGraph workflow (`docs/AGENT_WORKFLOW.md`) runs the checks:
- **Routing:** deterministic planning decides which checks run, with conditional parallel fan-out and a deferred
  join.
- **Robustness:** every run has a step bound and per-node timeouts.
- **Trace:** each run records a privacy-safe execution trace.
- **Function calling:** native tool calling (gpt-oss-20b) is implemented with allow-listed tools and no execution.
  It is intentionally not used for routing, because no deficiency of deterministic planning was demonstrated.

## 11. RAG [IMPLEMENTED — hosted FTS + pgvector hybrid with real embeddings; see docs/RAG_DESIGN.md §Hosted activation]
See `docs/RAG_DESIGN.md`. The kb-v1 corpus is an authored FTC note plus three City of Boston pages. Retrieval is BM25 now, and becomes Postgres hybrid (full-text search plus pgvector, fused with Reciprocal Rank Fusion) once embeddings exist. Queries are built from signal codes only, never from user text, and retrieved passages are cited and validated.

## 12. Risk assessment [IMPLEMENTED]
- Rules LS-1…3, CA-1…5 and CP-1, with the decision matrix in `docs/ARCHITECTURE.md` §5.
- Every report lists all matching rules.
- Thresholds are uncalibrated.
- Property-based testing covers all 2,000 reachable status combinations.

## 13. Database design [IMPLEMENTED, local]
- Design: `docs/DATABASE_DESIGN.md`.
- Three access classes, row-level security on every table, server-only report writes and atomic quota reservation.
- Tested with non-superuser roles; mutation-checked.

## 14. Implementation
- Engineering record: `docs/MASTER_PROGRESS_REPORT.md` (M01–M10).
- Phase summary: `docs/progress/PHASE_01.md`.

## 15. Experimental methodology and metrics
`docs/EVALUATION_PLAN.md` (defined before any experiment). Primary safety metric: the false-reassurance rate.

## 16. Results [DEVELOPMENT EVALUATION — evaluation/product_eval_v1/RESULTS.md; synthetic, small, not real-world accuracy]
No experiments yet. Phase 1 engineering verification, which is **not** detection performance:
- 2,190 backend tests (software correctness + synthetic fictional scenarios + 30 local DB tests)
- 10 Playwright end-to-end tests

## 17. Error analysis [PARTIAL — engineering and dev diagnostics]
The Phase 1 adversarial review is a qualitative case study in the brittleness of rule-based conversation analysis:
- **The miss:** a suite of 2,152 passing tests missed negation and homoglyph bypasses that led to false
  "checks passed" (self-review C1).
- **Why:** the tests encoded the designer's own phrasings.
- **What still evades the rules:** paraphrases (e.g. "the codes on the back of the card").
- **Implication:** an adversarial test set, separate from the designer, is needed in Phase 3.

### 17.1 Phase 2 findings
- **External review:** the reviewer found a combined false-reassurance path. A matching real record, a matching
  owner name, the user's own attestation and a paraphrased gift-card request produced "checks passed". The fix
  separated what the user reports from what SubletShield verifies, and required contextual analysis before a
  conversation can pass.
- **Dev adversarial set:** on 35 synthetic cases written by the rule author (circular), the rules got 24/35 labels
  right before fixes and 29/35 after. Remaining misses include non-English text. This diagnoses failure modes; it
  is not an accuracy estimate.

### 17.2 Phase 2.1 audit findings
The external audit showed three things:
- **Lexical explanation validation is not grounding.** A citation id can be valid while the sentence it supports is
  unsupported ("The unit has a swimming pool").
- **A string-normalisation bug changed numbers.** `rstrip("0")` made "$12" equal to "$1200".
- **Consent was enforced inconsistently** across input channels.

The design response treats deterministic explanations as authoritative. Model participation is limited to choosing
among pre-validated sentences. Free-form generation is kept only as an experimental condition, which makes the
E3/E4 comparison of "LLM explanation quality" an explicit research question rather than a product dependency.

## 18. Deployment [PENDING owner authorization after independent review; production RSS 93 MB measured]
Proposed architecture and verified free-tier limits: `docs/ARCHITECTURE.md` §7 and `docs/FREE_TIER_FEASIBILITY.md`.

## 19. Cost analysis [PARTIAL]
- Phase 1: $0.
- Illustrative estimate: about 90 AI-assisted analyses per day within Workers AI's free 10,000 neurons/day. This
  is arithmetic, not a measurement.

## 20. Security, privacy and ethics [PARTIAL]
- Threats and mitigations: `docs/THREAT_MODEL.md`.
- Ethics: verdicts are framed as risk assessments, never accusations. Demonstration data is fictional and labelled.
- Open issue: whether to show owner names from public records.

## 21. Limitations
`research/LIMITATIONS.md`.

## 22. Future work
`docs/IMPLEMENTATION_ROADMAP.md`.

## 23. Conclusion [PENDING]

## References
`research/REFERENCES.bib` (verified web sources only).
