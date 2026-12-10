"""INT (live): contacts data.boston.gov. Opt-in: SUBLETSHIELD_LIVE_TESTS=1 uv run pytest tests/integration -m live"""
import os

import pytest

from app.providers.base import LookupStatus
from app.providers.boston import BostonPropertySource
from app.tools.address import normalize_address

pytestmark = [pytest.mark.live,
              pytest.mark.skipif(os.environ.get("SUBLETSHIELD_LIVE_TESTS") != "1", reason="live tests are opt-in")]


async def test_live_apartment_building():
    r = await BostonPropertySource().lookup(normalize_address("249 Commonwealth Ave, Boston, MA 02116"))
    assert r.status == LookupStatus.FOUND and r.record.parcel_id == "0503394000"


async def test_live_ambiguous_without_zip():
    r = await BostonPropertySource().lookup(normalize_address("10 School St, Boston, MA"))
    assert r.status == LookupStatus.AMBIGUOUS


async def test_live_outside_boston_not_queried():
    r = await BostonPropertySource().lookup(normalize_address("100 Cambridge St, Cambridge, MA 02141"))
    assert r.status == LookupStatus.UNSUPPORTED_GEOGRAPHY
