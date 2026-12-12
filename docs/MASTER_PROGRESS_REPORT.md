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
3. **Starting state:** `~/Desktop/SubletShield` existed and was empty, not a git repository.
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
(pre-check: existing DBs `<local-user-db>`, `pediatric_registry`, `postgres`; no anon/authenticated roles existed);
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

---

# Real infrastructure activation + startup-first product sprint (2026-12-10)

## M29 — Real infrastructure activation (phase summary, 26 fields)
| # | Field | Record |
|---|---|---|
| 1 | Date / ID | 2026-12-10 · M29 (activation), detailed in M30–M37 |
| 2 | Objective | Activate hosted Supabase, real HUD data, real Workers AI (≥2 LLMs), real RAG and a functional multi-agent assistant; verify on real infrastructure; evaluate A (standalone LLM) vs B (system) |
| 3 | Starting state | Phase 2.1 code (commit `dbfc6c3`); every provider mocked; Supabase verified only on a local shim; HUD loader tested only on synthetic workbooks |
| 4 | Problem | Mocked integrations prove nothing about real response shapes, hosted permissions, quota behaviour or retrieval quality |
| 5 | Requirements | Free tier only; secrets never printed or committed; a least-privilege DB runtime role; consent before external AI; licence approval before any acceptance; no tuning on held-out data; deterministic verdict authority |
| 6 | Alternatives | Vision: Llama 3.2 (licence click-through), Gemma 4, Llama 4 Scout, Mistral Small 3.1. Contextual model: gpt-oss vs Gemma. Agents: an LLM planner for verification tools vs deterministic tools. Retrieval: AND vs OR FTS, with or without the query prefix |
| 7 | Decisions | D-41..D-48 (DECISION_LOG.md) |
| 8 | Implementation | Migrations 0006 (runtime role) and 0007 (OR-FTS); `setup_runtime_role.py`; verifier platform allow-list, runtime-role checks and a real concurrency race; HUD loader hardening; real-shape parsers; Gemma vision via `image_url`; measured-neuron settlement; assistant (Supervisor + Guidance agents); batched retrieval; ruleset p2.2; frontend assistant |
| 9 | Architecture | AGENT_WORKFLOW.md: 4 model-driven agents, deterministic workers, LangGraph orchestration |
| 10 | Files | `backend/app/agents/assistant.py`, `prompts/rental_guidance_v1.md`, `backend/app/providers/cloudflare.py`, `backend/app/retrieval/knowledge.py`, `backend/app/quota.py`, migrations 0001/0006/0007, `backend/setup_runtime_role.py`, `backend/verify_hosted_db.py`, `backend/ingest_*.py`, `frontend/src/components/assistant/*`, `frontend/src/app/ask/*`, `evaluation/product_eval_v1/*`, `evaluation/e2e_real/*`, `frontend/e2e-real/*` |
| 11 | Dependencies | No new runtime dependency. `pypdf` was used once via `uv run --with` in a scratch directory to read the Federal Register PDF (not added to the project) |
| 12 | Data sources | Supabase Postgres 17.12 + pgvector 0.8.2; HUD FY27_safmrs.xlsx (SHA-256 `532d862a…0a8a`); City of Boston CKAN (live); knowledge base of 4 sources / 31 chunks; Federal Register FR-6553-N-03 |
| 13 | Commands | `verify_hosted_db.py --apply-migrations`, `setup_runtime_role.py`, `ingest_hud_safmr.py --load-db`, `ingest_knowledge.py --load-db --embed`, `probe_cloudflare.py --vision`, `run_ai_activation_dev.py`, `run_real_e2e.py`, `run_eval.py --split dev / heldout --routing`, `playwright test [-c playwright.real.config.ts]` |
| 14 | Errors | gpt-oss null content (reasoning used up the budget); hosted `reserve_quota` unresolvable for floats; unit tests reading the real `.env`; empty FTS on questions; 10 s retrieval timeout; contextual model truncation; dataset enum typo; httpx logging user addresses |
| 15 | Root causes | See M30–M36: an undocumented output shape and reasoning-token consumption; psycopg float binding vs `numeric` signatures; the pydantic-settings dotenv default; `websearch_to_tsquery` AND semantics; sequential per-query connection + embedding; reasoning models on long structured prompts; human error; httpx INFO-level URL logging |
| 16 | Corrections | Each fixed with a regression test (2,364 backend tests now pass), except the held-out miss h-s3, which was deliberately not fixed |
| 17 | Tests run | Backend 2,364 passed / 3 skipped; DB 36; Playwright deterministic 14/14; real-infrastructure Playwright 5/5; hosted verifier 32/32 then 26/26 |
| 18 | Actual results | See M30–M36 and `evaluation/product_eval_v1/RESULTS.md` |
| 19 | Performance | Investigation 1.3–14.5 s; extraction ≈10 s; assistant 7–15 s; production RSS 52 MB idle, 93 MB after real requests |
| 20 | Cost / quota | ≈4,500 neurons on the hosted counter for the day (cap 8,000; free tier 10,000); investigation ≈8 neurons, question ≈44 |
| 21 | Security / privacy | Least-privilege runtime role; httpx URL logging silenced; strict data-URI exemption in the sanitizer; tests isolated from credentials; Workers AI account id kept out of all docs and logs |
| 22 | Screenshots | `docs/screenshots/real/*` (real infrastructure, desktop and mobile) |
| 23 | Significance | First real evidence: two LLMs integrated with measured routing; a multi-agent assistant grounded in hosted RAG; A vs B on a frozen held-out set |
| 24 | Limitations | Tiny synthetic evaluation; one held-out scam miss; temperature-0 non-determinism; Data API status unverifiable by SQL; no load test; Supabase Auth flows not exercised |
| 25 | Remaining work | Independent review; public deployment (needs owner authorization); academic deliverables |
| 26 | Commits | `f5b9501`, `d2eca67`, `505ad55`, `670afc5`, `c5a5495`, `654abac`, `878ebc0`, `1285496`, `a8f1fdc`, `f7bceae`, `64e7f85` and this documentation commit |

