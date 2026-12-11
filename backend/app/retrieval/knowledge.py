"""Retrieval over the versioned knowledge base (kb-v1) — the "R" in RAG.

Retrievers
  * KeywordRetriever (always available): Okapi BM25 over the ingested chunks (local cache file, built by
    ingest_knowledge.py). If the cache is absent (e.g. a fresh clone), only the committed SubletShield-authored
    notes are indexed and the limitation is reported.
  * HybridRetriever (when DATABASE_URL and an embedding provider are configured): Postgres full-text search +
    pgvector exact cosine search (filtered on embedding model + pooling), fused with Reciprocal Rank Fusion.
Queries are derived ONLY from detected signal codes / check outcomes — never from the user's text — so retrieval
leaks no user data. Every returned passage is the exact stored chunk text with its document metadata, so the
citation always resolves to a stored document and chunk.
Consumer guidance explains warning signs; it never proves that a specific person committed fraud.
"""
from __future__ import annotations

import json
import math
import re
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
KB = ROOT / "data" / "knowledge"
VERSION = "kb-v1"
_STOP = set("a an the and or of to in on for with is are be by at as it this that you your if from not can will "
            "any all their they them its into about more most than then there these those".split())

SIGNAL_QUERIES: dict[str, str] = {
    "GIFT_CARD_PAYMENT": "gift cards wiring money cryptocurrency same as sending cash",
    "CRYPTO_PAYMENT": "cryptocurrency wiring money gift cards sending cash",
    "IRREVERSIBLE_PAYMENT_METHOD": "wiring money gift cards cryptocurrency sending cash",
    "BANK_TRANSFER": "pay before you sign look at the property traceable method",
    "PAYMENT_BEFORE_VIEWING": "look at the property before you sign or pay",
    "KEYS_BY_MAIL": "mail keys after payment look at the property before you pay",
    "NO_TOUR_OR_OWNER_AWAY": "owner out of the country excuse not showing the property",
    "SENSITIVE_INFO_EARLY": "social security number driver's license paystubs application credit",
    "BANK_CREDENTIALS_REQUEST": "personal information social security number application credit check scammer",
    "NO_LEASE": "lease binding legal contract written agreement",
    "URGENCY_PRESSURE": "pressures you to make a decision quickly walk away",
    "BELOW_MARKET_RENT": "rent a lot cheaper than most rents in the area",
    "LANDLORD_UNVERIFIED": "search city tax assessment records owner check landlord ID",
    "BROKER": "broker fee law landlord hired the broker",
    "SUBLET": "shared living agreement housemates lease sublet",
    "FEES": "legal and illegal fees security deposit first last month rent",
}


@dataclass(frozen=True)
class Passage:
    source_key: str
    chunk_index: int
    title: str
    publisher: str
    url: str
    text: str
    score: float
    method: str


def _tok(s: str) -> list[str]:
    return [t for t in re.findall(r"[a-z0-9']+", s.lower()) if t not in _STOP and len(t) > 1]


class KeywordRetriever:
    method = "KEYWORD_BM25"

    def __init__(self, chunks: list[dict], docs: dict[str, dict], complete: bool):
        self.chunks, self.docs, self.complete = chunks, docs, complete
        self.toks = [_tok(c["text"]) for c in chunks]
        self.df = Counter(t for ts in self.toks for t in set(ts))
        self.avg = sum(map(len, self.toks)) / max(1, len(self.toks))

    def search(self, query: str, k: int = 3) -> list[Passage]:
        q = _tok(query)
        n = len(self.chunks)
        scored = []
        for i, ts in enumerate(self.toks):
            tf = Counter(ts)
            s = 0.0
            for t in q:
                if tf[t]:
                    idf = math.log(1 + (n - self.df[t] + 0.5) / (self.df[t] + 0.5))
                    s += idf * tf[t] * 2.2 / (tf[t] + 1.2 * (0.25 + 0.75 * len(ts) / self.avg))
            if s > 0:
                scored.append((s, i))
        out = []
        for s, i in sorted(scored, reverse=True)[:k]:
            c = self.chunks[i]
            d = self.docs[c["source_key"]]
            out.append(Passage(c["source_key"], c["index"], d["title"], d["publisher"], d["url"], c["text"],
                               round(s, 3), self.method))
        return out


