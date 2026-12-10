-- SubletShield initial schema (Phase 1). Target: Supabase PostgreSQL (15+) with pgvector.
-- Tested locally on PostgreSQL 16 + pgvector 0.5.0 with an auth shim (supabase/tests/local_auth_shim.sql).
-- The shim is NOT equivalent to hosted Supabase Auth/PostgREST; hosted verification is a deployment requirement.
--
-- Data classes and access model
--   PUBLIC REFERENCE (read-only to clients): rent_benchmarks, knowledge_documents, knowledge_chunks
--   PRIVATE USER DATA (owner-only via RLS):  profiles, analyses, verification_results, evidence, user_feedback
--   INTERNAL (server role only, no client grants): properties_cache, evaluation_runs, api_usage,
--                                                 quota_counters, quota_reservations
-- Supabase grants ALL on new public tables to anon/authenticated by default, so every grant here is explicit:
-- revoke everything first, then grant the minimum per class. EVERY FUTURE MIGRATION must do the same for
-- objects it creates; backend/tests/db/test_database.py::test_client_privileges_match_allowlist enforces this.
--
-- Privacy defaults: anonymous analyses are never written. A row in `analyses` exists only when a signed-in user
-- explicitly saves a report (saved_with_consent must be true). Raw screenshots and conversation text are never
-- stored: `report` holds the sanitized AnalysisReport (input_summary never contains messages).

create extension if not exists vector with schema extensions;
create extension if not exists pgcrypto with schema extensions;

revoke create on schema public from public;

-- ===================================================================================== enums as CHECKs
-- Text + CHECK (rather than Postgres ENUM types) keeps values identical to the API contract and easy to evolve.

-- ===================================================================================== PRIVATE USER DATA
create table public.profiles (
    id                    uuid primary key references auth.users (id) on delete cascade,
    display_name          text check (char_length(display_name) <= 80),
    research_consent      boolean not null default false,
    research_consent_at   timestamptz,
    created_at            timestamptz not null default now(),
    constraint research_consent_timestamp check (research_consent = (research_consent_at is not null))
);
comment on table public.profiles is 'One row per signed-in user. Research consent is separate from saving reports.';

create table public.analyses (
    id                    uuid primary key default extensions.gen_random_uuid(),
    user_id               uuid not null references public.profiles (id) on delete cascade,
    created_at            timestamptz not null default now(),
    expires_at            timestamptz not null default (now() + interval '90 days'),
    mode                  text not null check (mode in ('FIXTURE', 'LIVE')),
    demo_scenario         text check (demo_scenario ~ '^[a-z0-9_]{1,64}$'),
    verdict               text not null check (verdict in ('CHECKS_PASSED', 'CAUTION', 'LIKELY_SCAM')),
    ruleset_version       text not null check (char_length(ruleset_version) between 1 and 40),
    report                jsonb not null,
    input_address         text check (char_length(input_address) <= 200),
    saved_with_consent    boolean not null,
    research_use_consent  boolean not null default false,
    constraint saved_requires_consent check (saved_with_consent),
    constraint fixture_iff_scenario check ((mode = 'FIXTURE') = (demo_scenario is not null)),
    constraint expiry_after_creation check (expires_at > created_at),
    constraint expiry_within_one_year check (expires_at <= created_at + interval '365 days'),
    constraint report_size_limit check (pg_column_size(report) <= 262144),
    constraint report_is_object check (jsonb_typeof(report) = 'object')
);
create index analyses_user_created_idx on public.analyses (user_id, created_at desc);
create index analyses_expires_idx on public.analyses (expires_at);
comment on table public.analyses is 'Saved reports only (explicit consent). Default retention 90 days.';

create table public.verification_results (
    id                    bigint generated always as identity primary key,
    analysis_id           uuid not null references public.analyses (id) on delete cascade,
    check_name            text not null check (check_name in ('PROPERTY', 'LANDLORD', 'RENT', 'IMAGE', 'CONVERSATION')),
    status                text not null check (status in ('PASSED', 'WARNING', 'HIGH_RISK', 'UNKNOWN', 'NOT_APPLICABLE')),
    availability          text not null,
    critical              boolean not null,
    summary               text not null check (char_length(summary) <= 800),
    unique (analysis_id, check_name),
    unique (id, analysis_id)
);
create index verification_results_analysis_idx on public.verification_results (analysis_id);

