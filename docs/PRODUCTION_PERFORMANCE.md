# Latency and inference consumption (measured 2026-12-11)

Only measured numbers appear here.
- **Neurons:** Cloudflare's per-call `usage.neurons` as settled in the hosted ledger. Per request, it is the change in the hosted quota counter.
- **Times:** wall-clock at the client, plus the per-agent `duration_ms` from the traces.
- **Sample sizes:** small (8 questions, 6 investigations, 2 extractions); expect wide variance from Workers AI.

## Baseline vs this sprint (rental assistant, real infrastructure)
| Measure | Frozen Validator V2 E2E (2026-12-10, 8 questions) | This sprint (`local_realinfra.json`, 8 questions) |
|---|---|---|
| Median seconds per question | 29.5 | **34.6** (range 9.1–50.5) |
| Median seconds, verified answers | — | 38.3 |
| Median neurons per question | 134.2 | **154.8** (range 63.6–195.1) |
| Published verified | 6/8 | 5/8 (different questions; not comparable as accuracy) |

**Latency did not improve end to end in this run.** Two changes add work on purpose:
- R-1 verifies the clean claims of a rejected draft, so the one revision gets the full problem list;
- generation budgets are larger (R-2), so drafts are not cut off.

Also, 7 of 8 questions needed a revision.

## Where the time goes (median per question, `local_realinfra.json`)
| Stage | Model | Median | Max |
|---|---|---|---|
| Supervisor routing | gpt-oss-20b (native tool call) | 2.0 s | 2.3 s |
| Retrieval (query embedding + pgvector/FTS RRF) | bge-small | 2.3 s | 2.4 s |
| Initial generation | gpt-oss-20b | 8.9 s | 22.0 s |
| Claim extraction, deterministic facts, safety | none | < 1 ms | < 1 ms |
| Semantic verification (both passes) | gemma-4-26b | 9.0 s | 25.7 s |
| Revision | gpt-oss-20b | 7.5 s | 11.5 s |

The deterministic layers cost nothing. Time and neurons go to the three model stages, and above all to the **revision path**. That makes first-draft quality the main lever: prompt v3 / revision v2 (P-2) and fewer false rejections (P-1, P-8). Their end-to-end effect is **not yet measured**: Cloudflare's allocation ran out before the post-fix run.

## Optimisations investigated
| Option | Decision | Evidence |
|---|---|---|
| Concurrent verification shards (P-3) | **Adopted** | Same 5 real claims: serial 25.3 / 16.2 s, sharded 9.0 / 17.4 s; neurons 28.2 → 36.0 (+28%). Fail-closed on any shard |
| Retrieval in parallel with the Supervisor | **Rejected** | The retrieval query includes the Supervisor's extracted topic; running early would change what is retrieved |
| Smaller verifier context | Already minimal | Only cited evidence is sent (≤ 1,500 characters each) |
| Reuse verdicts across the revision | Already in place | ENTAILED verdicts cached for identical claims with identical evidence |
| Skip the Supervisor | **Rejected** | It is the routing agent (tool calling) and costs about 2 s / 9 neurons |
| Larger timeouts | **Rejected** | The browser's 170 s deadline bounds the worst case; one 30.5 s Gemma timeout failed closed |
| Lower generation budget | **Rejected** | A real draft used 1,780 of 1,868 tokens, and a reasoning run used all 2,568 (truncation) |

## Investigations and extraction
- **Investigations** (`local_realinfra.json`): 4.3–16.9 s, 5.5–20.2 neurons. The Gemma conversation analysis is the largest part, e.g. 15.4 s of 20.2 s in an earlier I1 run. Without AI (production): 0.2–3 s.
- **Screenshot extraction, 2 images (Gemma vision):** 12.8–17.8 s, 25–31 neurons.

## Daily capacity (from these measurements; not load-tested)
At about 155 neurons per AI answer and about 15 per AI investigation, the 8,000-neuron app cap allows roughly 50 assistant answers or about 500 AI investigations per day. Rule-based checks cost nothing.

**Open issue Q-1.** On 2026-12-11, Cloudflare's own 10,000 allocation was exhausted while the app ledger read about 3,046 for the UTC day. Until the owner checks Workers AI usage in the dashboard, treat the real daily capacity as **lower and uncertain**.
