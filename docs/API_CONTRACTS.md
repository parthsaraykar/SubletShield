# API Contracts

Machine-readable source of truth: `docs/api/openapi.json` (exported from the FastAPI app by
`backend/export_openapi.py`; `backend/tests/api/test_contract_drift.py` fails if it is stale). Frontend types are
generated from it: `cd frontend && npm run gen:api` → `src/lib/api-types.ts`.

## Endpoints [IMPLEMENTED]

| Method | Path | Purpose | Success | Errors |
|---|---|---|---|---|
| GET | `/health` | liveness | `{"status":"ok"}` | — |
| GET | `/ready` | readiness: config + fixtures load; reports which providers are configured | `ReadyResponse` | — |
| GET | `/api/v1/demo-scenarios` | UI-visible demonstration scenarios | `DemoScenarioInfo[]` | — |
| POST | `/api/v1/analyses` | run an analysis | `AnalysisReport` | 404 unknown_demo_scenario, 413, 422, 429, 500 |

### POST /api/v1/analyses — request
Exactly one of:
```json
{"demo_scenario": "high_risk_payment_scam"}
```
```json
{"listing": {
  "listing_url": "https://…", "address": "…", "zip_code": "02115", "advertised_rent_usd": 2400,
  "rental_type": "ENTIRE_UNIT", "bedrooms": 2, "lease_duration_months": 12,
  "landlord_name": "…", "claimed_role": "OWNER", "messages_text": "…",
  "payment_requests": [{"method": "ZELLE", "purpose": "SECURITY_DEPOSIT", "amount_usd": 500, "requested_before_viewing": true}],
  "listing_has_photos": true, "landlord_contacted": true,
  "verification_steps": {"toured_in_person": false, "owner_confirmed_independently": false}
}}
```
Rules: unknown fields rejected; both or neither → 422; a listing must contain at least one of URL, address,
rent, landlord name, messages, payment requests; URL must pass `validate_listing_url`; limits: address ≤ 200,
messages ≤ 20,000 chars, ≤ 10 payment requests, body ≤ 64 KiB.

### AnalysisReport — key fields
`report_id, created_at, mode (FIXTURE|LIVE), demo_scenario, demonstration_notice, ruleset_version, verdict,
headline, explanation, fired_rules[{id, description, effect}], checks{property, landlord, rent, image,
conversation}, contradictions[], completeness{applicable_checks, determined_checks, score, critical_checks,
critical_checks_unresolved, missing_user_inputs, unavailable_sources}, missing_information[],
questions_for_landlord[], next_actions[], limitations[], citations[], input_summary`.

Each check: `check, claim (computed), status, availability, critical, title, summary, evidence[], indicators[],
missing_information[], limitations[], error, risk_severity (computed), applicable (computed)` plus engine fields
(`matched_record`, `housing_issues`; `claimed_role`, `record_owner_name`, `name_match`, `identity_verified=false`;
`advertised_rent_usd`, `benchmark`, `ratio_to_benchmark`; `search_scope`, `images_checked`, `matches`;
`analyzer`, `signals`).

Guarantees enforced by validators (see `ARCHITECTURE.md` §4): FIXTURE ⇒ exact demonstration notice and all
evidence `is_fixture`; LIVE ⇒ no fixture data anywhere; every `citation_id` resolves; CHECKS_PASSED invariants.

### Error envelope
```json
{"error": {"code": "validation_error", "message": "Some fields are invalid.", "request_id": "3f…",
           "fields": [{"field": "listing.zip_code", "message": "String should match pattern '^\\d{5}$'"}]}}
```
Codes: `validation_error` (422), `unknown_demo_scenario` (404), `not_found` (404), `payload_too_large` (413),
`rate_limited` (429), `bad_request` (400), `internal_error` (500). Submitted values are never echoed.
Every response carries `x-request-id`.

## Versioning
Path-versioned (`/api/v1`). Enum values are contract constants shared with DB CHECK constraints. Ruleset
changes bump `RULESET_VERSION` (reported in every report).
