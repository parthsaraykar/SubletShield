# SubletShield — Check Before You Rent

An AI-assisted rental scam screening tool for students, starting with Boston. Independent academic project;
not affiliated with the City of Boston, the FTC, HUD or any government agency.

**Status: Phase 1 foundation.** Demonstration scenarios run end-to-end. Real public-record, rent and photo checks
are not connected yet. A "limited preview" analyses real listings, but only the deterministic conversation
red-flag rules run; every other check returns "Not verified".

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

## Try it
1. Start the backend and the frontend (above).
2. Open http://localhost:3000/analyze/ → "Try a demo scenario" → pick one → "Run demo analysis".
3. Or use "Check a listing (limited preview)" and paste landlord messages.

## Key documents
- `docs/progress/PHASE_01.md` — Phase 1 completion report
- `docs/MASTER_PROGRESS_REPORT.md` — chronological engineering record
- `docs/ARCHITECTURE.md`, `docs/DECISION_LOG.md`, `docs/THREAT_MODEL.md`, `docs/EVALUATION_PLAN.md`
- `docs/review/PHASE_01_SELF_REVIEW.md` — adversarial review findings and fixes