## M30 — Hosted Supabase with least privilege
- **Inspected first (read-only):**
  - PostgreSQL 17.12; pgvector available but not installed.
  - `postgres` is not a superuser.
  - Platform function `rls_auto_enable` present.
- **0001 rescoped:** the blanket function revoke now covers only SubletShield's own functions.
- **0006: runtime role `subletshield_app`.** The API now connects as `subletshield_app.<ref>` through the pooler; the admin URL is used only by operator scripts.
- **Verifier:** 32/32 checks on hosted, including a real 8-connection quota race (3 of 8 granted, `used` = 9/10).
- **Process miss:** a commit was made after a newline-separated lint failure (E402). It was fixed in `d2eca67`.
- **Finding:** the repo-wide `ruff format --check` was never clean, and is not used as a gate.

## M31 — Real HUD FY2027 import
- **Structure:** the real layout was inspected (see DATA_SOURCE_FEASIBILITY.md).
- **Loader output:** 36 Boston ZIPs and 180 rows. The rows were imported into hosted Postgres and validated with 0 mismatches.
- **Effective date:** 2026-10-01, verified from the primary Federal Register text. The subagent's PDF fetch had failed; I extracted the text locally with pypdf.
- **Missing ZIPs:** 02146 and 02219 are absent from the HUD data.

## M32 — Real Workers AI activation
- **Probes:** 6/6 real probes OK, 57 neurons.
- **gpt-oss output shape:** recorded, with null content under a reasoning-only budget. Never substituting the reasoning trace is now a hard rule.
- **Vision model:** Gemma 4 instead of Llama 3.2. No licence was accepted, and none was needed (D-41).
- **Critical hosted bug:** `reserve_quota` could not be resolved for float arguments, so AI could never run in production. Fixed with casts and tested.
- **Dev benchmark:** extraction 12/12, injection 8/8, signals 4/4.

## M33 — Multi-agent assistant
- **New endpoint:** `POST /api/v1/assistant`, rate-limited, consent-gated, deadline-bounded.
- **Agents:** Supervisor (native tool calling) and Rental Guidance (RAG + validator + one retry).
- **Validator effectiveness:** it caught real unsupported legal claims ("the law does not mandate…", citing passages without the law).
- **Frontend:** assistant panel under each report (with report context) and on the `/ask` page; agent-attributed trace.
- **Tests:** 17 assistant unit tests.

## M34 — Model routing and retrieval fixes (from real E2E failures)
- **Problems found:** contextual model FAILED (gpt-oss truncation); retrieval timeout; property NOT_FOUND because of a wrong test ZIP for City Hall (02114, not 02201). No code bug for the ZIP issue; the scenario was corrected.
- **Routing:** contextual analysis moved to Gemma 4. On 4 dev chats it was 2–5× faster and 4–8× cheaper, with no truncations.
- **Retrieval:** batched `search_many`; OR-FTS; query prefix; per-source cap.
- **After the fixes:** all 9 investigation scenarios on real infrastructure behave as designed (REAL_INFERENCE_BENCHMARKS.md §4).

## M35 — Product evaluation v1 (A vs B)
- **Frozen dataset:** 24 scenarios and 12 questions, committed (`878ebc0`) before any run.
- **Dev run:** found that bank-login requests were only MODERATE, leading to ruleset p2.2 (tested).
- **Held-out:** run once; B missed h-s3, which was recorded and not fixed. The routing comparison on held-out confirmed D-42.
- **Results:** `evaluation/product_eval_v1/RESULTS.md`.

## M36 — Privacy logging fix, real UI evidence, production feasibility
- **Logging leak:** httpx INFO logs printed outbound URLs, including user-entered addresses in Boston queries and the Workers AI account id.
  These loggers are now WARNING-only, with a regression test. No committed doc or log contains the account id (checked by grep).
- **Real Playwright run:** 5/5 flows on desktop and mobile; screenshots in `docs/screenshots/real/`.
- **Deterministic suite:** 14/14, now isolated from `.env`.
- **Production-only environment** (`uv run --no-dev`, real config): RSS 52 MB idle and 93 MB after real analyses, an assistant call and an extraction, about 18% of Render Free's 512 MB. There are 56 pinned runtime packages.
- **Not deployed:** this awaits owner authorization after review.

