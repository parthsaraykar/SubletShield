"""Phase 2.1 regressions for the independent external audit of the Phase 2 bundle
(docs/review/PHASE_02_EXTERNAL_CODE_REVIEW.md). Written before the corrections."""
import asyncio
import json

import httpx
import pytest

from app.agents import explainer
from app.quota import GLOBAL_KEY, InferenceBudget, InMemoryQuota
from app.schemas.enums import RiskVerdict


# ---- A1: external AI consent on /api/v1/analyses ----------------------------------------------------
def test_ai_configured_but_no_consent_means_zero_external_requests(monkeypatch, settings):
    from starlette.testclient import TestClient

    import app.providers.registry as reg
    from app.config import get_settings
    from app.main import create_app

    calls = []
    monkeypatch.setenv("SUBLETSHIELD_AI_ENABLED", "true")
    monkeypatch.setenv("SUBLETSHIELD_CLOUDFLARE_ACCOUNT_ID", "acct")
    monkeypatch.setenv("SUBLETSHIELD_CLOUDFLARE_API_TOKEN", "tok")
    monkeypatch.setenv("SUBLETSHIELD_QUOTA_STRICT", "false")
    monkeypatch.setenv("SUBLETSHIELD_EXPLANATION_MODE", "experimental_freeform")
    monkeypatch.setenv("SUBLETSHIELD_ENVIRONMENT", "development")
    get_settings.cache_clear()
    reg.reset_for_tests(transport=httpx.MockTransport(lambda r: calls.append(r) or httpx.Response(
        200, json={"result": {"response": json.dumps({"findings": []})}, "success": True})))
    client = TestClient(create_app(get_settings()))
    body = {"listing": {"messages_text": "Landlord: Hi, the unit is available. Tours on Saturday at noon, and we "
                                         "sign the lease at the office.", "messages_source": "FULL_CONVERSATION"}}
    r = client.post("/api/v1/analyses", json=body)
    assert r.status_code == 200 and calls == []  # consent absent -> nothing sent
    conv = r.json()["checks"]["conversation"]
    assert conv["model_status"] == "NOT_REQUESTED" and "consent" in conv["summary"].lower()
    r2 = client.post("/api/v1/analyses", json={"listing": {**body["listing"], "consent_external_ai": False}})
    assert r2.status_code == 200 and calls == []
    r3 = client.post("/api/v1/analyses", json={"listing": {**body["listing"], "consent_external_ai": True}})
    assert r3.status_code == 200 and len(calls) >= 1  # with consent the (mocked) provider is called
    reg.reset_for_tests()
    get_settings.cache_clear()


# ---- A2: explanation validator accepted unsupported text --------------------------------------------
@pytest.mark.parametrize("text", [
    "You have nothing further to verify. Proceed with the transaction.",
    "The unit has a swimming pool and a signed lease.",
    "The rent is $12 per month.",
])
def test_reviewer_explanations_are_rejected(text):
    t = json.dumps({"paragraphs": [{"text": text, "evidence_ids": ["rent-1"]}]})
    context = "Advertised $1,200/month is 40% of the benchmark $3,000. The rent is far below the benchmark."
    assert explainer.validate(t, {"rent-1"}, context, RiskVerdict.CAUTION) is None


def test_amount_normalisation_is_exact():
    assert explainer._amounts("$1200") != explainer._amounts("$12")
    assert explainer._amounts("$1,200.00") == explainer._amounts("$1200")
    assert explainer._amounts("$120") != explainer._amounts("$1,200")


def test_model_explanations_disabled_by_default():
    from app.config import Settings
    assert Settings().explanation_mode == "template"


# ---- A3: per-analysis quota race -----------------------------------------------------------------------
async def test_concurrent_calls_cannot_oversubscribe_analysis_budget():
    b = InferenceBudget(enabled=True, backend=InMemoryQuota(), strict=True, daily_limit=10_000,
                        per_analysis_limit=100, max_concurrency=4)
    a = b.new_analysis()
    started = []

    async def call():
        started.append(1)
        await asyncio.sleep(0.05)
        return "ok", None, {}

    results = await asyncio.gather(*[b.run(a, "m", 60.0, call) for _ in range(2)], return_exceptions=True)
    ok = [r for r in results if r == "ok"]
    assert len(ok) == 1 and len(started) == 1
    assert a.consumed <= 100 and a.in_flight == 0


async def test_cancelled_call_keeps_reservation():
    q = InMemoryQuota()
    b = InferenceBudget(enabled=True, backend=q, strict=True, daily_limit=10_000, per_analysis_limit=1000,
                        max_concurrency=1)
    a = b.new_analysis()

    async def slow():
        await asyncio.sleep(10)
        return "x", None, {}
    with pytest.raises(asyncio.TimeoutError):
        await asyncio.wait_for(b.run(a, "m", 40.0, slow), 0.05)
    await asyncio.sleep(0.01)
    assert q.used(GLOBAL_KEY) == pytest.approx(40.0) and a.unknown == pytest.approx(40.0) and a.in_flight == 0


def test_review_m5_per_client_daily_ai_allowance_degrades_to_no_model(monkeypatch, settings):
    """Over the per-client daily allowance a consented request still runs, but makes no model call."""
    from starlette.testclient import TestClient

    import app.providers.registry as reg
    from app.config import get_settings
    from app.main import create_app

    calls = []
    for k, v in {"SUBLETSHIELD_AI_ENABLED": "true", "SUBLETSHIELD_CLOUDFLARE_ACCOUNT_ID": "acct",
                 "SUBLETSHIELD_CLOUDFLARE_API_TOKEN": "tok", "SUBLETSHIELD_QUOTA_STRICT": "false",
                 "SUBLETSHIELD_AI_REQUESTS_PER_CLIENT_PER_DAY": "1"}.items():
        monkeypatch.setenv(k, v)
    get_settings.cache_clear()
    reg.reset_for_tests(transport=httpx.MockTransport(lambda r: calls.append(r) or httpx.Response(
        200, json={"result": {"response": json.dumps({"findings": []})}, "success": True})))
    client = TestClient(create_app(get_settings()))
    body = {"listing": {"messages_text": "Landlord: I'm abroad. Buy Apple gift cards and send me the codes.",
                        "messages_source": "LANDLORD_ONLY", "consent_external_ai": True}}
    r1 = client.post("/api/v1/analyses", json=body)
    n_first = len(calls)
    r2 = client.post("/api/v1/analyses", json=body)
    assert r1.status_code == r2.status_code == 200 and n_first >= 1 and len(calls) == n_first
    assert r2.json()["verdict"] == "LIKELY_SCAM"  # deterministic rules unaffected
    assert r2.json()["checks"]["conversation"]["model_status"] == "QUOTA_EXHAUSTED"
    reg.reset_for_tests()
    get_settings.cache_clear()
