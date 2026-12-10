-- LOCAL TEST SHIM ONLY — approximates the parts of hosted Supabase the migration depends on.
-- It is NOT equivalent to hosted Supabase Auth, GoTrue, PostgREST or Supabase's real role configuration.
-- Hosted verification (RLS with real JWTs through PostgREST) is a deployment requirement (docs/DATABASE_DESIGN.md §7).
--
-- Preconditions (created by the test harness, not here): roles anon, authenticated, service_role (NOLOGIN).
create schema if not exists auth;
create schema if not exists extensions;
create table if not exists auth.users (id uuid primary key, email text);

-- Mirrors Supabase's auth.uid(): subject claim of the request JWT, set by PostgREST per request.
create or replace function auth.uid() returns uuid
language sql stable set search_path = '' as $$
    select coalesce(nullif(current_setting('request.jwt.claim.sub', true), ''),
                    (nullif(current_setting('request.jwt.claims', true), '')::jsonb ->> 'sub'))::uuid
$$;

grant usage on schema auth, extensions, public to anon, authenticated, service_role;
grant execute on function auth.uid() to anon, authenticated, service_role;

-- Mirror Supabase's permissive default privileges so the migration's explicit REVOKE/GRANT is what is tested.
alter default privileges in schema public grant all on tables to anon, authenticated, service_role;
alter default privileges in schema public grant all on sequences to anon, authenticated, service_role;
alter default privileges in schema public grant all on functions to anon, authenticated, service_role;