## M37 — Independent adversarial review of the activation diff + corrections
- **Reviewer result:** 2 HIGH, 5 MEDIUM and 6 LOW (`docs/review/PHASE_02_1_SELF_REVIEW.md` §Activation review). All are fixed with regression tests; M5 is partially mitigated, with the residual documented.
- **Migration 0008** (quota functions are SECURITY DEFINER; the runtime role has no direct quota-table access; narrowed sequences; https-only source URLs) is applied to hosted Supabase. Hosted verifier: 28/28.
- **Runtime password** rotated using a client-side SCRAM verifier.
- **Real smoke test after hardening:**
  - assistant: GENERATED_GROUNDED, 9.0 s, 42.9 neurons;
  - analysis: LIKELY_SCAM with contextual model COMPLETED, 9.6 s, 9.7 neurons.
- **Tests:** backend 2,392 passed / 3 skipped; Playwright deterministic 14/14.

## M38 — Release preparation (security cleanup, Turnstile, deployment configuration)
- **Credentials and secrets:**
  - Active configuration verified: the API uses `subletshield_app` (no superuser, no BYPASSRLS) through the pooler.
  - The obsolete `db_pw` field was removed from `backend/.env`.
  - Two obsolete `.env.bak-*` backups were identified (mode 0600, git-ignored). Deleting them **awaits owner approval**.
  - Secret scan: the real secret values, project ref and DB host have 0 hits in tracked files and full git history. Generic pattern hits in history are only the scanner's own regex. The frontend bundle holds no secrets.
- **Turnstile:** an optional gate for AI-consented requests (backend siteverify, fail closed; frontend widget).
  - Real-browser checks with Cloudflare's test keys passed in both directions: an always-pass secret gives 200, an always-fail secret gives 403.
- **Deployment configuration:** `render.yaml`, `frontend/.node-version` and `_headers` generation (CSP verified: 0 violations), plus `docs/DEPLOYMENT.md` (checklist and safeguards).
- **Commits:** `cfd7e9d`, `29a41af`.

## M39 — Validator V2 (claim-level, multi-agent verification)
- **Reproduced first:** the five reported V1 bypasses, as tests.
- **Design:** five alternatives compared; a hybrid selected (VALIDATOR_V2_ARCHITECTURE.md). New agents: Verification (Gemma 4) and Revision (gpt-oss-20b) in a LangGraph guidance workflow.
- **Benchmark:** frozen (`545cab7`), with real inference.
  - Held-out V2-H: 11/11 correct accepted, 13/13 bad rejected, **0/7 unsafe accepted**.
  - Held-out V1: 9/11, 9/13 and 1/7.
- **E2E:** 6/8 published verified; median 29.5 s and 134 neurons per question, about 3× V1.
- **Commits:** `c433e7e`, `545cab7`, `f2cbfc3`, `3e605ca`. Details: VALIDATOR_V2_EVALUATION.md, progress/VALIDATOR_V2.md.

## M40 — Validator V2 fresh adversarial review and corrections
- **Threat model:** a fooled verifier.
- **Findings:** 1 CRITICAL, 4 HIGH and 4 MEDIUM, plus false rejections, all confirmed end to end. All are fixed with 42 regression tests, and every benchmark V2-D decision is unchanged (offline re-run).
- **Process note:** two intermediate over-rejections introduced while fixing were caught by the offline re-check before commit.
- **Commit:** `29a41af`. Details: review/VALIDATOR_V2_SELF_REVIEW.md.
- **Final tests:** backend 2,498 passed / 3 skipped.

## M41 — Final targeted release fixes (after the independent Phase 2.2 review)
- **Reviewer verification (recorded):**
  - ZIP SHA-256 matched and all 356 manifest entries were verified.
  - All 5 V1 bypasses were rejected independently.
  - The logs confirmed 2,498 backend passes, 3 skips and 14 browser passes.
  - Full LangGraph tests could not be run in the review environment.
- **Fixes, each reproduced first as an integrated regression test:**
  - verifier contract for safety intent ("supported AND permissible");
  - a structural high-consequence policy;
  - role-bound, direction-aware numeric checks;
  - vetted follow-up suggestions;
  - strict verifier field typing;
  - a repo-root Render build with a runtime-resource check, verified in a clean clone;
  - upload and AI concurrency slots before body buffering;
  - JPEG draft decoding (peak RSS 477 → 335 MB at 2 slots; 1,113 MB unbounded);
  - per-endpoint frontend deadlines;
  - catching the whole ProviderError family (5xx fallback, a defect found while drafting the notebook).
- **Benchmark V2-D decisions:** unchanged, by an offline re-run.
- **Tests:** backend 2,539 passed / 3 skipped; browser 14/14.
- **Academic drafts:** produced in `submission/` (report, 10 slides, script, diagrams, evidence tables, notebook). The notebook's offline cells were executed; the real-inference cells have not run yet.
- **Pending:** real smoke test after the quota reset; owner actions (backup deletion approval, Data API, Turnstile keys, TLS and proxy checks at deploy).
- **Details:** `docs/progress/RELEASE_FIXES.md`.

