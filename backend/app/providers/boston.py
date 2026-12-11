"""Live City of Boston public-records provider (Analyze Boston CKAN datastore API).

Datasets (resource IDs verified by probes on 2026-12-10; see docs/LIVE_DATA_INTEGRATION.md):
  * Property Assessment FY2026  ee73430d-96c0-423e-ad21-c4cfb54c8961
  * SAM addresses               6d6cfc99-6f26-4974-bbb3-17b5dbad49a9
  * RentSmart                   dc615ff7-2ff3-416a-922b-f0f334f085d0  (housing conditions, NOT rents)
  * Building & Property Viol.   800a2663-1d6a-46e7-9356-bedb70f5332c

Query safety: only `datastore_search` with JSON `filters` (exact structured matches) and an explicit `fields`
list — no SQL, so user input is never interpolated into a query. Filter values are validated against strict
patterns before use. Owner mailing addresses are never requested.

Matching algorithm
  1. Assessment exact filter {ST_NUM, ST_NAME, ZIP_CODE} using the normalized assessment-style street name.
  2. If no rows: SAM lookup {street_number, zip_code}; keep SAM rows whose street body + suffix match ours
     (suffix variants such as "Ave"/"AV" reconciled); collect their parcel ids; assessment filter by PID.
  3. Group rows into buildings (CM_ID for condos, else PID). >1 building -> AMBIGUOUS (never pick the first).
  4. Within the building: if a unit was given and a unit row (UNIT_NUM) matches -> UNIT match with that row;
     otherwise the building row (condo main, or the single parcel) -> BUILDING match.
  5. Housing-condition records: RentSmart filtered by parcel; violations filtered by number + street + ZIP.
"""
from __future__ import annotations

import json
import re
import time
from datetime import UTC, datetime

from app.providers.base import LookupStatus, PropertyLookup, SourceFailed
from app.providers.http import AllowListedClient
from app.schemas.checks import HousingIssue, PropertyRecord, Provenance
from app.schemas.evidence import Citation
from app.schemas.listing import NormalizedAddress

CKAN = "https://data.boston.gov/api/3/action/datastore_search"
ASSESSMENT = "ee73430d-96c0-423e-ad21-c4cfb54c8961"
SAM = "6d6cfc99-6f26-4974-bbb3-17b5dbad49a9"
RENTSMART = "dc615ff7-2ff3-416a-922b-f0f334f085d0"
VIOLATIONS = "800a2663-1d6a-46e7-9356-bedb70f5332c"
ASSESSMENT_FIELDS = "PID,CM_ID,GIS_ID,ST_NUM,ST_NAME,UNIT_NUM,ZIP_CODE,LU,LU_DESC,OWNER,OWN_OCC,RES_UNITS"
SAM_FIELDS = "sam_address_id,street_number,street_body,street_suffix_abbr,unit,zip_code,parcel_id"
CITATION = Citation(id="boston_property_assessment_fy2026", title="Property Assessment (FY2026)",
                    publisher="City of Boston Assessing Department via Analyze Boston",
                    url="https://data.boston.gov/dataset/property-assessment", accessed=None)
_SAFE_NUM = re.compile(r"^\d{1,6}[A-Z]?(?:-\d{1,6}[A-Z]?)?$")
_SAFE_NAME = re.compile(r"^[A-Z0-9 '.-]{1,60}$")
_SAFE_ZIP = re.compile(r"^\d{5}$")
_SAFE_PID = re.compile(r"^\d{10}$")
_SUFFIX_EQUIV = {"AVE": "AV", "BLVD": "BL", "TER": "TE", "LN": "LA", "CIR": "CI", "PKWY": "PW", "HWY": "HW",
                 "WAY": "WY", "PARK": "PK", "PLACE": "PL", "ROAD": "RD", "STREET": "ST", "COURT": "CT",
                 "SQUARE": "SQ", "DRIVE": "DR", "ROW": "RO", "WHARF": "WH"}
CACHE_TTL_S = 6 * 3600
CACHE_MAX = 500


