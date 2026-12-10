# Hosted Database Verification (Supabase)

**Status (2026-12-10): hosted verification NOT PERFORMED — no Supabase project has been provided.**
What *has* been verified: the same verifier passes 21/21 checks against a throwaway **local** PostgreSQL 16 + pgvector
0.5.0 database using a `service_role` *without* BYPASSRLS (`docs/review/phase_02_1_logs/hosted_db_verifier_local_dryrun.log`).
Local results do not prove hosted RLS behaviour.

## Owner setup
1. Create a Supabase **Free** project in its own, dedicated project; never reuse a project with unrelated tables.
2. *Project Settings → Database → Connection string → URI*. Use the server-side connection string with your database
   password. Keep it server-side only, and never use it in the frontend.
3. Add `SUBLETSHIELD_DATABASE_URL` to `backend/.env` with that connection string (git-ignored).
4. Run `cd backend && uv run python verify_hosted_db.py`. This inspects only: the server version, pgvector
   availability and any unrelated public tables (it refuses to continue if it finds any).
5. Then run `cd backend && uv run python verify_hosted_db.py --apply-migrations`. It applies
   `supabase/migrations/*.sql` in order, each once, with SHA-256 recorded in `public.subletshield_schema_migrations`.
6. Optional: load the knowledge base with `uv run python ingest_knowledge.py --database-url "$SUBLETSHIELD_DATABASE_URL"`,
   adding `--embed` once AI is configured.

## What the verifier checks (in rolled-back transactions, as real non-privileged roles)
- **Installation:** pgvector installed; all tables present; RLS enabled everywhere.
- **Grants:** the client grants are listed in the output for review.
- **Anonymous role:** `anon` cannot read analyses and can read public guidance.
- **Signed-in users:** cross-user reads are blocked; clients cannot insert reports or reserve quota; an owner can
  read their own analysis.
- **Quota:** a reservation succeeds and the limit is enforced (as `service_role`).
- **Retrieval:** the full-text query runs and the vector function exists.
Superuser success is never treated as evidence of RLS correctness.

## Known gaps
Real Supabase JWT verification through PostgREST/GoTrue is not exercised here. The script sets `request.jwt.claims`
directly, which is also how PostgREST passes claims to the database. A browser-level test with real Supabase Auth
would be needed before enabling saved reports, which are still disabled.

## Results
_Pending owner project._
