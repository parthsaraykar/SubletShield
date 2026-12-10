-- Record usage that exceeded a reservation (reported provider usage > reserved estimate). The counter is capped at
-- its limit, which conservatively blocks further AI calls for the rest of the UTC day.
create or replace function public.record_quota_overage(p_key text, p_amount numeric)
returns void language sql security invoker set search_path = '' as $$
    update public.quota_counters
       set used = least(limit_value, used + greatest(p_amount, 0))
     where quota_day = (now() at time zone 'utc')::date and quota_key = p_key;
$$;
revoke all on function public.record_quota_overage(text, numeric) from public, anon, authenticated;
grant execute on function public.record_quota_overage(text, numeric) to service_role;
