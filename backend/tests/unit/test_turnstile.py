"""Optional Turnstile gate for AI-consented requests (release safeguard against distributed quota draining)."""

import json

import httpx
import pytest
from starlette.testclient import TestClient

from app.config import get_settings
from app.main import create_app
from app.security import turnstile

BODY = {"listing": {"messages_text": "Landlord: buy Apple gift cards and send the codes.", "messages_source":
                    "LANDLORD_ONLY", "consent_external_ai": True}}


@pytest.fixture
def gated(monkeypatch, settings):
    seen = []

    def handler(req: httpx.Request) -> httpx.Response:
        body = json.loads(req.content)
        seen.append(body)
        return httpx.Response(200, json={"success": body["response"] == "good-token", "error-codes": []})

    monkeypatch.setenv("SUBLETSHIELD_TURNSTILE_SECRET_KEY", "test-secret")
    get_settings.cache_clear()
    turnstile.set_transport_for_tests(httpx.MockTransport(handler))
    yield TestClient(create_app(get_settings())), seen
    turnstile.set_transport_for_tests(None)
    get_settings.cache_clear()


def test_ai_consented_request_without_token_is_refused_with_clear_message(gated):
    client, seen = gated
    r = client.post("/api/v1/analyses", json=BODY)
    assert r.status_code == 403 and r.json()["error"]["code"] == "verification_required" and seen == []


def test_invalid_token_refused_valid_token_accepted_and_secret_never_returned(gated):
    client, seen = gated
    bad = client.post("/api/v1/analyses", json=BODY, headers={"x-turnstile-token": "bad"})
    ok = client.post("/api/v1/analyses", json=BODY, headers={"x-turnstile-token": "good-token"})
    assert bad.status_code == 403 and ok.status_code == 200
    assert seen[-1]["secret"] == "test-secret" and "test-secret" not in ok.text + bad.text


def test_requests_without_ai_consent_never_need_verification(gated):
    client, seen = gated
    body = {"listing": {**BODY["listing"], "consent_external_ai": False}}
    assert client.post("/api/v1/analyses", json=body).status_code == 200
    assert client.post("/api/v1/assistant", json={"question": "Is a deposit before viewing normal?"}).status_code == 200
    assert seen == []


def test_assistant_with_consent_is_gated(gated):
    client, _ = gated
    r = client.post("/api/v1/assistant", json={"question": "Is a deposit before viewing normal?",
                                               "consent_external_ai": True})
    assert r.status_code == 403


async def test_verify_fails_closed_on_errors():
    turnstile.set_transport_for_tests(httpx.MockTransport(lambda r: httpx.Response(500, text="boom")))
    try:
        assert await turnstile.verify("s", "tok", None) is False
        assert await turnstile.verify("s", "x" * 3000, None) is False
        assert await turnstile.verify("s", None, None) is False
    finally:
        turnstile.set_transport_for_tests(None)


# --- Production sprint P-4: access-controlled AI beta -------------------------------------------------------------
CODE = "beta-test-code-123"
DIGEST = __import__("hashlib").sha256(CODE.encode()).hexdigest()


@pytest.fixture
def beta(monkeypatch, gated):
    monkeypatch.setenv("SUBLETSHIELD_AI_BETA_CODE_SHA256", DIGEST)
    get_settings.cache_clear()
    client, seen = gated
    yield TestClient(create_app(get_settings())), seen
    get_settings.cache_clear()


def test_beta_gate_refuses_missing_and_wrong_codes_before_any_turnstile_call(beta):
    client, seen = beta
    ok_token = {"x-turnstile-token": "good-token"}
    r1 = client.post("/api/v1/analyses", json=BODY, headers=ok_token)
    r2 = client.post("/api/v1/analyses", json=BODY, headers={**ok_token, "x-beta-access": "wrong"})
    assert r1.status_code == r2.status_code == 403
    assert r1.json()["error"]["code"] == r2.json()["error"]["code"] == "beta_access_required"
    assert seen == [] and CODE not in r1.text + r2.text and DIGEST not in r1.text + r2.text


def test_beta_code_plus_valid_turnstile_token_is_accepted_and_both_are_required(beta):
    client, _ = beta
    code = {"x-beta-access": CODE}
    assert client.post("/api/v1/analyses", json=BODY, headers=code).status_code == 403  # no Turnstile token
    assert client.post("/api/v1/analyses", json=BODY, headers={**code, "x-turnstile-token": "good-token"}).status_code \
        == 200
    q = {"question": "Is a deposit before viewing normal?", "consent_external_ai": True}
    assert client.post("/api/v1/assistant", json=q, headers={**code, "x-turnstile-token": "good-token"}).status_code \
        == 200


def test_beta_gate_never_affects_requests_without_ai_consent(beta):
    client, seen = beta
    body = {"listing": {**BODY["listing"], "consent_external_ai": False}}
    assert client.post("/api/v1/analyses", json=body).status_code == 200 and seen == []


def test_beta_digest_setting_is_validated():
    from pydantic import ValidationError

    from app.config import Settings

    with pytest.raises(ValidationError):
        Settings(ai_beta_code_sha256="not-a-digest")


def test_public_deployment_refuses_to_start_with_ungated_ai():
    from pydantic import ValidationError

    from app.config import Settings

    with pytest.raises(ValidationError):  # AI on, no Turnstile
        Settings(public_deployment=True, ai_enabled=True, ai_beta_code_sha256=DIGEST)
    with pytest.raises(ValidationError):  # AI on, Turnstile, but neither beta gate nor explicit public access
        Settings(public_deployment=True, ai_enabled=True, turnstile_secret_key="s")
    assert Settings(public_deployment=True, ai_enabled=True, turnstile_secret_key="s", ai_beta_code_sha256=DIGEST)
    assert Settings(public_deployment=True, ai_enabled=False)  # deterministic-only deployment needs neither