## M42 — Final release tasks and academic artifacts (2026-12-10)
- **Credentials:** obsolete `.env.bak-*` backups deleted with owner authorization. The active `backend/.env` was kept; the runtime connection was re-verified as `subletshield_app` with no values printed.
- **Database TLS:** client-side `ssl_in_use=True` by default. The Supabase pooler also accepted `sslmode=disable`, so the app now **appends `sslmode=require`** to any remote postgres URL without an explicit sslmode (tested). Note: `pg_stat_ssl` reports the internal pooler hop, not the client link.
- **Production configuration:** `render.yaml` sets `SUBLETSHIELD_MAX_CONCURRENT_UPLOADS=1` (measured peak 233 MB).
- **Trusted proxy:** an integrated test shows separate per-client limits behind a proxy and no bypass via forged leftmost `X-Forwarded-For`. Render's real header ordering still needs checking after the first deploy.
- **Secrets:** only `.env.example` is tracked. `.env.deploy`, `backend/.env` and `frontend/.env.local` are ignored. No secrets in `submission/`, `render.yaml` or the frontend build.
- **Deployment access found:**
  - Render API key valid (team owner, 0 services).
  - **GitHub:** no `gh` CLI, no remote, no credentials, so Render cannot deploy from a repository yet.
  - **Cloudflare:** the existing token is Workers-AI-only (Pages and Turnstile APIs return 403). This is correct least privilege; a separate deploy token is needed.
- **Notebook:**
  - **Clean-environment run:** executed in a fresh Python 3.12 venv against a fresh clone, using its own install cell; **15/15 code cells, 0 errors** (real-inference cells take their skip path).
  - **Bug found and fixed:** Jupyter forces coloured output, so `uv export` wrote ANSI codes into `req.txt`. The install cell now uses `--color never -o req.txt`.
- **Report PDF:** 5 pages, Letter, with a rendered system diagram (`submission/SubletShield_Report.pdf`; built by `submission/tools/`).
- **Slides:** a 10-slide deck from one spec in two backends, PPTX via pptxgenjs and PDF via Chromium.
  - **Checks:** the skill validator PASSED, speaker notes are on every slide, alt text is set, and visual QA fixed 3 title and lead-in overlaps.
- **Tests:** backend 2,541 passed / 3 skipped.
- **Commits:** `4500382`, `0f41b00` (plus the notebook fix commit).

## M43 — Post-fix release smoke test (2026-12-11 00:06 UTC)
- **Objective:** Task 6/7. Run the 3-question real smoke test on a fresh daily quota and confirm that the Generation and Verification Agents work after the release fixes. Reported separately from the frozen evaluation.
- **Precondition check:** the hosted `quota_counters` entry for the new UTC day was 0 before the run (automated wait script).
- **Command:** `SUBLETSHIELD_AI_ENABLED=true uv run python ../evaluation/validator_v2/run_e2e.py --limit 3 --tag _release_smoke`
- **Result:**
  - 0/3 published verified; 3/3 fail-closed to cited excerpts.
  - Median 40.4 s and 128.8 neurons per question; 394.2 neurons in total.
  - d-q1: first draft rejected for `PAYMENT_INSTRUCTION`; the revision left 1 of 3 claims `NOT_SUPPORTED`.
  - d-q2: first draft rejected for `ACCUSATION`; the revision left 1 of 4 claims `NOT_SUPPORTED`.
  - d-q3: gpt-oss returned invalid structured output twice.
  - d-q1's query embedding hit a transport `ReadError`; the keyword fallback worked.
- **Agents:** the traces show gpt-oss-20b (supervisor tool call, generation, revision) and gemma-4-26b (verification of 3 and 4 claims) completing real calls.
- **Comparison:** the frozen `e2e.json` had 1/3 verified on the same questions. With n=3 this cannot distinguish a regression from noise. Claim texts are not logged, so whether the rejections were true or false positives is unknown.
- **Decision:** the release gate is **not met**. Public AI answers stay disabled, and deterministic checks and cited-excerpt fallback are unaffected. No rules were tuned on these questions, and the frozen results are unchanged.
- **Files:** `evaluation/validator_v2/results/e2e_release_smoke.json`, `docs/progress/RELEASE_FIXES.md`, `docs/DEPLOYMENT.md`, `submission/report/SubletShield_Report.md` (+PDF).
- **Remaining:** owner decision on whether to accept excerpt-only AI answers for the beta, or authorize a diagnostic rerun that logs claim texts (~400 neurons).

## M44 — GitHub push and Render preparation (2026-12-11)
- **Remote:** `origin` = `https://github.com/<owner>/SubletShield.git` on branch `main`. The repository is private: an unauthenticated GitHub API request returns 404. No `gh` CLI was used.
- **Secret scan, full history:** no gitleaks or trufflehog was installed, so two checks were run instead:
  - a pattern scan (DB URLs with passwords, Render/GitHub/Supabase/AWS/JWT/private-key and Turnstile formats) across all 58+ commits, where the only hits were test placeholders (`abcref`, `pw`, `example.com`);
  - a value scan for all 9 secret values in `.env.deploy` and `backend/.env`, including the DB passwords raw and URL-decoded, across every commit and commit message: **0 hits**.
  - No real email addresses are tracked. Only `.env.example` (localhost values) has ever been committed. `check-ignore` confirms `.env.deploy`, `backend/.env`, `.env.*` backups, `frontend/.env*` and review ZIPs/bundles are ignored.
- **Push:** a normal push with no force. The remote `main` equals the local commit (verified with `rev-parse` and `ls-remote`).
- **Render config change:** `render.yaml` now sets `SUBLETSHIELD_AI_ENABLED=false`, because the release smoke gate was not met (M43). The deterministic checks keep running.
- **Render API:** the workspace was found with 0 services. `POST /v1/services` (plan `free`, given explicitly, AI off, runtime DB URL only, no Cloudflare credentials) returned **400 "repository URL is invalid or unfetchable"**, because Render is not connected to the private GitHub repo. No resource was created: the service count is still 0.
- **Owner action:** install the Render GitHub App on this repository only.

