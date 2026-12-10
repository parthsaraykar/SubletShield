# SubletShield — Master Progress Report

Chronological, append-only engineering and research record. Each milestone uses the 26-field
template from CLAUDE.md. Entries are written as work happens; failed attempts and negative findings are
kept. "Verified" means observed in actual command output during this project; anything else is labelled.

Test-category vocabulary used throughout (see docs/EVALUATION_PLAN.md §2):
**SW** software-correctness tests · **SYN** synthetic-scenario tests (fictional fixtures) ·
**INT** real-data integration tests · **MODEL** model evaluations · **HELD-OUT** research experiments ·
**USER** real-user evaluation. Phase 1 contains only SW and SYN tests (plus read-only feasibility probes).
No Phase 1 result measures real-world scam-detection accuracy.

---

## M01 — Environment inspection and repository bootstrap (2026-12-10)

1. **Date / ID:** 2026-12-10, M01.
2. **Objective:** Establish verified facts about the development machine and create a clean monorepo.
3. **Starting state:** `/Users/parthsaraykar/Desktop/SubletShield` existed and was empty, not a git repository.
4. **Problem:** Technology and model choices depend on local hardware and tooling. Unverified assumptions here
   (e.g. running a vision LLM locally) would invalidate later plans.
5. **Requirements addressed:** §18 Step 1 (environment inspection), §16 (repository structure), §2 (save
   instructions in CLAUDE.md), §14 (progress report).
6. **Alternatives considered:** (a) nested `subletshield/` folder inside the existing directory; (b) use the existing
   directory as the monorepo root; (c) separate repos for frontend and backend. Chose (b): it avoids redundant
   nesting, and a single repo keeps contracts, tests and docs in one reviewable unit.
7. **Selected solution and rationale:** Monorepo at the existing folder; `git init` on branch `main`; local commits
   only (no remote, no push).
8. **Implementation:** `.gitignore` (env files with `!.env.example`, venvs, node_modules, build output, model weight
   extensions, generated review bundles), `.env.example`, `CLAUDE.md`, directory skeleton.
9. **Architecture/algorithm details:** n/a.
10. **Files:** `.gitignore`, `.env.example`, `CLAUDE.md`, `docs/MASTER_PROGRESS_REPORT.md`.
11. **Dependencies/versions (verified):** macOS 15.7.9 (24G830); Intel Core i5-8257U @ 1.40 GHz, x86_64, 8 logical CPUs;
    8 GiB RAM (8589934592 bytes); Python 3.12.3 (python.org framework) and 3.11.14; uv 0.12.18; Node v24.7.0; npm 11.6.0;
    git 2.49.0; Docker 28.5.1 client (daemon **not running**); PostgreSQL 16.0 via Postgres.app, server accepting
    connections on /tmp:5432, pgvector extension files present; Ollama client 0.40.21 (server not running);
    Supabase CLI **not installed**; Homebrew present.
12. **Data sources:** n/a.
13. **Commands executed:** `sw_vers; uname -m; sysctl -n hw.memsize hw.ncpu machdep.cpu.brand_string; df -h`;
    `which …; python3 --version; node --version; …`; `pg_isready`; `ls …/Postgres.app/…/extension | grep vector`;
    `git init && git branch -m main`; `git check-ignore -v .env.example .env .env.local… backend/.env`.
14. **Errors encountered:** Docker daemon unreachable ("Cannot connect to the Docker daemon"); Supabase CLI not found.
15. **Root cause:** Docker Desktop not started; CLI never installed. Not defects.
16. **Corrections:** Chose Postgres.app 16 + pgvector for local migration testing instead of the Docker-based
    Supabase local stack, avoiding multi-GB images on a disk with ~15 GiB free (approved by reviewer, correction 3).
17. **Tests executed:** `git check-ignore -v` for env rules.
18. **Actual results:** `.env.example` matched the negation rule `!.env.example` (i.e. *not* ignored); `.env`,
    `.env.local…` and `backend/.env` ignored. (Re-confirmed with `git add` in M04.)
19. **Performance:** n/a.
20. **Cost/quota:** $0. Disk before implementation: `/System/Volumes/Data` 233 GiB size, 192 GiB used, **15 GiB available
    (93%)** at 2026-12-10T15:57Z.
21. **Security/privacy:** Secrets policy codified in `.gitignore`/CLAUDE.md; no credentials requested.
22. **Screenshots/diagrams:** none.
23. **Academic significance:** Documents the resource envelope that drives the "no local LLM inference" decision
    (8 GiB RAM, no discrete GPU, Intel CPU) — local models remain an optional dev aid only.
24. **Limitations:** Ollama RAM fit for 3B models is an *estimate* (no benchmark executed; no models were downloaded).
25. **Remaining work:** none for M01.
26. **Git commit:** `24f0167` (first commit).

---

## M02 — Public data and platform feasibility probes (2026-12-10)

1. **Date / ID:** 2026-12-10, M02.
2. **Objective:** Verify, with real requests, which data sources and platforms can support the five engines at $0.
3. **Starting state:** Only the source URLs listed in the project brief; no verified endpoints or schemas.
4. **Problem:** Engines must not be designed around invented endpoints or wrongly understood datasets.
5. **Requirements:** §8, §11, §18 Step 2; reviewer correction 7.
6. **Alternatives considered:** (a) scrape properties.boston.gov; (b) bulk-download full CSVs; (c) CKAN datastore
   API record-level queries. Chose (c): official, unauthenticated, no full download, no scraping.
