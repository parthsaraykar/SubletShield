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
26. **Git commit:** included in the first commit (see M04).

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
26. **Git commit:** see M04.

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
26. **Git commit:** see M04.
