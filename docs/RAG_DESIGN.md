# RAG Design (knowledge base kb-v1)

## Purpose and limits
Retrieval supplies authoritative consumer guidance that *explains* detected warning signs and next steps. It never
decides the verdict and never proves anything about a specific landlord.

## Corpus (`data/knowledge/sources.json`, manifest `data/knowledge/manifest_kb-v1.json`)
| Source key | Publisher | Ingestion | Chunks | Repository content |
|---|---|---|---|---|
| ftc_rental_listing_scams_note | SubletShield (authored summary of FTC guidance) | authored_summary | 8 | full text committed (own text + verified short quotes) |
| boston_top_ten_tenants_landlords | City of Boston | automated (robots.txt allowed) | 10 | **not committed** (git-ignored cache); checksums only |
| boston_broker_fees_law | City of Boston OHS | automated | 3 | not committed |
| boston_shared_living_resources | City of Boston | automated | 10 | not committed |
The FTC page and mass.gov return 403/404 to automated clients; they are not scraped. City of Boston reuse terms
were not reviewed, so their text stays out of the repository and review bundle.

## Pipeline
1. **Ingestion** (`backend/ingest_knowledge.py`): robots.txt check → fetch → HTML cleaning (main element, site-chrome
   removal; iterated three times after inspecting real chunks — negative findings: ".gov banner", "Boston.gov
   Search", multilingual link lists) → section-aware chunking (new chunk per heading, ≤ 900 chars) → SHA-256 per
   document and chunk → optional Postgres load.
2. **Embeddings** (when AI is configured): `@cf/baai/bge-small-en-v1.5`, 384-d, **mean pooling for both indexing and
   queries** (Cloudflare docs: mean and cls vectors are incompatible). Model and pooling are stored per chunk.
   **No embeddings have been generated yet (no credentials); none are fabricated.**
3. **Retrieval**: `KeywordRetriever` (Okapi BM25 over chunks, always available) or `PgHybridRetriever` (Postgres
   `websearch_to_tsquery` full-text + pgvector exact cosine filtered on model + pooling, fused by Reciprocal Rank
   Fusion, k = 60). Exact search, no ANN index (D-12).
4. **Query construction** from signal codes / check outcomes only (`SIGNAL_QUERIES`) — no user text.
5. **Report integration**: `guidance[]` passages (exact stored chunk text, `chunk_ref`, score, method) + citations;
   the report validator requires every guidance citation to resolve; retrieval failure becomes a stated limitation.

## Observed retrieval (real corpus, keyword BM25, 2026-12-10)
| Query (signal) | Top chunk | Score |
|---|---|---|
| GIFT_CARD_PAYMENT | ftc note §Payment methods | 31.26 |
| NO_TOUR_OR_OWNER_AWAY | ftc note §Seeing the place before paying | 18.32 |
| LANDLORD_UNVERIFIED | ftc note §Checking who owns the property | 27.51 |
| URGENCY_PRESSURE | ftc note §Pressure to decide quickly | 23.07 |
| SENSITIVE_INFO_EARLY | ftc note §Requests for personal information | 26.66 |
| BROKER | Boston broker-fee law | 14.82 |
Before section-aware chunking, LANDLORD_UNVERIFIED retrieved the "Prices that look too good" chunk (sections were
merged) — fixed by splitting per heading. A Postgres FTS run over the real corpus is exercised in
`test_real_corpus_ingestion_and_postgres_keyword_retrieval`.

## Not yet done
Vector and hybrid retrieval quality (needs embeddings), comparison of keyword vs hybrid on a labelled query set
(Phase 3), additional Massachusetts sources (blocked by 403).