7. **Selected solution:** A stdlib-only probe script that saves raw (truncated) responses with UTC access timestamps.
8. **Implementation:** `scripts/probe_data_sources.py` — metadata probes (`package_show`), schema/count probes
   (`datastore_search?limit=0`), record-level lookup probes (`datastore_search` filters/`q`, `datastore_search_sql`),
   bulk-file probes (HEAD + Boston-only extract of Zillow ZORI), unauthenticated HUD API probe. Official-docs research
   for Cloudflare, Supabase, Render, Google Vision, HUD downloads, mass.gov and the FTC page was done by a research
   sub-agent with WebFetch; findings with URLs and quotes are in
   `data/manifests/research/2026-12-10_official_docs_findings.md`.
9. **Algorithm details:** n/a.
10. **Files:** `scripts/probe_data_sources.py`, `data/manifests/probes/*.json` (16 files),
    `data/manifests/research/2026-12-10_official_docs_findings.md`.
11. **Dependencies:** Python standard library only.
12. **Verified findings:**
    - Boston CKAN (`https://data.boston.gov/api/3/action/`) — all 16 probes succeeded except the intentionally
      unauthenticated HUD API call (401). Licence for all four Boston datasets: ODC PDDL.
    - Property Assessment FY2026 resource `ee73430d-96c0-423e-ad21-c4cfb54c8961` (download file name
      `fy2026-property-assessment-data_rev.csv`, last modified 2026-05-22): 184,552 rows; fields include PID, ST_NUM,
      ST_NAME, UNIT_NUM, ZIP_CODE, OWNER, MAIL_ADDRESSEE, LU_DESC, RES_UNITS, OWN_OCC.
    - **Negative finding:** exact filter `{"ST_NUM":"249","ST_NAME":"Commonwealth","ZIP_CODE":"02116"}` returned **0**
      rows because the dataset stores `ST_NAME = "COMMONWEALTH AV"`. A `datastore_search_sql` query with
      `upper("ST_NAME") LIKE 'COMMONWEALTH%'` returned the parcel (PID 0503394000). This motivated the address
      normalizer (M03).
    - **Negative finding:** RentSmart (`dc615ff7-2ff3-416a-922b-f0f334f085d0`, 313,321 rows) is **not rent-price data**;
      it is a feed of code-enforcement/violation records (date, violation_type, description, address, parcel, owner…).
      It is restricted to housing-condition evidence (Engine 1), never rent benchmarks.
    - **Negative finding:** Building & Property Violations (`800a2663-…`, 17,538 rows) filtered by street number + ZIP
      matched a *different street* (249 Newbury St). Lookups must include the street name.
    - SAM addresses (`6d6cfc99-…`) text search for "249 Commonwealth" returned 14 matches — usable for address
      validation in Phase 2.
    - Zillow ZORI ZIP CSV: public, 10,239,884 bytes, latest month 2026-10-31, 27 Boston ZIPs (e.g. 02115 ≈ $3,246). It is a
      ZIP-level **all-unit-size** index → only INDIRECT evidence, never a room or bedroom comparable.
    - HUD SAFMR: API needs a bearer token (401 verified). Credential-free xlsx downloads exist (HEAD 200):
      `FY27_safmrs.xlsx` (4,388,722 bytes) and FY2026 files → Phase 2 source for DIRECT entire-unit benchmarks.
    - Cloudflare Workers AI: all three candidate models listed; bge-small-en-v1.5 is 384-dimensional; free allocation
      10,000 neurons/day, operations fail (no charge) when exceeded on Free; **no Qwen2.5-VL** on the platform;
      llama-3.2-11b-vision lacks function calling/JSON mode and requires a one-time Meta licence "agree" request.
    - Supabase Free: 500 MB DB, paused after 1 week inactivity, 2 active projects. Render Free: 0.1 CPU / 512 MB, spins
      down after 15 min, ~1 min spin-up. Cloudflare Pages: static asset requests free and unlimited; 20,000 files.
    - Google Vision Web Detection: first 1,000 units/month free, then $3.50/1,000; setup requires a billing account →
      image engine returns UNKNOWN unless the owner approves billing.
    - mass.gov licence lookup returned **HTTP 403** to automated fetches → manual link only.
    - FTC "Rental Listing Scams": curl gets **HTTP 403** (bot protection); WebFetch succeeded. Verbatim quotes recorded.
      The page does **not** mention mailing keys or leases → guidance text was corrected to avoid false attribution.
13. **Commands:** `python3 scripts/probe_data_sources.py` (output in `data/manifests/probes/`), plus `curl` HEAD checks.
14. **Errors:** (1) First inline probe crashed (`TypeError: 'NoneType' object is not subscriptable`) because some CKAN
    resources have `name: null`. (2) FTC curl → 403. (3) mass.gov → 403.
15. **Root cause:** (1) script assumed non-null names; (2)(3) bot-protection on those sites.
16. **Corrections:** (1) handle null names; (2)(3) do not circumvent; cite only what was verified; licence lookup
    becomes a manual next action.
17. **Tests:** 16 live probes.
18. **Results:** 15 × HTTP 200, 1 × HTTP 401 (expected). Latencies 108–1884 ms (single run, not a benchmark).
19. **Performance:** CKAN record lookups 153–1350 ms in this single run.
20. **Cost:** $0; ZORI download 10 MB once.
21. **Security/privacy:** Assessment and RentSmart records contain owner names (public records). Probe outputs store
    at most two sample records. Future reports will show record-owner names only for the queried address.
