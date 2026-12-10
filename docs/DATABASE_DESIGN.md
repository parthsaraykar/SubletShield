# Database Design

Migration: `supabase/migrations/20261210000001_init.sql`. Seed: `supabase/seed.sql`. Local test shim:
`supabase/tests/local_auth_shim.sql`. Tests: `backend/tests/db/test_database.py` (26 tests).
**Status:** migrations applied and tested on local PostgreSQL 16.0 + pgvector 0.5.0. **No hosted Supabase
project exists yet**; hosted verification is a deployment requirement (§7).

## 1. Entity relationships

```mermaid
erDiagram
    AUTH_USERS ||--|| PROFILES : "id"
    PROFILES ||--o{ ANALYSES : "user_id"
    ANALYSES ||--o{ VERIFICATION_RESULTS : "analysis_id"
    VERIFICATION_RESULTS ||--o{ EVIDENCE : "(id, analysis_id)"
    ANALYSES ||--o{ EVIDENCE : "analysis_id"
    ANALYSES ||--o{ USER_FEEDBACK : "analysis_id"
    PROFILES ||--o{ USER_FEEDBACK : "user_id"
    KNOWLEDGE_DOCUMENTS ||--o{ KNOWLEDGE_CHUNKS : "document_id"
    ANALYSES |o--o{ API_USAGE : "analysis_id (set null)"
    QUOTA_COUNTERS ||--o{ QUOTA_RESERVATIONS : "(quota_day, quota_key)"
    RENT_BENCHMARKS
    PROPERTIES_CACHE
    EVALUATION_RUNS
```

## 2. Access classes (correction 3: not one policy for everything)

| Class | Tables | anon | authenticated | service_role (server) |
|---|---|---|---|---|
| Public reference | rent_benchmarks, knowledge_documents, knowledge_chunks | SELECT | SELECT | ALL |
| Private user data | profiles, analyses, verification_results, evidence, user_feedback | none | owner-only via RLS (column-limited UPDATE) | ALL |
| Internal | properties_cache, evaluation_runs, api_usage, quota_counters, quota_reservations | none | none | ALL |

- RLS is enabled on **every** table (tested). Internal tables have no client policies and no client grants.
- Supabase grants ALL on new public tables to anon/authenticated by default; the migration revokes everything
  and re-grants the minimum. The local shim reproduces those permissive defaults so tests prove the revokes work
  (mutation check: removing the REVOKE line made 11 tests fail).
- Child tables (verification_results, evidence) are authorized through ownership of the parent analysis
  (`exists (select 1 from analyses where id = analysis_id and user_id = auth.uid())`). A composite FK
  `(verification_result_id, analysis_id) → verification_results(id, analysis_id)` prevents evidence from pointing at
  another analysis's result (tested).
- `auth.uid()` is wrapped in `(select auth.uid())` so Postgres evaluates it once per statement.
- `profiles` and `analyses` UPDATE is column-restricted (display name / consent flags only). Reports are immutable.

## 3. Functions
All functions are `SECURITY INVOKER`, `set search_path = ''`, fully qualified, and `EXECUTE` is revoked from
PUBLIC/anon/authenticated (tested via `pg_proc.proconfig`, `aclexplode`).

| Function | Purpose | Execute |
|---|---|---|
| `reserve_quota(key, amount, limit) → bigint` | atomic reservation via `INSERT … ON CONFLICT DO UPDATE … WHERE used + amount <= limit`; returns reservation id or NULL | service_role |
| `settle_quota(reservation_id, actual)` | return unused units; rejects double settlement | service_role |
| `purge_expired_analyses() → int` | retention enforcement | service_role |
| `match_knowledge_chunks(vector(384), count)` | exact cosine search (`<=>`), max 20 results | anon, authenticated, service_role |

Concurrency test: 25 threads each reserving 10 units against a shared limit of 100 → exactly 10 granted, counter
= 100 (row lock serializes the upsert).

## 4. Vector search decision
`knowledge_chunks.embedding extensions.vector(384)` (bge-small-en-v1.5 dimension verified on Cloudflare's model
page). **No HNSW/IVFFlat index**: the guidance corpus is expected to be tens to hundreds of chunks; exact search has
perfect recall and no index memory/build cost on a 500 MB free database. Revisit if the corpus exceeds a few thousand
chunks or measured p95 retrieval latency exceeds ~100 ms (test asserts no ANN index exists).

## 5. Data dictionary (key columns)

| Table.column | Type | Constraint / meaning |
|---|---|---|
| analyses.mode | text | `FIXTURE` or `LIVE`; `(mode='FIXTURE') = (demo_scenario is not null)` |
| analyses.verdict | text | CHECK in API verdict values |
| analyses.report | jsonb | sanitized `AnalysisReport` (no raw messages); ≤ 256 KiB; must be an object |
| analyses.saved_with_consent | boolean | CHECK must be true — rows exist only after explicit consent |
| analyses.research_use_consent | boolean | separate opt-in for research use |
| analyses.expires_at | timestamptz | default created_at + 90 days; purge function |
| verification_results.status | text | five API statuses; unique per (analysis, check) |
| evidence.* | text | stance / relevance CHECKs mirror the API enums; `is_fixture` preserved |
| rent_benchmarks | — | `unique nulls not distinct (source, geography, rental_type, bedrooms, period)`; `relevance` DIRECT/INDIRECT |
| knowledge_chunks.embedding / embedding_model | vector(384) / text | both null or both set |
| quota_counters | — | PK (quota_day, quota_key); CHECK `used <= limit_value` |
| profiles.research_consent_at | timestamptz | set iff research_consent is true |

## 6. Retention and storage
- Anonymous analyses: **not stored**. Saved reports: 90-day default expiry, user-deletable (owner DELETE policy,
  cascades to results/evidence/feedback).
- `properties_cache`: 30-day expiry. `api_usage`: aggregate counts only, no content.
- Size estimate: a full report JSON is ≈ 20 KB (measured: 19,987 bytes for the high-risk demo). 10,000 saved reports
  ≈ 200 MB before indexes → acceptable for a beta under the 500 MB limit, but retention must be enforced.
- `rent_benchmarks`: few hundred rows. Do not import full Boston datasets into Supabase (assessment alone is
  184,552 rows); query the CKAN API and cache per parcel instead.

## 7. What local tests do NOT prove (must verify on hosted Supabase)
- Real JWT verification and claim propagation through PostgREST/GoTrue (shim sets `request.jwt.claims` manually).
- Supabase's actual role attributes and default privileges in the target project.
- `vector` extension availability in the `extensions` schema on the free plan.
- Behaviour of the Supabase Data API exposure settings for internal tables.
Deployment checklist item: rerun the RLS test matrix against the hosted project with real anon/user JWTs.
