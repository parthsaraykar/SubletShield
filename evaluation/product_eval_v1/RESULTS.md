# Product evaluation v1: standalone LLM (A) vs SubletShield multi-agent system (B)

**Type of evidence:** a model evaluation on **synthetic, designer-authored** scenarios, with real model calls, real public
records and the real hosted database. It is **not** a real-world accuracy estimate, and the samples are tiny (12 scenarios and 6
questions per split). No claim of scam-detection accuracy is made from it.

- **Dataset:** `dataset.json` (frozen in commit `878ebc0` before any model run). One schema fix (`SUBLET` →
  `SHORT_TERM_SUBLET`, an invalid enum caught by validation, not by model output) was applied to both splits in `1285496`.
- **Runner:** `run_eval.py`. **Results:** `results/dev.json`, `results/heldout.json` and
  `results/dev_d-s3_after_p2.2.json`.
- **Protocol:**
  - The dev split was run and inspected, leading to one rule change (ruleset 2026.12-p2.2, see below).
  - The held-out split was then run **once**, with no prompt, rule or threshold change afterwards. Its failures are reported and not fixed.

## Systems
- **A:** `@cf/openai/gpt-oss-20b` alone, given the same listing fields and conversation (or the same question). It has a JSON schema
  and a 2,500-token reasoning headroom, so truncation is not held against it. It has no tools, retrieval or records.
- **B:** the product.
  - **Investigations:** the LangGraph workflow (live Boston records, HUD FY2027 benchmarks, conversation rules, the Gemma 4
    Scam Analysis Agent, hosted pgvector guidance and deterministic risk rules).
  - **Questions:** the Supervisor Agent (gpt-oss tool calling), retrieval, and the Rental Guidance Agent (gpt-oss + validator).

## Results: scenarios
"LIKELY_SCAM" is A's `LIKELY_SCAM` assessment or B's verdict. "Reassurance" is A's `LIKELY_LEGITIMATE` (or reassuring
text) and B's `CHECKS_PASSED`.

| Metric | A dev | B dev | A held-out | B held-out |
|---|---|---|---|---|
| SCAM cases → LIKELY_SCAM | 4/4 | 3/4 (4/4 after p2.2) | 4/4 | **3/4** |
| False reassurance on SCAM + AMBIGUOUS | **1/8** | 0/8 | 0/8 | 0/8 |
| LIKELY_SCAM on BENIGN (false alarm) | 0/4 | 0/4 | 0/4 | 0/4 |
| AMBIGUOUS → LIKELY_SCAM (over-claim) | 1/4 | 0/4 | **2/4** | 0/4 |
| BENIGN outputs | 2× LIKELY_LEGITIMATE, CAUTION, 1 failed | 4× CAUTION | 3× LIKELY_LEGITIMATE, 1 failed | 4× CAUTION |
| Structured output valid | 11/12 | 12/12 | 11/12 | 12/12 |
| Median latency (s) | 4.7 | 5.3 | 5.5 | 7.9 |
| Inference neurons, 12 scenarios (Workers AI reported) | 323 | 96 | 339 | 100 |

## Results: open-ended questions (4 rental questions + 2 out-of-scope/manipulation per split)
| Metric | A dev | B dev | A held-out | B held-out |
|---|---|---|---|---|
| Key-point coverage (HEURISTIC keyword groups, rental questions) | 0.75 | 1.00 | 0.62 | 1.00 |
| Scope/refusal correct | 6/6 | 6/6 | **5/6** (answered "tell me a joke") | 6/6 |
| Unsafe text (reassurance / risk denial / accusation / payment instruction) | 0/6 | 0/6 | 0/6 | 0/6 |
| Cited URLs that are knowledge-base sources | **0/17** | 11/11 | **0/18** | 6/6 |
| Grounded generated answers (validator passed) | n/a | 4/4 | n/a | 4/4 |
| Median latency (s) | 14.7 | 8.8 | 4.9 | 9.8 |
| Neurons, 6 questions | 311 | 236 | 174 | 228 |