@lru_cache(maxsize=1)
def default_retriever() -> KeywordRetriever:
    manifest_p = KB / f"manifest_{VERSION}.json"
    sources = json.loads((KB / "sources.json").read_text())
    docs = {d["source_key"]: d for d in sources["documents"]}
    cache = KB / "cache" / f"chunks_{VERSION}.json"
    if cache.exists() and manifest_p.exists():
        return KeywordRetriever(json.loads(cache.read_text()), docs, complete=True)
    # Fresh clone without the third-party cache: index the committed authored notes only.
    import sys

    sys.path.insert(0, str(ROOT / "backend"))
    from ingest_knowledge import chunk  # noqa: PLC0415

    chunks = []
    for d in docs.values():
        if d["ingestion_method"] == "authored_summary":
            chunks += [{"source_key": d["source_key"], "index": i, "text": t}
                       for i, t in enumerate(chunk((ROOT / d["path"]).read_text()))]
    return KeywordRetriever(chunks, docs, complete=False)


_STOP = set("""a an and are as at be before by can could do does for from had has have how i if in is it its me my of
on or should so than that the their them then there they this to was we what when where which who why will with would
you your about any after also been being but did into just more most not only other our out over same some such too
very am""".split())


def _stem(w: str) -> str:
    for suf in ("ings", "ing", "edly", "ied", "ies", "ed", "es", "s"):
        if len(w) > len(suf) + 3 and w.endswith(suf):
            return w[: -len(suf)]
    return w


# A few renter phrasings mapped onto the words the guidance itself uses (e.g. "viewing" vs "seeing / look at").
_SYN = {"view": "see", "viewing": "see", "seeing": "see", "look": "see", "tour": "see", "visit": "see",
        "sublease": "sublet", "subletting": "sublet", "sublessee": "sublet", "legitimate": "legit", "genuine": "legit",
        "verify": "check", "confirm": "check", "authorization": "authoriz", "authorized": "authoriz",
        "benchmark": "fmr", "fair": "fmr", "deposits": "deposit"}


def _content_terms(s: str) -> set[str]:
    """Distinct content-word stems (lower-cased, stopwords removed, light synonyms) to re-rank full-text candidates."""
    return {_stem(_SYN.get(w, w)) for w in re.findall(r"[a-z]{3,}", s.lower()) if w not in _STOP}


def rrf(lists: list[list[Passage]], k: int = 60, top: int = 3, per_source: int | None = None) -> list[Passage]:
    """Reciprocal Rank Fusion of several ranked lists (keyword + vector). `per_source` caps chunks per document so
    one long source cannot crowd out the others (activation finding)."""
    scores: dict[tuple[str, int], float] = {}
    best: dict[tuple[str, int], Passage] = {}
    for lst in lists:
        for rank, p in enumerate(lst):
            key = (p.source_key, p.chunk_index)
            scores[key] = scores.get(key, 0) + 1 / (k + rank + 1)
            best.setdefault(key, p)
    ranked, seen = [], {}
    for key in sorted(scores, key=scores.get, reverse=True):
        if per_source is not None and seen.get(key[0], 0) >= per_source:
            continue
        seen[key[0]] = seen.get(key[0], 0) + 1
        ranked.append(key)
        if len(ranked) == top:
            break
    return [Passage(**{**best[key].__dict__, "score": round(scores[key], 4), "method": "HYBRID_RRF"}) for key in ranked]


def queries_for(signal_codes: set[str], *, rent_low: bool, landlord_unverified: bool,
                role: str) -> list[tuple[str, str]]:
    qs = [(c, SIGNAL_QUERIES[c]) for c in sorted(signal_codes) if c in SIGNAL_QUERIES]
    if rent_low:
        qs.append(("BELOW_MARKET_RENT", SIGNAL_QUERIES["BELOW_MARKET_RENT"]))
    if landlord_unverified:
        qs.append(("LANDLORD_UNVERIFIED", SIGNAL_QUERIES["LANDLORD_UNVERIFIED"]))
    if role == "BROKER":
        qs.append(("BROKER", SIGNAL_QUERIES["BROKER"]))
    if role in ("SUBLETTER", "TENANT"):
        qs.append(("SUBLET", SIGNAL_QUERIES["SUBLET"]))
    return qs[:6]


