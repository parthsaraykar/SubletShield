-- Phase 2 migration. Re-applies explicit privileges for every object it creates (Supabase default privileges
-- would otherwise grant them to anon/authenticated); enforced by test_client_privileges_match_allowlist.

-- 1. Quota day = UTC date (Cloudflare: "All limits reset daily at 00:00 UTC"), independent of server timezone.
create or replace function public.reserve_quota(p_key text, p_amount numeric, p_limit numeric)
returns bigint language plpgsql security invoker set search_path = '' as $$
declare
    v_ok boolean;
    v_id bigint;
    v_day date := (now() at time zone 'utc')::date;
begin
    if p_amount is null or p_amount <= 0 or p_limit is null or p_limit < 0 then
        raise exception 'invalid quota arguments';
    end if;
    if p_amount > p_limit then
        return null;
    end if;
    insert into public.quota_counters as q (quota_day, quota_key, used, limit_value)
    values (v_day, p_key, p_amount, p_limit)
    on conflict (quota_day, quota_key)
        do update set used = q.used + excluded.used
        where q.used + excluded.used <= q.limit_value
    returning true into v_ok;
    if v_ok is null then
        return null;
    end if;
    insert into public.quota_reservations (quota_day, quota_key, reserved) values (v_day, p_key, p_amount)
    returning id into v_id;
    return v_id;
end;
$$;
revoke all on function public.reserve_quota(text, numeric, numeric) from public, anon, authenticated;
grant execute on function public.reserve_quota(text, numeric, numeric) to service_role;

-- 2. Saved reports are immutable as a unit: clients may delete a whole report (cascade) but not individual
--    results/evidence, which could make a stored report misleading.
revoke delete on public.verification_results, public.evidence from authenticated;
drop policy if exists vr_delete_own on public.verification_results;
drop policy if exists evidence_delete_own on public.evidence;

-- 3. Knowledge base provenance and versioning.
alter table public.knowledge_documents
    add column if not exists version text not null default '1',
    add column if not exists content_sha256 text check (content_sha256 ~ '^[0-9a-f]{64}$'),
    add column if not exists publication_date date,
    add column if not exists usage_restrictions text,
    add column if not exists ingestion_method text not null default 'manual'
        check (ingestion_method in ('manual', 'automated', 'authored_summary'));
alter table public.knowledge_chunks
    add column if not exists chunk_sha256 text check (chunk_sha256 ~ '^[0-9a-f]{64}$'),
    add column if not exists embedding_pooling text check (embedding_pooling in ('mean', 'cls')),
    add column if not exists content_tsv tsvector generated always as (to_tsvector('english', content)) stored;
create index if not exists knowledge_chunks_tsv_idx on public.knowledge_chunks using gin (content_tsv);

-- Vector search restricted to ONE embedding model + pooling, so incompatible vectors are never compared.
create or replace function public.match_knowledge_chunks_v2(p_query extensions.vector(384), p_model text,
                                                            p_pooling text, p_match_count integer default 5)
returns table (chunk_id bigint, document_id uuid, content text, distance double precision)
language sql stable security invoker set search_path = '' as $$
    select c.id, c.document_id, c.content, (c.embedding operator(extensions.<=>) p_query)::double precision
      from public.knowledge_chunks c
     where c.embedding is not null and c.embedding_model = p_model and c.embedding_pooling = p_pooling
     order by c.embedding operator(extensions.<=>) p_query
     limit least(greatest(p_match_count, 1), 20);
$$;

-- Keyword retrieval (baseline / hybrid component).
create or replace function public.search_knowledge_chunks_text(p_query text, p_match_count integer default 5)
returns table (chunk_id bigint, document_id uuid, content text, rank real)
language sql stable security invoker set search_path = '' as $$
    select c.id, c.document_id, c.content,
           ts_rank(c.content_tsv, pg_catalog.websearch_to_tsquery('english', p_query)) as rank
      from public.knowledge_chunks c
     where c.content_tsv operator(pg_catalog.@@) pg_catalog.websearch_to_tsquery('english', p_query)
     order by rank desc
     limit least(greatest(p_match_count, 1), 20);
$$;
revoke all on function public.match_knowledge_chunks_v2(extensions.vector, text, text, integer),
    public.search_knowledge_chunks_text(text, integer) from public;
grant execute on function public.match_knowledge_chunks_v2(extensions.vector, text, text, integer),
    public.search_knowledge_chunks_text(text, integer) to anon, authenticated, service_role;
