-- Conservative rolling 24-hour usage guard (2026-12-11).
-- Workers AI documents a 00:00 UTC reset, but enforcement has been observed to refuse requests (HTTP 429, code 4006)
-- while the UTC day's usage was below 10,000 neurons, consistent with a ~24 h window (cloudflare/cloudflare-docs
-- issue #34137; our own 2026-12-11 dashboard: today ~3,020, last 24 h ~10,551). The UTC-day cap (reserve_quota) stays
-- authoritative; this read-only function lets the API also stay below a rolling limit. Settled values are used
-- (reserved amounts for calls still in flight).
create or replace function public.quota_rolling_24h(p_key text)
returns numeric
language sql
stable
security definer
set search_path = ''
as $$
    select coalesce(sum(coalesce(r.settled, r.reserved)), 0)
    from public.quota_reservations r
    where r.quota_key = p_key and r.created_at > now() - interval '24 hours'
$$;
revoke all on function public.quota_rolling_24h(text) from public, anon, authenticated;
grant execute on function public.quota_rolling_24h(text) to service_role, subletshield_app;
