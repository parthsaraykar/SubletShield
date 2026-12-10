"""SW: retrieval over the knowledge base (real ingested chunks when the local cache exists; otherwise the committed
authored notes). Keyword BM25 only — no embeddings are fabricated."""
from app.agents.pipeline import run_analysis
from app.providers.fixtures import load_scenarios
from app.providers.registry import fixture_providers
from app.retrieval.knowledge import SIGNAL_QUERIES, KeywordRetriever, Passage, default_retriever, rrf


def test_signal_queries_retrieve_matching_sections():
    r = default_retriever()
    assert "gift cards" in r.search(SIGNAL_QUERIES["GIFT_CARD_PAYMENT"], 1)[0].text.lower()
    assert "tax assessment" in r.search(SIGNAL_QUERIES["LANDLORD_UNVERIFIED"], 1)[0].text.lower()


def test_unrelated_query_returns_nothing():
    assert default_retriever().search("zebra quantum volcano", 3) == []


def test_rrf_fuses_and_deduplicates():
    a = Passage("d", 1, "t", "p", "u", "x", 1, "K")
    b = Passage("d", 2, "t", "p", "u", "y", 1, "K")
    fused = rrf([[a, b], [b]], top=2)
    assert [p.chunk_index for p in fused] == [2, 1] and fused[0].method == "HYBRID_RRF"


async def test_report_guidance_citations_resolve_to_stored_chunks():
    sc = load_scenarios()["high_risk_payment_scam"]
    rep = await run_analysis(sc.input, fixture_providers(sc), demo_scenario=sc.id, engine_timeout_s=1)
    assert rep.guidance
    cits = {c.id for c in rep.citations}
    r = default_retriever()
    stored = {f"{c['source_key']}#{c['index']}": c["text"] for c in r.chunks}
    for g in rep.guidance:
        assert g.citation_id in cits
        assert stored[g.chunk_ref].startswith(g.passage[:200])  # passage is real stored text


async def test_retrieval_failure_becomes_limitation_not_crash():
    from app.retrieval.knowledge import retrieve_guidance

    class Broken(KeywordRetriever):
        def __init__(self):
            pass

        def search(self, q, k=3):
            raise RuntimeError("db down")
    sc = load_scenarios()["high_risk_payment_scam"]
    rep = await run_analysis(sc.input, fixture_providers(sc), demo_scenario=sc.id, engine_timeout_s=1)
    passages, cits, lim = retrieve_guidance(rep.checks, Broken())
    assert passages == [] and "failed" in lim[0]
