"""Knowledge-base ingestion for RAG (version kb-v1).

  cd backend && uv run python ingest_knowledge.py                 # fetch/clean/chunk -> local cache + manifest
  cd backend && uv run python ingest_knowledge.py --database-url postgresql://...   # also load Postgres
  (embeddings are added only when Cloudflare AI is configured: --embed)

* Automated sources are fetched only if robots.txt allows the path; pages that block automation (HTTP 403/WAF)
  are never bypassed — those sources are represented by SubletShield-authored notes with verified quotes.
* Third-party page text goes to data/knowledge/cache/ (git-ignored) and the database, never to the repository;
  the committed manifest records URL, retrieval time, SHA-256 of the cleaned text and per-chunk SHA-256.
* Chunking: one chunk per section heading, paragraph-aware, ≤ 900 characters, no overlap.
* Embeddings: @cf/baai/bge-small-en-v1.5, 384-d, pooling "mean" for both indexing and queries; model + pooling
  are stored per chunk and the vector search filters on them, so incompatible vectors are never mixed.
"""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import html
import json
import re
import sys
import urllib.robotparser
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit

import httpx

ROOT = Path(__file__).resolve().parents[1]
KB = ROOT / "data" / "knowledge"
CACHE = KB / "cache"
UA = "SubletShield/0.2 (student rental-safety research project)"
MAX_CHUNK = 900


def sha(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()


def clean_html(raw: str) -> str:
    m = re.search(r"<main.*?</main>", raw, re.S | re.I)
    t = m.group(0) if m else raw
    t = re.sub(r"<(script|style|nav|footer|header|form|button|svg)[^>]*>.*?</\1>", " ", t, flags=re.S | re.I)
    t = re.sub(r"<(h[1-6])[^>]*>", "\n\n## ", t, flags=re.I)
    t = re.sub(r"</(p|li|div|h[1-6]|tr|section)>", "\n", t, flags=re.I)
    t = re.sub(r"<li[^>]*>", "\n- ", t, flags=re.I)
    t = re.sub(r"<[^>]+>", " ", t)
    t = html.unescape(t)
    boiler = re.compile(r"^(skip to main content|official websites use|a \.boston\.gov website|secure \.gov websites|"
                        r"an official website of|a lock|or https://|lock\b|toggle|menu|share|expand all|collapse all|"
                        r"here's how you know|city_hall|.*\| boston\.gov$|\)|.*safely connected to the \.gov|"
                        r"share sensitive information only)", re.I)
    lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in t.splitlines()]
    lines = [ln for ln in lines if len(ln) > 2 and not boiler.match(ln)]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


def chunk(text: str) -> list[str]:
    paras = [p.strip() for p in re.split(r"\n\s*\n|\n(?=## )", text) if p.strip()]
    chunks, cur, heading = [], "", ""
    for p in paras:
        if p.startswith("## ") or p.startswith("# "):
            heading = p.lstrip("# ").strip().split("\n")[0]
            if cur.strip():  # every section starts a new chunk (better retrieval precision)
                chunks.append(cur.strip())
                cur = ""
        piece = p if not heading or p.lstrip("# ").strip() == heading else p
        if len(cur) + len(piece) + 1 > MAX_CHUNK and cur:
            chunks.append(cur.strip())
            cur = (f"{heading}\n" if heading and not piece.startswith("#") else "")
        cur += piece + "\n"
    if cur.strip():
        chunks.append(cur.strip())
    # Drop navigation/link-list chunks: keep only chunks with at least two prose sentences.
    chrome = re.compile(r"get direct answers to your questions|sign up for the mayor's office|stay connected", re.I)
    chunks = [c for c in chunks if len(re.findall(r"[a-z][^.!?\n]{20,}[.!?]", c)) >= 2 and not chrome.search(c)]
    out = []
    for c in chunks:  # hard-split any oversize paragraph
        while len(c) > MAX_CHUNK:
            cut = c.rfind(". ", 0, MAX_CHUNK) + 1 or MAX_CHUNK
            out.append(c[:cut].strip())
            c = c[cut:].strip()
        if c:
            out.append(c)
    return out


async def fetch_allowed(client: httpx.AsyncClient, url: str) -> str:
    parts = urlsplit(url)
    rp = urllib.robotparser.RobotFileParser()
    robots = await client.get(f"{parts.scheme}://{parts.netloc}/robots.txt")
    rp.parse(robots.text.splitlines() if robots.status_code == 200 else [])
    if not rp.can_fetch(UA, url):
        raise PermissionError(f"robots.txt disallows {url}")
    r = await client.get(url)
    if r.status_code != 200 or "text/html" not in r.headers.get("content-type", ""):
        raise PermissionError(f"not retrievable ({r.status_code}); not bypassed")
    return r.text


