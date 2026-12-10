# SubletShield — Check Before You Rent

An AI-assisted rental scam screening tool for students, starting with Boston. Independent academic project;
not affiliated with the City of Boston, the FTC, HUD or any government agency.

**Status: Phase 2.** Demonstration scenarios run end to end. The live path checks real City of Boston property
and housing-condition records and runs attributed conversation rules with RAG guidance, all orchestrated by a
LangGraph workflow. Some capabilities need configuration and show as "Not verified" until it exists:
- **AI:** Cloudflare Workers AI (contextual analysis, screenshot reading, explanations) is implemented but needs
  credentials.
- **Rent benchmarks:** HUD SAFMR data needs a one-time manual download.
- **Photo search:** needs a billing decision.

See `docs/progress/PHASE_02.md` and `docs/progress/PHASE_02_1.md` (audit corrections, AI consent, real-activation tooling).

## Repository layout
```
backend/     FastAPI service (Python 3.12, uv): schemas, engines, risk rules, API, tests
frontend/    Next.js 16 static-export site (TypeScript, Tailwind, shadcn/ui), Playwright e2e
supabase/    SQL migrations, seed, local auth shim for tests
data/        fixture scenarios (fictional), feasibility probe outputs, research findings
docs/        architecture, feasibility, design, threat model, evaluation plan, progress, reviews
research/    living academic report and research documents
scripts/     probes and review-bundle builder
```

## Local development

Prerequisites (versions used in Phase 1): Python 3.12 + [uv](https://docs.astral.sh/uv/), Node 20+ / npm,
optionally PostgreSQL 16 with pgvector for the database tests.

### Backend
```bash
cd backend
uv sync                                   # create .venv from uv.lock
uv run uvicorn app.main:app --reload      # http://127.0.0.1:8000  (docs at /docs)
uv run pytest -q                          # all tests; DB tests skip if no local Postgres
uv run ruff check .
uv run python export_openapi.py           # regenerate docs/api/openapi.json after contract changes
```
Settings come from environment variables with the `SUBLETSHIELD_` prefix (see `.env.example`).

### Frontend
```bash
cd frontend
npm ci
npm run gen:api                           # TS types from docs/api/openapi.json
NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8000 npm run dev      # http://localhost:3000
npm run build && npm start                # static export in out/, served on :3000
npx playwright install chromium && npm run test:e2e   # starts backend on :8765 and static site on :3100
```
If `npm` fails with `EACCES` inside `~/.npm/_cacache`, some cache entries are root-owned (from an earlier
`sudo npm`). Either fix ownership (`sudo chown -R $(whoami) ~/.npm`) or use a temporary cache:
`npm_config_cache=/tmp/npm-cache npm ci`.

### Database tests (local)
The DB suite creates a uniquely named database `subletshield_test_<hex>` on the local server (default socket
`/tmp`, port 5432; override with `SUBLETSHIELD_TEST_PGHOST/PGPORT`), applies `supabase/tests/local_auth_shim.sql`,
the migrations and the seed, tests as non-superuser roles, then drops only what it created.

### Phase 2 data and AI tooling
```bash
cd backend
uv run python ingest_knowledge.py                    # build RAG corpus (robots-checked; third-party text stays in git-ignored cache)
uv run python ingest_knowledge.py --database-url "$DATABASE_URL" [--embed]   # load into Postgres (+embeddings if AI configured)
uv run python ingest_hud_safmr.py --xlsx ~/Downloads/FY27_safmrs.xlsx --fiscal-year 2027 \
    --effective-date <from HUD page> --source-url https://www.huduser.gov/portal/datasets/fmr/fmr2027/FY27_safmrs.xlsx
uv run python record_boston_fixtures.py              # re-record real Analyze Boston responses (owners redacted)
SUBLETSHIELD_LIVE_TESTS=1 uv run pytest tests/integration -m live   # opt-in live tests
uv run python ../evaluation/run_conversation_dev.py  # dev-only rule diagnostics
```
AI is off unless `SUBLETSHIELD_AI_ENABLED=true` with `SUBLETSHIELD_CLOUDFLARE_ACCOUNT_ID`,
`SUBLETSHIELD_CLOUDFLARE_API_TOKEN` and (strict quota mode) `SUBLETSHIELD_DATABASE_URL`, and even then only for
requests where the user ticks the AI consent box (`consent_external_ai`). Activation steps:
`docs/REAL_MODEL_ACTIVATION.md`, `docs/HOSTED_DATABASE_VERIFICATION.md`.

### Hosted activation (operator only; values in `backend/.env` are never printed)
```bash
cd backend
uv run python verify_hosted_db.py --apply-migrations     # admin URL; migrations + 32 role/RLS/quota checks
uv run python setup_runtime_role.py                      # login for least-privilege role subletshield_app; rewrites .env
uv run python ingest_hud_safmr.py --xlsx ../data/raw/hud/FY27_safmrs.xlsx --fiscal-year 2027 \
    --effective-date 2026-10-01 --source-url https://www.huduser.gov/portal/datasets/fmr/fmr2027/FY27_safmrs.xlsx --load-db
SUBLETSHIELD_AI_ENABLED=true uv run python ingest_knowledge.py --load-db --embed
SUBLETSHIELD_AI_ENABLED=true uv run python probe_cloudflare.py --vision          # ~60 neurons
SUBLETSHIELD_AI_ENABLED=true uv run python ../evaluation/e2e_real/run_real_e2e.py
SUBLETSHIELD_AI_ENABLED=true uv run python ../evaluation/product_eval_v1/run_eval.py --split dev
cd ../frontend && npx playwright test -c playwright.real.config.ts   # real-infra UI run + screenshots (~150 neurons)
```
`SUBLETSHIELD_DATABASE_URL` is the runtime role and `SUBLETSHIELD_ADMIN_DATABASE_URL` is the admin connection (operator scripts only).
The test suites set `SUBLETSHIELD_IGNORE_DOTENV=1` and never use these credentials.

## Try it
1. Start the backend and the frontend (above).
2. Open http://localhost:3000/analyze/ → "Try a demo scenario" → pick one → "Run demo analysis".
3. Or use "Check a listing (limited preview)" and paste landlord messages.

## Key documents
- `docs/progress/PHASE_01.md` — Phase 1 completion report
- `docs/MASTER_PROGRESS_REPORT.md` — chronological engineering record
- `docs/ARCHITECTURE.md`, `docs/DECISION_LOG.md`, `docs/THREAT_MODEL.md`, `docs/EVALUATION_PLAN.md`
- `docs/review/PHASE_01_SELF_REVIEW.md` — adversarial review findings and fixes