create table public.evidence (
    id                        bigint generated always as identity primary key,
    analysis_id               uuid not null,
    verification_result_id    bigint not null,
    evidence_key              text not null check (evidence_key ~ '^[A-Za-z0-9_.:-]{1,80}$'),
    claim                     text not null,
    stance                    text not null check (stance in ('SUPPORTS', 'CONTRADICTS', 'NEUTRAL')),
    relevance                 text not null check (relevance in ('DIRECT', 'INDIRECT', 'CONTEXTUAL')),
    quality                   text not null,
    summary                   text not null check (char_length(summary) <= 600),
    source_name               text not null check (char_length(source_name) <= 200),
    citation_url              text check (char_length(citation_url) <= 2048),
    is_fixture                boolean not null default false,
    unique (analysis_id, evidence_key),
    -- composite FK guarantees the evidence row belongs to a result of the SAME analysis
    foreign key (verification_result_id, analysis_id)
        references public.verification_results (id, analysis_id) on delete cascade
);
create index evidence_analysis_idx on public.evidence (analysis_id);
create index evidence_result_idx on public.evidence (verification_result_id);

create table public.user_feedback (
    id                    bigint generated always as identity primary key,
    analysis_id           uuid not null references public.analyses (id) on delete cascade,
    user_id               uuid not null references public.profiles (id) on delete cascade,
    helpful               boolean,
    comment               text check (char_length(comment) <= 1000),
    created_at            timestamptz not null default now(),
    unique (analysis_id, user_id)
);

-- ===================================================================================== PUBLIC REFERENCE DATA
create table public.rent_benchmarks (
    id                    bigint generated always as identity primary key,
    source                text not null,
    geography_type        text not null check (geography_type in ('ZIP', 'CITY', 'METRO')),
    geography             text not null,
    rental_type           text not null check (rental_type in ('ENTIRE_UNIT', 'PRIVATE_ROOM', 'SHARED_ROOM', 'SHORT_TERM_SUBLET')),
    bedrooms              smallint check (bedrooms between 0 and 10),
    statistic             text not null,
    monthly_rent_usd      numeric(10, 2) not null check (monthly_rent_usd > 0),
    period                text not null,
    relevance             text not null check (relevance in ('DIRECT', 'INDIRECT')),
    source_url            text,
    retrieved_at          timestamptz not null,
    constraint rent_benchmarks_unique unique nulls not distinct (source, geography, rental_type, bedrooms, period)
);
create index rent_benchmarks_lookup_idx on public.rent_benchmarks (geography, rental_type, bedrooms);
comment on table public.rent_benchmarks is 'Compact public benchmark snapshot (e.g. HUD SAFMR per ZIP x bedrooms, Zillow ZORI per ZIP). ZORI rows are INDIRECT.';

create table public.knowledge_documents (
    id                    uuid primary key default extensions.gen_random_uuid(),
    source_key            text not null unique check (source_key ~ '^[a-z0-9_]{1,80}$'),
    title                 text not null,
    publisher             text not null,
    url                   text not null,
    accessed_on           date not null,
    verified              boolean not null default false,
    license_note          text,
    created_at            timestamptz not null default now()
);

create table public.knowledge_chunks (
    id                    bigint generated always as identity primary key,
    document_id           uuid not null references public.knowledge_documents (id) on delete cascade,
    chunk_index           integer not null check (chunk_index >= 0),
    content               text not null check (char_length(content) between 1 and 4000),
    -- 384 dims = @cf/baai/bge-small-en-v1.5 (verified on the Cloudflare model page 2026-12-10).
    embedding             extensions.vector(384),
    embedding_model       text,
    unique (document_id, chunk_index),
    constraint embedding_has_model check ((embedding is null) = (embedding_model is null))
);
-- Deliberately NO ANN (HNSW/IVFFlat) index: the guidance corpus is tens to hundreds of chunks, where exact
-- search is fast, has perfect recall and avoids index build/memory cost. Revisit when the corpus or measured
-- retrieval latency justifies it (see docs/DECISION_LOG.md D-12).

-- ===================================================================================== INTERNAL TABLES
create table public.properties_cache (
    id                    bigint generated always as identity primary key,
    source_dataset        text not null,
    parcel_id             text not null,
    normalized_address    text not null,
    record                jsonb not null check (jsonb_typeof(record) = 'object'),
    fetched_at            timestamptz not null default now(),
    expires_at            timestamptz not null default (now() + interval '30 days'),
    unique (source_dataset, parcel_id)
);
create index properties_cache_address_idx on public.properties_cache (normalized_address);
comment on table public.properties_cache is 'Server-side cache of public-record lookups. Not client-readable: aggregated owner names enable enumeration.';

create table public.evaluation_runs (
    id                    uuid primary key default extensions.gen_random_uuid(),
    experiment            text not null check (experiment in ('E1', 'E2', 'E3', 'E4', 'ABLATION')),
    dataset_split         text not null check (dataset_split in ('dev', 'test')),
    dataset_version       text not null,
    config                jsonb not null default '{}'::jsonb,
    git_commit            text,
    started_at            timestamptz not null default now(),
    finished_at           timestamptz,
    metrics               jsonb,
    notes                 text,
    constraint finished_after_start check (finished_at is null or finished_at >= started_at)
);

