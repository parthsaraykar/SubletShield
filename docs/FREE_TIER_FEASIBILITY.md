# Free-Tier Feasibility and Budget Enforcement

All limits below were read from official pages on **2026-12-10** (quotes and URLs in
`data/manifests/research/2026-12-10_official_docs_findings.md`). Free tiers change; re-verify before deployment.
Nothing has been deployed and no billing has been enabled.

## 1. Verified platform limits

| Platform | Verified limit (2026-12-10) | Consequence for SubletShield |
|---|---|---|
| Cloudflare Pages (Free) | 500 builds/month, 1 concurrent build, ≤ 20,000 files, ≤ 25 MiB/asset; static asset requests "free and unlimited" | Static export (Phase 1 build: 40 files, 1.1 MB) fits easily |
| Render Free web service | 0.1 CPU / 512 MB RAM; spins down after 15 min idle; ~1 min spin-up; 750 instance-hours/month/workspace; may restart any time; no persistent disk | No local models; no filesystem persistence; cold-start UX (90 s client timeout, explanatory copy) |
| Supabase Free | 500 MB DB, 500 MB RAM shared CPU; paused after 1 week inactivity; 2 active projects; 5 GB egress; 1 GB storage | Compact data only; keep-alive or accept pauses; store sanitized reports only |
| Supabase pgvector | `create extension vector with schema extensions` documented; plan restriction not stated | Free availability implied, to be confirmed on the hosted project |
| Cloudflare Workers AI (Free) | 10,000 neurons/day; "further operations will fail with an error" when exceeded; paid overage $0.011/1,000 neurons only on Workers Paid | Hard daily ceiling, no surprise bill on Free; must degrade gracefully |
| Google Vision Web Detection | 1,000 units/month free then $3.50/1,000; billing-enabled project required | Not enabled without owner approval → image check UNKNOWN |
| HUD SAFMR files | Free download, no login | $0 rent benchmarks |
| Boston CKAN | No auth observed; rate limits not documented (UNVERIFIED) | Cache lookups; polite outbound rate limit |

## 2. Inference budget estimate (illustrative arithmetic, not a measurement)

Neuron rates (pricing page): llama-3.2-11b-vision 4,410 neurons / M input tokens and 61,493 / M output tokens;
gpt-oss-20b 18,182 / M input and 27,273 / M output; bge-small 1,841 / M input.

Hypothetical per-analysis budget: one vision extraction (2,000 input tokens incl. image, 400 output) +
one text interpretation (3,000 in, 600 out) + embeddings (1,000 tokens):

- vision: 0.002 × 4,410 + 0.0004 × 61,493 ≈ 8.8 + 24.6 ≈ **33.4 neurons**
- text: 0.003 × 18,182 + 0.0006 × 27,273 ≈ 54.5 + 16.4 ≈ **70.9 neurons**
- embeddings: 0.001 × 1,841 ≈ **1.8 neurons**
- total ≈ **106 neurons → roughly 90 AI-assisted analyses/day** within 10,000 neurons.

The image token count for the vision model is **unknown** (not verified); real consumption must be measured in
Phase 2 and recorded in `api_usage`. This estimate only shows the design is plausible for a limited student beta.

## 3. Budget enforcement design (Phase 1 status in brackets)

| Control | Design | Status |
|---|---|---|
| Per-client request limit | Sliding window per IP on `POST /api/v1/analyses` | [IMPLEMENTED, in-memory, single instance] |
| Request size | 64 KiB body limit (declared and chunked) | [IMPLEMENTED] |
| Max images | 6 per analysis, 5 MB each, magic-byte validation | [CONTRACT ONLY] |
| Daily global quota | `quota_counters` with atomic `reserve_quota()` / `settle_quota()` | [IMPLEMENTED in SQL, tested with 25 concurrent reservations; not yet wired to the API] |
| Per-analysis token budget | `max_tokens` on every provider call; reserve before call, settle after | [CONTRACT ONLY] |
| Max agent iterations / bounded retries | LangGraph recursion limit; ≤ 1 retry on 5xx | [PROPOSED] |
| Concurrency | `asyncio.Semaphore` around AI calls | [PROPOSED] |
| Public-data caching | `properties_cache` (30-day expiry), `rent_benchmarks` snapshot | [SCHEMA IMPLEMENTED] |
| Emergency shutdown | env flag disabling AI providers → AI checks UNKNOWN, deterministic checks continue | [PROPOSED] |
| Quota exhausted | provider raises `SourceUnavailable` → engine returns UNKNOWN (never PASSED) | [IMPLEMENTED for data sources; same path for AI] |
| No paid fallback | no paid provider configured; registry has no fallback chain | [IMPLEMENTED by construction] |

## 4. Cost status
Phase 1 operating cost: **$0** (local only). One-off resource usage: ~10 MB ZORI download, Playwright Chromium
(~610 MB in `~/Library/Caches/ms-playwright`), frontend `node_modules` 544 MB, backend `.venv` (see M09 disk report).
