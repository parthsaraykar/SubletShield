# Data Source Feasibility (Phase 1)

Evidence: raw probe outputs in `data/manifests/probes/*.json` (each with URL, UTC access timestamp, HTTP status,
latency and a truncated response excerpt), produced by `scripts/probe_data_sources.py` on **2026-12-10**, and
official-documentation findings in `data/manifests/research/2026-12-10_official_docs_findings.md`.
"Metadata verified" = dataset/resource exists (CKAN `package_show`). "Record query verified" = a single-address
lookup returned rows via the API without a bulk download.

## Summary

| Source | Engine | Auth | Metadata verified | Record query verified | Phase 1 use | Phase 2 plan |
|---|---|---|---|---|---|---|
| Boston Property Assessment FY2026 | 1, 2 | none | yes | yes (SQL LIKE) / **no** (exact filter) | probe only | live provider via `datastore_search_sql` |
| Boston RentSmart | 1 (housing conditions only) | none | yes | yes (`q`) | probe only | attach as NEUTRAL housing records |
| Building & Property Violations | 1 (housing conditions only) | none | yes | partial (street-number+ZIP matched wrong street) | probe only | filter by number + street + ZIP |
| SAM addresses | normalization | none | yes | yes (`q`) | probe only | address validation |
| properties.boston.gov | — | web UI | not probed (UI site) | — | **not used** | link only; no scraping |
| HUD SAFMR | 3 | API: bearer token (401 verified); files: none | yes (files HEAD 200) | n/a | none | load FY2027 xlsx snapshot into `rent_benchmarks` (DIRECT for entire units) |
| Zillow ZORI (ZIP) | 3 | none | yes | file parsed (27 Boston ZIPs) | none | INDIRECT index only |
| FTC Rental Listing Scams | 5 (guidance) | none | yes (WebFetch; curl 403) | n/a | cited guidance | RAG corpus |
| MA license lookup (mass.gov) | 2 | — | **blocked (HTTP 403)** | — | manual next action | investigate official API (UNVERIFIED) |
| Google Cloud Vision Web Detection | 4 | GCP project + billing | docs verified | not called | none | only with owner-approved billing |

## 1. Boston Property Assessment (City of Boston Assessing Department)
- **Official source:** https://data.boston.gov/dataset/property-assessment (CKAN package `property-assessment`).
- **Resource:** `ee73430d-96c0-423e-ad21-c4cfb54c8961` — file `fy2026-property-assessment-data_rev.csv`;
  resource last modified 2026-05-22T15:39:06; package metadata modified 2026-05-22T15:38:49. 39 resources in the
  package (prior fiscal years). Update frequency field: not populated in metadata (annual fiscal-year releases
  observed in resource history — inference, not stated).
- **Mechanism:** `GET https://data.boston.gov/api/3/action/datastore_search?resource_id=…` and
  `datastore_search_sql?sql=…`. No authentication.
- **Schema (verified, first 40 of the fields):** `_id, PID, CM_ID, GIS_ID, ST_NUM, ST_ALPHA, ST_NUM2, ST_NAME, UNIT_NUM,
  CITY, ZIP_CODE, BLDG_SEQ, NUM_BLDGS, LUC, LU, LU_DESC, BLDG_TYPE, OWN_OCC, OWNER, MAIL_ADDRESSEE,
  MAIL_STREET_ADDRESS, MAIL_CITY, MAIL_STATE, MAIL_ZIP_CODE, RES_FLOOR, CD_FLOOR, RES_UNITS, COM_UNITS, RC_UNITS,
  LAND_SF, GROSS_AREA, LIVING_AREA, LAND_VALUE, BLDG_VALUE, SFYI_VALUE, TOTAL_VALUE, GROSS_TAX, YR_BUILT,
  YR_REMODEL, STRUCTURE_CLASS, …` (full list in `ckan_schema__property_assessment_latest.json`). Rows: **184,552**.
- **Sample (verified):** `PID 0503394000, ST_NUM 249, ST_NAME "COMMONWEALTH AV", ZIP_CODE 02116, LU_DESC
  "APT 7-30 UNITS", OWN_OCC N`.
- **Quality notes:** street names use uppercase + abbreviated suffix ("AV"); an exact filter on "Commonwealth"
  returned 0 rows (negative finding). ZIP stored with leading zero in this row.
