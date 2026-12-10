# Hosted Database Verification (Supabase)

**Status (2026-12-10): VERIFIED on the owner's hosted Supabase Free project.** All 8 migrations (0008 after the activation review: SECURITY DEFINER quota functions, no direct quota-table access for the runtime role, 28/28 checks) applied in order with
SHA-256 tracking; 32/32 verifier checks passed (first run with `--apply-migrations`), 26/26 on re-verification, and
0007 applied later with every earlier migration hash-verified as unchanged. Log:
`docs/review/phase_02_1_logs/hosted_db_verification.json` (no connection strings, hosts or credentials in it).

## Environment found before any change (read-only inspection)
| Item | Observed |
|---|---|
| Server | PostgreSQL 17.12 (Supabase), session pooler on port 5432, user format `postgres.<project_ref>` |
| pgvector | 0.8.2 available, **not installed** |
| `public` schema | empty except Supabase's platform event-trigger function `rls_auto_enable` (owner `postgres`, SECURITY DEFINER, trigger `ensure_rls`) |
| `postgres` role | **not superuser**; BYPASSRLS, CREATEROLE; ADMIN on anon/authenticated/service_role |
| Default privileges in `public` | ALL to anon / authenticated / service_role (Supabase default) |
| `createrole_self_grant` | empty: a role created by `postgres` gets only ADMIN membership (no SET) |

## Findings and corrections made because of the hosted environment
1. **Blanket function revoke would alter a platform object.** Migration 0001 revoked privileges on *all* functions in
   `public`, which would have changed `rls_auto_enable`. It now revokes only SubletShield's own functions. The verifier
   allow-lists platform functions (`PLATFORM_FUNCTIONS`) and records them (`platform_objects_left_untouched`); after
   activation, `rls_auto_enable` still has its original Supabase ACL.
2. **Least-privilege runtime role (migration 0006).** `subletshield_app` has NOSUPERUSER, NOBYPASSRLS, NOCREATEROLE and NOCREATEDB.
   - **Allowed:** read public guidance and rent benchmarks; quota functions plus select/insert/update on the quota tables; insert into `api_usage`; full CRUD on `properties_cache`.
   - **Denied:** any access to user-data tables (profiles, analyses, verification_results, evidence, user_feedback), deleting quota reservations, writing knowledge, and running the purge function.
   - **Login.** It is given only by `backend/setup_runtime_role.py`:
     - a 32-byte random password, connection limit 10, `statement_timeout` 15 s;
     - writes `.env` without printing anything;
     - backs up the previous `.env` as a mode-0600, git-ignored file.
   - **Connection URLs:**
     - `SUBLETSHIELD_DATABASE_URL`: the runtime role (`subletshield_app.<ref>` through the pooler);
     - `SUBLETSHIELD_ADMIN_DATABASE_URL`: the admin connection, used only by migrations, ingestion and verification.
3. **SET membership for verification.** Because of `createrole_self_grant`, `postgres` could not `SET ROLE
   subletshield_app`. Migration 0006 grants membership `WITH INHERIT FALSE, SET TRUE` to the migration owner. The owner gains no privileges implicitly; it can only switch role to test.
4. **Float binding bug (CRITICAL, fixed).** Real providers pass float neuron amounts, which psycopg binds as `double precision`.
   `reserve_quota(text, numeric, numeric)` could not be resolved for them, so every AI call failed closed: safe, but AI
   never ran. The fix is explicit `::numeric` / `::bigint` casts in `PostgresQuota`, with the regression test
   `test_postgres_quota_adapter_accepts_float_amounts`. The local suite had missed this because it used integer amounts.
5. **Keyword search returned nothing for natural questions.** `websearch_to_tsquery` ANDs every term. Migration 0007 adds
   `search_knowledge_chunks_any`, which uses OR semantics and `ts_rank_cd` and is executable only by `service_role` and `subletshield_app`.
6. **Unit tests read the real `backend/.env`.** After the runtime URL was written there, a unit test picked up hosted
   credentials. Tests now set `SUBLETSHIELD_IGNORE_DOTENV=1` and strip credential variables. Hosted quota tables
   were checked afterwards and held no test rows (0 counters, 0 reservations, 0 usage rows). The regression test is
   `test_tests_never_read_real_dotenv`.

## Verifier checks (hosted, all PASS)
These run as real roles inside rolled-back transactions, except the concurrency race:
- **Installation:** pgvector 0.8.2 installed; all tables present; RLS enabled on every table; client grants listed.
- **`anon`:** cannot read analyses; can read public guidance.
- **`authenticated`:** cross-user read blocked; cannot insert reports; cannot reserve quota; the owner reads their own analysis.
- **`service_role`:** reservation succeeds and the limit is enforced.
- **`subletshield_app` attributes:** unprivileged `(False, False, False, False)`.
- **`subletshield_app` can:** reserve quota; read guidance.
- **`subletshield_app` cannot:** read analyses; read profiles; write knowledge; delete reservations; run the purge function.
- **Concurrency (real, committed):** 8 separate connections, as `subletshield_app`, race to reserve 3 units each against a
  10-unit limit. Result: exactly 3 succeed and `used = 9.000`, with 0 errors. The throwaway key is deleted afterwards.
- **Retrieval:** the full-text query runs; the vector function is present.

The same verifier was first dry-run against a local throwaway database. It ran as a non-superuser admin that mirrors
Supabase's `postgres`, with CREATEROLE, BYPASSRLS and ADMIN on the API roles. The dry run was idempotent, and only the roles that run created were dropped afterwards.

## Data imported to the hosted database
- `rent_benchmarks`: 180 rows (36 ZIPs × 0–4 bedrooms), HUD SAFMR FY2027, all DIRECT and ENTIRE_UNIT. Every value was
  checked against the workbook, **read back as the runtime role: 0 mismatches**. A re-import is idempotent (still 180 rows).
- `knowledge_documents` and `knowledge_chunks`: 4 sources, 31 chunks, all with 384-d `bge-small-en-v1.5` mean-pooled vectors.

## Data API (PostgREST): owner action
Whether the Data API is enabled cannot be read through SQL. **Recommended owner action:**
1. In the Supabase dashboard, open *Project Settings → Data API*.
2. Disable the Data API, or remove `public` from the exposed schemas. SubletShield's backend connects with Postgres directly and does not use the Data API.

Even if the Data API is left enabled, the verified grants mean:
- `anon` and `authenticated` can only **read** public guidance and benchmarks and, for `authenticated`, their own saved analyses (saved reports are still disabled);
- they cannot call the quota functions or `search_knowledge_chunks_any`.

## Known gaps
- Real Supabase Auth JWTs through PostgREST/GoTrue are not exercised. The verifier sets `request.jwt.claims` the way
  PostgREST does. This must be tested before saved reports are enabled.
- Connection limit 10 on the runtime role: each analysis opens short-lived connections (quota and retrieval). That
  is enough for a single Render Free instance, but no pooling has been load-tested.
- The Supabase Free tier pauses projects after inactivity (see FREE_TIER_FEASIBILITY.md). When paused, quota fails
  closed (AI steps become UNKNOWN) and retrieval falls back to the local index. This was verified with an unreachable
  database URL in `real_e2e_scenarios.json` (scenario `db_unavailable`).
