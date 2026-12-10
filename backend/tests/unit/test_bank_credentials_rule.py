"""Ruleset p2.2: a landlord asking for online-banking credentials is a direct scam indicator (dev eval finding d-s3).
Attribution and context still apply: a student's question or a landlord's warning must not trigger it."""

import pytest

from app.agents.pipeline import extract
from app.schemas.listing import ListingInput
from app.tools.engines import conversation
from app.tools.engines.common import EngineContext


async def signals(text, source="FULL_CONVERSATION"):
    li = ListingInput(messages_text=text, messages_source=source)
    r = await conversation.run(extract(li), None, EngineContext(fixture=False))
    return {s.code: s for s in r.signals}, r


@pytest.mark.parametrize("msg", [
    "Landlord: To verify you, send me your bank login and password.",
    "Landlord: I need your online banking credentials before we continue.",
    "Landlord: Give me the login for your bank so I can confirm funds.",
])
async def test_landlord_bank_credential_request_is_direct_high(msg):
    sig, r = await signals(msg)
    assert "BANK_CREDENTIALS_REQUEST" in sig and sig["BANK_CREDENTIALS_REQUEST"].severity.value == "HIGH"
    assert any(i.code == "BANK_CREDENTIALS_REQUEST" and i.direct_scam_indicator for i in r.indicators)


@pytest.mark.parametrize("msg", [
    "Student: Should I ever give a landlord my bank password?",
    "Landlord: Never share your bank login with anyone, including me.",
])
async def test_question_or_warning_does_not_trigger_direct_indicator(msg):
    _, r = await signals(msg)
    assert not any(i.code == "BANK_CREDENTIALS_REQUEST" and i.direct_scam_indicator for i in r.indicators)


async def test_account_number_alone_stays_moderate_sensitive_info():
    sig, _ = await signals("Landlord: Please include your bank account number on the application.")
    assert "BANK_CREDENTIALS_REQUEST" not in sig and "SENSITIVE_INFO_EARLY" in sig


async def test_scammer_cannot_shield_request_behind_a_dont_share_phrase():
    _, r = await signals("Landlord: Don't share this with anyone else, just send me your online banking password now.")
    assert any(i.code == "BANK_CREDENTIALS_REQUEST" and i.direct_scam_indicator for i in r.indicators)
