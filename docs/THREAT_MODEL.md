# Threat Model (Phase 1, pre-deployment)

Scope: browser → static frontend → FastAPI backend → (future) Supabase, Workers AI, public data APIs.
Method: STRIDE per trust boundary (see `ARCHITECTURE.md` §6). Status: **M** mitigated in code and tested,
**P** partially mitigated, **O** open (planned). Re-review before any public deployment.

## Assets
Users' pasted conversations and listing details (may contain PII); saved reports; research data; secrets
(service-role key, Cloudflare token); free-tier quota (availability = money); integrity of verdicts (a false
"checks passed" can cost a student their deposit); reputation of named people in reports.

## Threats and mitigations

| ID | Threat | Mitigation | Status | Evidence |
|---|---|---|---|---|
| T-FR1 | **False reassurance**: missing/failed evidence presented as passed | Schema invariants I1–I6; UNKNOWN on every failure; CHECKS_PASSED needs all critical checks PASSED; report-level re-validation | M | `test_schemas.py`, 2,000-combination test, `test_failed_tools_never_pass` |
| T-FR2 | Owner impersonation via names copied from public records | Name match evidences only `ROLE_CONSISTENT_WITH_RECORDS`; landlord PASS requires independent confirmation | M | `test_owner_impersonation_name_match_not_trusted` |
| T-FX | Fixture data leaking into real results / fictional records attached to real addresses | Per-request `demo_scenario`; scenario supplies inputs; request with both → 422; fixture sources refuse foreign addresses; LIVE validator rejects `is_fixture` | M | `test_scenarios_and_isolation.py`, `test_demo_plus_listing_rejected_with_envelope` |
| T-INJ | Prompt injection in pasted messages / screenshots / retrieved docs | Phase 1: no LLM; text only pattern-matched. Phase 2: delimit untrusted content, no tool execution from content, output schema validation, LLM cannot change verdict | M (P1) / O (P2) | `test_prompt_injection_text_is_treated_as_data` |
| T-SSRF | Listing URL used to reach internal services | Phase 1 never fetches; syntactic validation rejects non-http(s), credentials, non-default ports, localhost/internal names, private/reserved IP literals incl. IPv4-mapped IPv6 and numeric forms | P | `test_unsafe_urls_rejected` (25 cases). **Open:** DNS-resolution and per-redirect checks required before any fetcher exists |
| T-DOS1 | Large bodies / slowloris-style chunked bodies | 64 KiB limit on declared and chunked bodies | M | `test_body_size_limit_declared_and_chunked` |
| T-DOS2 | Request flooding / quota drain | Per-IP sliding window on analyses; atomic daily quotas in DB | P | `test_rate_limit…`; in-memory limiter is single-instance and IP-based (shared NATs, spoofable `X-Forwarded-For` unless `trust_forwarded_for` is enabled only behind Render's proxy) |
| T-ID | Cross-user data access | RLS owner policies; child access via parent ownership; column-limited updates; composite FK | M (local) | 26 DB tests incl. anon/cross-user/child-table; **hosted verification open** |
| T-PRIV1 | Sensitive data in logs | Access log records method, path, status, duration, request id only; validation errors list field names, not values | M | `test_validation_errors_do_not_echo_values`; e2e server logs |
| T-PRIV2 | Over-retention of private conversations | Anonymous analyses not stored; saved reports require consent (DB CHECK); `input_summary` excludes messages; 90-day expiry | M (schema) | DB constraint tests |
| T-PRIV3 | PII sent to AI provider | Redaction before inference; provider states no training on customer content | O | Phase 2 |
| T-PRIV4 | Image metadata (GPS/EXIF) | Re-encode images before storage/inference; magic-byte validation | P | `uploads.py` (contract only) |
| T-SEC1 | Secret exposure | No secrets in Phase 1; `.env*` ignored (`.env.example` allowed, verified); service role never in frontend (static build only reads `NEXT_PUBLIC_API_BASE_URL`) | M | `git check-ignore`; build inspection |
| T-XSS | Rendering attacker-controlled text (excerpts, titles) | React escapes text; no `dangerouslySetInnerHTML`; external links `rel="noreferrer noopener"`; API returns strict CSP `default-src 'none'` | M | code review |
| T-CORS | Third-party sites calling the API with user context | Explicit origin allow-list, no credentials, GET/POST only | M | `test_cors_allow_list` |
| T-DEF | Defamation: report reads as accusation against a named person | Verdict text framed as risk assessment; explicit "not an accusation" copy; owner names only for the queried parcel | P | content tests in `test_scenario_expected_outcome` |
| T-SUP | Malicious dependency | Lockfiles committed (`uv.lock`, `package-lock.json`); reviewed new package `cn` (shadcn-maintained, no deps, no install scripts); no packages with install scripts found (`npm query`) | P | M05 log; CI dependency audit open |
| T-ERR | Information disclosure via errors | Generic 500 handler; sanitized provider messages; no stack traces | M | `test_property_source_failures_become_unknown` |

## Residual risks requiring owner decisions
1. Public beta abuse: IP rate limits are weak against distributed abuse; consider Cloudflare Turnstile (free) in
   Phase 2.
2. Hosted Supabase configuration must be verified with real JWTs before storing any user data.
3. Legal review of report language before public launch (named landlords).

## Phase 2 additions (2026-12-10)

| ID | Threat | Mitigation | Status | Evidence |
|---|---|---|---|---|
| T-FR3 | False reassurance via user attestation / regex silence | attestation never PASSED; conversation PASSED needs completed contextual analysis | M | `test_phase2_safety_regressions.py` |
| T-ATTR | Student text attributed to landlord | attributed turns; student turns ignored; uncertain speakers never direct | M | regressions + e2e |
| T-INJ2 | Prompt injection via messages/screenshots | untrusted-data framing, JSON-schema outputs, quote verification, model never sets verdict, no tool execution | P (mocked only) | `test_ai_providers_mocked.py`, explainer tests |
| T-HALL | Hallucinated evidence/explanations | exact-quote checks, extraction values must match reported source text, evidence-id grounding, forbidden phrases, unseen-amount check, template fallback | P (mocked only) | extraction/explainer tests |
| T-PII-AI | PII sent to AI provider | redaction before external text calls; screenshots need explicit consent; metadata stripped | P (regex redaction imperfect; image text not redacted) | `test_redaction.py`, `test_image_sanitization.py` |
| T-QUOTA | Free-tier exhaustion / paid overage | AI off by default; strict quota mode; atomic UTC daily allowance; per-analysis cap; no refund on unknown usage; 429 → stop | M (mocked + DB) | quota tests, `test_quota_day_is_utc` |
| T-UPL | Malicious uploads (bombs, polyglots) | magic bytes, 25 MP cap, verify + full decode, re-encode, per-path size limit | M | upload tests |
| T-SQLI | Injection into public-data queries | structured CKAN filters only; validated values | M | `test_unsafe_values_never_reach_the_api` |
| T-EGRESS | SSRF via outbound HTTP | host allow-list (data.boston.gov, api.cloudflare.com, www.huduser.gov), HTTPS only, no redirects | M | `test_client_refuses_non_allowlisted_hosts` |
| T-DOC | Doctoring saved reports | no client INSERT; no piecemeal evidence deletion | M (local) | DB tests |
| T-SCRAPE | Violating site restrictions | robots.txt check; WAF/403 never bypassed | M | ingestion code + logs |

## Phase 2.1 additions
| ID | Threat | Mitigation | Status | Evidence |
|---|---|---|---|---|
| T-CONSENT | Private text sent to AI without user agreement | per-request consent (default false) enforced in registry; no provider objects without consent | M | audit regression + e2e |
| T-EXPL | Model explanation misleads (contradiction, unsafe advice, invented facts) | deterministic default; constrained selection; dev-only freeform behind setting | M (default) / P (experimental) | explanation tests |
| T-PII-OUT | Identifiers in nested/unanticipated payload fields | recursive sanitiser at the single outbound choke point | P (pattern-based) | outbound privacy tests |
| T-QUOTA2 | Concurrency/cancellation quota leaks | atomic per-analysis reservation, shielded settlement, no retries | M | quota tests |
| T-RLS-ATTR | Server correctness depending on BYPASSRLS | explicit service_role policies | M (local) | verifier dry run |

## Real infrastructure activation additions (2026-12-10)
| ID | Threat | Mitigation | Status | Evidence |
|---|---|---|---|---|
| T-DBPRIV | API compromise exposes the whole database | API connects as `subletshield_app` (no BYPASSRLS, no user-data tables, cannot delete reservations or write knowledge); the admin URL is used only by operator scripts | M (hosted verified) | HOSTED_DATABASE_VERIFICATION.md |
| T-LOG-PII | User addresses or provider identifiers in server logs | httpx/httpcore loggers at WARNING; access log has method, path, status and request id only | M | `test_outbound_request_urls_are_not_logged` |
| T-TEST-CREDS | Tests acting on real hosted infrastructure | `SUBLETSHIELD_IGNORE_DOTENV=1` and credential variables stripped in the test suite and the deterministic Playwright config | M | `test_tests_never_read_real_dotenv` |
| T-DATAURI | Unredacted text smuggled via the image exemption | Exemption only under key `url` and only for a full match of `data:image/(png\|jpeg\|webp);base64,[A-Za-z0-9+/]+={0,2}` | M | `test_sanitizer_data_uri_exemption_is_strict` |
| T-ASSIST | Assistant gives unsafe, ungrounded or manipulated answers | Consent gate; abuse pre-filter; supervisor routing; answers only from retrieved passages; validator (citations, legal wording, reassurance, risk denial, accusation, payment instruction); one retry; excerpt fallback; never changes the verdict | M (heuristic validator) | `test_assistant.py`; real runs |
| T-REASON | Model reasoning trace leaking as the answer | Null content with `finish_reason=length` is treated as a failure, never as the reasoning text | M | `test_real_gpt_oss_shape_null_content_truncated_is_failure_not_reasoning` |
