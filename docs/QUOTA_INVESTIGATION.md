# Workers AI quota investigation (2026-12-11)

## Observation
- **From 16:04 UTC:** every Workers AI call was refused with HTTP 429, code **4006**: *"you have used up your daily free allocation of 10,000 neurons, please upgrade to Cloudflare's Workers Paid plan…"*.
- **One minimal probe at 16:37 UTC** (bge-small, one token) got the same 4006.
- **Error 3036** never appeared in any response we received.
- **Free plan:** nothing can be billed; the account stays on Workers Free.

## Evidence
| Source | UTC day 2026-12-11 | Last 24 h |
|---|---|---|
| Cloudflare dashboard (owner) | ≈ 3,020 | ≈ 10,551 (gpt-oss-20b 8,020; Gemma 4 2,510; bge 21) |
| App ledger, before the first refusal (16:04) | 3,136 (134 calls) | — |
| App ledger, 2026-12-10 | 7,654 (19:00–21:00 UTC: 7,646) | — |

- **Documented behaviour.** Cloudflare's pricing page (read 2026-12-11) says the allocation is 10,000 neurons per day and *"All limits reset daily at 00:00 UTC."* Its published per-token rates match the app's table exactly (gpt-oss-20b 18,182 / 27,273; Gemma 4 9,091 / 27,273; bge-small 1,841 neurons per M tokens).
- **Daily accounting agrees:** the app's UTC-day ledger and the dashboard differ by < 1% (3,046 / 3,136 vs ≈ 3,020).
- **The refusal fits a 24-hour window, not the UTC day:** usage over the last 24 hours exceeded 10,000.
- **The same symptom is reported publicly:** open issue https://github.com/cloudflare/cloudflare-docs/issues/34137 (opened 2026-10-09; no Cloudflare staff reply). Workers Free accounts there got **4006** after 00:00 UTC while the UTC day's usage was below 10,000. In one account the first success came about 24 h 15 m after the last usage.

## Audit of the application's accounting
| Check | Result |
|---|---|
| Every inference call site | All four provider calls (`text`, `vision`, `embeddings`, `tool calling`) wrap the HTTP request in `InferenceBudget.run` (reserve → call → settle). One production client (`registry.cloudflare_client`). `/ai/run` appears nowhere else in the repository |
| HTTP retries | `retries=0` for inference (one attempt per reservation); the `retries=1` default client is never used by the app |
| Scripts, evaluations, notebook | All import the app's providers (same ledger). The notebook's real cells were not run. Direct probes outside the ledger: 4 one-token bge calls today, all refused |
| UTC boundary | Database time zone is UTC; 0 reservations whose `quota_day` differs from the UTC date of `created_at` |
| Ledger consistency | Daily counter = sum of settlements (5,026.969 vs 5,027.0); 0 unsettled reservations |
| Provider vs estimate | Per call, the settled value is Cloudflare's reported `usage.neurons` (e.g. 50.10 vs 50.0999); estimates are used only when usage is not reported |

**Conclusion.** No application accounting defect was found. The refusal is a **provider-side enforcement behaviour**, consistent with issue #34137, and is documented as a provider limitation.

**One related application defect was fixed.** Calls that Cloudflare *refused* (HTTP 429) were settled at the full reservation, as "unknown usage". That added about 1,980 phantom neurons to the app ledger on 2026-12-11. Refusals now raise `ProviderRefused` and settle at **0** (`df0c23e`). The historical rows were left unchanged: they age out of the rolling window by 2026-12-12 16:06 UTC and only make the guard more conservative.

## Mitigation (no architectural change, no billing)
- **UTC-day cap kept:** the 8,000/day atomic hosted reservation stays authoritative.
- **Conservative rolling 24-hour guard:** `SUBLETSHIELD_AI_ROLLING_24H_NEURON_LIMIT=9000`.
  - Migration 0009 `quota_rolling_24h()` is read-only and SECURITY DEFINER, executable only by the runtime and service roles.
  - The API refuses AI when rolling usage plus the estimate would exceed 9,000. It fails closed if the check cannot run.
- **Failure mode:** when refused, AI steps report UNKNOWN or cited excerpts, and the deterministic checks continue.
- **Probes stopped:** the recurring availability probe was stopped, and no further evaluations will run today.

## Capacity plan for final testing and the recording
From the ledger, the rolling window falls to about 8,130 after 20:00 UTC and about 5,040 after 21:00 UTC. The latter leaves **≈ 3,900 neurons** under the 9,000 guard. Cloudflare's own window should clear on a similar schedule (unverified).

| Use | Estimate |
|---|---|
| Owner's manual production run (`docs/MANUAL_AI_VERIFICATION.md`) | ≈ 600–700 |
| Recorded demo (one listing with AI, one or two questions) | ≈ 400–600 |
| Reserve for retries | ≈ 500 |

Run nothing else that uses AI before the recording.
