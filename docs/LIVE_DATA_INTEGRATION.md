# Live Data Integration (Phase 2)

Status legend: **VERIFIED REAL** (real calls succeeded and are logged) · **RECORDED** (real responses captured,
replayed offline in tests) · **MOCKED** · **BLOCKED**.

## 1. City of Boston records — VERIFIED REAL
Provider: `backend/app/providers/boston.py` (`BostonPropertySource`), enabled by default
(`SUBLETSHIELD_BOSTON_DATA_ENABLED=true`; tests force it off).

| Dataset | Resource id (verified 2026-12-10) | Used for |
|---|---|---|
| Property Assessment FY2026 | `ee73430d-96c0-423e-ad21-c4cfb54c8961` | parcel existence, land use, units, owner (consistency only) |
| SAM addresses | `6d6cfc99-6f26-4974-bbb3-17b5dbad49a9` | suffix-variant fallback → parcel ids |
| RentSmart | `dc615ff7-2ff3-416a-922b-f0f334f085d0` | housing-condition records (informational) |
| Building & Property Violations | `800a2663-1d6a-46e7-9356-bedb70f5332c` | housing-condition records (informational) |

**Query safety.** Only `datastore_search` with JSON `filters` (exact structured matches) and explicit `fields` lists:
no SQL, so user input is never interpolated into a query. Inputs are validated against strict patterns first
(`_SAFE_NUM`, `_SAFE_NAME`, `_SAFE_ZIP`, `_SAFE_PID`). Owner mailing-address columns are never requested.
Outbound requests go through `AllowListedClient` (HTTPS + host allow-list, 10 s timeout, 1 retry on 5xx/timeouts,
5 MB response cap, concurrency 4). TTL cache 6 h / 500 addresses (in-process).

**Matching algorithm.** (1) exact filter `{ST_NUM, ST_NAME, ZIP_CODE}` using the assessment-style normalized
street name (verified format, e.g. `COMMONWEALTH AV`, `ADAMS TE`); (2) if no rows, SAM `{street_number, zip_code}`
with street body + suffix reconciliation, then assessment by parcel; (3) group rows by building (`CM_ID` for
condos, else `GIS_ID`/`PID`) — **more than one building ⇒ AMBIGUOUS** (never the first row); (4) unit row if the
unit matches (`UNIT`), otherwise the condo-main/building row (`BUILDING`); (5) RentSmart by parcel, violations by
number + street + ZIP with suffix check (Phase 1 found number+ZIP alone matched a different street).

**Real results** (`data/fixtures/recorded/boston_ckan/_summary.json`, recorded 2026-12-10; individual owner names
redacted at recording time):

| Address | Status | Match | Parcel |
|---|---|---|---|
| 249 Commonwealth Ave, Boston, MA 02116 | FOUND | BUILDING | 0503394000 (APT 7-30 UNITS, 10 housing records) |
| 100 Beacon St Unit 1A, Boston, MA 02116 | FOUND | UNIT | 0502566002 (RESIDENTIAL CONDO) |
| 100 Beacon St, Boston, MA 02116 | FOUND | BUILDING | 0502566000 (CONDO MAIN) |
| 99999 Commonwealth Ave, Boston, MA 02116 | NOT_FOUND | — | — |
| 10 School St, Boston, MA (no ZIP) | AMBIGUOUS (2 buildings) | — | — |
| 1 City Hall Sq, Boston, MA 02201 | NOT_FOUND (naming differs; negative finding) | — | — |

Opt-in live tests (`SUBLETSHIELD_LIVE_TESTS=1`): 3/3 passed against data.boston.gov on 2026-12-10. A full live
end-to-end analysis (real records + fictional messages) is logged in
`docs/review/phase_02_logs/live_end_to_end_boston.log` (2.19 s total; property lookup 628 ms).

**Boston ZIP classification** derived from the real assessment ZIP distribution
(`data/manifests/probes/ckan_assessment_zip_distribution.json`, 38 ZIPs + 4 null): 28 Boston ZIPs; 10 "shared"
ZIPs with only a handful of Boston parcels (e.g. 02467, 02445/02446) require the municipality.

## 2. HUD Small Area FMR — BLOCKED (automated download), loader implemented
`curl` of `https://www.huduser.gov/portal/datasets/fmr/fmr2027/FY27_safmrs.xlsx` on 2026-12-10 returned
**HTTP 202, `x-amzn-waf-action: challenge`, 0 bytes** (3 attempts). Phase 1's HEAD 200 no longer holds for
automated clients. SubletShield does not bypass WAF challenges. Options: (a) owner downloads the file in a browser
and runs `ingest_hud_safmr.py`; (b) a free HUD USER API token (response schema not yet verified).
Loader: pattern-based header detection that fails loudly on unexpected layouts; base SAFMR columns only (payment
standards excluded); Boston ZIPs only; multi-area ZIPs with differing values flagged and refused; SHA-256,
source URL, fiscal year and an explicitly supplied effective date recorded. **Tested only on synthetic workbooks**;
real column names are unverified until the file is ingested.

## 3. Zillow ZORI — not integrated
The CSV remains downloadable, but zillow.com research/terms pages return HTTP 403 to automated reads, so the terms
of use could not be verified. No Zillow data is committed or used.

## 4. Cloudflare Workers AI — BLOCKED (credentials)
Implemented against the verified docs; all tests are MOCKED. See `MODEL_BENCHMARKS.md`.

## 5. Image reverse search — BLOCKED (billing decision)
Google Vision Web Detection not enabled. The image provider interface now takes image bytes; the check returns
UNKNOWN with manual reverse-search instructions.