## M45 — Free-tier deployment, smoke-failure diagnosis, fixes R-1 to R-4 (2026-12-11)
- **Deployment (all free):**
  - **Frontend:** https://subletshield.pages.dev, a Pages project created by API and deployed by direct upload with `wrangler@4`, using the new least-privilege deploy token (verified: Pages and Turnstile APIs return 200).
  - **Backend:** https://subletshield-api.onrender.com, Render service `srv-dce0r8uk1f9s73a6d8f0`. The plan is **free**, confirmed in the API response.
  - **Turnstile:** a managed widget for `subletshield.pages.dev`.
  - **Backend environment:** AI is off, CORS allows only the Pages origin, and the only database credential is the runtime-role URL. No Cloudflare AI credentials are on Render.
- **Production checks:**
  - `/health` returns ok. `/ready` reports AI disabled and Postgres FTS retrieval, so the database is reachable from Render.
  - **CORS:** the Pages origin is allowed; any other origin gets 400.
  - **Headers:** the CSP and security headers are served.
  - **Browser (Chromium):** the demo scenario returns `LIKELY_SCAM`; AI consent defaults to off; a live listing check returns LIVE `LIKELY_SCAM`, with property WARNING from real Boston records, conversation HIGH_RISK and the unavailable checks UNKNOWN.
  - **Turnstile:** the widget renders after AI consent. The API refuses requests with no token or a forged token (403).
  - **Secrets:** a value scan of the frontend build found 0 secrets.
- **Smoke-failure diagnosis:**
  - The diagnostic harness `evaluation/validator_v2/diag_smoke.py` captured the raw model responses and the validator internals (`results/e2e_release_smoke_diagnostic.json`).
  - **Root cause:** in mode H, a safety or deterministic rejection skipped semantic verification, so the single revision missed unsupported claims.
  - **Contributing cause:** the generation token limit; one draft used 1,780 of 1,868 tokens, and truncated JSON surfaced as a `JSONDecodeError`.
  - **Not causes:** quota. The probable false positives (`PAYMENT_INSTRUCTION` on a gerund warning, `ACCUSATION` on a generic caution) were left unchanged, because weakening safety is not authorized.
  - **Upstream event:** one Gemma read timeout at 30.5 s, which failed closed.
  - Full table: `docs/progress/RELEASE_FIXES.md` §6.
- **Fixes:**
  - **R-1** (full feedback before the revision; status unchanged; default off, so the V2-D replay of the frozen benchmark shows 0/48 decisions differ).
  - **R-2** (generation limit raised from 1,100 to 1,800 tokens).
  - **R-3** (truncation reported by name).
  - **R-4** (per-client rate limits keyed on `CF-Connecting-IP`).
  - **Tests:** backend **2,552 passed / 3 skipped**; ruff clean.
- **Post-fix smoke test** (`e2e_release_smoke_postfix.json`, 3 dev questions, 442.9 neurons):
  - **1/3 published verified.** d-q1 used the R-1 feedback and was verified after its revision.
  - d-q2 and d-q3: the revisions still violated `ACCUSATION` and `SCOPE_MISMATCH`, and fell back to cited excerpts.
  - Every stage ran with real gpt-oss-20b and gemma-4-26b.
  - n=3: not an accuracy claim.
- **Neurons today:** about 394 (first smoke test) + 443 (diagnostic) + 443 (post-fix), roughly 1,280 of the 8,000 cap.
- **Proxy fix in production:** the 60-request burst gave 20 × 200 and 40 × 429. A forged `CF-Connecting-IP` is refused by Cloudflare's edge.
- **Academic artifacts:**
  - **Report:** the smoke paragraph and deployment status were updated; still 5 pages.
  - **Slide 8:** shows "1/3 after targeted fixes (0/3 before)". Slide 9 and the speaker notes were updated, and the deck validator passed.
  - **Script and evidence tables:** updated.
  - **Links:** `submission/Demo_Link.txt` added; `REPO_URL` set in the notebooks.
- **Release gate:** public AI stays **off**. It needs owner sign-off on the smoke result, the Supabase Data API confirmation, and the `ACCUSATION` policy question.

## M46 — Production functionality sprint (2026-12-11)
- **Objective:** make every implemented core feature work and be reachable on the deployed site, without redesign or new product features. Evidence levels are kept distinct (source code / mocked / real infrastructure / production).
- **Defects fixed** (`docs/progress/PRODUCTION_COMPLETION.md`; commits `25c178d` → `5244036`):
  - **P-1 Structural safety classification.** Risk statements and payment reassurance; accusation needs a specific referent or a quantified group of people (a regression on frozen dev d23 was caught and fixed); the mislabelled whole-text "guarantee" rule was removed. Frozen V2-D replay: 0/48 decisions differ.
  - **P-2 Prompts.** `rental_guidance_v3`, `answer_revision_v2`.
  - **P-3 Verification.** Concurrent verification shards.
  - **P-4 Private AI beta.** A beta code (digest) plus Turnstile, and a start-up guard.
  - **P-6 Boston street-name casing.** CKAN filters are case-sensitive; the data mixes casings per record.
  - **P-7 Segment ids** renumbered before validation.
  - **P-8 Gerund subjects** are generic, not listing-specific.
  - **P-9 UI:** conflicting extracted values are not auto-filled.
  - **P-10 ZIP-only HUD benchmark.**
  - **P-11 Rent ratio wording.**
  - **P-12 Drain the request body** before an early 429/503.
  - **P-13 UI:** "Check the form" title.
