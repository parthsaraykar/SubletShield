-- Phase 2.1: charge overage to the reservation's own UTC day (a call reserved before midnight and settled after
-- midnight must not be charged to the next day). Supersedes record_quota_overage (kept for compatibility).
create or replace function public.record_quota_overage_for_reservation(p_reservation_id bigint, p_amount numeric)
returns void language sql security invoker set search_path = '' as $$
    update public.quota_counters q
       set used = least(q.limit_value, q.used + greatest(p_amount, 0))
      from public.quota_reservations r
     where r.id = p_reservation_id and q.quota_day = r.quota_day and q.quota_key = r.quota_key;
$$;
revoke all on function public.record_quota_overage_for_reservation(bigint, numeric) from public, anon, authenticated;
grant execute on function public.record_quota_overage_for_reservation(bigint, numeric) to service_role;
