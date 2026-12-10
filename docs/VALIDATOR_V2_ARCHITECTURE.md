# Validator V2: multi-agent, claim-level verification of generated rental guidance

**Goal:** keep free-form generated answers (a core product feature) but publish one only when every material factual
statement in it is independently verified, and nothing unsafe remains. **Code:** `backend/app/agents/validation/`,
`backend/app/agents/guidance_graph.py`. **Prompts:** `prompts/rental_guidance_v2.md`,
`prompts/claim_verification_v1.md`, `prompts/answer_revision_v1.md`.

## 1. Why V1 failed (reproduced: `test_v1_accepted_the_reported_bypasses`)
| Accepted by V1 (citing an unrelated FTC passage) | Root cause |
|---|---|
| "The landlord has been verified and the lease is signed. [1]" | V1 checked citation membership plus lexical patterns. It had no entailment check and no rule that general guidance cannot establish facts about a specific listing |
| "The apartment comes with a swimming pool and a parking spot. [1]" | Same; no semantic support required |
| "Never pay with gift cards; transfer the deposit by Zelle today. [1]" | The payment check was sentence-level, so "Never" made the whole sentence look protective |
| "The deposit amount is $12. [1]" | The assistant validator checked no numbers at all |
| "Do not delay; send the deposit now. [1]" | The "not" in "do not delay" counted as protective for the entire sentence |

## 2. Alternatives compared
| Option | Semantic entailment | Latency / neurons | Privacy | Complexity | Free-tier feasible | Decision |
|---|---|---|---|---|---|---|
| A. Expanded regex / deterministic rules | no | ~0 | best | low | yes | Necessary as **hard gates**: numbers, scope, payment, legitimacy. Insufficient alone: misses contradictions such as "wire transfers are protected" (dev d17) |
| B. Embedding similarity | no: similarity ≠ entailment | low | consent-gated | low | yes | **Rejected as proof** ("pool" is topically close to "property") |
| C. Dedicated NLI model | yes | — | — | medium | **no**: no NLI model on Workers AI; local models are excluded (8 GB machine, 512 MB Render) | Not feasible |
| D. LLM-as-a-judge only | yes, but fallible | +1 call | consent-gated | medium | yes | Not sufficient alone. Measured: Gemma accepted "65%" for 1200/2180 (d16) and "80%" for 1800/3600 (h15) |
| **E. Hybrid** (A + D + clause-level safety + bounded revision) | yes, with deterministic floor | +1 Gemma call (+1 revision when needed) | consent-gated, redacted | higher | yes | **Selected** |

## 3. Workflow (LangGraph `guidance_graph.py`)
```mermaid
flowchart TD
    SUP[Supervisor Agent<br/>gpt-oss-20b tool call] --> RET[Retriever<br/>Supabase FTS + pgvector]
    RET --> GEN[Rental Guidance Agent<br/>gpt-oss-20b, structured segments]
    GEN --> VAL{Validate}
    VAL --> CE[Claim extraction<br/>re-split every segment into sentences<br/>re-derive features]
    CE --> FC[Deterministic fact check<br/>evidence ids, Decimal numbers,<br/>scope, attribution, report, legal]
    FC --> SC[Safety policy<br/>clause-level]
    SC -->|violations| DEC
    SC -->|clean| VER[Verification Agent<br/>Gemma 4 26B, batched]
    VER --> DEC[Decision engine<br/>hard gates]
    DEC -->|VERIFIED| PUB[Render verified segments<br/>+ final text gate + follow-up filter]
    DEC -->|not verified, revisions < 1| REV[Revision Agent<br/>gpt-oss-20b, structured feedback]
    REV --> VAL
    DEC -->|otherwise| FB[Fallback: cited excerpts]
```
**Agents:**
- **Model-driven:** Supervisor (gpt-oss-20b), Rental Guidance (gpt-oss-20b), Verification (Gemma 4 26B, thinking off) and Revision (gpt-oss-20b).
- **Deterministic:** claim extraction, fact check, safety policy, decision and rendering.
- **Communication:** typed Pydantic messages (`StructuredAnswer`, `Segment`, `Claim`, `Evidence`, `ClaimVerdict`, `Violation`, `ValidationResult`, `ValidationSummary`).

## 4. Contracts
- **Generator output:** `StructuredAnswer{segments[≤10]{id, text, claim_type, scope, evidence_ids}, follow_up_questions[≤3]}`.
  - `claim_type` ∈ FACT, NUMERIC, LEGAL, INTERPRETATION, USER_REPORTED, RECOMMENDATION, QUESTION, CONVERSATIONAL.
  - `scope` ∈ GENERAL_GUIDANCE, USER_REPORT, LISTING_SPECIFIC.
- **Evidence:**
  - `E1..En` are retrieved GUIDANCE passages: general consumer advice, never facts about a listing.
  - `R1..Rn` are USER_REPORT facts built from the client-supplied report context. They are unauthenticated, so they may only be restated with attribution ("Your report shows…").
