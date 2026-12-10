"""HTTP contract tests via the real ASGI stack (CORS + security middleware + FastAPI)."""
import json

from starlette.testclient import TestClient

from app.config import Settings
from app.main import create_app

ORIGIN = "http://localhost:3000"


def test_health_and_ready(client):
    assert client.get("/health").json() == {"status": "ok"}
    r = client.get("/ready").json()
    assert r["status"] == "ready" and r["ruleset_version"]
    assert "not configured" in r["providers"]["property_records"]


def test_demo_scenarios_lists_only_ui_visible(client):
    ids = {s["id"] for s in client.get("/api/v1/demo-scenarios").json()}
    assert ids == {"low_risk_verified", "high_risk_payment_scam", "ambiguous_incomplete"}


def test_demo_analysis_is_labelled(client):
    r = client.post("/api/v1/analyses", json={"demo_scenario": "high_risk_payment_scam"})
    assert r.status_code == 200
    body = r.json()
    assert body["mode"] == "FIXTURE" and body["verdict"] == "LIKELY_SCAM"
    assert body["demonstration_notice"].startswith("DEMONSTRATION ONLY")
    assert all(e["is_fixture"] for c in body["checks"].values() for e in c["evidence"])
    assert body["checks"]["property"]["claim"] == "PROPERTY_EXISTS"  # computed fields serialised


def test_live_analysis_fails_closed_and_never_echoes_messages(client):
    secret_text = "My SSN is 123-45-6789. The landlord says we can tour Saturday and sign a lease first."
    r = client.post("/api/v1/analyses", json={"listing": {
        "address": "1 Real Street, Boston, MA 02115", "landlord_name": "Pat Owner", "claimed_role": "OWNER",
        "messages_text": secret_text, "verification_steps": {"owner_confirmed_independently": True}}})
    assert r.status_code == 200
    body = r.json()
    assert body["mode"] == "LIVE" and body["demonstration_notice"] is None
    assert body["verdict"] != "CHECKS_PASSED"
    assert body["checks"]["property"]["status"] == "UNKNOWN"
    assert body["checks"]["property"]["availability"] == "NOT_CONFIGURED"
    assert "123-45-6789" not in json.dumps(body["input_summary"])
    assert not any(e["is_fixture"] for c in body["checks"].values() for e in c["evidence"])


def test_demo_plus_listing_rejected_with_envelope(client):
    r = client.post("/api/v1/analyses", json={"demo_scenario": "low_risk_verified",
                                              "listing": {"address": "9 Real St, Boston, MA 02115"}})
    assert r.status_code == 422
    err = r.json()["error"]
    assert err["code"] == "validation_error" and err["request_id"] and err["fields"]


def test_validation_errors_do_not_echo_values(client):
    r = client.post("/api/v1/analyses", json={"listing": {"zip_code": "SECRET-VALUE-XYZ", "address": "1 A St"}})
    assert r.status_code == 422 and "SECRET-VALUE-XYZ" not in r.text


def test_unknown_scenario_and_bad_inputs(client):
    assert client.post("/api/v1/analyses", json={"demo_scenario": "nope"}).json()["error"]["code"] == \
        "unknown_demo_scenario"
    assert client.post("/api/v1/analyses", json={"demo_scenario": "../../x"}).status_code == 422
    assert client.post("/api/v1/analyses", json={"listing": {"listing_url": "http://169.254.169.254/"}}).status_code \
        == 422
    r = client.post("/api/v1/analyses", content=b"{not json", headers={"content-type": "application/json"})
    assert r.status_code == 422 and r.json()["error"]["code"] == "validation_error"
    assert client.post("/api/v1/analyses", json={"listing": {"address": "1 A St", "evil": 1}}).status_code == 422
    nf = client.get("/does-not-exist")
    assert nf.status_code == 404 and nf.json()["error"]["code"] == "not_found"


def test_body_size_limit_declared_and_chunked(client, settings):
    big = json.dumps({"listing": {"messages_text": "a" * (settings.max_body_bytes + 10)}})
    r = client.post("/api/v1/analyses", content=big, headers={"content-type": "application/json"})
    assert r.status_code == 413 and r.json()["error"]["code"] == "payload_too_large"

    def gen():
        for _ in range(100):
            yield b"a" * 1024
    r2 = client.post("/api/v1/analyses", content=gen(), headers={"content-type": "application/json"})
    assert r2.status_code == 413


def test_cors_allow_list(client):
    ok = client.options("/api/v1/analyses", headers={"Origin": ORIGIN, "Access-Control-Request-Method": "POST",
                                                     "Access-Control-Request-Headers": "content-type"})
    assert ok.headers.get("access-control-allow-origin") == ORIGIN
    bad = client.post("/api/v1/analyses", json={"demo_scenario": "low_risk_verified"},
                      headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in bad.headers


def test_security_headers_and_request_id(client):
    r = client.get("/health")
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"
    assert len(r.headers["x-request-id"]) == 16


def test_rate_limit_returns_429_readable_by_browser(monkeypatch):
    s = Settings(rate_limit_per_minute=2)
    c = TestClient(create_app(s))
    codes = [c.post("/api/v1/analyses", json={"demo_scenario": "low_risk_verified"},
                    headers={"Origin": ORIGIN}) for _ in range(3)]
    assert [x.status_code for x in codes] == [200, 200, 429]
    assert codes[2].json()["error"]["code"] == "rate_limited"
    assert codes[2].headers.get("access-control-allow-origin") == ORIGIN


def test_openapi_exposes_contract(client):
    spec = client.get("/openapi.json").json()
    assert "/api/v1/analyses" in spec["paths"]
    for name in ("AnalysisReport", "ListingInput", "CheckStatus", "RiskVerdict", "ErrorResponse"):
        assert name in spec["components"]["schemas"]