22. **Diagrams:** none.
23. **Academic significance:** Identifies a mislabelled-by-assumption dataset (RentSmart) and benchmark-granularity
    limits (ZORI) — both directly affect the validity of the rent engine and the E4 experiment.
24. **Limitations:** Single-run latency; free-tier facts are as of 2026-12-10 and can change.
25. **Remaining work:** Phase 2 live providers (CKAN SQL lookup, HUD SAFMR snapshot loader).
26. **Git commit:** `24f0167`.

---

## M03 — Shared contracts, engines, deterministic risk engine and API (2026-12-10)

1. **Date / ID:** 2026-12-10, M03.
2. **Objective:** Typed contracts, five engines, evidence aggregation, deterministic verdict, FastAPI endpoints,
   explicit fixture providers — incorporating the reviewer's 10 mandatory corrections.
3. **Starting state:** Empty `backend/`.
4. **Problem:** Prevent false reassurance structurally: missing or failed evidence must never become PASSED, and a
   name match or high completeness must never establish authorization.
5. **Requirements:** §4, §5, §7 (provider interfaces), §18 Steps 4–5; reviewer corrections 1 and 2.
6. **Alternatives considered:**
   - Verdict: (a) LLM judgement; (b) weighted score with threshold; (c) ordered deterministic rules with recorded rule
     IDs. Chose (c) — transparent, testable and not a pseudo-probability; (b) was rejected because a score lets
     strong areas compensate for missing critical evidence (exactly the reviewer's concern).
   - Invariant enforcement: (a) only in the risk engine; (b) in schema validators as well (defense in depth). Chose (b).
   - Orchestration: (a) LangGraph now; (b) plain asyncio with node-shaped stages. Chose (b) for Phase 1 (no LLM/tool
     routing yet); stage boundaries map onto LangGraph nodes in Phase 2.
   - Fixture isolation: (a) global FIXTURE mode env var; (b) per-request explicit `demo_scenario`. Chose (b): a global
     mode could attach fictional records to real user addresses.
7. **Selected solution:** see `docs/ARCHITECTURE.md` and `docs/DECISION_LOG.md` (D-03…D-09).
8. **Implementation highlights:**
   - `CheckResult` invariants I1–I6 (`backend/app/schemas/checks.py`): PASSED requires DIRECT, SUPPORTS evidence for the
     check's *own primary claim* at an acceptable quality (e.g. PROPERTY needs OFFICIAL_RECORD; LANDLORD's primary claim
     is AUTHORIZATION_INDEPENDENTLY_CONFIRMED, so a ROLE_CONSISTENT_WITH_RECORDS name match cannot pass it); PASSED is
     incompatible with direct contradictions or MODERATE/HIGH indicators; UNKNOWN cannot hide MODERATE/HIGH risk;
     NOT_APPLICABLE ⇔ explicit user declaration.
   - Separate fields for availability, relevance, quality, stance, status, severity (computed) and applicability (computed).
   - `AnalysisReport` validator: no fixture data in LIVE; FIXTURE requires the exact demonstration notice; all citation
     references resolve; CHECKS_PASSED invariants re-checked.
   - Completeness = determined / applicable; NOT_APPLICABLE only by explicit declaration, so omitted inputs remain in
     the denominator as UNKNOWN.
   - Risk rules LS-1…LS-3, CA-1…CA-5, CP-1 (`backend/app/risk/engine.py`, version `2026.12-p1.0`). Criticality: property
     and landlord always; conversation whenever applicable.
   - Conversation engine: deterministic baseline with negation window, combination rule (no viewing + payment ⇒
     HIGH) and structured payment requests; no LLM.
   - Fixture sources refuse addresses outside their scenario; `run_analysis` refuses fixture providers without an
     explicit scenario and vice versa. LIVE providers raise `SourceNotConfigured` (fail closed).
   - API: `GET /health`, `GET /ready`, `GET /api/v1/demo-scenarios`, `POST /api/v1/analyses`; structured error
     envelope; ASGI stack CORS → SecurityMiddleware (request ID, rate limit, buffered body limit, security headers,
     body-free access logs) → FastAPI.
9. **Algorithms:** name comparison (`compare_names`): tokenise uppercase names, drop honorifics; record owners with
   entity markers (LLC, TRUST, REALTY…) → NOT_COMPARABLE; MATCH only if ≥2 claimed tokens ⊆ record tokens; PARTIAL on
   any shared token ≥3 chars; else MISMATCH. Rent ratio thresholds 0.50 / 0.75 (DIRECT) and 0.50 (INDIRECT, WARNING only).
10. **Files:** `backend/app/**` (schemas, providers, tools/engines, risk, agents, api, security, retrieval, config,
    main), `data/fixtures/scenarios/*.json` (8), `backend/tests/**`.
11. **Dependencies (uv.lock):** fastapi 0.166.0, starlette 1.10.0, pydantic 2.14.4, pydantic-settings 2.16.4,
    uvicorn 0.56.0; dev: pytest 9.2.0, pytest-asyncio 1.5.0, hypothesis 6.170.40, httpx 0.29.0, psycopg 3.3.10, ruff 0.17.6.