async def build(manifest_path: Path) -> tuple[dict, list[dict]]:
    sources = json.loads(manifest_path.read_text())
    CACHE.mkdir(parents=True, exist_ok=True)
    now = datetime.now(UTC).isoformat(timespec="seconds")
    docs, chunks = [], []
    async with httpx.AsyncClient(timeout=20, headers={"User-Agent": UA}, follow_redirects=True) as client:
        for d in sources["documents"]:
            entry = {k: d[k] for k in ("source_key", "title", "publisher", "url", "publication_date",
                                       "ingestion_method", "usage_restrictions")}
            try:
                if d["ingestion_method"] in ("authored_summary", "manual"):  # local text (manual: official API copy)
                    text = (ROOT / d["path"]).read_text()
                else:
                    text = clean_html(await fetch_allowed(client, d["url"]))
                    (CACHE / f"{d['source_key']}.txt").write_text(text)
                entry.update(status="INGESTED", retrieved_at=now, content_sha256=sha(text))
                parts = chunk(text)
                entry["chunks"] = [{"index": i, "chars": len(c), "sha256": sha(c)} for i, c in enumerate(parts)]
                chunks += [{"source_key": d["source_key"], "index": i, "text": c, "sha256": sha(c)}
                           for i, c in enumerate(parts)]
            except Exception as e:  # noqa: BLE001 — recorded as a negative finding, never silently skipped
                entry.update(status="FAILED", error=f"{type(e).__name__}: {e}"[:200], retrieved_at=now)
            docs.append(entry)
    manifest = {"version": sources["version"], "built_at": now,
                "chunking": f"section-aware (new chunk per heading), paragraph-aware, max {MAX_CHUNK} chars",
                "embedding": {"model": "@cf/baai/bge-small-en-v1.5", "dimensions": 384, "pooling": "mean"},
                "documents": docs}
    return manifest, chunks


def load_database(manifest: dict, chunks: list[dict], url: str, embeddings: dict[str, list[float]] | None) -> None:
    import psycopg

    with psycopg.connect(url) as conn:
        for d in manifest["documents"]:
            if d["status"] != "INGESTED":
                continue
            doc_id = conn.execute(
                "insert into public.knowledge_documents (source_key, title, publisher, url, accessed_on, verified, "
                "license_note, version, content_sha256, publication_date, usage_restrictions, ingestion_method) "
                "values (%s,%s,%s,%s,%s,true,%s,%s,%s,%s,%s,%s) on conflict (source_key) do update set "
                "title=excluded.title, content_sha256=excluded.content_sha256, version=excluded.version, "
                "accessed_on=excluded.accessed_on returning id",
                (d["source_key"], d["title"], d["publisher"], d["url"], d["retrieved_at"][:10], d["usage_restrictions"],
                 manifest["version"], d["content_sha256"], d["publication_date"], d["usage_restrictions"],
                 d["ingestion_method"])).fetchone()[0]
            conn.execute("delete from public.knowledge_chunks where document_id=%s", (doc_id,))
            for c in (c for c in chunks if c["source_key"] == d["source_key"]):
                vec = (embeddings or {}).get(c["sha256"])
                conn.execute(
                    "insert into public.knowledge_chunks (document_id, chunk_index, content, chunk_sha256, embedding, "
                    "embedding_model, embedding_pooling) values (%s,%s,%s,%s,%s::extensions.vector,%s,%s)",
                    (doc_id, c["index"], c["text"], c["sha256"], str(vec) if vec else None,
                     manifest["embedding"]["model"] if vec else None, "mean" if vec else None))
        print(f"loaded {len(chunks)} chunks (embeddings: {len(embeddings or {})})")


async def embed_chunks(chunks: list[dict]) -> dict[str, list[float]]:
    from app.providers.cloudflare import CloudflareEmbeddingProvider
    from app.providers.registry import cloudflare_client, inference_budget

    client = cloudflare_client()
    if client is None:
        print("AI not configured: skipping embeddings (keyword retrieval only)", file=sys.stderr)
        return {}
    budget = inference_budget()
    prov = CloudflareEmbeddingProvider(client, budget, budget.new_analysis())
    out: dict[str, list[float]] = {}
    for i in range(0, len(chunks), 50):
        batch = chunks[i:i + 50]
        for c, v in zip(batch, await prov.embed([c["text"] for c in batch]), strict=True):
            out[c["sha256"]] = v
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sources", type=Path, default=KB / "sources.json")
    ap.add_argument("--database-url", default=None)
    ap.add_argument("--embed", action="store_true")
    ap.add_argument("--load-db", action="store_true", help="load into SUBLETSHIELD_ADMIN_DATABASE_URL (never printed)")
    a = ap.parse_args(argv)
    manifest, chunks = asyncio.run(build(a.sources))
    (KB / f"manifest_{manifest['version']}.json").write_text(json.dumps(manifest, indent=1) + "\n")
    (CACHE / f"chunks_{manifest['version']}.json").write_text(json.dumps(chunks, indent=1) + "\n")
    for d in manifest["documents"]:
        print(f"{d['status']:9} {d['source_key']}: {len(d.get('chunks', []))} chunks {d.get('error', '')}")
    url = a.database_url
    if a.load_db and not url:
        from app.config import get_settings

        secret = get_settings().admin_database_url
        if secret is None:
            print("--load-db needs SUBLETSHIELD_ADMIN_DATABASE_URL", file=sys.stderr)
            return 3
        url = secret.get_secret_value()
    if url:
        emb = asyncio.run(embed_chunks(chunks)) if a.embed else None
        load_database(manifest, chunks, url, emb)
    return 0


if __name__ == "__main__":
    sys.exit(main())
