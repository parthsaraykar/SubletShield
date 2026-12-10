import os

import pytest

# Unit/API tests must never touch the network: live providers are disabled unless a test opts in explicitly.
os.environ.setdefault("SUBLETSHIELD_BOSTON_DATA_ENABLED", "false")
# Never read backend/.env in tests: it holds real hosted DB / Cloudflare credentials (activation phase finding).
os.environ["SUBLETSHIELD_IGNORE_DOTENV"] = "1"
for _k in [
    k for k in os.environ if k.startswith("SUBLETSHIELD_") and k.endswith(("DATABASE_URL", "API_TOKEN", "ACCOUNT_ID"))
]:
    del os.environ[_k]
from starlette.testclient import TestClient  # noqa: E402 - env must be set first

from app.config import Settings, get_settings  # noqa: E402
from app.main import create_app  # noqa: E402


@pytest.fixture
def settings(monkeypatch) -> Settings:
    monkeypatch.setenv("SUBLETSHIELD_ENGINE_TIMEOUT_S", "0.3")
    monkeypatch.setenv("SUBLETSHIELD_RATE_LIMIT_PER_MINUTE", "1000")
    monkeypatch.setenv("SUBLETSHIELD_BOSTON_DATA_ENABLED", "false")
    get_settings.cache_clear()
    s = get_settings()
    yield s
    get_settings.cache_clear()


@pytest.fixture
def client(settings) -> TestClient:
    return TestClient(create_app(settings))