- **Licence:** Open Data Commons PDDL (CKAN `license_title`).
- **Privacy:** contains owner names and mailing addresses (public records). SubletShield displays only the owner
  of the queried parcel and does not expose the cache table to clients.
- **Free usage limits:** none documented in the probed metadata (UNVERIFIED); Phase 2 will cache lookups in
  `properties_cache` and rate-limit outbound calls.
- **Fallback:** source error/unavailable → property check UNKNOWN (never PASSED).

## 2. RentSmart (City of Boston)
- **Source:** https://data.boston.gov/dataset/rentsmart, resource `dc615ff7-2ff3-416a-922b-f0f334f085d0`,
  PDDL, metadata modified 2026-12-09 (frequent updates observed).
- **Schema (verified):** `_id, date, violation_type, description, address, neighborhood, zip_code, parcel, owner,
  year_built, year_remodeled, property_type, latitude, longitude`; **313,321** rows.
- **Key finding:** despite its name, RentSmart is **not rent-price data** — records are code-enforcement and
  housing-complaint/violation events (e.g. "Enforcement Violations — Improper storage trash: res").
- **Use:** housing-condition evidence for Engine 1 only (NEUTRAL; never a fraud indicator). Text query
  `q="249 Commonwealth"` returned 38 matches; Phase 2 should filter by `parcel` from the assessment match.

## 3. Building and Property Violations
- Resource `800a2663-1d6a-46e7-9356-bedb70f5332c` (package `building-and-property-violations1`), PDDL, 17,538 rows.
- Fields include `case_no, status_dttm, status, code, description, violation_stno, violation_street,
  violation_suffix, violation_zip, sam_id, latitude, longitude`.
- **Negative finding:** filters `{violation_stno: 249, violation_zip: 02116}` returned a record on **Newbury St** —
  lookups must include street name (or `sam_id`).

## 4. SAM (Street Address Management) addresses
- Resource `6d6cfc99-6f26-4974-bbb3-17b5dbad49a9` (CSV, datastore active), PDDL. `q="249 Commonwealth"` → 14 matches
  with `sam_address_id, building_id, full_address, street_number, unit, full_street_name, …`.
- **Use (Phase 2):** canonical address validation before assessment lookup.

## 5. HUD Small Area Fair Market Rents
- **Page:** https://www.huduser.gov/portal/datasets/fmr/smallarea/index.html
- **API:** `https://www.huduser.gov/hudapi/public/fmr/...` returned **401** without a token (verified) — requires a
  free HUD USER account token (not requested in Phase 1).
- **Credential-free files (HEAD 200, verified by research agent):** FY2027
  `https://www.huduser.gov/portal/datasets/fmr/fmr2027/FY27_safmrs.xlsx` (4,388,722 bytes, Last-Modified 2026-08-31);
  FY2026 revised and original files at `/fmr2026/`.
- **Semantics:** SAFMRs are ZIP-level by bedroom count (0–4) and are HUD program rent standards (commonly described
  as a 40th-percentile gross rent — from background knowledge, **to be verified against HUD methodology documentation
  in Phase 2**), **not** asking-rent medians. Suitable as a DIRECT comparison only for entire units with known
  bedroom count; unsuitable for private/shared rooms or short-term sublets → UNKNOWN.
- **Plan:** load only Boston ZIP rows into `rent_benchmarks` (≈ 30 ZIPs × 5 bedroom sizes — a few hundred rows).

## 6. Zillow Observed Rent Index (ZORI), ZIP level
- **File:** `https://files.zillowstatic.com/research/public_csvs/zori/Zip_zori_uc_sfrcondomfr_sm_month.csv` — HTTP 200,
  `content-length 10239884`, latest column **2026-10-31**, 27 Boston ZIP rows (e.g. 02115 ≈ $3,245.91; 02215 ≈
  $3,359.37; 02120 ≈ $4,429.96).
- **Semantics:** a smoothed all-unit-size index; not bedroom- or room-specific → **INDIRECT** only (can flag
  extreme differences, never PASS).
- **Licence/terms:** Zillow Research data terms not reviewed in Phase 1 (UNVERIFIED) — must be checked before
  storing or redistributing.