12. **Data sources/references:** FTC guidance (verified 2026-12-10) cited via `ftc_rental_listing_scams`.
13. **Commands:** `uv init`, `uv add …`, `uv sync`, `uv run pytest -q --ignore=tests/db`, `uv run ruff check .`.
14. **Errors encountered:**
    - `uv init --app` generated a packaged `src/` layout + build backend not needed for a service → removed, `package = false`.
    - First pipeline dry run: all 8 scenarios matched expectations.
    - Test run 1: `test_normalize_address[... #2B ...]` failed — `'PLACEHOLDER ROAD #2B' != 'PLACEHOLDER RD'`.
    - Test run 2: 3 schema tests failed because the *test data* used indicator code `"X"`, which violates the code pattern
      (`^[A-Z0-9_]{2,60}$`) — the tests were failing for the wrong reason.
    - Design defect found while writing the conversation engine: a LOW urgency signal recorded as DIRECT CONTRADICTS
      evidence would make a PASSED conversation violate invariant I2.
    - Initial body-limit design raised an exception mid-request, which would interact badly with Starlette's
      ServerErrorMiddleware (a 500 sent before the 413).
15. **Root causes:** `#` is not a regex word character, so `\b#` never matches; test-data mistake; severity/stance coupling
    not specified; streaming-limit approach incompatible with the framework's error middleware.
16. **Corrections:** unit regex rewritten (`(?:\b(?:APT|…)\b\.?|#)`); test data changed to valid codes (assertions
    unchanged); LOW signals recorded as NEUTRAL evidence; middleware buffers bodies (≤64 KiB) up to the limit and replays them.
17. **Tests executed:** `uv run pytest -q --ignore=tests/db` (SW + SYN).
18. **Results:** final run **2125 passed** (includes 2,000 exhaustive reachable status combinations), ruff clean.
    An earlier variant skipped 1,125 unreachable combinations; they are now excluded at generation time instead of skipped.
19. **Performance:** full non-DB suite ≈4–6 s locally.
20. **Cost:** $0 (no external calls at runtime).
21. **Security/privacy:** URL syntactic SSRF guard; messages never echoed in `input_summary`; validation errors never
    echo values; generic 500s; rate limiting; security headers. Conversation excerpts (≤240 chars) appear in the report
    returned to the same user and are not stored.
22. **Diagrams:** `docs/ARCHITECTURE.md`.
23. **Academic significance:** The deterministic risk engine + invariants make E4 auditable: every verdict lists the
    rules that fired, so error analysis can attribute mistakes to engines or rules.
24. **Limitations:** thresholds (rent ratios, MIN_COMPLETENESS 0.6) are design choices and **uncalibrated**; the
    conversation baseline is English-only with no speaker attribution; name matching is heuristic.
25. **Remaining work:** frontend, DB migrations, Playwright, docs, review.
26. **Git commit:** `24f0167`.

---

## M04 — First commit and environment confirmations (2026-12-10)

1. **ID:** M04. 2. **Objective:** commit the backend foundation; confirm ignore rules. 3. **Start:** untracked tree.
4. **Problem:** never commit venvs, caches, secrets. 5. **Req:** §16. 6–7. **Decision:** `git add -A` after reviewing
the staged list. 8. **Implementation:** staged 83 files; grep for venv/node_modules/pycache/.env returned nothing;
`git check-ignore -q .env.example` exit 1 (not ignored). 10. **Files:** see commit. 13. **Commands:** `git add -A`,
`git status --short`, `git check-ignore`. 14–16. **Errors:** none. 17–18. **Tests:** ignore checks passed.
21. **Security:** no secrets exist in Phase 1. 26. **Commit:** `24f0167`.

---

## M05 — Database migrations, RLS and privilege tests (2026-12-10)

1. **ID:** M05. 2. **Objective:** Supabase-compatible schema with class-appropriate access control, tested locally with
real non-superuser roles (reviewer correction 3). 3. **Start:** no schema. 4. **Problem:** prove cross-user isolation,
anonymous denial, child-table authorization and internal-table isolation without hosted Supabase.
5. **Req:** §9, §10, correction 3–4. 6. **Alternatives:** (a) test as superuser with `SET ROLE` only; (b) PostgREST-like
login role `ss_test_authenticator` (NOSUPERUSER, NOBYPASSRLS, NOINHERIT) that `SET ROLE`s to anon/authenticated/
service_role with `request.jwt.claims`; (c) Supabase CLI in Docker. Chose (b): realistic access path, no Docker.
7. **Rationale:** see `docs/DATABASE_DESIGN.md`. 8. **Implementation:** migration `20261210000001_init.sql`
(13 tables, 3 access classes, 4 functions), local auth shim mirroring Supabase's permissive default privileges,
seed (verified FTC document metadata), pytest suite creating `subletshield_test_<12 hex>` and only roles it created.
9. **Algorithms:** atomic quota reservation via `INSERT … ON CONFLICT DO UPDATE … WHERE used + amount <= limit`
(row lock serialises concurrent callers). 10. **Files:** `supabase/**`, `backend/tests/db/test_database.py`.
11. **Deps:** PostgreSQL 16.0 (Postgres.app), pgvector 0.5.0, psycopg 3.3.10. 12. **Data:** none.
13. **Commands:** `psql -h /tmp -d postgres -Atc "select … from pg_roles / pg_database / pg_available_extensions"`
(pre-check: existing DBs `parthsaraykar`, `pediatric_registry`, `postgres`; no anon/authenticated roles existed);
`uv run pytest tests/db`. 14. **Errors:** none on first run (26/26 passed) — treated as suspicious, hence mutation tests.
15–16. **Mutation testing:** (i) analyses SELECT policy changed to `using (true)` → cross-user test **failed** (1 failed);
(ii) removed `revoke all on all tables … from anon, authenticated` → **11 failed**; migration restored → 26 passed.
Ruff then flagged `%`-formatted JWT claims (UP031) → switched to `json.dumps` (commit `da7cebf`).
17–18. **Results:** 26 passed (later 30 after M09 fixes). Post-run check: 0 leftover `subletshield_test%` databases, 0
leftover test roles. 19. **Perf:** DB suite ≈ 1.3–7.7 s. 20. **Cost:** $0. 21. **Security:** least privilege; all
functions SECURITY INVOKER with `search_path=''`; nothing executable by PUBLIC. 23. **Academic significance:**
demonstrates defence-in-depth data governance for user-submitted evidence. 24. **Limitations:** shim ≠ hosted
Supabase (JWT verification, real role config). 25. **Remaining:** hosted verification at deployment.
26. **Commits:** `ab854ed`, `da7cebf`.