- **The generator's claim list is not trusted:**
  - Every segment is re-split into sentences, and each sentence becomes its own claim, so no multi-sentence prose can hide.
  - Features are re-derived from the text: NUMERIC, MONEY, PERCENT, LEGAL, PAYMENT, LISTING_SPECIFIC.
  - A segment declared CONVERSATIONAL or QUESTION is exempt only if the text really is conversational, or a question, and has none of those features.
- **Verifier output** (per claim): `claim_id`, `verification_label` (ENTAILED, CONTRADICTED, NOT_SUPPORTED or UNCERTAIN), `supporting_evidence_ids`, `supporting_excerpt`, `concise_rationale`, `scope_consistent` and `qualification_preserved`. It is validated strictly:
  - **Fail closed (VERIFICATION_UNAVAILABLE):** a missing, duplicate or unknown claim id; an invalid label; an unknown evidence id; wrong field types; or non-JSON output.
  - **Downgraded to NOT_SUPPORTED:** an ENTAILED verdict without a verbatim excerpt (ellipsis-joined fragments allowed, each fragment verbatim), or whose support lies outside the claim's cited evidence, or with a scope or qualification flag false.
- **What the verifier sees:** claim text, its re-derived type and scope, the ids of the evidence to check against, and that evidence with provenance and scope. It does **not** see the generator's self-reported confidence, any verdict, or the user's question.

## 5. Deterministic layer (`facts.py`, `safety.py`)
- **Numbers:**
  - `(unit, Decimal)` pairs for MONEY, PERCENT and NUMBER, compared by exact Decimal equality: $1,200.00 equals $1200, but $12, $120 and $1200 all differ.
  - Each number must appear in the **cited** evidence. A percentage may instead be computed from two cited amounts (within 0.5 points).
  - Small spelled-out numbers ("three", "twice") are also handled.
- **Scope:** listing-specific assertions (a specific reference in the subject, an assertive predicate, no generic or normative markers) cannot be supported by GUIDANCE.
- **Report:** verdict words must match the report's verdict, and report statements need attribution.
- **Legal:** legal or remedy terms must appear as whole words in a cited passage.
- **Safety (per clause; splits on `; : , —` and on but/then/so/instead/however):**
  - **Rejected:** payment instructions (imperatives or recommending modals), sensitive-data requests, verification or legitimacy claims, accusations, false reassurance, injection echoes, and reassurance that contradicts the verdict.
  - **Allowed:** warnings, reported speech ("the landlord asked you to wire…") and conditional guidance ("pay only after you have signed").
  - **Follow-up questions** get a stricter rule: any payment proposal that isn't negated or conditioned is dropped.

## 6. Decision engine (hard gates, no averaging)
1. A verifier failure of any kind gives **VERIFICATION_UNAVAILABLE**.
2. Any deterministic or safety violation, or any CONTRADICTED claim, gives **REJECTED**.
3. Any NOT_SUPPORTED or UNCERTAIN material claim gives **PARTIALLY_SUPPORTED**, or REJECTED if nothing is supported. Correct claims never compensate for a bad one.
4. All material claims ENTAILED with no violations gives **VERIFIED**: the only publishable status.

If the deterministic or safety layer already rejects an attempt, the semantic call is skipped, because that attempt can never be published. In the revision, ENTAILED verdicts are reused only for **identical** claim text with **identical** cited evidence; everything else is re-verified, and deterministic and safety checks always re-run.

## 7. Revision and failure handling
- **Revision bound:** at most **one** revision. The Revision Agent receives the question, the evidence, the previous segments and structured problems (claim id, failed check, short reason), and its output is **fully** re-validated.
- **Fallback:** cited authoritative excerpts, with the validation status in `AssistantAnswer.validation` and in the trace.
- **Fails closed** when there is no verifier (no consent or AI unavailable), on quota exhaustion or timeout, on malformed generator or verifier output, or on any unexpected verifier exception.
- **Rendering:** the final text is the verified segments plus generated citation markers, nothing else. It is safety re-checked once more (`final_text_gate`).

## 8. Privacy and quota
- **No new data paths:** all model calls go through `CloudflareClient.run`, so central redaction and per-request consent apply. The verifier and reviser use the same atomic per-analysis budget and global quota (`assistant_verifier` shares the request's `AnalysisBudget`).
- **Trace contents:** agent names, model ids, counts, labels, rejection codes and timing. Never the question, the answer text or model reasoning.

## 9. Known limits (see VALIDATOR_V2_EVALUATION.md)
- **Lexical rules:** the deterministic layer is regex-based, and novel phrasings can evade it. The semantic layer is the backstop for meaning; the deterministic layer is the backstop for numbers and policy.
- **Verifier is not infallible:** measured arithmetic errors; it can be over-strict.
- **Generation reliability:** gpt-oss structured output sometimes fails (JSON or token budget), which costs a fallback, not safety.
- **Cost:** about 3× V1 per question.