## 7. FTC — Rental Listing Scams
- https://consumer.ftc.gov/articles/rental-listing-scams. `curl` → HTTP 403 (bot protection); WebFetch → 200.
  Verbatim quotes recorded in the research findings file. The page does not mention mailing keys or leases; our
  guidance strings therefore quote only general FTC advice for those signals.
- U.S. federal government work (public domain in the U.S. — general rule; page-specific terms not reviewed).

## 8. Massachusetts license verification
- https://www.mass.gov/info-details/division-of-occupational-licensure-check-a-license → **HTTP 403** to automated
  fetches (WebFetch and curl). Not circumvented. Broker/manager licence checks are a manual next action. A
  possible official licensing API seen in search snippets is UNVERIFIED.

## 9. Google Cloud Vision Web Detection
- Docs: https://docs.cloud.google.com/vision/docs/detecting-web ; pricing https://cloud.google.com/vision/pricing —
  first 1,000 units/month free, then $3.50 per 1,000; setup requires a billing-enabled project.
- **Decision:** not enabled (billing not approved). Image engine returns UNKNOWN with a manual reverse-image-search
  suggestion. Local perceptual-hash duplicate detection (our own corpus) is a possible free alternative but is
  INDIRECT and cannot establish PASSED.

## 10. Listing URLs (Facebook Marketplace, Craigslist, etc.)
- Not fetched in Phase 1. Many platforms prohibit automated access or require login; SubletShield will not bypass
  authentication, robots rules or CAPTCHA. Supported path: screenshots + manually entered fields.

## Blockers / open items
- HUD token (optional — files suffice). Google billing (owner decision). Zillow terms review. mass.gov automated
  access (blocked). Address matching accuracy must be measured on a labelled sample before relying on NOT_FOUND
  warnings.

## HUD SAFMR FY2027: real import (2026-12-10)
- **File:** `data/raw/hud/FY27_safmrs.xlsx`, provided by the owner and downloaded in a browser, because huduser.gov serves an AWS WAF
  challenge to scripts. It is git-ignored: 4,388,722 bytes, SHA-256 `532d862a0a95ebb6ef7ff35a9a12924d2451a5fc985ca57a83fc334f229f0a8a`.
- **Real structure:**
  - one sheet, `SAFMRs`, of 51,872 rows × 18 columns, with the header on row 1;
  - columns `ZIP\nCode`, `HUD Area Code`, `HUD Fair Market Rent Area Name`, then for each of 0–4BR the base `SAFMR\nnBR` plus `90%` and
    `110%` payment-standard columns;
  - ZIPs are strings; 38,601 distinct ZIPs nationally, 10,093 of them appearing in more than one HUD area.
- **Boston ZIPs:**
  - 36 configured ZIPs were found, all in area `METRO14460MM1120` (Boston-Cambridge-Quincy, MA-NH HUD Metro FMR Area), with no duplicate or conflicting rows.
  - Two configured ZIPs, **02146 and 02219, are absent** from HUD's list. Rent checks there correctly return UNKNOWN.
- **Loader:**
  - **Checks:** `ingest_hud_safmr.py` was verified on the real layout and selects base columns only, never the payment standards. It records the area code, the header and the columns used, and the configured ZIPs missing from the source.
  - **Regression test:** uses the exact real header and the real 02115 row (`2920/3010/3600/4290/4730`).
- **Effective date:** **2026-10-01**, verified from the primary Federal Register notice, Docket FR-6553-N-03:
  "Effective Date of FY 2027 FMRs: October 1, 2026, unless HUD receives a valid request for reevaluation". The notice
  also states HUD used 2024 local survey data for Boston-Cambridge-Quincy. Whether a reevaluation changed Boston's
  figures **could not be verified**, because huduser.gov blocks automated access.
- **Loaded:**
  - `data/snapshots/hud_safmr_boston_fy2027.json` (committed; public-domain HUD data).
  - Hosted `rent_benchmarks`: 180 rows, 0 mismatches against the workbook when read back as the runtime role, and idempotent on re-import.
- **Semantics (unchanged):** HUD program gross-rent standards by ZIP and bedroom count; not asking rents. They are used only for
  entire units. Private rooms and shared rooms return UNKNOWN (no compatible benchmark).
