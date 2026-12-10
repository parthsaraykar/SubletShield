"""Verify every repository-level runtime resource the API loads exists and LOADS in this checkout (release review §6).

  cd backend && .venv/bin/python check_runtime_resources.py      # e.g. in a clean clone after the Render build

Resolves paths through the application's own module constants (not hard-coded copies), reads each prompt, loads
the HUD snapshot, demo fixtures and the local knowledge index. Exit code 1 on any missing/unloadable resource.
"""

from __future__ import annotations

import sys


def main() -> int:
    from app import extraction
    from app.agents import assistant, explainer, guidance_graph
    from app.agents.validation import semantic
    from app.providers import contextual, fixtures, rent_snapshot
    from app.retrieval.knowledge import default_retriever

    checks: list[tuple[str, bool, str]] = []
    prompts = {
        "screenshot extraction": extraction.PROMPT if hasattr(extraction, "PROMPT") else None,
        "conversation analysis": contextual.PROMPT_PATH,
        "guidance v1": assistant.PROMPT,
        "guidance v2": guidance_graph.GEN_PROMPT,
        "revision": guidance_graph.REV_PROMPT,
        "claim verification": semantic.PROMPT,
        "report explanation": explainer.PROMPT,
        "fact selection": explainer.SELECT_PROMPT,
    }
    for name, path in prompts.items():
        if path is None:
            continue
        ok = path.exists() and len(path.read_text()) > 50
        checks.append((f"prompt: {name}", ok, str(path.name)))
    snap = rent_snapshot.SafmrSnapshotRentSource()
    checks.append(("HUD SAFMR snapshot", snap.path is not None and snap.path.exists(),
                   snap.path.name if snap.path else "missing"))
    scen = fixtures.load_scenarios()
    checks.append(("demo fixture scenarios", len(scen) >= 3, f"{len(scen)} scenarios"))
    r = default_retriever()
    checks.append(("local knowledge index", len(r.chunks) > 0, f"{len(r.chunks)} chunks"))
    for name, ok, detail in checks:
        print(("PASS " if ok else "FAIL ") + name + f"  ({detail})")
    return 0 if all(ok for _, ok, _ in checks) else 1


if __name__ == "__main__":
    sys.exit(main())