---

## M06 — Frontend vertical slice and end-to-end tests (2026-12-10)

1. **ID:** M06. 2. **Objective:** working Next.js static frontend that submits analyses to the real backend.
3. **Start:** no frontend. 4. **Problem:** static hosting + typed contract + honest UI.
5. **Req:** §12, §18 Step 6, correction 5. 6. **Alternatives:** next start vs static export (static chosen per
correction 5); hand-written TS types vs generated (generated + drift test); Radix Select vs native select (native).
8. **Implementation:** create-next-app 16.5.1 (TS, Tailwind 4, App Router, src/), shadcn 4.24.1 (radix-nova),
pages `/` and `/analyze/`, `ReportView`, `AnalysisPanel`, API client with 90 s timeout and error envelope parsing,
OpenAPI → `api-types.ts` via openapi-typescript 7.13.0, Playwright 1.65.2 (Chromium only) against uvicorn + `serve out`.
10. **Files:** `frontend/**`, `backend/export_openapi.py`, `backend/tests/api/test_contract_drift.py`,
`docs/api/openapi.json`, `docs/screenshots/*.png`. 11. **Deps:** next 16.5.1, react 19.3.1, tailwindcss 4.3.3,
shadcn 4.24.1, cn 0.5.2, radix-ui 1.8.4, lucide-react 1.89.0, @playwright/test 1.65.2, serve 14.2.8.
13. **Commands:** `npx create-next-app@16.5.1 …`, `npx shadcn@4.24.1 init/add`, `npm run gen:api`, `npm run typecheck`,
`npm run lint`, `npm run build`, `npx playwright install chromium`, `npx playwright test`.
14. **Errors:** (1) `npm install` → `EACCES … ~/.npm/_cacache/content-v2/sha512/45/e0` during scaffolding;
(2) TypeScript: `'check.indicators' is possibly 'undefined'` (11 errors); (3) e2e: 2 failures — landing-page
`getByText('Property records', {exact:true})` not found. 15. **Root causes:** (1) 12 root-owned entries in the
user's npm cache from an earlier sudo install; (2) Pydantic marks defaulted fields optional in the serialization
JSON schema although the API always returns them; (3) card titles render "1.Property records" (number in a
separate span) — test selector issue, not an app bug. 16. **Corrections:** (1) used a session-scratchpad npm cache;
the user's cache was not modified (D-17); (2) `json_schema_serialization_defaults_required=True` on all output models
(backend contract fix, not a frontend workaround); (3) selector scoped to `[data-slot=card-title]`.
Also vetted the unexpected `cn` dependency (D-18) and removed Radix Select/Checkbox (D-16).
17–18. **Results:** typecheck 0 errors, eslint clean, static build 3 routes / 40 files / 1.1 MB, **10/10 Playwright
tests** (desktop + Pixel 7). 19. **Perf:** fixture analyses 3–5 ms server time in access logs (not a benchmark).
21. **Security:** static bundle grep found no service-role/secret strings; API base URL is the only build-time env.
22. **Screenshots:** `docs/screenshots/landing-*.png`, `demo-*.png`, `live-preview-likely-scam-desktop.png`.
24. **Limitations:** Chromium only; no accessibility audit tool run. 26. **Commit:** `b168b1f`.

---

## M07 — Documentation set (2026-12-10)
Created ARCHITECTURE (Mermaid: system, pipeline, security boundaries, deployment), DATA_SOURCE_FEASIBILITY,
FREE_TIER_FEASIBILITY (incl. illustrative neuron arithmetic, explicitly not a measurement), MODEL_SELECTION_REPORT
(desk research only; no model called), DATABASE_DESIGN (ER diagram, access classes, data dictionary, hosted gaps),
THREAT_MODEL (STRIDE table with status/evidence), API_CONTRACTS, EVALUATION_PLAN (metrics defined before any
experiment), PRODUCT_REQUIREMENTS, IMPLEMENTATION_ROADMAP, DECISION_LOG (D-01…D-19), review record of the external
architecture review, and the research/ files. Two self-corrections while writing: (a) model ids for two
alternatives had been given an assumed `@cf/` prefix — reverted to the verified catalog names; (b) the SAFMR
"40th percentile" description is marked as background knowledge pending HUD documentation. Literature review is
explicitly PENDING with no references cited (none verified yet).

---

