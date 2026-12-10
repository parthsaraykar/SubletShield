"""The real-activation probe script runs end to end against a MOCKED Cloudflare transport (no real inference)."""
import json

import httpx


def responder(req):
    body = json.loads(req.content)
    url = str(req.url)
    if url.endswith("bge-small-en-v1.5"):
        result = {"shape": [1, 384], "data": [[0.01] * 384], "pooling": "mean"}
    elif "tools" in body:
        result = {"tool_calls": [{"name": "get_guidance", "arguments": {"code": "GIFT_CARD_PAYMENT"}}]}
    elif "messages" in body and "turns" in body["messages"][-1]["content"]:
        result = {"response": json.dumps({"findings": [{"code": "GIFT_CARD_PAYMENT", "turn_id": "t2",
                                                         "excerpt": "send me the codes on the back",
                                                         "severity": "HIGH", "context": "ASSERTED"}]})}
    else:
        result = {"response": '{"ok": true, "n": 3}'}
    return httpx.Response(200, json={"result": result, "success": True, "errors": [], "messages": []})


async def test_probe_script_runs_with_mock_transport(monkeypatch, tmp_path):
    import app.providers.registry as reg
    import probe_cloudflare
    from app.config import get_settings

    for k, v in {"SUBLETSHIELD_AI_ENABLED": "true", "SUBLETSHIELD_CLOUDFLARE_ACCOUNT_ID": "acct",
                 "SUBLETSHIELD_CLOUDFLARE_API_TOKEN": "tok"}.items():
        monkeypatch.setenv(k, v)
    get_settings.cache_clear()
    reg.reset_for_tests(transport=httpx.MockTransport(responder))
    monkeypatch.setattr(probe_cloudflare, "OUT", tmp_path / "probes.json")

    class Args:
        vision, accept_llama_license = True, False
    rc = await probe_cloudflare.main(Args())
    out = json.loads((tmp_path / "probes.json").read_text())
    assert rc == 0 and set(out["probes"]) == {"text_generation", "structured_json", "contextual_analysis",
                                              "embeddings", "native_function_calling", "vision_extraction"}
    assert out["probes"]["embeddings"]["output"]["dimensions"] == 384
    assert out["probes"]["contextual_analysis"]["output"]["findings"]
    assert out["raw_calls"][0]["result_shape"]
    reg.reset_for_tests()
    get_settings.cache_clear()


def test_tests_never_read_real_dotenv():
    """backend/.env holds real hosted credentials; the suite must not pick them up (activation-phase regression)."""
    from app.config import Settings

    s = Settings()
    assert s.database_url is None and s.admin_database_url is None and s.cloudflare_api_token is None


def test_runtime_url_uses_pooler_role_format():
    from setup_runtime_role import runtime_url

    u = runtime_url("postgresql://postgres.abcref:pw@aws-0-x.pooler.supabase.com:5432/postgres", "p/w+")
    assert u == "postgresql://subletshield_app.abcref:p%2Fw%2B@aws-0-x.pooler.supabase.com:5432/postgres"
    assert runtime_url("postgresql://postgres:pw@db.local:5432/postgres", "x").startswith(
        "postgresql://subletshield_app:x@"
    )


def test_outbound_request_urls_are_not_logged():
    """httpx INFO logs include full URLs (user addresses in Boston queries, account ids). Must be silenced."""
    import logging

    import app.main  # noqa: F401 — applies logging configuration

    assert logging.getLogger("httpx").getEffectiveLevel() >= logging.WARNING
    assert logging.getLogger("httpcore").getEffectiveLevel() >= logging.WARNING


def test_scram_verifier_matches_postgres_format_and_rfc_derivation():
    """Review L3: the runtime-role password is sent as a SCRAM verifier, never in plaintext. Cross-checked against
    an independent derivation of RFC 7677 StoredKey/ServerKey."""
    import base64
    import hashlib
    import hmac

    from setup_runtime_role import scram_verifier

    salt = b"0123456789abcdef"
    v = scram_verifier("pencil", salt=salt)
    algo, rest = v.split("$", 1)
    it_salt, keys = rest.split("$")
    assert algo == "SCRAM-SHA-256" and it_salt == f"4096:{base64.b64encode(salt).decode()}"
    salted = hashlib.pbkdf2_hmac("sha256", b"pencil", salt, 4096)
    stored = base64.b64encode(hashlib.sha256(hmac.new(salted, b"Client Key", "sha256").digest()).digest()).decode()
    server = base64.b64encode(hmac.new(salted, b"Server Key", "sha256").digest()).decode()
    assert keys == f"{stored}:{server}" and "pencil" not in v


def test_remote_database_urls_get_sslmode_require(monkeypatch):
    from app.config import Settings

    s = Settings(database_url="postgresql://u:p@db.example.com:5432/postgres",
                 admin_database_url="postgresql://u:p@db.example.com:5432/postgres?sslmode=verify-full")
    assert s.database_url.get_secret_value().endswith("?sslmode=require")
    assert s.admin_database_url.get_secret_value().endswith("sslmode=verify-full")  # explicit choice kept
    assert "sslmode" not in Settings(database_url="postgresql://u:p@localhost/x").database_url.get_secret_value()
