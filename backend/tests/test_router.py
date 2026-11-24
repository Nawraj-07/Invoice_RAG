"""Tests for query classification / routing."""

from __future__ import annotations

from app.chat.router import (
    ROUTE_CALCULATION,
    ROUTE_CONVERSATIONAL,
    ROUTE_FIRM,
    ROUTE_GENERAL,
    ROUTE_HYBRID,
    ROUTE_PROFESSIONAL,
    ROUTE_WEB,
    ROUTE_WRITING,
    classify_query,
    privacy_safe_search_query,
)


def test_conversational_routing():
    for question in ["Hello", "Hi", "Thank you", "What can you do?"]:
        assert (
            classify_query(question, use_llm=False) == ROUTE_CONVERSATIONAL
        ), question


def test_general_knowledge_people_and_concepts():
    cases = [
        "Who is Amitabh Bachchan?",
        "Amitabh Bachchan kon h?",
        "What is artificial intelligence?",
        "Explain photosynthesis.",
        "Who was Albert Einstein?",
    ]
    for question in cases:
        assert (
            classify_query(question, use_llm=False) == ROUTE_GENERAL
        ), question


def test_professional_routing():
    cases = [
        "What is double-entry bookkeeping?",
        "Explain GST input tax credit",
        "Company ka annual return kab file hota hai?",
    ]
    for question in cases:
        route = classify_query(question, use_llm=False)
        assert route in {ROUTE_PROFESSIONAL, ROUTE_GENERAL}, (
            question,
            route,
        )


def test_firm_document_routing():
    cases = [
        "Who is the vendor on the HANS I TECH invoice?",
        "What is the turnover of our client ABC?",
        "Summarize our firm's internal audit policy",
        "Is invoice mein vendor kaun hai?",
        "What is the RBI circular reference number on 246MD?",
        "According to the Draft Audit Engagement Letter, which SA is cited?",
        "Does Media Interactions.pdf contain press transcripts?",
        "Hans Sumitron invoice ka total kitna hai?",
        "Hans invoice ka total kitna hai?",
        "Cite section 999ZZZ of the Companies Act from our firm PDFs.",
        "Is there an Ind AS 116 lease schedule for client ABC in our files?",
    ]
    for question in cases:
        assert classify_query(question, use_llm=False) == ROUTE_FIRM, question


def test_named_corpus_not_hijacked_by_circular_keyword():
    # "circular" alone would look web-like; MD code must force firm.
    assert (
        classify_query(
            "What is the circular reference on 246MD.PDF?",
            use_llm=False,
        )
        == ROUTE_FIRM
    )


def test_firm_mandatory_hamare_documents():
    q = "Hamare documents ke hisaab se tax audit kab applicable hota hai?"
    assert classify_query(q, use_llm=False) == ROUTE_FIRM


def test_web_search_routing():
    cases = [
        "Find the latest GST notifications",
        "What are the latest RBI policy updates?",
        "Find recent Indian tax law amendments",
    ]
    for question in cases:
        assert classify_query(question, use_llm=False) == ROUTE_WEB, question


def test_hybrid_routing():
    question = (
        "Explain the latest GST amendment and how it affects our client's accounting"
    )
    assert classify_query(question, use_llm=False) == ROUTE_HYBRID


def test_calculation_routing():
    assert (
        classify_query("Calculate GST at 18% on 10000", use_llm=False)
        == ROUTE_CALCULATION
    )


def test_writing_routing():
    assert (
        classify_query("Help me write an email to the client", use_llm=False)
        == ROUTE_WRITING
    )


def test_privacy_safe_search_query_strips_client():
    safe = privacy_safe_search_query(
        "Explain the latest GST amendment for our client ABC Corp turnover"
    )
    assert "ABC" not in safe
    assert "turnover" not in safe.lower()