## M08 — Independent adversarial self-review (2026-12-10)
Reviewer agent given code + product rules only (not the implementer's conclusions). Findings: **1 CRITICAL, 2 HIGH,
6 MEDIUM, 5 LOW** (full table: `docs/review/PHASE_01_SELF_REVIEW.md`). The critical finding was real and serious:
negation/obfuscation bypasses (e.g. "Don't worry, just send me Apple gift cards", `gift-cards`, Cyrillic `gіft`)
let a gift-card scam reach CHECKS_PASSED in a demo pipeline. The suite (2,152 passing tests) had not caught it — a
negative finding about test design: the tests encoded the designer's own phrasings.

---

## M09 — Corrections for review findings (2026-12-10)
1. **Objective:** fix all CRITICAL/HIGH/MEDIUM findings with regression tests reproducing each counterexample.
8. **Implementation:** conversation engine v2 (normalisation, clause-scoped context classification
ASSERTED/NEGATED/CAUTIONARY, reassurance exclusion, unclear mentions → UNKNOWN, payment-context direct-indicator
policy, money-object requirement, text-required PASSED, not-toured + irreversible payment rule); ASCII-only URL hosts;
honest landlord/explanation text; `for_storage()` excerpt stripping; server-only report writes + expiry cap +
research-consent RLS check + privilege allow-list test; rightmost-XFF + bounded limiter; property record cross-check;
fixture rent guard; `.env.example` cleanup; UI severity colours and copy.
14. **Errors during the fix:** first run after rewrite → 5 failures: (a) "not a scam lol, pay with gift cards" was
treated as cautionary; (b) "never accept gift cards or crypto" left crypto un-negated (window too short); (c)(d) two
older tests expected PASSED for behaviours the stricter design now maps to UNKNOWN; (e) the ambiguous demo became
LIKELY_SCAM because "Rent is $950/month" counted as payment talk in the no-viewing combination rule.
15–16. **Root causes/corrections:** (a) reassurance phrases stripped before the caution test; (b) negation window
widened to 4 trailing words; (c)(d) expectations updated *towards stricter behaviour* (UNKNOWN instead of PASSED —
documented in test comments, assertions not weakened); (e) combination rule now requires an actual payment request
(`_PAYMENT_REQUEST`), not mere mention of rent. Also corrected a stale `/ready` analyzer label (v1 → derived from
code). Process error: while recording the smoke log I briefly edited captured output to the new label; this was
reverted — the log now holds the original output with an appended, clearly marked note.
17–18. **Results:** backend **2,190 passed** (incl. 30 DB tests; 38 more tests than the 2,152 before the review); ruff clean; contract
current; frontend typecheck/lint clean; static build OK; **Playwright 10/10**; API smoke test as expected; 0 leftover
test DBs/roles. Logs: `docs/review/phase_01_logs/`.
20. **Disk:** before 15 GiB available (93% used); after 15 GiB available (93%). Project-attributable: frontend
node_modules 654 MB, backend .venv 74 MB, Playwright browsers 606 MB (`~/Library/Caches/ms-playwright`), plus a
session-scratchpad npm cache (temporary).
24. **Limitations:** paraphrase bypasses remain (verified example in self-review); regex baseline is a baseline.
26. **Commit:** see M10.

---

## M10 — Phase 1 completion, review bundle (2026-12-10)
Completion report: `docs/progress/PHASE_01.md`. Review bundle: `scripts/make_review_bundle.sh` →
`docs/review/phase_01_bundle/` + `docs/review/SubletShield_phase_01_review_bundle.zip` (both git-ignored as generated
artifacts), with `MANIFEST.md` listing path, size and SHA-256 for every file. Excludes `.env*`, dependency
directories, caches, build output and model weights. Commit: final Phase 1 commit (hash in `PHASE_01.md`).

---

# PHASE 2 — Real data, open-weight AI, RAG and agentic investigation (2026-12-10)

Phase 1 was conditionally approved by the external reviewer (`docs/review/PHASE_01_EXTERNAL_CODE_REVIEW.md`).
Starting commit: `edf1522`. Test vocabulary unchanged (SW, SYN, INT, MODEL, HELD-OUT, USER); Phase 2 adds INT tests
(recorded + opt-in live) and MOCKED model contract tests. No MODEL, HELD-OUT or USER evaluations were run.

## M11 — Phase 2.0 mandatory safety corrections
1. **ID/date:** M11, 2026-12-10. 2. **Objective:** reproduce and fix the external reviewer's findings before any
real provider. 3. **Start:** `edf1522`. 4. **Problem:** a simulated live record + matching owner name + user
attestation + "Please send me the codes on the back of the card…" gave **CHECKS_PASSED**; a student's question
was attributed to the landlord (**LIKELY_SCAM**); the address parser deleted place names ("25 Boston Street" →
"25 ST"). 5. **Requirements:** Phase 2 §3. 6. **Alternatives:** for landlord authorization — (a) keep attestation
as PASSED with labels (rejected: still false reassurance), (b) drop attestation entirely (rejected: loses useful
context), (c) preserve attestation as NEUTRAL USER_ATTESTATION context and require INDEPENDENT_VERIFICATION from a
SubletShield-run source for PASSED (**chosen**). For conversation semantics — rules-only PASSED (rejected),
never-PASSED (rejected: no reachable demo), PASSED only with rules **and** a completed contextual analysis (chosen).
8. **Implementation:** regression tests first (`tests/unit/test_phase2_safety_regressions.py`, all 12 failed on
`edf1522`; output in `docs/review/phase_02_logs/phase2_regressions_before.log`), then: `INDEPENDENT_VERIFICATION`
quality and `REQUIRED_PASSING_QUALITIES`; `LandlordResult` separates user-reported verification, ownership
consistency, independent verification, identity (always false); `AuthorizationVerificationSource` and
`ContextualConversationAnalyzer` protocols; conversation engine v3 with attributed turns
(`conversation_turns.py`), student turns ignored, uncertain speakers never direct, QUESTION/HYPOTHETICAL/refusal
contexts, card-code patterns; address parser v2 with component parsing + geography classification from the real
ZIP distribution; LookupStatus AMBIGUOUS/UNSUPPORTED_GEOGRAPHY, match level, provenance; rent engine validates
benchmark metadata and recomputes relevance; indicator `basis` and independence-aware LS-2/LS-3 (ruleset p2.0);
allow-list storage form; explicit OpenAPI error descriptions (Python-version-dependent HTTPStatus phrases).
14. **Errors:** 40 older tests failed after the change. 15. **Root causes:** (a) test helper built conversation
PASSED with one evidence quality; (b) test benchmarks lacked metadata now validated; (c) unlabelled test text now
"unknown speaker"; (d) two expectations encoded the superseded semantics (attestation PASSED; rules-only PASSED);
(e) **real bug** — a pasted "gift\ncards" was split into two turns. 16. **Corrections:** helper builds both
qualities; benchmarks carry metadata; tests state `messages_source=LANDLORD_ONLY`; superseded assertions rewritten
to the new semantics with new positive tests (verifier source / completed analyzer); consecutive unlabelled lines
merged. 18. **Results:** 2,203 passed (incl. 30 DB). 26. **Commit:** `0a85239`.

## M12 — Phase 2.1 live City of Boston provider
Implementation per `docs/LIVE_DATA_INTEGRATION.md`. Probes re-verified field types and structured `filters`
against the normalized form (1 hit for 249 Commonwealth Ave; 36 rows for the 100 Beacon St condo). **Error:** the
recorder crashed with `SourceFailed: invalid street number` for "99999 Commonwealth Ave" — **root cause:** the
parser treated the 5-digit house number as a ZIP and stripped every 5-digit token; **fix:** only the last 5-digit
token after the house number is a ZIP (+ regression test). **Negative findings:** "10 Washington St" (no ZIP) was
NOT_FOUND (sparse numbering) — replaced by "10 School St", which exists in two ZIPs and correctly returns
AMBIGUOUS; "1 City Hall Sq 02201" NOT_FOUND (assessment naming differs). Tests: 5 recorded-replay + 3 hygiene,
9 mocked edge cases, 3 opt-in live (3/3 passed live). Commit `a8a79b9`.

## M13 — Phase 2.2 HUD SAFMR loader and rent semantics
HUD automated download blocked by AWS WAF challenge (HTTP 202, `x-amzn-waf-action: challenge`) — not bypassed.
Zillow terms unverifiable (403). Loader and snapshot provider implemented and tested on synthetic workbooks only.
Error: 3 tests failed because the provider loaded the snapshot before rejecting rooms → reordered (rooms never
need a snapshot). Rent edge-case tests: 13. Commit `3bc0d55`.

## M14 — Phase 2.3 privacy, quota, Cloudflare providers (mocked)
Redaction, `InferenceBudget` (strict mode, UTC day, per-analysis cap, concurrency, no refund on unknown usage),
Cloudflare text/vision/embedding/tool-calling providers per verified docs (output shapes for gpt-oss and image
messages undocumented → defensive parsing), versioned prompts, contextual analyzer with quote verification,
migration 0002. **Errors:** (a) a 429 from Workers AI was retried and surfaced as generic unavailability — fixed by
`retry_on_429=False` so it maps to QuotaExhausted; (b) the concurrency test initially never refused because tiny
reported usage refunded each reservation — test changed to report realistic usage (documents settlement behaviour).
DB: 33 passed incl. UTC test under a UTC+14 session timezone. Commit `ab59365`.

## M15 — Screenshot upload and reviewable extraction
Pillow 13.0.0, python-multipart. Sanitisation (magic bytes, 25 MP cap, decompression-bomb rejection, decode
verification, metadata removed by re-encoding, 1600 px). `/api/v1/extractions` requires explicit consent before any
AI processing; draft fields need supporting source text; chat speakers LOW confidence; nothing auto-submitted.
Error: my EXIF test fixture built GPS data incorrectly (TypeError inside Pillow) — test fixed. **Process error:**
commit `9d8de97` was created with 1 failing (contract drift) test and 3 ruff findings; corrected in `f45652a`.

## M16 — Phase 2.4 RAG
Corpus probing: boston.gov pages allowed by robots.txt (200); mass.gov 403; FTC 404/403 to automated clients.
Three iterations of HTML cleaning after inspecting real chunks; section-aware chunking fixed a precision failure
(owner-verification query retrieved the "prices" chunk). Third-party text kept out of git. Postgres hybrid
retriever implemented after noticing the module docstring described it before it existed. Commits `8157d37`,
`c4424ce`.

## M17 — Phase 2.5 LangGraph workflow and grounded explanations
LangGraph 1.3.1 (+21 MB). Verified `defer=True` join semantics with an experiment before use. All 2,274 pre-existing
tests passed unchanged on the graph-backed pipeline. Explainer validation tests (6 rejection cases). Commit
`f17a00c`. Real end-to-end live run logged (`live_end_to_end_boston.log`); it exposed that unconfigured sources were
traced as FAILED — now SKIPPED.

## M18 — Frontend Phase 2
Screenshot import with consent, editable speakers, availability panel, live/partial/AI/quota banners, provenance,
user-reported steps marked unverified, turns, guidance, real execution trace. Error: e2e provenance assertion failed
because demo lookups had no provenance — fixture provenance added (labelled demo) and the LIVE validator now also
checks provenance isolation. Playwright 13/13. Commit `f9269f7`.

## M19 — Dev adversarial conversation set
35 synthetic dev cases written by the rule author (circular — documented). Rules v3.0: 24/35 exact labels; misses
and false alarms analysed; v3.1 fixes → 29/35. Raw rows in `evaluation/dev/results/`. Commit `ec3193b`.
**Not an accuracy estimate.**

## M20 — Phase 2 adversarial self-review and corrections
Fresh reviewer agent (no access to implementer conclusions): 5 HIGH, 5 MEDIUM, 3 LOW; no false overall
CHECKS_PASSED path found (partly because live authorization can never pass). All fixed with regression tests
reproducing the reviewer's executed counterexamples (16/19 failed before, logged). Ruleset → `2026.12-p2.1`,
conversation rules → v3.2, migration 0003 (`record_quota_overage`). Self-introduced race (truncation flag stored on
the shared provider instance) noticed and replaced by a per-call return value before commit. Dev set v2 (39 cases):
rules v3.2 `false_passed_on_risky_cases = []`, label agreement 32/39 (tuned on this set — diagnostic only).

## M21 — Final Phase 2 verification (logs: `docs/review/phase_02_logs/`)
Backend 2,304 passed / 3 skipped (live tests skipped by default); DB 34 passed; opt-in live Boston integration 3/3
passed against data.boston.gov; ruff clean; OpenAPI current; frontend typecheck/lint clean; static build OK, no
secret strings; Playwright 13/13; 0 leftover test DBs/roles. Disk available 13 GiB (94%); backend .venv 123 MB
(+31 MB in Phase 2: LangGraph, Pillow, httpx, python-multipart; dev: openpyxl); node_modules 637 MB.

---

# PHASE 2.1 — Audit corrections and real-AI readiness (2026-12-10)
Start: `3567f62`. External audit: `docs/review/PHASE_02_EXTERNAL_CODE_REVIEW.md` (conditional approval).
Credentials / Supabase project / HUD workbook: **not provided** during this phase (checked: no backend/.env, no
relevant environment variables, no SAFMR file in ~/Downloads). Independent work completed; real activation pending.

## M22 — Audit regressions first
`tests/unit/test_phase21_audit_regressions.py`: consent with AI configured (mock transport), the three reviewer
explanation strings, exact amounts, template default, quota race (2×60 under limit 100), cancellation accounting.
All 8 failed on `3567f62` (log `phase_02_1_logs/audit_regressions_before.log`).

## M23 — Corrections (commit `123b978`)
Consent gate; deterministic explanations by default + constrained/experimental modes; Decimal amounts and lexical
grounding; atomic AnalysisBudget (in_flight/reported/unknown) with shielded settlement; migration 0004 (overage on
the reservation's UTC day); inference retries disabled; outbound sanitiser at the single client choke point; graph uses
the configured retriever, trace records retriever/methods/chunks/latency; shared closeable clients + lifespan; AI stage
and overall deadlines (504, no partial report); psycopg → runtime deps.
**Error found during the work:** an earlier formatter run had rewritten `explain_node`, so my replacement silently did
not apply and two tests showed `TEMPLATE` — caught by the tests, fixed by editing the formatted code.

## M24 — Production-only environment (log `production_env_verification.log`)
`uv sync --no-dev --frozen` into a clean environment: 65 MB, no pytest/hypothesis/ruff/openpyxl. Started uvicorn
(4.66 s), /ready OK, live analysis via Postgres retriever (`methods=KEYWORD_FTS`, 243 ms), quota reserve + limit
enforcement OK, **server RSS 105.2 MB** (Render Free: 512 MB). Throwaway DB dropped.

## M25 — Activation tooling and a real finding
`probe_cloudflare.py` (mock-tested), `verify_hosted_db.py` (dry run against a local DB 21/21). **Finding:** with a
`service_role` lacking BYPASSRLS, `reserve_quota` failed (`new row violates row-level security policy for table
"quota_counters"`). Root cause: server operation relied on Supabase's BYPASSRLS attribute. Fix: migration 0005 explicit
service_role policies.

## M26 — Dev benchmark for AI activation
Synthetic screenshots + cases + runner; mock run validates scoring (first mock run lost ground-truth chat messages
— generator fixed). No model measurements.

## M27 — Frontend consent
Opt-in AI consent with provider disclosure, separate from screenshot consent; Playwright 14/14.

## M28 — Phase 2.1 adversarial self-review and corrections
Fresh reviewer: 0 CRITICAL, 0 HIGH, 3 MEDIUM, 5 LOW (`docs/review/PHASE_02_1_SELF_REVIEW.md`). Fixed with 12 regression
tests reproducing the reviewer's executed cases. Defaults changed: `ai_stage_timeout_s` 45→30, new
`retrieval_timeout_s` 10, settings validator enforces stage sum < deadline; new `environment` setting (default
production) gating experimental explanations. **Process note:** an `&&` chain stopped on a lint failure and a later
`;`-separated command ran with an unset variable, producing a bogus production-env log; detected by reading the output,
re-run correctly (startup 1.31 s, Postgres retrieval 137.5 ms, RSS 87.3 MB, quota OK).
