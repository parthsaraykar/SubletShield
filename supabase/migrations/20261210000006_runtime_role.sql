-- Least-privilege backend runtime role (Phase 2.1 hosted activation).
-- The public API process connects as subletshield_app, NOT as postgres/service_role:
--   * no superuser, no BYPASSRLS, no role creation;
--   * reads public guidance/benchmarks, uses the quota functions, maintains the property cache;
--   * NO access to user data tables (profiles, analyses, verification_results, evidence, user_feedback) — saved
--     reports are disabled; when enabled they must go through dedicated policies.
-- LOGIN and its password are set outside migrations (backend/setup_runtime_role.py) so no secret lives in git.
do $$
begin
    if not exists (select 1 from pg_roles where rolname = 'subletshield_app') then
        create role subletshield_app nologin noinherit nosuperuser nobypassrls nocreatedb nocreaterole;
    end if;
end
$$;

grant usage on schema public, extensions to subletshield_app;
grant select on public.rent_benchmarks, public.knowledge_documents, public.knowledge_chunks to subletshield_app;
grant select, insert, update on public.quota_counters, public.quota_reservations to subletshield_app;
grant insert on public.api_usage to subletshield_app;
grant select, insert, update, delete on public.properties_cache to subletshield_app;
grant usage, select on all sequences in schema public to subletshield_app;
grant execute on function public.reserve_quota(text, numeric, numeric), public.settle_quota(bigint, numeric),
    public.record_quota_overage_for_reservation(bigint, numeric),
    public.match_knowledge_chunks_v2(extensions.vector, text, text, integer),
    public.search_knowledge_chunks_text(text, integer) to subletshield_app;

create policy rent_benchmarks_app on public.rent_benchmarks for select to subletshield_app using (true);
create policy knowledge_documents_app on public.knowledge_documents for select to subletshield_app using (true);
create policy knowledge_chunks_app on public.knowledge_chunks for select to subletshield_app using (true);
create policy quota_counters_app on public.quota_counters for all to subletshield_app using (true) with check (true);
create policy quota_reservations_app on public.quota_reservations for all to subletshield_app
    using (true) with check (true);
create policy api_usage_app on public.api_usage for insert to subletshield_app with check (true);
create policy properties_cache_app on public.properties_cache for all to subletshield_app using (true) with check (true);

-- Let the migration owner SET ROLE subletshield_app for verification (PG16+: membership with ADMIN alone does not allow
-- SET ROLE). INHERIT FALSE: the owner gains no privileges implicitly. Superusers already pass pg_has_role.
do $$
begin
    if not pg_has_role(current_user, 'subletshield_app', 'SET') then
        execute format('grant subletshield_app to %I with inherit false, set true', current_user);
    end if;
end
$$;
