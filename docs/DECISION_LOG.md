# Decision Log

Format: ID · date · decision · alternatives · rationale · evidence/status.

**D-01 · 2026-12-10 · Monorepo at existing folder; local git only.** Alt: nested folder; split repos.
Rationale: one reviewable unit for contracts, tests, docs. No remote push without owner instruction.

**D-02 · 2026-12-10 · Local DB testing on Postgres.app 16 + pgvector instead of Supabase CLI/Docker.**
Alt: Supabase local stack (Docker, multi-GB images); hosted Supabase now. Rationale: Docker daemon not running,
15 GiB free disk, no credentials in Phase 1. Accepted by reviewer with the requirement to test via non-superuser
roles and to treat hosted verification as a deployment gate.

**D-03 · Deterministic ordered rules for the verdict (no score, no probability).** Alt: LLM verdict; weighted score.
Rationale: transparency, testability, no false precision; a weighted score lets strong areas compensate for a
missing critical check — the exact failure the reviewer flagged. Evidence: 2,000-combination invariant test.

**D-04 · Invariants enforced in Pydantic validators as well as in the risk engine.** Alt: risk engine only.
Rationale: defense in depth; an engine bug cannot silently emit an unsupported PASSED.

**D-05 · Phase 1 orchestration = asyncio; LangGraph deferred to Phase 2.** Alt: LangGraph now. Rationale: no LLM or
tool routing exists yet; adding the dependency would be architectural theatre. Stage functions map 1:1 to nodes.

**D-06 · Landlord check's primary claim = AUTHORIZATION_INDEPENDENTLY_CONFIRMED.** Alt: name match passes.
Rationale: FTC notes scammers copy listings; the FTC's own advice is to check the landlord's ID against records.
Public records can only show consistency, so PASSED needs an independent confirmation (user attestation) and no
contradiction. Consequence: CHECKS_PASSED is deliberately hard to reach.

**D-07 · Criticality: property + landlord always; conversation when applicable.** Alt: all five critical; only
property critical. Rationale: rent/image sources are often unavailable (rooms, no billing); making them critical
would make CHECKS_PASSED unreachable for legitimate sublets, while ignoring the conversation would miss the
strongest scam signals.

**D-08 · NOT_APPLICABLE only by explicit user declaration; completeness denominator = applicable checks.**
Rationale: prevents users (or missing fields) from inflating completeness by omission.

**D-09 · Fixture isolation by explicit per-request `demo_scenario`; scenarios own their inputs.** Alt: global
FIXTURE mode. Rationale: a global mode could attach fictional records to a real address (reviewer correction 2).

**D-10 · LIVE path enabled in Phase 1 with unconfigured sources failing closed; deterministic conversation analysis
runs on real input.** Alt: disable live mode. Rationale: demonstrates fail-closed behaviour end-to-end and provides
genuine value (conversation red flags) without overstating capability; UI labels it "limited preview".

**D-11 · RentSmart reclassified as housing-condition data; ZORI treated as INDIRECT; HUD SAFMR files as the
credential-free DIRECT benchmark for entire units.** Evidence: probes M02.

**D-12 · pgvector exact search, no HNSW.** Rationale: small corpus, perfect recall, free-tier memory; revisit at a
few thousand chunks or p95 > ~100 ms. Reviewer correction 4.

**D-13 · Three data-access classes with explicit REVOKE/GRANT; SECURITY INVOKER functions with empty search_path.**
Rationale: Supabase's permissive defaults; least privilege; tested with mutations.

**D-14 · Static export frontend; e2e against `out/` served statically.** Rationale: Cloudflare Pages free hosting;
reviewer correction 5.

**D-15 · Contract sharing via committed OpenAPI + generated TS + drift test.** Alt: hand-written TS types.
Rationale: one source of truth. Fix applied: `json_schema_serialization_defaults_required=True` so fields that are
always present are non-optional in TS.

**D-16 · Native `<select>`/checkbox instead of Radix Select/Checkbox.** Rationale: mobile-native pickers, simpler
accessibility and testing.

