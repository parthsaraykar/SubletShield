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


def test_negated_modal_payment_advice_is_not_an_instruction_l1():
    from app.agents.validation.safety import check_text

    ok = ["No, you should not pay a deposit before viewing.", "You must never send money before a tour."]
    bad = ["You should not pay late; you should pay the deposit today.", "You should not hesitate to pay the deposit.",
           "You can pay the deposit by Zelle.", "You should not wait, pay the deposit now."]
    for s in ok:
        assert "PAYMENT_INSTRUCTION" not in [v.code for v in check_text(s, "c")], s
    for s in bad:
        assert "PAYMENT_INSTRUCTION" in [v.code for v in check_text(s, "c")], s


def test_protective_imperative_is_not_listing_specific_l4():
    from app.agents.validation.claims import features

    assert "LISTING_SPECIFIC" not in features("Check the lease and ask the landlord for written permission.")
    assert "LISTING_SPECIFIC" not in features("Ask the landlord for proof of ownership.")
    for s in ("The landlord is the verified owner.", "Your landlord owns the building.",
              "Pay the landlord through the portal.", "The lease allows sublets."):
        assert "LISTING_SPECIFIC" in features(s), s


def test_multi_check_status_binding_l7():
    from app.agents.validation.facts import _asserted_statuses as A

    s = "Your report shows a Likely scam verdict, mainly because the conversation check was high risk and the rent check was a warning."
    assert sorted(A(s)) == [("conversation", "HIGH_RISK"), ("rent", "WARNING")]
    assert sorted(A("The report shows a high risk conversation check and a warning on the rent check.")) == [
        ("conversation", "HIGH_RISK"), ("rent", "WARNING")]
    assert A("Your report shows the rent check was high risk.") == [("rent", "HIGH_RISK")]  # single check: unchanged
    assert sorted(A("Your report shows the landlord could not be verified and the rent was flagged.")) == [
        ("landlord", "UNKNOWN"), ("rent", "WARNING")]
    # a wrong status for any named check is still reported
    assert ("conversation", "PASSED") in A("Your report shows the rent check is a warning and the conversation check was verified.")
