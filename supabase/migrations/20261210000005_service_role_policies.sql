-- Phase 2.1: explicit server-role policies on internal/reference tables, so server-side operation does not depend
-- on service_role having BYPASSRLS (found while verifying the hosted-DB checker against a role without it).
-- Client roles (anon/authenticated) still have NO grants on internal tables.
create policy quota_counters_service on public.quota_counters for all to service_role using (true) with check (true);
create policy quota_reservations_service on public.quota_reservations for all to service_role using (true) with check (true);
create policy api_usage_service on public.api_usage for all to service_role using (true) with check (true);
create policy properties_cache_service on public.properties_cache for all to service_role using (true) with check (true);
create policy evaluation_runs_service on public.evaluation_runs for all to service_role using (true) with check (true);
create policy knowledge_documents_service on public.knowledge_documents for all to service_role using (true) with check (true);
create policy knowledge_chunks_service on public.knowledge_chunks for all to service_role using (true) with check (true);
create policy rent_benchmarks_service on public.rent_benchmarks for all to service_role using (true) with check (true);
create policy analyses_service on public.analyses for all to service_role using (true) with check (true);
create policy verification_results_service on public.verification_results for all to service_role using (true) with check (true);
create policy evidence_service on public.evidence for all to service_role using (true) with check (true);
