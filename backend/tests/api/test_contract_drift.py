"""Contract drift guard: the committed OpenAPI file (which generates the frontend types) must match the code."""
from export_openapi import OUT, render


def test_committed_openapi_matches_code():
    assert OUT.exists(), "run: uv run python export_openapi.py"
    assert OUT.read_text() == render(), "docs/api/openapi.json is stale; run: uv run python export_openapi.py"
