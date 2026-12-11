"""SW (mocked transport): edge cases of the Boston provider that real recordings do not cover."""
import json

import httpx
import pytest

from app.providers.base import LookupStatus, SourceFailed, SourceUnavailable
from app.providers.boston import ASSESSMENT, RENTSMART, SAM, VIOLATIONS, BostonPropertySource
from app.providers.http import AllowListedClient
from app.tools.address import normalize_address

ROW = {"PID": "0100000000", "CM_ID": None, "GIS_ID": "0100000000", "ST_NUM": "5", "ST_NAME": "EXAMPLE ST",
       "UNIT_NUM": None, "ZIP_CODE": "02115", "LU": "R3", "LU_DESC": "THREE-FAM DWELLING", "OWNER": "X LLC",
       "OWN_OCC": "N", "RES_UNITS": "3"}


def ok(records):
    return httpx.Response(200, json={"success": True, "result": {"records": records}})


def transport(handler):
    return BostonPropertySource(AllowListedClient(transport=httpx.MockTransport(handler), retries=1))


ADDR = normalize_address("5 Example St, Boston, MA 02115")


async def test_duplicate_rows_are_deduplicated():
    def h(req):
        rid = req.url.params["resource_id"]
        return ok([ROW, dict(ROW)] if rid == ASSESSMENT else [])
    r = await transport(h).lookup(ADDR)
    assert r.status == LookupStatus.FOUND and r.candidate_count == 1


async def test_two_buildings_are_ambiguous():
    other = dict(ROW, PID="0200000000", GIS_ID="0200000000", ZIP_CODE="02130")
    r = await transport(lambda req: ok([ROW, other] if req.url.params["resource_id"] == ASSESSMENT else [])).lookup(
        normalize_address("5 Example St, Boston, MA"))
    assert r.status == LookupStatus.AMBIGUOUS and r.record is None


async def test_unit_not_found_falls_back_to_building_match():
    main = dict(ROW, PID="0300000000", CM_ID="0300000000", LU="CM", LU_DESC="CONDO MAIN")
    unit = dict(ROW, PID="0300000002", CM_ID="0300000000", UNIT_NUM="2", LU="CD", LU_DESC="RESIDENTIAL CONDO")
    r = await transport(lambda req: ok([main, unit] if req.url.params["resource_id"] == ASSESSMENT else [])).lookup(
        normalize_address("5 Example St Apt 9, Boston, MA 02115"))
    assert r.match_level == "BUILDING" and r.record.parcel_id == "0300000000"


async def test_sam_fallback_matches_suffix_variant():
    calls = []

    def h(req):
        rid = req.url.params["resource_id"]
        f = json.loads(req.url.params["filters"])
        calls.append((rid, f))
        if rid == ASSESSMENT and "ST_NUM" in f:
            return ok([])
        if rid == SAM:
            return ok([{"street_number": "5", "street_body": "Example", "street_suffix_abbr": "Ter",
                        "zip_code": "02115", "parcel_id": "0400000000"}])
        if rid == ASSESSMENT and f.get("PID") == "0400000000":
            return ok([dict(ROW, PID="0400000000", GIS_ID="0400000000", ST_NAME="EXAMPLE TE")])
        return ok([])
    r = await transport(h).lookup(normalize_address("5 Example Terrace, Boston, MA 02115"))
    assert r.status == LookupStatus.FOUND and r.provenance.match_quality == "SAM_SUFFIX_VARIANT"


async def test_malformed_and_failing_upstream():
    with pytest.raises(SourceFailed):
        await transport(lambda req: httpx.Response(200, text="<html>not json")).lookup(ADDR)
    with pytest.raises(SourceFailed):
        await transport(lambda req: httpx.Response(200, json={"success": False})).lookup(ADDR)
    with pytest.raises(SourceUnavailable):
        await transport(lambda req: httpx.Response(503)).lookup(ADDR)

    def timeout(req):
        raise httpx.ReadTimeout("slow")
    with pytest.raises(SourceUnavailable):
        await transport(timeout).lookup(ADDR)


async def test_unsafe_values_never_reach_the_api():
    seen = []
    src = transport(lambda req: seen.append(req) or ok([]))
    bad = ADDR.model_copy(update={"street_name": "X\"); DROP TABLE", "normalized": "bad"})
    with pytest.raises(SourceFailed):
        await src.lookup(bad)
    assert seen == []


async def test_outside_boston_not_queried():
    seen = []
    r = await transport(lambda req: seen.append(req) or ok([])).lookup(normalize_address("1 Main St, Somerville, MA"))
    assert r.status == LookupStatus.UNSUPPORTED_GEOGRAPHY and seen == []


async def test_housing_issue_queries_do_not_request_owner_fields():
    fields = {}

    def h(req):
        fields[req.url.params["resource_id"]] = req.url.params["fields"]
        return ok([ROW] if req.url.params["resource_id"] == ASSESSMENT else [])
    await transport(h).lookup(ADDR)
    assert "owner" not in fields[RENTSMART].lower() and "contact" not in fields[VIOLATIONS].lower()
    assert "MAIL" not in fields[ASSESSMENT]


async def test_client_refuses_non_allowlisted_hosts():
    c = AllowListedClient(transport=httpx.MockTransport(lambda r: ok([])))
    with pytest.raises(SourceFailed):
        await c.get_json("https://evil.example/x")
    with pytest.raises(SourceFailed):
        await c.get_json("http://data.boston.gov/x")


async def test_p6_street_name_filter_covers_both_casings_used_in_the_dataset():
    """Production sprint P-6: CKAN filters are case-sensitive and the assessment data mixes 'BOYLSTON ST' and
    'Boylston ST' per record; a mixed-case-only record must still be found."""
    seen = []

    def h(req):
        rid = req.url.params["resource_id"]
        f = json.loads(req.url.params["filters"])
        seen.append((rid, f))
        if rid == ASSESSMENT and "ST_NUM" in f:
            names = f["ST_NAME"] if isinstance(f["ST_NAME"], list) else [f["ST_NAME"]]
            return ok([dict(ROW, ST_NAME="Boylston ST", ST_NUM="651")] if "Boylston ST" in names else [])
        return ok([])

    r = await transport(h).lookup(normalize_address("651 Boylston Street, Boston, MA 02115"))
    assert r.status == LookupStatus.FOUND
    first = next(f for rid, f in seen if rid == ASSESSMENT)
    assert first["ST_NAME"] == ["BOYLSTON ST", "Boylston ST"]
    viol = [f for rid, f in seen if rid == VIOLATIONS]
    assert viol and viol[0]["violation_street"] == ["Boylston", "BOYLSTON"]
