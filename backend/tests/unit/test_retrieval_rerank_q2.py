"""Local validation Q-2: full-text candidates are re-ranked by coverage of the question's content words, so a short,
on-topic passage beats a long passage that only repeats common words (real case: 'deposit before viewing' returned
heat/hot-water text first)."""

from app.retrieval.knowledge import PgHybridRetriever, _content_terms


def test_viewing_and_seeing_map_to_the_same_concept():
    assert _content_terms("Should I pay a deposit before viewing?") & _content_terms("insist on seeing the apartment")


def test_fuse_prefers_question_coverage_over_raw_fts_rank():
    r = PgHybridRetriever("postgresql://unused", per_source=None)
    meta = {1: ("boston_top_ten", 0, "Top ten things", "City", "u"), 2: ("boston_scams", 0, "Apartment scams", "City", "u")}
    kw = [(1, "You must pay for heat and hot water unless a written agreement says otherwise.", 0.9),
          (2, "Always insist on seeing the apartment before you pay a deposit or rent it.", 0.2)]
    out = r._fuse(kw, [], meta, 2, "Should I pay a deposit before viewing?")
    assert [p.source_key for p in out] == ["boston_scams", "boston_top_ten"]
