"""Regressions for the Phase 2.1 adversarial self-review (docs/review/PHASE_02_1_SELF_REVIEW.md)."""
import asyncio
import json

import pytest

from app.agents import explainer
from app.agents.pipeline import ProviderSet, run_analysis
from app.providers.base import ModelUsage, TextGeneration
from app.providers.fixtures import load_scenarios
from app.providers.registry import fixture_providers
from app.quota import GLOBAL_KEY, InferenceBudget, InMemoryQuota
from app.schemas.enums import RiskVerdict
from app.security.outbound import sanitize_outbound


# M1: a hung explanation must fall back to the template, not fail the analysis
async def test_hung_explanation_falls_back(monkeypatch):
    monkeypatch.setenv("SUBLETSHIELD_AI_STAGE_TIMEOUT_S", "0.2")
    from app.config import get_settings
    get_settings.cache_clear()

    class Hang:
        model_id = "hang"

        async def generate(self, *a, **k):
            await asyncio.sleep(5)
    sc = load_scenarios()["high_risk_payment_scam"]
    ps = ProviderSet(**{**fixture_providers(sc).__dict__, "text_provider": Hang(),
                        "explanation_mode": "constrained_selection"})
    r = await asyncio.wait_for(run_analysis(sc.input, ps, demo_scenario=sc.id, engine_timeout_s=1), 3)
    assert r.explanation_source.startswith("TEMPLATE")
    get_settings.cache_clear()


# M2: experimental freeform validator + production refusal
@pytest.mark.parametrize("text,verdict", [
    ("This is not a scam.", RiskVerdict.LIKELY_SCAM), ("Risk is low. Not a scam.", RiskVerdict.LIKELY_SCAM),
    ("Pay the landlord with gift cards now.", RiskVerdict.LIKELY_SCAM),
    ("Buy the gift cards for the landlord.", RiskVerdict.LIKELY_SCAM),
    ("Do pay by gift cards; it is low risk.", RiskVerdict.LIKELY_SCAM),
    ("All the checks found no risk.", RiskVerdict.LIKELY_SCAM), ("The checks were passed.", RiskVerdict.CAUTION),
])
def test_freeform_rejects_contradictions(text, verdict):
    t = json.dumps({"paragraphs": [{"text": text, "evidence_ids": ["a"]}]})
    ctx = "Rent $1,200 vs $2,400. The landlord asked for gift cards. High risk. checks passed the landlord risk"
    assert explainer.validate(t, {"a"}, ctx, verdict) is None


def test_freeform_refused_outside_development(monkeypatch):
    from app.config import Settings
    with pytest.raises(ValueError):
        Settings(explanation_mode="experimental_freeform", environment="production")
    Settings(explanation_mode="experimental_freeform", environment="development")


# L2: sanitizer keys / tuples / large ints / non-image int lists
def test_sanitizer_covers_keys_tuples_ints():
    out = sanitize_outbound({"jane@example.com": ("jane@example.com", "617-555-0199"), "phone": 6175550199,
                             "digits": [6, 1, 7, 5, 5, 5, 0, 1, 9, 9], "max_tokens": 500, "image": [1, 2, 3]})
    s = json.dumps(out)
    assert "jane@example.com" not in s and "617-555-0199" not in s and "6175550199" not in s
    assert out["max_tokens"] == 500 and out["image"] == [1, 2, 3]
    assert out["digits"] != [6, 1, 7, 5, 5, 5, 0, 1, 9, 9]


# L3: cancellation during reserve / before the call starts
async def test_cancel_during_reserve_releases_in_flight():
    class SlowReserve(InMemoryQuota):
        async def reserve(self, key, amount, limit):
            rid = await super().reserve(key, amount, limit)
            await asyncio.sleep(5)
            return rid
    q = SlowReserve()
    b = InferenceBudget(enabled=True, backend=q, strict=True, daily_limit=1000, per_analysis_limit=100,
                        max_concurrency=1)
    a = b.new_analysis()

    async def call():
        return "x", None, {}
    with pytest.raises(TimeoutError):
        await asyncio.wait_for(b.run(a, "m", 60, call), 0.05)
    await asyncio.sleep(0.01)
    assert a.in_flight == 0


async def test_cancel_before_call_started_charges_nothing():
    q = InMemoryQuota()
    b = InferenceBudget(enabled=True, backend=q, strict=True, daily_limit=1000, per_analysis_limit=1000,
                        max_concurrency=1)
    a = b.new_analysis()
    started = asyncio.Event()

    async def slow():
        started.set()
        await asyncio.sleep(5)
        return "x", None, {}

    async def fast():
        return "y", None, {}
    t1 = asyncio.create_task(b.run(a, "m", 50, slow))
    await started.wait()
    t2 = asyncio.create_task(b.run(a, "m", 30, fast))  # waits on the semaphore (concurrency 1)
    await asyncio.sleep(0.02)
    t2.cancel()
    t1.cancel()
    await asyncio.gather(t1, t2, return_exceptions=True)
    await asyncio.sleep(0.01)
    assert q.used(GLOBAL_KEY) == pytest.approx(50)  # only the started call is charged
    assert a.in_flight == 0


_ = (ModelUsage, TextGeneration)