create table public.api_usage (
    id                    bigint generated always as identity primary key,
    occurred_on           date not null default current_date,
    provider              text not null,
    model                 text,
    analysis_id           uuid references public.analyses (id) on delete set null,
    units                 numeric(14, 3) not null check (units >= 0),
    unit_type             text not null check (unit_type in ('neurons', 'input_tokens', 'output_tokens', 'requests', 'image_units')),
    created_at            timestamptz not null default now()
);
create index api_usage_day_idx on public.api_usage (occurred_on, provider);

create table public.quota_counters (
    quota_day             date not null,
    quota_key             text not null check (quota_key ~ '^[a-z0-9_:.-]{1,120}$'),
    used                  numeric(14, 3) not null default 0 check (used >= 0),
    limit_value           numeric(14, 3) not null check (limit_value >= 0),
    primary key (quota_day, quota_key),
    constraint used_within_limit check (used <= limit_value)
);

create table public.quota_reservations (
    id                    bigint generated always as identity primary key,
    quota_day             date not null,
    quota_key             text not null,
    reserved              numeric(14, 3) not null check (reserved > 0),
    settled               numeric(14, 3) check (settled >= 0),
    created_at            timestamptz not null default now(),
    settled_at            timestamptz,
    foreign key (quota_day, quota_key) references public.quota_counters (quota_day, quota_key) on delete cascade
);

-- ===================================================================================== FUNCTIONS
-- Atomic quota reservation: a single INSERT ... ON CONFLICT DO UPDATE ... WHERE takes a row lock, so concurrent
-- callers serialize on the counter row and can never exceed limit_value. Returns the reservation id, or NULL
-- when the reservation would exceed the limit (caller must then skip the AI call and mark the check UNKNOWN).
create function public.reserve_quota(p_key text, p_amount numeric, p_limit numeric)
returns bigint
language plpgsql
security invoker
set search_path = ''
as $$
declare
    v_ok boolean;
    v_id bigint;
begin
    if p_amount is null or p_amount <= 0 or p_limit is null or p_limit < 0 then
        raise exception 'invalid quota arguments';
    end if;
    if p_amount > p_limit then
        return null;
    end if;
    insert into public.quota_counters as q (quota_day, quota_key, used, limit_value)
    values (current_date, p_key, p_amount, p_limit)
    on conflict (quota_day, quota_key)
        do update set used = q.used + excluded.used
        where q.used + excluded.used <= q.limit_value
    returning true into v_ok;
    if v_ok is null then
        return null;
    end if;
    insert into public.quota_reservations (quota_day, quota_key, reserved)
    values (current_date, p_key, p_amount)
    returning id into v_id;
    return v_id;
end;
$$;

-- Settle a reservation with the actual usage (<= reserved), returning unused units to the counter.
create function public.settle_quota(p_reservation_id bigint, p_actual numeric)
returns void
language plpgsql
security invoker
set search_path = ''
as $$
declare
    r public.quota_reservations%rowtype;
begin
    select * into r from public.quota_reservations where id = p_reservation_id for update;
    if not found or r.settled is not null then
        raise exception 'reservation not found or already settled';
    end if;
    if p_actual < 0 or p_actual > r.reserved then
        raise exception 'actual usage must be between 0 and the reserved amount';
    end if;
    update public.quota_counters
       set used = used - (r.reserved - p_actual)
     where quota_day = r.quota_day and quota_key = r.quota_key;
    update public.quota_reservations set settled = p_actual, settled_at = now() where id = p_reservation_id;
end;
$$;

-- Retention: delete saved reports past expires_at (scheduled server-side).
create function public.purge_expired_analyses()
returns integer
language sql
security invoker
set search_path = ''
as $$
    with d as (delete from public.analyses where expires_at <= now() returning 1)
    select count(*)::integer from d;
$$;

-- Exact (sequential) cosine-distance search over public guidance chunks.
create function public.match_knowledge_chunks(p_query extensions.vector(384), p_match_count integer default 5)
returns table (chunk_id bigint, document_id uuid, content text, distance double precision)
language sql
stable
security invoker
set search_path = ''
as $$
    select c.id, c.document_id, c.content, (c.embedding operator(extensions.<=>) p_query)::double precision
      from public.knowledge_chunks c
     where c.embedding is not null
     order by c.embedding operator(extensions.<=>) p_query
     limit least(greatest(p_match_count, 1), 20);
$$;