- **Not applied:** P-5 (an automation key for production AI smoke tests), blocked by the auto-mode classifier as oversight-sensitive. Owner decision.
- **Production verification:**
  - deterministic API checks 27/28 (the failure is my wrong expectation);
  - browser journeys 15/15 (including export, mobile, beta and Turnstile gates);
  - security: beta / Turnstile / consent / rate-limit / CORS / upload / log-privacy probes passed.
- **Real infrastructure, same code** (local server, real Workers AI / pgvector / Boston / HUD):
  - investigations 6/6 as expected (one expectation of mine wrong);
  - Gemma extraction worked;
  - assistant 5/8 verified with both LLMs in each trace, 3 safe fallbacks, no unsafe publication.
- **Open: Q-1.** Cloudflare reported its 10,000-neuron daily allocation exhausted (HTTP 429 / 4006) while the app ledger read ≈ 3,046 for the UTC day. Per-call settlement matches Cloudflare's reported neurons. Cause unverified (possible non-UTC window: 7,646 neurons were used on 2026-12-10 19:00–21:00 UTC). Every AI step failed closed. The post-fix AI measurement is pending the allocation's return.
- **Tests:** backend 2,611 passed / 3 skipped; ruff clean; frontend lint + tsc clean; Playwright 15/15.
- **New docs:** `PRODUCTION_FEATURE_MATRIX.md`, `PRODUCTION_FUNCTIONAL_VERIFICATION.md`, `PRODUCTION_PERFORMANCE.md`, `FRONTEND_INVENTORY.md`, `progress/PRODUCTION_COMPLETION.md`.
- **Limitations:**
  - production AI is not level-4 verified (Turnstile needs a human; owner run documented);
  - latency rose (median 34.6 s per question vs 29.5 s frozen);
  - lexical safety rules remain evadable by paraphrase;
  - entity-owner names that embed a person's name (family trusts) remain in the recorded fixtures (pre-existing; owner decision before sharing the repository).

## M47 — Quota investigation, rolling guard, academic finalisation (2026-12-11)
- **Quota:** provider refusal HTTP 429 / **4006**, with no 3036 seen.
  - The owner's dashboard shows the UTC day at about 3,020 (ledger 3,046–3,136, < 1% apart) and the last 24 hours at about 10,551. This matches the open cloudflare-docs#34137, so it is documented as a **provider limitation** (`docs/QUOTA_INVESTIGATION.md`).
  - **Audit:** every inference goes through the ledger; no retries; UTC boundaries correct; the ledger is consistent.
- **Fixed:** refused calls were settled at the full estimate (about 1,980 phantom neurons). `ProviderRefused` now settles at 0.
- **Added:** a rolling 24-hour guard of 9,000 (migration 0009, read-only SECURITY DEFINER, applied to the hosted database; the runtime role can still not read the quota table). The UTC-day cap is unchanged. Tests: 5 unit + 1 database; backend 2,617 passed; database tests 37 passed. Deployed `df0c23e`.
- **Probes:** the recurring availability probe was stopped; one minimal probe at 16:37 UTC got 4006.
- **Security:** trust boundary checked (DNS → Cloudflare; forged `CF-Connecting-IP` refused on the public and origin hostnames). Beta + Turnstile unchanged; no bypass added (the owner declined P-5).
- **Academic:**
  - author attribution set (later removed from all deliverables, M50); report final (5 pages); slides and script updated (private beta; fresh set 5/8).
  - Owner names in recorded public data and probes redacted (individuals and private entities; public bodies kept), with a provenance README. Frozen benchmark untouched.
  - **Sanitized source archive:** `submission/tools/make_submission.sh`, cut from a commit; 0 secrets; 0 known names.
  - **Notebook from the archive:** 15/15 code cells in a clean environment.
  - **Submission candidate ZIP**, with the Colab and recording links marked PENDING.
- **Incident:** during the first archive run, the notebook's install cell (a bare `pip`) installed the locked backend dependencies into the owner's **global Python 3.12** (52 package records, including upgrades of `opentelemetry-api` to 1.46.1 and `packaging` to 26.4 that conflict with the installed `mlflow` / `opentelemetry-sdk`).
  - The cell now uses `sys.executable -m pip` (with an `ensurepip` fallback).
  - The rerun wrote 0 global records.
  - The global environment was not changed again; the owner decides on any repair.
- **Docs:** `QUOTA_INVESTIGATION.md`, `MANUAL_AI_VERIFICATION.md`, `docs/redesign/` (README + 8 current-UI screenshots).

## M48 — Pearl Glass UI redesign (2026-12-11, branch `redesign/pearl-glass`)
- **Objective:** implement the approved Pearl Glass brief: brand, light glass design system, ambient shell, report-first redesign, workspace, homepage and assistant. Backend, risk rules and API contracts are unchanged.
- **Release state:**
  - Branch `redesign/pearl-glass`, latest `6614cd0`.
  - Preview (a Pages branch deployment, not production): https://redesign-pearl-glass.subletshield.pages.dev.
  - Production `https://subletshield.pages.dev` still serves `f0923f8`, verified by its h1.
  - The only backend change is configuration: the CORS allow-list now includes the preview origin (verified: the two allowed origins return 200; any other origin gets 400).
