"""API: screenshot extraction endpoint (no model configured in tests -> honest NOT_CONFIGURED/NOT_REQUESTED)."""
import io

from PIL import Image


def png(size=(300, 200)):
    b = io.BytesIO()
    Image.new("RGB", size, (10, 120, 200)).save(b, format="PNG")
    return b.getvalue()


def test_without_consent_nothing_is_sent(client):
    r = client.post("/api/v1/extractions", files=[("listing_screenshots", ("a.png", png(), "image/png"))])
    assert r.status_code == 200
    d = r.json()
    assert d["status"] == "NOT_REQUESTED" and d["images_processed"] == 0 and d["fields"] == []


def test_with_consent_but_no_provider_is_not_configured(client):
    r = client.post("/api/v1/extractions", data={"consent_external_ai": "true"},
                    files=[("chat_screenshots", ("c.png", png(), "image/png"))])
    assert r.json()["status"] == "NOT_CONFIGURED"


def test_bad_images_rejected_individually_and_limits_enforced(client):
    r = client.post("/api/v1/extractions", files=[("photos", ("x.svg", b"<svg onload=alert(1)>", "image/png")),
                                                  ("photos", ("ok.png", png(), "image/png"))])
    d = r.json()
    assert d["images_received"] == 2 and len(d["rejected_images"]) == 1
    too_many = [("photos", (f"{i}.png", png(), "image/png")) for i in range(5)]
    assert client.post("/api/v1/extractions", files=too_many).status_code == 422


def test_extraction_body_limit_is_path_specific(client):
    big = b"\\x89PNG\\r\\n\\x1a\\n" + b"0" * (6 * 1024 * 1024)
    r = client.post("/api/v1/extractions", files=[("photos", ("big.png", big, "image/png"))])
    assert r.status_code == 200 and r.json()["rejected_images"]  # accepted by size limit, rejected by sanitizer
    assert client.post("/api/v1/analyses", content=b"x" * 70_000,
                       headers={"content-type": "application/json"}).status_code == 413
