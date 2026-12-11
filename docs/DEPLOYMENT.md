# Deployment guide and release gate (prepared 2026-12-10; NOT deployed)

**Gate:** deploy only after (1) the independent source-code review of Validator V2 is complete and (2) the owner
authorizes deployment. No billing anywhere. All provider facts below were checked on the official docs on 2026-12-10.

## Architecture
| Part | Host | Config in repo |
|---|---|---|
| Frontend | Cloudflare Pages (free): static export `out/` | `frontend/.node-version` (22), `postbuild` writes `out/_headers` (CSP + security headers) |
| Backend | Render Free web service (0.1 CPU / 512 MB, sleeps after 15 min idle, ~1 min cold start, 750 h/month) | `render.yaml` (Blueprint; **no rootDir**: builds from the repo root so prompts/ and data/ are available; build runs `check_runtime_resources.py`) |
| Database | Existing Supabase Free project (runtime role `subletshield_app`) | migrations 0001–0008 applied |
| AI | Existing Cloudflare Workers AI Free (10,000 neurons/day; app cap 8,000) | — |

## Consolidated account checklist
### GitHub
1. Create a **private** repository, for example `subletshield` (it can be made public later).
2. Push `main` from this machine (`git remote add origin …`; `git push -u origin main`).
   - Files that must not be pushed are git-ignored. Verified: `backend/.env`, `backend/.env.bak-*` and `data/raw/` are ignored.
   - A scan of the full history for the real secret values found 0 hits.

### Render
1. In the Render dashboard, choose *New → Blueprint* and select the repo; Render reads `render.yaml`. Plan: **Free**.
2. Enter the `sync: false` values when prompted:
   - `SUBLETSHIELD_DATABASE_URL`: the **runtime** URL (user `subletshield_app.<ref>`, session pooler). Copy it from
     `backend/.env`. **Never** enter `SUBLETSHIELD_ADMIN_DATABASE_URL` on Render.
   - `SUBLETSHIELD_CLOUDFLARE_ACCOUNT_ID` and `SUBLETSHIELD_CLOUDFLARE_API_TOKEN` (the Workers AI Read + Edit token).
   - `SUBLETSHIELD_CORS_ORIGINS`: the Pages URL from the next section (`https://<project>.pages.dev`). Set it after Pages exists.
   - `SUBLETSHIELD_TURNSTILE_SECRET_KEY`: optional but recommended (see Turnstile below).
3. Deploy manually (`autoDeployTrigger: off`). Check `https://<service>.onrender.com/health` → `{"status":"ok"}` and
   `/ready`.
