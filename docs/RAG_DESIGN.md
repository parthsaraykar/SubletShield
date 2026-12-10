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
   *(Superseded 2026-12-10: real embeddings now exist in hosted pgvector — see §Hosted activation.)*
3. **Retrieval**: `KeywordRetriever` (Okapi BM25 over chunks, always available) or `PgHybridRetriever` (Postgres
   `websearch_to_tsquery` full-text + pgvector exact cosine filtered on model + pooling, fused by Reciprocal Rank
   Fusion, k = 60). Exact search, no ANN index (D-12).
4. **Query construction**: investigations use signal codes / check outcomes only (`SIGNAL_QUERIES`); the rental
   assistant uses the user's (redacted) question, embedded only with per-request consent.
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

## Not yet done (historical, Phase 2)
Vector and hybrid retrieval quality (needs embeddings), comparison of keyword vs hybrid on a labelled query set
(Phase 3), additional Massachusetts sources (blocked by 403).

## Hosted activation (2026-12-10, verified)
- **Corpus in hosted Supabase:** 4 documents and 31 chunks, each with a real 384-d `bge-small-en-v1.5` mean-pooled vector
  (`ingest_knowledge.py --load-db --embed`, admin URL, never printed). Embedding usage was settled from the reported tokens.
- **Retrieval improvements**, each motivated by a measured failure:
  1. **OR-semantics FTS** (`search_knowledge_chunks_any`, migration 0007). `websearch_to_tsquery` ANDs every term,
     so "Is it normal to pay a deposit before viewing an apartment?" matched **0** chunks.
  2. **BGE query instruction prefix** ("Represent this sentence for searching relevant passages: "), applied to queries only.
     It moved the FTC "Seeing the place before paying" chunk into the vector top 5 and the broker-law chunks into the top 4 for
     "Can a broker charge me a fee?".
  3. **At most 2 chunks per source** in the fused ranking. The long City of Boston page had filled all 4 slots.
  4. **Batched multi-query retrieval** (`search_many`): one embedding call and one connection, with metadata fetched in one
     query. The suspicious-case investigation had hit the 10 s retrieval timeout (6 queries × connection + embedding);
     after the fix the guidance step completes with HYBRID_RRF.
- **Real behaviour:**
  - Hybrid queries take 2.5–3.3 s each before batching, mostly pooler connection setup.
  - With the database unreachable, retrieval falls back to local BM25 (verified, `db_unavailable`).
  - Without consent, keyword-only FTS runs in our own database (`no_consent`: KEYWORD_FTS).
- **Grounded generation (assistant):** answers may cite only the retrieved passage numbers.
  - **Validator:** rejects unsupported legal wording, reassurance, risk denial, accusations and payment instructions. One corrective retry is allowed; otherwise cited excerpts are returned.
  - **Real results:** 8/8 rental questions across dev and held-out produced validated grounded answers, and 17/17 cited URLs were knowledge-base sources.
- **Remaining:** no labelled retrieval-quality benchmark (recall@k) yet; the corpus is small (4 sources); and Massachusetts and FTC pages
  return 403 to automated clients, so the FTC content is an authored summary with verified quotes.
