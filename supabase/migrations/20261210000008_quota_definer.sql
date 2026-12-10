-- Activation review M4 / L4 / L6.
-- M4: the runtime role needed SELECT/INSERT/UPDATE on the quota tables only because the quota functions were
-- SECURITY INVOKER, so a leaked app credential could reset `used` and bypass the daily cap. The three functions the
-- API calls now run as SECURITY DEFINER (owner = migration owner; search_path is already '' and every object is
-- schema-qualified), and the runtime role loses all direct access to the quota tables.
alter function public.reserve_quota(text, numeric, numeric) security definer;
alter function public.settle_quota(bigint, numeric) security definer;
alter function public.record_quota_overage_for_reservation(bigint, numeric) security definer;
revoke all on function public.reserve_quota(text, numeric, numeric), public.settle_quota(bigint, numeric),
    public.record_quota_overage_for_reservation(bigint, numeric) from public, anon, authenticated;
grant execute on function public.reserve_quota(text, numeric, numeric), public.settle_quota(bigint, numeric),
    public.record_quota_overage_for_reservation(bigint, numeric) to service_role, subletshield_app;

revoke all on public.quota_counters, public.quota_reservations from subletshield_app;
drop policy if exists quota_counters_app on public.quota_counters;
drop policy if exists quota_reservations_app on public.quota_reservations;

-- L4: sequence grants only where the runtime role inserts directly (properties_cache, api_usage).
revoke all on all sequences in schema public from subletshield_app;
do $$
declare s text;
begin
    foreach s in array array[pg_get_serial_sequence('public.properties_cache', 'id'),
                             pg_get_serial_sequence('public.api_usage', 'id')] loop
        if s is not null then
            execute format('grant usage, select on sequence %s to subletshield_app', s);
        end if;
    end loop;
end
$$;

-- L6: guidance source links rendered in the UI must be https.
alter table public.knowledge_documents add constraint knowledge_documents_url_https check (url ~ '^https://');
