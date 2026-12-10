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
