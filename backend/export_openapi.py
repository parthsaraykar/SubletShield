"""Export the OpenAPI contract to docs/api/openapi.json (source for frontend/src/lib/api-types.ts).

Usage:  cd backend && uv run python export_openapi.py         (write)
        cd backend && uv run python export_openapi.py --check (exit 1 if the committed file is stale)
"""
import json
import sys
from pathlib import Path

from app.config import Settings
from app.main import create_fastapi

OUT = Path(__file__).resolve().parents[1] / "docs" / "api" / "openapi.json"


def render() -> str:
    return json.dumps(create_fastapi(Settings()).openapi(), indent=2, sort_keys=True) + "\n"


if __name__ == "__main__":
    spec = render()
    if "--check" in sys.argv:
        if not OUT.exists() or OUT.read_text() != spec:
            print("docs/api/openapi.json is stale; run: uv run python export_openapi.py", file=sys.stderr)
            sys.exit(1)
        print("openapi.json up to date")
    else:
        OUT.write_text(spec)
        print(f"wrote {OUT}")