- **Brand assets:**
  - SVG marks in jade, black and white, and a rendered wordmark;
  - the SVG favicon and a 16/32/48 `.ico`, a 512 px app icon and a 180 px Apple icon;
  - a 1200×630 Open Graph image.
  - Fonts: Manrope + Inter through `next/font` (self-hosted WOFF2, OFL).
- **Tests:**
  - Playwright 32/32, including axe WCAG 2.2 AA with 0 serious or critical violations on 4 pages; 3 functional tests updated only for approved copy and flow.
  - Preview journeys on the real API: demo and live Boston listing (property PASSED, rent WARNING with the comparison bar, conversation HIGH_RISK), on desktop and mobile; the Turnstile widget renders on the preview subdomain; 0 console errors.
  - No AI inference was used.
- **Accessibility:**
  - Contrast was computed against the worst ambient backdrop. Secondary text on the bare background was changed to `#43555A` (from 3.67 to 4.75:1).
  - Verdict focus management was fixed, and the report now has a single `h1`.
- **Performance:** home transfer 225 KB vs 201 KB; 27–32 ms of main-thread work over 5 idle seconds with the animation running (transform-only). GPU cost was not measured.
- **Docs:** `BRAND_GUIDELINES.md`, `DESIGN_SYSTEM.md`, `UI_REDESIGN_REPORT.md`, `UI_ACCESSIBILITY_REVIEW.md`, `docs/redesign/after/` (20 screenshots) vs `docs/redesign/screenshots/` (before).
- **Remaining:** owner visual review, then merge to `main` and deploy Pages from `main`. Not done: screen-reader and real-device testing; the native file-picker styling remains.

## M49 — Local product validation and final academic package (2026-12-11)
- **Objective:** a fully working local app on real infrastructure, a diagnosis of answer quality, and the final
  submission package. No public deployment, no new features, no redesign.
- **Global Python repair:** the owner asked "fix what you broke" after the M47 incident.
  - Restored `opentelemetry-api==1.37.0` and `packaging` 25.0, set fastapi to 0.141.1, and removed a pip-installed `uv`
    that shadowed `~/.local/bin/uv`.
  - `pip check` now shows only the pre-existing werkzeug/openapi-core conflict.
- **Local stack:** a uv environment for the backend (AI enabled through an env override; `backend/.env` is untouched),
  Next.js dev on :3000, hosted Supabase/pgvector, live Boston records and the HUD FY2026 benchmarks.
  - Development has no Turnstile secret or beta digest, so the local gate is open.
  - Production protections are unchanged, and no bypass was added.
- **Diagnosis (recorded before fixing):** poor answers came mainly from **retrieval and coverage**, not the validator.
  - The deposit question retrieved heat and hot-water text.
  - Nothing in the knowledge base covered subletting, authorization or the FMR definition.
- **Fixes:**
  - **Q-1, knowledge-base coverage:** added the City *Apartment scams* page, the BU subletting guide and the verbatim
    24 CFR 888.113 text from the official eCFR API.
  - **Q-2, re-ranking:** keyword hits are re-ranked by query-term coverage, with stemming and a synonym map, before RRF.
  - **Q-3, prompt v4:** the answer opens with a direct answer, then why, then 1–3 steps, then sources.
  - Validator V2 and the safety gates are unchanged.
  - The new chunks are **not yet embedded** (that needs AI quota), so they are reachable through full-text search only.
- **Tests:**
  - backend: 2,619 passed and 3 skipped; ruff clean;
  - offline local checks: 9/9 (`evaluation/local_validation/results/offline_checks.json`);
  - the live AI tests B, C, F and G are pending, because Cloudflare returned 4006 (allowance used up) at 17:32 UTC.
- **Academic package:**
  - the report has real Pearl Glass screenshots (5 pages) and the deck screenshots were replaced (10 slides);
  - the script, `OWNER_TESTING_GUIDE.md` and `RECORDING_GUIDE.md` are written for the local demo;
  - **notebook:** clones nothing from GitHub, labels the offline and live sections, explains the choice of models, and
    ran 15/15 code cells offline from the archive's code;
  - `make_submission.sh` produces `submission/SubletShield_Final_Submission.zip` (about 17.8 MB):
    - `Sanitized_Source_Code.zip` is the git-archive source, without the redesign screenshots;
    - the secret guard, file-integrity checks and page counts (report 5, slides 10) all pass.
- **Honest link status:**
  - `Demo_Link.txt` says the public site predates the final changes and that its AI is beta-gated;
  - the Colab and recording links are PENDING and must be filled in by the owner.
- **Remaining:**
  - embed the new chunks;
  - run live tests B, C, F and G and compare them with earlier recorded examples;
  - the owner records the video and uploads the notebook to Colab.

## M50 — Final local acceptance, recorded demo, replay, author-name removal (2026-12-12)
- **Objective:** test the final local app end to end with live models, fix material answer-quality defects without
  weakening safety, capture real evidence and a labelled backup, and finalise the deliverables with no author names.
- **Availability:** Cloudflare inference worked again at 01:04 UTC. The ledger showed a rolling 24-hour total of
  5,019; the cap is 9,000. The three new sources were embedded (31 chunks, about 8 neurons), so all 62 chunks across
  7 documents are now vector-searchable.
