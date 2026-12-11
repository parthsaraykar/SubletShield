"""Provider-quota limitation (docs/QUOTA_INVESTIGATION.md): HTTP 429 refusals settle at zero; a conservative rolling
24 h guard sits below the provider allocation while the UTC-day cap stays authoritative."""

import httpx
import pytest

from app.providers.base import ProviderRefused, QuotaExhausted
from app.providers.cloudflare import CloudflareClient
from app.providers.http import AllowListedClient
from app.quota import GLOBAL_KEY, InferenceBudget, InMemoryQuota


def budget(q, rolling=None, strict=True):
    return InferenceBudget(enabled=True, backend=q, strict=strict, daily_limit=8000, per_analysis_limit=1500,
                           max_concurrency=2, rolling_limit=rolling)


async def ok(amount=10.0):
    async def call():
        return "r", amount, {}
    return call


async def test_cloudflare_429_raises_provider_refused():
    def h(req):
        return httpx.Response(429, json={"success": False, "errors": [{"code": 4006, "message": "daily free allocation"}]})

    c = CloudflareClient("a", "t", AllowListedClient(transport=httpx.MockTransport(h), retries=0, retry_on_429=False))
    with pytest.raises(ProviderRefused):
        await c.run("@cf/openai/gpt-oss-20b", {"messages": []})


async def test_provider_refusal_settles_at_zero_and_is_still_quota_exhausted():
    q = InMemoryQuota()
    b = budget(q)

    async def refused():
        raise ProviderRefused()

    with pytest.raises(QuotaExhausted):
        await b.run(b.new_analysis(), "m", 120.0, refused)
    assert q.used(GLOBAL_KEY) == 0.0 and await q.rolling_usage(GLOBAL_KEY) == 0.0


async def test_other_failures_still_keep_the_full_reservation():
    q = InMemoryQuota()
    b = budget(q)

    async def timeout():
        raise TimeoutError()

    with pytest.raises(TimeoutError):
        await b.run(b.new_analysis(), "m", 120.0, timeout)
    assert q.used(GLOBAL_KEY) == 120.0  # unknown usage is never refunded


async def test_rolling_guard_refuses_before_any_reservation():
    q = InMemoryQuota()
    b = budget(q, rolling=100)
    await b.run(b.new_analysis(), "m", 90.0, await ok(90.0))
    with pytest.raises(QuotaExhausted):
        await b.run(b.new_analysis(), "m", 20.0, await ok(20.0))
    assert q.used(GLOBAL_KEY) == 90.0


async def test_rolling_check_failure_fails_closed_in_strict_mode():
    class Broken(InMemoryQuota):
        async def rolling_usage(self, key):
            raise RuntimeError("db down")

    b = budget(Broken(), rolling=9000)
    with pytest.raises(QuotaExhausted):
        await b.run(b.new_analysis(), "m", 10.0, await ok())
