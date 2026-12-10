# Inference Cost and Quota Analysis

**Measured on 2026-12-10.** Workers AI reports `usage.neurons` for the LLMs, and those values match the published rates exactly. For bge-small,
neurons are computed from the reported tokens. The free allocation is 10,000 neurons per day, reset at 00:00 UTC. On the Free plan,
calls beyond it fail rather than incur a charge. **SubletShield cap:** 8,000 per day (hosted Postgres counter) and 1,500 per analysis.

Rates (neurons per million tokens, from the pricing page, dateModified 2026-12-09):

| Model | Input | Output |
|---|---|---|
| gpt-oss-20b | 18,182 | 27,273 |
| gemma-4-26b-a4b-it | 9,091 | 27,273 |
| bge-small | 1,841 | — |

## Measured per-operation cost
| Operation | Measured neurons | Source |
|---|---|---|
| Investigation with consent (Gemma contextual analysis + query embeddings) | **≈ 8 per case** (96–100 for 12 cases; scam chats 10–15) | product_eval_v1 B |
| Same task with a standalone gpt-oss-20b assessment | ≈ 28 per case (323–339 for 12) | product_eval_v1 A |
| Contextual analysis with gpt-oss-20b instead of Gemma | ≈ 50 per chat (604 for 12, with truncations) | routing comparison |
| Screenshot read (Gemma 4, 640×360) | ≈ 13.6 (725 prompt tokens incl. the image) | probe |
| Assistant question, consented (supervisor + embedding + answer) | **35–70** (median ≈ 44) | product_eval_v1 B |
| Out-of-scope question (supervisor only) | ≈ 8 | product_eval_v1 B |

## Capacity (calculated from the measured costs, not load-tested)
With the 8,000-neuron daily cap, the budget supports one of the following per day (they share the same budget):
- **About 1,000 AI-assisted investigations** (≈ 8 neurons each);
- **About 180 assistant questions** (≈ 44 each);
- **About 95 full sessions** (2 screenshots, 1 investigation, 2 questions ≈ 84 neurons each).

When the cap is reached, AI steps return UNKNOWN or excerpts, and the deterministic checks continue.

## Consumption on activation day (hosted counter)
Probes ran on an in-memory cap of about 100 neurons. The hosted counter recorded 4,334 neurons after the dev and held-out evaluation, the
E2E scenarios, and the debugging, plus about 150 for the real UI run. The free tier was never exhausted.

## Accounting rules (unchanged)
- **Reservations and settlement:** quota is reserved before each call using a pessimistic estimate and settled on the reported neurons. Unknown usage after a failure keeps
  the full reservation (no refund). Calls that never started are charged 0.
- **Concurrency:** verified on hosted Postgres with 8 racers and a 10-unit limit; exactly 3 of the 3-unit reservations succeeded.
- **Fail closed:** strict mode refuses model calls if the quota database is unreachable (verified).
