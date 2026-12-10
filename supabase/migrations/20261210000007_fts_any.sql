-- Keyword retrieval with OR semantics for natural-language questions (hosted activation finding: websearch_to_tsquery
-- ANDs every term, so questions such as "Is it normal to pay a deposit before viewing an apartment?" matched nothing).
-- plainto_tsquery normalises and removes stop words; '&' is turned into '|'. Ranked with ts_rank_cd (cover density).
create or replace function public.search_knowledge_chunks_any(p_query text, p_match_count integer default 5)
returns table (chunk_id bigint, document_id uuid, content text, rank real)
language sql stable security invoker set search_path = '' as $$
    with q as (
        select pg_catalog.replace(pg_catalog.plainto_tsquery('english', p_query)::text, '&', '|') as t
    )
    select c.id, c.document_id, c.content,
           pg_catalog.ts_rank_cd(c.content_tsv, pg_catalog.to_tsquery('english', q.t)) as rank
      from public.knowledge_chunks c, q
     where q.t <> '' and c.content_tsv operator(pg_catalog.@@) pg_catalog.to_tsquery('english', q.t)
     order by rank desc
     limit least(greatest(p_match_count, 1), 20);
$$;
revoke all on function public.search_knowledge_chunks_any(text, integer) from public, anon, authenticated;
grant execute on function public.search_knowledge_chunks_any(text, integer) to service_role, subletshield_app;
