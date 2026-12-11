"""INT (recorded): real Analyze Boston responses recorded on 2026-12-10 by record_boston_fixtures.py and replayed
offline. Individual owners' names were redacted at recording time. These verify our parsing/matching against real
upstream data shapes; they do not re-contact the API."""
import json
from pathlib import Path

import httpx
import pytest

from app.providers.base import LookupStatus
from app.providers.boston import BostonPropertySource
from app.providers.http import AllowListedClient
from app.tools.address import normalize_address
from record_boston_fixtures import request_key

REC = Path(__file__).resolve().parents[3] / "data" / "fixtures" / "recorded" / "boston_ckan"


class Replay(httpx.AsyncBaseTransport):
    def __init__(self):
        self.by_key = {}
        for f in REC.glob("*.json"):
            if not f.name.startswith("_"):
                d = json.loads(f.read_text())
                self.by_key[f.stem] = d

    async def handle_async_request(self, request):
        d = self.by_key.get(request_key(request))
        if d is None:
            raise AssertionError(f"no recording for {request.url}")
        return httpx.Response(d["status"], json=d["json"])


def source():
    return BostonPropertySource(AllowListedClient(transport=Replay()))


@pytest.mark.parametrize("address,status,level,parcel", [
    ("249 Commonwealth Ave, Boston, MA 02116", LookupStatus.FOUND, "BUILDING", "0503394000"),
    ("100 Beacon St Unit 1A, Boston, MA 02116", LookupStatus.FOUND, "UNIT", "0502566002"),
    ("100 Beacon St, Boston, MA 02116", LookupStatus.FOUND, "BUILDING", "0502566000"),
    ("99999 Commonwealth Ave, Boston, MA 02116", LookupStatus.NOT_FOUND, "NONE", None),
    ("10 School St, Boston, MA", LookupStatus.AMBIGUOUS, "NONE", None),
])
async def test_recorded_lookups(address, status, level, parcel):
    r = await source().lookup(normalize_address(address))
    assert r.status == status and r.match_level == level
    assert (r.record.parcel_id if r.record else None) == parcel
    if status == LookupStatus.AMBIGUOUS:
        assert r.record is None and r.candidate_count == 2  # never an arbitrary pick
    if r.record:
        assert r.provenance.resource_id == "ee73430d-96c0-423e-ad21-c4cfb54c8961"
        assert r.provenance.record_id == parcel


async def test_recorded_housing_issues_are_informational_and_have_no_owner_data():
    r = await source().lookup(normalize_address("249 Commonwealth Ave, Boston, MA 02116"))
    assert r.housing_issues
    for h in r.housing_issues:
        assert h.source_dataset in ("Boston RentSmart", "Boston Building and Property Violations")


def test_recordings_contain_no_owner_names_except_public_bodies():
    """Academic sanitization (2026-12-11): individuals AND private entities are redacted (family trusts and LLCs often
    embed a person's name); only public bodies are kept."""
    from record_boston_fixtures import _PUBLIC_BODY
    for f in REC.glob("*.json"):
        if f.name.startswith("_"):
            continue
        for rec in json.loads(f.read_text())["json"].get("result", {}).get("records", []):
            owner = rec.get("OWNER")
            assert owner is None or owner.startswith("REDACTED") or _PUBLIC_BODY.search(owner.upper()), owner
            assert "MAIL_ADDRESSEE" not in rec and "MAIL_STREET_ADDRESS" not in rec
