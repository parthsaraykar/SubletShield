"""Verify the PRODUCTION-ONLY environment (no dev dependencies) end to end against a throwaway local database.

Usage (from backend/):
  UV_PROJECT_ENVIRONMENT=/tmp/prodenv uv sync --no-dev --frozen
  /tmp/prodenv/bin/python verify_production_env.py

Creates `subletshield_prodcheck_<hex>` (never touches other databases), applies the local auth shim + all migrations,
loads the knowledge corpus, starts uvicorn with SUBLETSHIELD_DATABASE_URL pointing at it, checks /ready, runs a
live analysis (Boston network data disabled) and asserts the trace used the Postgres retriever, exercises the
quota functions through PostgresQuota, records the server's RSS, then stops the server and drops the database.
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import signal
import subprocess
import sys
import time
import urllib.request
import uuid
from pathlib import Path

import psycopg

ROOT = Path(__file__).resolve().parents[1]
HOST, PORT = os.environ.get("PGHOST", "/tmp"), os.environ.get("PGPORT", "5432")
NAME = f"subletshield_prodcheck_{uuid.uuid4().hex[:12]}"
ROLES = ("anon", "authenticated", "service_role")


def admin(db="postgres"):
    return psycopg.connect(host=HOST, port=PORT, dbname=db, autocommit=True)


def main() -> int:
    report: dict = {"python": sys.executable, "database": NAME}
    created_roles = []
    with admin() as c:
        for r in ROLES:
            if not c.execute("select 1 from pg_roles where rolname=%s", (r,)).fetchone():
                c.execute(f'create role "{r}" nologin')
                created_roles.append(r)
        c.execute(f'create database "{NAME}"')
    proc = None
    try:
        with admin(NAME) as c:
            for p in [ROOT / "supabase/tests/local_auth_shim.sql", *sorted((ROOT / "supabase/migrations").glob("*.sql")),
                      ROOT / "supabase/seed.sql"]:
                c.execute(p.read_text())
        dsn = f"postgresql://?host={HOST}&port={PORT}&dbname={NAME}"
        sys.path.insert(0, str(ROOT / "backend"))
        from app.retrieval.knowledge import default_retriever
        from ingest_knowledge import load_database
        r = default_retriever()
        import hashlib
        docs = [{**d, "status": "INGESTED", "retrieved_at": "2026-12-10T00:00:00+00:00", "content_sha256": "0" * 64}
                for d in r.docs.values() if any(c["source_key"] == d["source_key"] for c in r.chunks)]
        chunks = [{**c, "sha256": hashlib.sha256(c["text"].encode()).hexdigest()} for c in r.chunks]
        load_database({"version": "kb-v1", "embedding": {"model": "@cf/baai/bge-small-en-v1.5"}, "documents": docs},
                      chunks, dsn, embeddings=None)
        report["knowledge_chunks_loaded"] = len(chunks)

        # Minimal environment: never inherit real credentials; AI explicitly off (review L5).
        env = {"PATH": os.environ.get("PATH", ""), "HOME": os.environ.get("HOME", ""),
               "SUBLETSHIELD_DATABASE_URL": dsn, "SUBLETSHIELD_BOSTON_DATA_ENABLED": "false",
               "SUBLETSHIELD_RETRIEVAL_MODE": "postgres", "SUBLETSHIELD_QUOTA_STRICT": "true",
               "SUBLETSHIELD_AI_ENABLED": "false"}
        proc = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--port", "8799"], cwd=ROOT / "backend",
                                env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        t0 = time.time()
        while True:
            try:
                urllib.request.urlopen("http://127.0.0.1:8799/health", timeout=1)
                break
            except Exception:  # noqa: BLE001
                if time.time() - t0 > 30:
                    raise RuntimeError("server did not start") from None
                time.sleep(0.3)
        report["startup_seconds"] = round(time.time() - t0, 2)
        report["ready"] = json.load(urllib.request.urlopen("http://127.0.0.1:8799/ready"))
        body = json.dumps({"listing": {"address": "1 Example St, Boston, MA 02115", "messages_source": "LANDLORD_ONLY",
                                       "messages_text": "I'm overseas so I can't show it. Send the deposit by Zelle "
                                                        "today."}}).encode()
        req = urllib.request.Request("http://127.0.0.1:8799/api/v1/analyses", data=body,
                                     headers={"content-type": "application/json"})
        t1 = time.time()
        rep = json.load(urllib.request.urlopen(req, timeout=60))
        report["analysis_seconds"] = round(time.time() - t1, 3)
        node = next(t for t in rep["execution_trace"] if t["node"] == "retrieve_guidance")
        report["retrieval_trace"] = node["detail"]
        report["verdict"] = rep["verdict"]
        assert "retriever=postgres-hybrid" in node["detail"] and "KEYWORD_FTS" in node["detail"], node
        rss_kb = int(subprocess.check_output(["ps", "-o", "rss=", "-p", str(proc.pid)]).decode().strip())
        report["server_rss_mb"] = round(rss_kb / 1024, 1)

        from app.quota import PostgresQuota

        async def quota():
            q = PostgresQuota(dsn)
            a = await q.reserve("global:prodcheck", 6, 10)
            b = await q.reserve("global:prodcheck", 6, 10)
            await q.settle(a, 2)
            return a is not None, b is None
        report["quota_reserve_ok_and_limit_enforced"] = asyncio.run(quota())
        print(json.dumps(report, indent=1))
        return 0
    finally:
        if proc:
            proc.send_signal(signal.SIGINT)
            proc.wait(timeout=10)
        assert re.fullmatch(r"subletshield_prodcheck_[0-9a-f]{12}", NAME)
        with admin() as c:
            c.execute("select pg_terminate_backend(pid) from pg_stat_activity where datname=%s and pid<>pg_backend_pid()",
                      (NAME,))
            c.execute(f'drop database if exists "{NAME}"')
            for r in created_roles:
                c.execute(f'drop role if exists "{r}"')


if __name__ == "__main__":
    sys.exit(main())