4. **Verify client-IP handling** (Render's docs do not state the `X-Forwarded-For` order). From two different networks, send
   2 requests each and confirm that the per-client limits are separate. If they are not, set `SUBLETSHIELD_TRUST_FORWARDED_FOR=false`.
   All clients then share one limiter key: safe, but stricter.
5. If `PYTHON_VERSION=3.12.8` is not available on Render, choose an available 3.12.x.

### Cloudflare Pages
1. In the Workers & Pages dashboard, create a Pages project from the GitHub repo.
2. Build settings:
   - root directory `frontend`;
   - build command `npm run build` (this runs `postbuild`, which writes `_headers`);
   - output directory `out`.
3. Environment variables (build time):
   - `NEXT_PUBLIC_API_BASE_URL=https://<service>.onrender.com`;
   - optional `NEXT_PUBLIC_TURNSTILE_SITE_KEY`.
4. After the first deploy, put the Pages URL into Render's `SUBLETSHIELD_CORS_ORIGINS` and redeploy Render.

### Turnstile (optional; free, unlimited verifications, up to 20 widgets)
1. In the Cloudflare dashboard, open Turnstile and add a widget with hostname `<project>.pages.dev`, mode Managed.
2. Put the site key in Pages (`NEXT_PUBLIC_TURNSTILE_SITE_KEY`) and the secret key in Render (`SUBLETSHIELD_TURNSTILE_SECRET_KEY`).
3. With it on, AI-consented requests need a single-use token; requests without AI are unaffected. This raises the cost of
   automated quota draining, but **it does not make abuse impossible**. The widget plus CSP combination needs one manual check
   after deploy.

### Supabase (owner actions)
1. Disable the Data API (Project Settings → Data API). The backend does not use it. (I can't verify this through SQL.)
2. Keep the project active. Free projects pause after inactivity; if paused, quota fails closed and AI steps become UNKNOWN.

## Release safeguards (verified locally)
| Safeguard | Evidence |
|---|---|
| Explicit AI consent (default off) | registry consent gating; e2e `AI consent defaults to off`; `no_consent` real scenario |
| Restricted production database permissions | runtime role, migrations 0006/0008, hosted verifier 28/28 |
| Upload validation | `security/uploads.py`; `invalid_screenshot` real scenario; upload tests |
| PII redaction before inference | `sanitize_outbound` at the single outbound choke point; outbound privacy tests |
| Prompt injection | real `prompt_injection` scenario; validator injection rules; screenshot injection 8/8 |
| Grounded assistant | Validator V2 (VALIDATOR_V2_EVALUATION.md) |
| Deterministic verdicts | risk engine 2026.12-p2.2; the assistant cannot change verdicts (tests) |
| Global and per-analysis quota | hosted `reserve_quota` (SECURITY DEFINER), 8-connection race test, per-analysis budget tests |
| Anonymous request limits | per-IP rate limit; per-client daily AI allowance (40); optional Turnstile |
| Concurrency | `ai_max_concurrency=2`, atomic reservations |
| Maximum model calls | at most 1 revision; bounded verifier batch (12 claims); graph step limit 30 |
| Budget exhaustion degrades gracefully | `exhausted_budget` real scenario |
| CORS | allow-list from `SUBLETSHIELD_CORS_ORIGINS` (no `*`) |
| Development-only features off | `environment=production` default; experimental explanations rejected in production |
| No fixture leakage into live reports | validator + tests (fixture isolation suite) |
| No secrets in frontend or logs | bundle scan; httpx/httpcore logging silenced; history scan 0 hits |

**Not claimed:** IP-based limits and Turnstile reduce abuse; they cannot prevent a distributed attacker from using up the free
AI budget. When the budget runs out, the deterministic checks keep working.

## Release gates (status 2026-12-10)
| Gate | Status |
|---|---|
| New critical safety regressions resolved | ✅ `test_release_fixes.py` (fooled-verifier simulation) |
| Numerical relationships validated (role-bound, direction-aware) | ✅ |
| Malformed verifier responses fail gracefully | ✅ |
| Follow-up safety | ✅ vetted suggestions only |
| Render runtime resources verified | ✅ clean clone: build, resource check, server endpoints |
| Upload concurrency bounded | ✅ slots before buffering; peak 335 MB at the default 2 (`SUBLETSHIELD_MAX_CONCURRENT_UPLOADS=1` → 233 MB) |
| Production Turnstile enabled and verified | ⏳ needs production keys (the code path is verified with test keys) |
| Supabase Data API disabled | ⏳ owner confirmation |
| Restricted DB account + TLS | ✅ runtime role; the app enforces `sslmode=require` on remote URLs (client-side `ssl_in_use=True`; `pg_stat_ssl` reports the internal pooler hop) |
| Trusted proxy configuration | ⏳ verify after the first deploy (see Render step 4) |
| Real post-fix inference smoke test | ❌ **ran 2026-12-11 00:06 UTC on fresh quota: 0/3 published verified, 3/3 fail-closed to cited excerpts** (`evaluation/validator_v2/results/e2e_release_smoke.json`, 394 neurons). Both agents ran (gpt-oss generation and revision, Gemma verification). Public AI answers stay **off**; deterministic checks are unaffected |

Until every ⏳ is closed, run as a **limited, access-controlled beta**: share the URL privately and keep Turnstile on.

## Access status and owner steps (checked 2026-12-10)
| Account | Status | Owner action |
|---|---|---|
| Render | API key works (workspace `tea-dcdhm2k9v7es73booli0`, 0 services). **Create-service via API returned 400 "repository URL is invalid or unfetchable"** (2026-12-11): Render has no access to the private repo. Nothing was created | Connect GitHub to Render: Render Dashboard → *New → Web Service* (or Account Settings → Git) → *Connect GitHub* → install the **Render** GitHub App on **only** `parthsaraykar/SubletShield`. Then the service can be created (API or *New → Blueprint*) |
| GitHub | ✅ Private repo `parthsaraykar/SubletShield` (unauthenticated API → 404). `main` pushed over HTTPS with the macOS keychain credential; remote = local (`74e605b`). History secret scan: pattern scan (only test placeholders) + value scan of 9 real values: 0 hits | none |
| Cloudflare Pages + Turnstile | **Blocked:** the existing token is Workers-AI-only (Pages/Turnstile return 403), which is correct least privilege | Create a **separate** API token with *Account → Cloudflare Pages: Edit* and *Account → Turnstile: Edit* (or do both steps in the dashboard). Do not widen the Workers AI token used by the backend. |
| Supabase | Runtime role, RLS and TLS (`sslmode=require` enforced by the app) verified | Confirm the Data API is disabled |

Order once access exists: push to GitHub, create the Render Blueprint (the env vars from `render.yaml`; runtime DB URL only), check `/health` and `/ready`, create the Pages project (`NEXT_PUBLIC_API_BASE_URL`), create the Turnstile widget (site key in Pages, secret in Render), set `SUBLETSHIELD_CORS_ORIGINS`, then verify the proxy, TLS and Turnstile. Run as a private beta until every gate is green.