-- ===================================================================================== PRIVILEGES
revoke all on all tables in schema public from anon, authenticated;
revoke all on all sequences in schema public from anon, authenticated;
-- Only SubletShield's own functions (a blanket "all functions in schema public" would also alter Supabase platform
-- functions such as public.rls_auto_enable; found while inspecting the hosted project, Phase 2.1).
revoke all on function public.reserve_quota(text, numeric, numeric), public.settle_quota(bigint, numeric),
    public.purge_expired_analyses(), public.match_knowledge_chunks(extensions.vector, integer)
    from public, anon, authenticated;

-- public reference data: read-only
grant select on public.rent_benchmarks, public.knowledge_documents, public.knowledge_chunks to anon, authenticated;
grant execute on function public.match_knowledge_chunks(extensions.vector, integer) to anon, authenticated;

-- private user data: signed-in users only, further restricted by RLS.
-- Reports, results and evidence are WRITTEN ONLY BY THE BACKEND (service_role) so clients cannot forge
-- verdicts, evidence or retention dates (self-review finding M5). Users may read, delete and change consent.
grant select, insert on public.profiles to authenticated;
grant update (display_name, research_consent, research_consent_at) on public.profiles to authenticated;
grant select, delete on public.analyses to authenticated;
grant update (research_use_consent) on public.analyses to authenticated;
grant select, delete on public.verification_results, public.evidence to authenticated;
grant select, insert on public.user_feedback to authenticated;

-- internal: server role only
grant all on all tables in schema public to service_role;
grant usage, select on all sequences in schema public to service_role;
grant execute on function public.reserve_quota(text, numeric, numeric), public.settle_quota(bigint, numeric),
    public.purge_expired_analyses(), public.match_knowledge_chunks(extensions.vector, integer) to service_role;

-- ===================================================================================== ROW LEVEL SECURITY
alter table public.profiles             enable row level security;
alter table public.analyses             enable row level security;
alter table public.verification_results enable row level security;
alter table public.evidence             enable row level security;
alter table public.user_feedback        enable row level security;
alter table public.rent_benchmarks      enable row level security;
alter table public.knowledge_documents  enable row level security;
alter table public.knowledge_chunks     enable row level security;
alter table public.properties_cache     enable row level security;
alter table public.evaluation_runs      enable row level security;
alter table public.api_usage            enable row level security;
alter table public.quota_counters       enable row level security;
alter table public.quota_reservations   enable row level security;

-- profiles: a user sees and edits only their own row
create policy profiles_select_own on public.profiles for select to authenticated using (id = (select auth.uid()));
create policy profiles_insert_own on public.profiles for insert to authenticated with check (id = (select auth.uid()));
create policy profiles_update_own on public.profiles for update to authenticated
    using (id = (select auth.uid())) with check (id = (select auth.uid()));

-- analyses: owner-only
create policy analyses_select_own on public.analyses for select to authenticated using (user_id = (select auth.uid()));
create policy analyses_update_own on public.analyses for update to authenticated
    using (user_id = (select auth.uid()))
    with check (user_id = (select auth.uid())
                and (not research_use_consent
                     or exists (select 1 from public.profiles p where p.id = user_id and p.research_consent)));
create policy analyses_delete_own on public.analyses for delete to authenticated using (user_id = (select auth.uid()));

-- child tables: access derives from ownership of the parent analysis
create policy vr_select_own on public.verification_results for select to authenticated
    using (exists (select 1 from public.analyses a where a.id = analysis_id and a.user_id = (select auth.uid())));
create policy vr_delete_own on public.verification_results for delete to authenticated
    using (exists (select 1 from public.analyses a where a.id = analysis_id and a.user_id = (select auth.uid())));

create policy evidence_select_own on public.evidence for select to authenticated
    using (exists (select 1 from public.analyses a where a.id = analysis_id and a.user_id = (select auth.uid())));
create policy evidence_delete_own on public.evidence for delete to authenticated
    using (exists (select 1 from public.analyses a where a.id = analysis_id and a.user_id = (select auth.uid())));

create policy feedback_select_own on public.user_feedback for select to authenticated using (user_id = (select auth.uid()));
create policy feedback_insert_own on public.user_feedback for insert to authenticated
    with check (user_id = (select auth.uid())
                and exists (select 1 from public.analyses a where a.id = analysis_id and a.user_id = (select auth.uid())));

-- public reference data: readable by everyone; no write policies (writes only via service_role)
create policy rent_benchmarks_read on public.rent_benchmarks for select to anon, authenticated using (true);
create policy knowledge_documents_read on public.knowledge_documents for select to anon, authenticated using (true);
create policy knowledge_chunks_read on public.knowledge_chunks for select to anon, authenticated using (true);

-- internal tables: RLS enabled with NO policies for anon/authenticated (and no grants). service_role is the only
-- intended accessor (on hosted Supabase service_role has BYPASSRLS; the local shim mirrors that).