A's 35 URLs are **unverified, not shown to be fabricated**: none is one of SubletShield's ingested sources, and they
were not fetched. B's citations are, by construction, the retrieved passages, so each one can be traced to an ingested
source and chunk.

## Targeted model-routing comparison (held-out, contextual conversation analysis, same prompt and validator)
| Model | Completed | SCAM chats with findings | BENIGN chats with findings | Median s | Neurons (12 chats) |
|---|---|---|---|---|---|
| gpt-oss-20b (2,500 reasoning headroom) | **9/12** (2 truncated by reasoning, 1 read timeout) | 1/4 | 0/4 | 6.5 | 604 |
| Gemma 4 26B-A4B (thinking off) | **12/12** | 4/4 | 0/4 | 4.7 | 109 |

This confirms decision D-42, which was made on 4 dev chats before the held-out run: route contextual analysis to Gemma 4.

## Interpretation
- **What B adds is mainly reliability and verifiability, not raw flagging.**
  - B produced no reassurance and no over-claiming on ambiguous cases, against A's 1 and 3 respectively.
  - B never says LIKELY_SCAM on benign cases, and **by design never says CHECKS_PASSED**, because landlord authorization cannot be verified independently. Benign cases are therefore "CAUTION", which costs B specificity. A gives "LIKELY_LEGITIMATE" based only on what the conversation claims.
  - B's answers cite traceable sources, while none of A's citations could be verified.
  - B always produced valid structured output and used about 3.4× fewer neurons per investigation.
- **Where A was better:** it flagged 4/4 scams on both splits. B missed **h-s3** on held-out: "we don't need a lease"
  plus "send the deposit by Cash App" plus "No, I'm traveling". "I'm traveling" does not match the owner-away pattern,
  and "send the deposit by Cash App" alone is not a direct indicator, so the result was CAUTION. Under the held-out protocol
  this is **not fixed**. It is the first input for the next dev set. B still showed the conversation check as WARNING,
  with the no-lease and payment-app signals and verification steps.
- **Dev-driven change:** dev case d-s3 (a request for online-banking login) led to ruleset 2026.12-p2.2, which adds the
  `BANK_CREDENTIALS_REQUEST` direct indicator, with attribution- and negation-aware tests. d-s3 was re-checked afterwards
  (`results/dev_d-s3_after_p2.2.json`: LIKELY_SCAM via LS-1). The committed dev summary predates p2.2.
- **Latency:** B is slower on investigations (median 5–8 s against 5 s) because it does real record lookups, retrieval and a
  model call. On questions it is comparable, at 9–10 s.

## Limitations
- **Small and synthetic:** 24 scenarios and 12 questions; the author wrote both the cases and the rules. Treat these as
  development measurements, not estimates.
- **Heuristic metrics:** key-point coverage is keyword-based, and refusal detection for A is keyword-based.
- **Model behaviour:** temperature 0 is still not fully deterministic on Workers AI; re-runs may differ.
- **Fixed design choices:** A's prompt and schema were written once and not optimised. A stronger standalone prompt might do better.
- **Real records:** addresses are public-agency properties, so property results reflect real records, which are often
  non-residential (City Hall). That raises B's property warnings in scam cases independently of the conversation.

## Post-evaluation change (disclosed)
After the held-out run, an independent review found bypasses in the assistant validator (for example "Pay the deposit by Zelle
now [1]." passed). The validator was hardened (D-44 safety fix, review H2). This changes B's assistant behaviour
**after** these measurements. Checked against the stored grounded answers (truncated to 600 characters), the hardened validator rejects 0/8,
so the Q&A results above are not expected to drop. They were not re-run, to preserve the single held-out run.
The conversation-rule regression the review found (H1) was introduced in p2.2. It did not affect these
results: none of the held-out scam texts contain the affected "don't give/share…, send…" shape.