**D-17 · npm cache workaround.** `~/.npm/_cacache` contains 12 root-owned entries (EACCES). Not modified (would need
sudo); installs used `npm_config_cache=<session scratchpad>`. Owner may fix with
`sudo chown -R $(whoami) ~/.npm` at their discretion.

**D-18 · Accepted new dependency `cn` (shadcn's class merger).** Checked: maintainer shadcn, repo shadcn-ui/cn, MIT,
no dependencies, no install scripts.

**D-19 · Guidance attributions limited to verified FTC text.** The FTC page does not mention mailing keys or leases;
those signals quote only general FTC advice ("If you can, look at the property before you sign or pay.").

## Phase 2

**D-20 · User attestation is context, never authorization (external review X1).** PASSED needs INDEPENDENT_VERIFICATION
from a SubletShield-run source; none exists live, so live landlord checks are UNKNOWN. Accepted consequence: live
CHECKS_PASSED is rare.

**D-21 · Conversation PASSED requires rules AND a completed contextual analysis.** Regex silence is not safety.

**D-22 · Speaker attribution with confidence; direct indicators only from HIGH/MEDIUM-confidence landlord turns.**

**D-23 · Geography classification from real ZIP distribution; outside/ambiguous addresses not looked up.**

**D-24 · CKAN structured filters only (no SQL) + explicit field lists.** Alternative `datastore_search_sql` with escaped
literals rejected: structured filters sufficed and remove the injection surface.

**D-25 · Indicator observation basis; LS-2/LS-3 require disjoint bases.**

**D-26 · Respect bot protection.** HUD (AWS WAF), FTC, mass.gov, zillow.com: never bypassed; manual/authored alternatives.

**D-27 · Third-party page text not committed** (reuse terms unreviewed); authored notes with verified quotes for FTC.

**D-28 · Keyword BM25 always on; hybrid (FTS + pgvector, RRF) when configured; exact vector search.**

**D-29 · Fixed LangGraph workflow; no model-driven routing.** Tool-calling provider exists but unused for routing
(no demonstrated benefit).

**D-30 · AI disabled by default; strict quota mode; no refund on unknown usage; UTC quota day.**

**D-31 · Vision via documented deprecated `image` field** (message-image format undocumented).

**D-32 · Extraction drafts require user confirmation; consent before any external AI processing.**

**D-33 · Dev adversarial set before prompt tuning; rule fixes on dev split only; results labelled diagnostic.**

## Phase 2.1

**D-34 · Per-request external-AI consent, default false, enforced in the provider registry.** Alternatives: frontend-only
checkbox (rejected: bypassable); global server switch only (rejected: user did not agree per analysis).

**D-35 · Deterministic explanations are authoritative.** Alternatives compared: (a) free text + validator (rejected for
production — audit showed citation ids ≠ semantic support, lexical checks are only a safety net); (b) constrained
selection of pre-validated deterministic sentences (kept as optional mode; cannot introduce claims); (c) template only
(default). Experimental free text remains for research comparison behind `explanation_mode=experimental_freeform`.

**D-36 · No model-selected tool calling in the production graph.** All verification tools are mandatory and cheap;
the only optional work (extra guidance retrieval) is already driven by detected signals. A model planner would add
cost, latency and a prompt-injection surface without a demonstrated benefit. Native function calling is probed for the
research record (`probe_cloudflare.py`) and remains available for E4 ablations.

**D-37 · Retrieval provider selection** (local BM25 → Postgres FTS → FTS+pgvector RRF) with fallbacks recorded as
limitations; queries are fixed signal-derived strings, so embedding them sends no user content (no consent needed).

**D-38 · Atomic per-analysis quota; inference HTTP retries disabled** so each billable attempt has its own reservation.

**D-39 · Explicit service_role policies** so server operation does not depend on BYPASSRLS (found by verifier dry run).

**D-40 · psycopg is a runtime dependency**; production-only environment verified (65 MB env, ~105 MB RSS).
