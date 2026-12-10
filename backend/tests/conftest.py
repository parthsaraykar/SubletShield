import os

import pytest

# Unit/API tests must never touch the network: live providers are disabled unless a test opts in explicitly.
os.environ.setdefault("SUBLETSHIELD_BOSTON_DATA_ENABLED", "false")
from starlette.testclient import TestClient

from app.config import Settings, get_settings
from app.main import create_app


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
