"""SW: retrieval over the knowledge base (real ingested chunks when the local cache exists; otherwise the committed
authored notes). Keyword BM25 only — no embeddings are fabricated."""
from app.agents.pipeline import run_analysis
from app.providers.fixtures import load_scenarios
from app.providers.registry import fixture_providers
from app.retrieval.knowledge import SIGNAL_QUERIES, Passage, default_retriever, rrf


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

    class Broken:
        name = "broken"

        async def search(self, q, k=3):
            raise RuntimeError("db down")
    sc = load_scenarios()["high_risk_payment_scam"]
    rep = await run_analysis(sc.input, fixture_providers(sc), demo_scenario=sc.id, engine_timeout_s=1)
    passages, cits, lim, stats = await retrieve_guidance(rep.checks, Broken())
    assert passages == [] and "failed" in lim[0] and stats["retriever"] == "broken"


async def test_graph_invokes_the_configured_retriever():
    """Integration: the LangGraph node must call the retriever from the ProviderSet (not a hard-coded path)."""
    from app.agents.pipeline import ProviderSet
    from app.retrieval.knowledge import LocalRetriever

    calls = []

    class Spy(LocalRetriever):
        name = "spy"

        async def search(self, q, k=3):
            calls.append(q)
            return await super().search(q, k)
    sc = load_scenarios()["high_risk_payment_scam"]
    ps = ProviderSet(**{**fixture_providers(sc).__dict__, "retriever": Spy()})
    rep = await run_analysis(sc.input, ps, demo_scenario=sc.id, engine_timeout_s=1)
    assert calls and rep.guidance
    node = next(t for t in rep.execution_trace if t.node == "retrieve_guidance")
    assert "retriever=spy" in node.detail and "chunks=" in node.detail and "latency_ms=" in node.detail