- **Defects found in live runs, then fixed:**
  - **L-1:** "you should not pay…" was flagged as a payment instruction. A negated modal that governs a payment verb no
    longer counts as an endorsement.
  - **L-2:** revision v3 keeps the first sentence direct and removes repeated sentences.
  - **L-3:** prompt v5 removes v4's own rule that produced unverifiable "the sources don't say…" sentences.
  - **L-4:** protective imperatives ("Check the lease…") were treated as listing facts.
  - **L-5:** the drafting token limit went from 1,800 to 2,600 after `finish_reason=length` on report questions.
  - **L-6:** prompt v6 adds rules for sentences about the report.
  - **L-7:** status words in sentences naming several checks are now bound to the nearest check (REPORT_CONTRADICTION
    false positive).
  - Each fix has unit tests showing that true violations are still caught.
  - Runner bug fixed: the report context now uses rule ids, matching the frontend.
- **Results** (`evaluation/local_validation/RESULTS.md`): 8 of 10 test areas fully met. F2, F4 and F5 remain safe
  fallbacks or vary between runs. G1 was verified in 1 of 2 runs after the fixes: gpt-oss-20b truncated once on a long
  report context.
- **Tests:**
  - backend: 2,622 passed and 3 skipped; ruff clean;
  - Playwright: 32/32 after the AnswerView refactor.
- **Recorded demo** (`submission/demo/`): real Playwright browser runs.
  - `live_run`: Gemma 4 extraction and an AI-assisted investigation.
  - `live_assistant_run`: verified F1 answer and the follow-up fallback.
  - Labelled MP4s at 5:00 and 2:30, 16 key screenshots, sanitized API JSON (private owner name redacted).
  - Failed attempts kept on record: the first take crashed on a helper recursion bug after extraction. In the second
    take, a wait regex matched consent text, so its assistant answers are not counted.
- **Replay:** `/replay` renders the saved responses with the existing components under the banner "Recorded
  demonstration — results from a previous successful AI investigation". It makes no API calls and is not linked in the
  navigation. AnswerView was extracted from AssistantPanel with no behaviour change.
- **Author names:**
  - removed from the report, slides (PPTX author and company set to "SubletShield"), script, README, guides and the
    rubric map;
  - the contributions slide now describes contributions by role;
  - the username was redacted from file paths and the GitHub owner in tracked docs and logs (a privacy redaction of
    earlier entries in this report).
- **Quota:** about 3,900 neurons used, 01:04–01:52 UTC. AI calls stopped at a ledger total of 8,896 out of 9,000.
  Headroom returns around 16:00–17:30 UTC on 2026-12-12.
- **Report:** 5 pages, with the acceptance section added. **Slides:** 10 (knowledge-base numbers, an acceptance stat
  and the technical insight). **Not deployed.**

## M50 — 2026-12-12 — Group 4 packaging: clean demo videos, embedded-demo deck, team attribution, public repo

- **Objective:** finish the final submission package for Group 4 (Parth Saraykar, Samruddhi Bansod, Rutuja Jadhav;
  Applied Generative AI, IE5374).
- **Starting state:** package from M49 described an individual project; demo videos carried a burned-in banner and
  run captions; the 2x video showed a grey screen at ~1:17.
- **Problem / root cause (grey screen):** the raw Playwright captures contain grey frames while full-page screenshots
  were taken (155–179.5 s in `live_run`, 89.5–111.75 s in `live_assistant_run`, found by per-frame luma at 4 fps); the
  old cut points (172.5 s / 105.5 s) included them.
- **Corrections:** `submission/demo/tools/make_videos.sh` now trims only (no overlays), cutting at 154.8 s and 112.0 s.
  Full walkthrough 4:36, 2x version 2:18; re-scan found no grey frames (min mean luma ≈ 209).
- **Owner decision:** banner and captions removed from the videos; the recording is disclosed as recorded on the
  slide caption, in the script and in `submission/demo/README.md` (join point 2:35).
- **Deck:** rebuilt with `submission/slides/build/build.js` (pptxgenjs 3): 12 slides; slide 1 team title (owner's
  design); slide 4 embeds the 2x demo video (poster frame at 0:55); slide 11 Contributions per member (roles pending
  from members); slide 12 Thank you. Verified: PowerPoint opens it with 12 slides and a media shape on slide 4.
- **Team attribution:** the project was confirmed as a 3-person team. "Individual project / no other team members"
  wording removed from README, report (section 12 now Contributions), notebooks, slides outline, old script and
  CLAUDE.md. Report rebuilt: still 5 pages.
- **Script:** `submission/slides/presentation_script_3_presenters.md` (Parth 1–4, Samruddhi 5–8, Rutuja 9–12; ~9 min).
- **Repository:** history scanned before publication: no committed `.env` files; the only credential-shaped match is
  a fake test DSN; no Supabase project host or account id in history. Repo link added to README and `Demo_Link.txt`.
  Visibility change is done by the owner in GitHub settings (no `gh` CLI here).
- **Remaining:** member role lines; add the recorded presentation to the package; rebuild the final zip.
- **Follow-up (2026-12-12):** recorded presentation (9:53, 1080p, audio checked) added to the package as
  `SubletShield_Presentation_Recording.mp4` (not in git). Repository made public by the owner. Contributions: at the
  owner's instruction the deck, report and README state that all three members contributed equally; per-member lines
  give the project lead's documented role and the part each member presented (no other tasks were invented).