RELATED_CHECK = {"BELOW_MARKET_RENT": "RENT", "LANDLORD_UNVERIFIED": "LANDLORD", "BROKER": "LANDLORD",
                 "SUBLET": "LANDLORD", "FEES": "CONVERSATION"}


async def retrieve_guidance(report_checks, retriever=None, per_query: int = 1, limit: int = 5):
    """Return (passages, citations, limitations, stats). Never raises: failures become a stated limitation.
    stats = {"retriever", "methods", "chunk_refs", "latency_ms"} for the execution trace."""
    import time

    from app.schemas.enums import CheckStatus
    from app.schemas.evidence import Citation
    from app.schemas.report import GuidancePassage

    t0 = time.perf_counter()
    r = retriever or LocalRetriever()
    stats = {"retriever": getattr(r, "name", type(r).__name__), "methods": set(), "chunk_refs": []}
    try:
        conv = report_checks.conversation
        codes = {s.code for s in conv.signals if s.severity.value != "LOW" or s.code == "URGENCY_PRESSURE"}
        qs = queries_for(codes, rent_low=report_checks.rent.status in (CheckStatus.WARNING, CheckStatus.HIGH_RISK),
                         landlord_unverified=report_checks.landlord.status != CheckStatus.PASSED,
                         role=report_checks.landlord.claimed_role.value)
        out, cits, seen = [], {}, set()
        if hasattr(r, "search_many"):  # one embedding batch + one DB connection for all queries (latency fix)
            results = await r.search_many([q for _, q in qs], k=per_query)
        else:
            results = [await r.search(q, k=per_query) for _, q in qs]
        for (label, _q), found in zip(qs, results, strict=True):
            for p in found:
                ref = f"{p.source_key}#{p.chunk_index}"
                if ref in seen:
                    continue
                seen.add(ref)
                stats["methods"].add(p.method)
                cid = f"kb_{p.source_key}"
                cits[cid] = Citation(id=cid, title=p.title, publisher=p.publisher, url=p.url,
                                     accessed=None, is_fixture=False)
                out.append(GuidancePassage(citation_id=cid, chunk_ref=ref, passage=p.text[:1200], matched_for=label,
                                           related_check=RELATED_CHECK.get(label, "CONVERSATION"),
                                           retrieval_method=p.method, score=p.score))
        lim = list(getattr(r, "notes", []))
        if not getattr(r, "complete", True):
            lim.append("Only SubletShield-authored guidance notes were available for retrieval (the City of Boston "
                       "pages have not been ingested on this server).")
        out = out[:limit]
        stats["chunk_refs"] = [g.chunk_ref for g in out]
        return out, list(cits.values()), lim, _fin(stats, t0)
    except Exception as e:  # noqa: BLE001
        return [], [], [f"Guidance retrieval failed ({type(e).__name__}); official guidance is linked below "
                         "instead."], _fin(stats, t0)


def _fin(stats: dict, t0: float) -> dict:
    import time

    stats["methods"] = sorted(stats["methods"])
    stats["latency_ms"] = round((time.perf_counter() - t0) * 1000, 1)
    return stats


class LocalRetriever:
    """Async wrapper around the in-process BM25 index (always available)."""

    name = "local-bm25"

    def __init__(self, inner: KeywordRetriever | None = None):
        self.inner = inner

    @property
    def complete(self) -> bool:
        return (self.inner or default_retriever()).complete

    async def search(self, query: str, k: int = 3) -> list[Passage]:
        return (self.inner or default_retriever()).search(query, k)