class BostonPropertySource:
    name = "boston:analyze-boston-ckan"

    def __init__(self, client: AllowListedClient | None = None, max_rows: int = 200):
        self.client = client or AllowListedClient(timeout_s=10.0, retries=1)
        self.max_rows = max_rows
        self._cache: dict[str, tuple[float, PropertyLookup]] = {}

    # -- helpers -------------------------------------------------------------------------------------
    async def _search(self, resource: str, filters: dict, fields: str, limit: int, sort: str | None = None
                      ) -> list[dict]:
        return (await self._search_page(resource, filters, fields, limit, sort))[0]

    async def _search_page(self, resource: str, filters: dict, fields: str, limit: int, sort: str | None = None
                           ) -> tuple[list[dict], bool]:
        """Returns (records, truncated) — truncated when CKAN reports more matches than were returned."""
        params = {"resource_id": resource, "filters": json.dumps(filters), "fields": fields, "limit": limit}
        if sort:
            params["sort"] = sort
        data = await self.client.get_json(CKAN, params)
        if not isinstance(data, dict) or not data.get("success") or not isinstance(data.get("result"), dict):
            raise SourceFailed("unexpected CKAN response shape")
        records = data["result"].get("records")
        if not isinstance(records, list):
            raise SourceFailed("unexpected CKAN records")
        total = data["result"].get("total")
        truncated = isinstance(total, int) and total > len(records)
        return [r for r in records if isinstance(r, dict)], truncated

    @staticmethod
    def _validate(addr: NormalizedAddress) -> None:
        if not (addr.street_number and _SAFE_NUM.match(addr.street_number)):
            raise SourceFailed("invalid street number")
        if not (addr.street_name and _SAFE_NAME.match(addr.street_name)):
            raise SourceFailed("invalid street name")
        if addr.zip_code and not _SAFE_ZIP.match(addr.zip_code):
            raise SourceFailed("invalid ZIP")

    @staticmethod
    def _body_suffix(street: str) -> tuple[str, str | None]:
        parts = street.split()
        if len(parts) >= 2 and len(parts[-1]) <= 4:
            return " ".join(parts[:-1]), parts[-1]
        return street, None

    @classmethod
    def _name_variants(cls, street: str) -> list[str]:
        """Production sprint P-6: the assessment dataset mixes casings PER RECORD ("BOYLSTON ST" 136 rows, "Boylston ST"
        688 rows; "COMMONWEALTH AV" 4,820, "Commonwealth AV" 0; measured 2026-12-11) and CKAN filters are
        case-sensitive, so an upper-case-only filter silently missed most records. Both spellings are sent as one OR
        filter (CKAN accepts a list of values)."""
        body, suffix = cls._body_suffix(street)
        mixed = f"{body.title()} {suffix}" if suffix else body.title()
        return list(dict.fromkeys([street.upper(), mixed]))

    # -- main ----------------------------------------------------------------------------------------
    async def lookup(self, address: NormalizedAddress) -> PropertyLookup:
        if address.geography != "BOSTON":
            return PropertyLookup(status=LookupStatus.UNSUPPORTED_GEOGRAPHY, source_name=CITATION.publisher)
        self._validate(address)
        key = address.normalized
        hit = self._cache.get(key)
        if hit and time.monotonic() - hit[0] < CACHE_TTL_S:
            return hit[1]
        result = await self._lookup(address)
        if len(self._cache) >= CACHE_MAX:
            self._cache.pop(next(iter(self._cache)))
        self._cache[key] = (time.monotonic(), result)
        return result

    async def _lookup(self, address: NormalizedAddress) -> PropertyLookup:
        retrieved = datetime.now(UTC).isoformat(timespec="seconds")
        filters: dict = {"ST_NUM": address.street_number, "ST_NAME": self._name_variants(address.street_name or "")}
        if address.zip_code:
            filters["ZIP_CODE"] = address.zip_code
        rows, truncated = await self._search_page(ASSESSMENT, filters, ASSESSMENT_FIELDS, self.max_rows)
        if truncated:  # more matches than one page: never pick from a partial view (review M10)
            return PropertyLookup(status=LookupStatus.AMBIGUOUS, source_name=CITATION.publisher, citation=CITATION,
                                  candidate_count=2, provenance=self._prov(None, retrieved, "TRUNCATED_RESULT_PAGE"))
        quality = "EXACT_NORMALIZED"
        if not rows and address.zip_code:
            rows, quality = await self._sam_fallback(address), "SAM_SUFFIX_VARIANT"
        rows = list({r.get("PID"): r for r in rows if r.get("PID")}.values())  # de-duplicate
        if not rows:
            return PropertyLookup(status=LookupStatus.NOT_FOUND, source_name=CITATION.publisher, citation=CITATION,
                                  provenance=self._prov(None, retrieved, quality))

        buildings: dict[str, list[dict]] = {}
        for r in rows:
            buildings.setdefault(r.get("CM_ID") or r.get("GIS_ID") or r["PID"], []).append(r)
        zips = {r.get("ZIP_CODE") for r in rows}
        if len(buildings) > 1:
            return PropertyLookup(status=LookupStatus.AMBIGUOUS, source_name=CITATION.publisher, citation=CITATION,
                                  candidate_count=len(buildings),
                                  provenance=self._prov(None, retrieved, f"{quality}; {len(zips)} ZIP(s)"))
        group = next(iter(buildings.values()))
        unit_row = None
        if address.unit:
            unit_row = next((r for r in group if (r.get("UNIT_NUM") or "").upper() == address.unit), None)
        main = next((r for r in group if r.get("LU") == "CM"), None) or next(
            (r for r in group if not r.get("UNIT_NUM")), None) or group[0]
        row = unit_row or main
        record = PropertyRecord(
            parcel_id=row["PID"], address=f"{row.get('ST_NUM', '')} {row.get('ST_NAME', '')}".strip(),
            zip_code=row.get("ZIP_CODE"), land_use=row.get("LU_DESC"),
            residential_units=_int(row.get("RES_UNITS")), owner_name=row.get("OWNER"),
            owner_occupied=(row.get("OWN_OCC") == "Y") if row.get("OWN_OCC") in ("Y", "N") else None,
            source_dataset="Boston Property Assessment FY2026")
        building_pid = (main or row).get("GIS_ID") or (main or row)["PID"]
        issues = await self._housing_issues(building_pid, address)
        return PropertyLookup(
            status=LookupStatus.FOUND, record=record, housing_issues=issues, source_name=CITATION.publisher,
            citation=CITATION, match_level="UNIT" if unit_row else "BUILDING", candidate_count=1,
            provenance=self._prov(row["PID"], retrieved, quality))

    async def _sam_fallback(self, address: NormalizedAddress) -> list[dict]:
        sam = await self._search(SAM, {"street_number": address.street_number, "zip_code": address.zip_code},
                                 SAM_FIELDS, 100)
        body, suffix = self._body_suffix(address.street_name or "")
        pids = set()
        for s in sam:
            sb = (s.get("street_body") or "").upper()
            ss = (s.get("street_suffix_abbr") or "").upper()
            ss = _SUFFIX_EQUIV.get(ss, ss)
            if sb == body and (suffix is None or ss == suffix):
                pid = s.get("parcel_id") or ""
                if _SAFE_PID.match(pid):
                    pids.add(pid)
        rows: list[dict] = []
        for pid in sorted(pids)[:5]:
            rows += await self._search(ASSESSMENT, {"PID": pid}, ASSESSMENT_FIELDS, 50)
            rows += await self._search(ASSESSMENT, {"CM_ID": pid}, ASSESSMENT_FIELDS, self.max_rows)
        return rows

    async def _housing_issues(self, parcel: str, address: NormalizedAddress) -> list[HousingIssue]:
        issues: list[HousingIssue] = []
        if _SAFE_PID.match(parcel or ""):
            for r in await self._search(RENTSMART, {"parcel": parcel}, "date,violation_type,description", 10,
                                        sort="date desc"):
                issues.append(HousingIssue(date=(r.get("date") or "")[:10] or None,
                                           category=f"RentSmart: {r.get('violation_type') or 'record'}",
                                           description=(r.get("description") or "")[:300],
                                           source_dataset="Boston RentSmart"))
        body, suffix = self._body_suffix(address.street_name or "")
        if address.zip_code:
            vfilters = {"violation_stno": address.street_number,
                        "violation_street": list(dict.fromkeys([body.title(), body.upper()])),
                        "violation_zip": address.zip_code}
            for r in await self._search(VIOLATIONS, vfilters,
                                        "status_dttm,status,description,violation_suffix", 10, sort="status_dttm desc"):
                vs = (r.get("violation_suffix") or "").upper()
                if suffix and vs and _SUFFIX_EQUIV.get(vs, vs) != suffix:
                    continue  # same number + body but a different street type
                issues.append(HousingIssue(date=(r.get("status_dttm") or "")[:10] or None,
                                           category="Building/property violation",
                                           description=(r.get("description") or "")[:300], status=r.get("status"),
                                           source_dataset="Boston Building and Property Violations"))
        return issues

    @staticmethod
    def _prov(record_id: str | None, retrieved: str, quality: str) -> Provenance:
        return Provenance(source_organization="City of Boston (Analyze Boston)", dataset_id="property-assessment",
                          resource_id=ASSESSMENT, source_url=CITATION.url or "", record_id=record_id,
                          source_date="FY2026 (resource last modified 2026-05-22)", retrieved_at=retrieved,
                          match_quality=quality,
                          limitations=["Assessment records reflect ownership as of the fiscal-year snapshot and may "
                                       "be outdated."])


def _int(v) -> int | None:
    try:
        return int(float(v)) if v not in (None, "") else None
    except (TypeError, ValueError):
        return None