class PgHybridRetriever:
    """Postgres retrieval: full-text (search_knowledge_chunks_text) + pgvector exact search
    (match_knowledge_chunks_v2, filtered on model + pooling) fused with RRF. Without an embedding provider, or if
    embedding fails (quota/provider), it degrades to keyword-only FTS; if the database fails it falls back to the
    local retriever. Every degradation is recorded in `notes`."""

    name = "postgres-hybrid"
    complete = True

    # BGE v1.5 short-query -> passage retrieval instruction (model card); applied to queries only, never passages.
    QUERY_PREFIX = "Represent this sentence for searching relevant passages: "

    def __init__(self, database_url: str, embedder=None, model: str = "@cf/baai/bge-small-en-v1.5",
                 pooling: str = "mean", fallback=None, per_source: int | None = 2):
        self.url, self.embedder, self.model, self.pooling = database_url, embedder, model, pooling
        self.fallback, self.per_source = fallback, per_source
        self.notes: list[str] = []

    async def search(self, query: str, k: int = 3) -> list[Passage]:
        return (await self.search_many([query], k))[0]

    async def search_many(self, queries: list[str], k: int = 3) -> list[list[Passage]]:
        if not queries:
            return []
        try:
            return await self._search_many(queries, k)
        except Exception as e:  # noqa: BLE001 — database unavailable: degrade, never crash
            self.notes.append(f"database retrieval failed ({type(e).__name__}); used local keyword index")
            if self.fallback is None:
                raise
            return [await self.fallback.search(q, k) for q in queries]

    async def _search_many(self, queries: list[str], k: int) -> list[list[Passage]]:
        import psycopg

        vecs: list | None = None
        if self.embedder is not None:
            try:  # with consent only (registry); one batched call for all queries
                vecs = await self.embedder.embed([self.QUERY_PREFIX + q for q in queries])
            except Exception as e:  # noqa: BLE001 — quota exhausted / provider failure
                self.notes.append(f"query embedding unavailable ({type(e).__name__}); keyword-only retrieval")
        out: list[list[Passage]] = []
        async with await psycopg.AsyncConnection.connect(self.url, autocommit=True, connect_timeout=3) as conn:
            for qi, query in enumerate(queries):
                kw_rows = await (await conn.execute(
                    "select chunk_id, content, rank from public.search_knowledge_chunks_any(%s, %s)", (query, k * 3)
                )).fetchall()
                v_rows = []
                if vecs is not None:
                    v_rows = await (await conn.execute(
                        "select chunk_id, content, distance from public.match_knowledge_chunks_v2("
                        "%s::extensions.vector, %s, %s, %s)", (str(vecs[qi]), self.model, self.pooling, k * 3)
                    )).fetchall()
                    if not v_rows and "no stored vectors for this embedding model; keyword-only retrieval" \
                            not in self.notes:
                        self.notes.append("no stored vectors for this embedding model; keyword-only retrieval")
                ids = list({r[0] for r in kw_rows} | {r[0] for r in v_rows})
                meta = {r[0]: r[1:] for r in await (await conn.execute(
                    "select c.id, d.source_key, c.chunk_index, d.title, d.publisher, d.url "
                    "from public.knowledge_chunks c join public.knowledge_documents d on d.id = c.document_id "
                    "where c.id = any(%s)", (ids,))).fetchall()}
                out.append(self._fuse(kw_rows, v_rows, meta, k, query))
        return out

    def _fuse(self, kw_rows, v_rows, meta, k: int, query: str = "") -> list[Passage]:
        def passage(cid, text, score, method):
            sk, idx, title, pub, url = meta[cid]
            return Passage(sk, idx, title, pub, url, text, round(score, 4), method)

        kw = [passage(cid, text, float(r), "KEYWORD_FTS") for cid, text, r in kw_rows]
        if query:  # Q-2 (local validation): prefer passages that cover MORE of the question's content words
            q = _content_terms(query)
            kw.sort(key=lambda p: (-len(q & _content_terms(f"{p.title} {p.text}")), -p.score))
        vl = [passage(cid, text, 1 - float(d), "VECTOR") for cid, text, d in v_rows]
        if not vl:  # keyword-only: keep the FTS label and ranking, apply only the per-source cap
            res, seen = [], {}
            for p in kw:
                if self.per_source is None or seen.get(p.source_key, 0) < self.per_source:
                    seen[p.source_key] = seen.get(p.source_key, 0) + 1
                    res.append(p)
            return res[:k]
        return rrf([kw, vl] if kw else [vl], top=k, per_source=self.per_source)
