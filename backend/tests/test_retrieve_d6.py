"""D6 retrieval optimization unit tests (no live Qdrant required)."""

from __future__ import annotations

import pytest

from app.ingest.query_rewrite import expand_retrieval_query, should_rewrite
from app.ingest.retrieve import (
    _diversify_by_document,
    _fts_query_text,
    _merge_hits_best,
    _rerank_hits,
    reciprocal_rank_fusion,
)


def test_rrf_prefers_items_high_in_both_lists():
    dense = [
        {"chunk_id": 1, "score": 0.9, "base_score": 0.9, "text": "a", "relative_path": "a.pdf"},
        {"chunk_id": 2, "score": 0.8, "base_score": 0.8, "text": "b", "relative_path": "b.pdf"},
        {"chunk_id": 3, "score": 0.7, "base_score": 0.7, "text": "c", "relative_path": "c.pdf"},
    ]
    fts = [
        {"chunk_id": 3, "score": 0.85, "base_score": 0.85, "text": "c", "relative_path": "c.pdf"},
        {"chunk_id": 1, "score": 0.5, "base_score": 0.5, "text": "a", "relative_path": "a.pdf"},
        {"chunk_id": 99, "score": 0.4, "base_score": 0.4, "text": "z", "relative_path": "z.pdf"},
    ]
    fused = reciprocal_rank_fusion([dense, fts])
    # chunk 1 and 3 appear in both — should outrank fts-only 99
    top_ids = [h["chunk_id"] for h in fused[:3]]
    assert 1 in top_ids
    assert 3 in top_ids
    assert fused[0]["chunk_id"] in {1, 3}


def test_merge_keeps_strongest_and_provenance():
    a = [{"chunk_id": 5, "score": 0.4, "base_score": 0.4, "dense_rank": 2, "text": "x"}]
    b = [{"chunk_id": 5, "score": 0.7, "base_score": 0.7, "fts_rank": 1, "text": "y"}]
    merged = _merge_hits_best(a, b)
    assert len(merged) == 1
    assert merged[0]["score"] == 0.7
    assert merged[0]["dense_rank"] == 2
    assert merged[0]["fts_rank"] == 1


def test_rerank_does_not_double_count_bonus_when_score_already_boosted():
    query = "What is the invoice total on the HANS Sumitron invoice?"
    hit = {
        "score": 0.90,  # already boosted
        "base_score": 0.42,
        "document_id": 1,
        "chunk_id": 6,
        "page_number": 1,
        "relative_path": "sample_bot_hans_sumitron.pdf",
        "text": "Sub Total 2,50,000.00 Total 2,95,000.00 Balance Due HANS",
    }
    ranked = _rerank_hits(query, [hit])
    # Bonus applied from base_score (0.42), not from the already-inflated 0.90.
    assert ranked[0]["base_score"] == 0.42
    assert ranked[0]["score"] > 0.42
    assert ranked[0]["rerank_bonus"] > 0
    # If bonuses had compounded onto 0.90, score would be >= 0.90 + bonus.
    assert ranked[0]["score"] == pytest.approx(0.42 + ranked[0]["rerank_bonus"])


def test_diversify_caps_per_document():
    hits = [
        {"chunk_id": i, "document_id": 1 if i < 5 else 2, "score": 1.0 - i * 0.01}
        for i in range(8)
    ]
    out = _diversify_by_document(hits, max_per_doc=2)
    # First two from doc1, then doc2 items, then deferred extras at end
    first_docs = [h["document_id"] for h in out[:4]]
    assert first_docs.count(1) == 2


def test_fts_query_prefers_identifiers():
    q = _fts_query_text(
        "Explain ITC eligibility under section 16 and Rule 36",
        "ITC claim kar sakte hain kya section 16",
    )
    low = q.lower()
    assert "section" in low or "16" in low
    assert "itc" in low or "rule" in low


def test_query_rewrite_expands_itc_topic():
    out = expand_retrieval_query(
        "Can I claim ITC if supplier has not filed GSTR-1?",
        topic_id="itc",
        domain_search_terms=["GSTR-2B supplier reporting"],
    )
    assert out["skipped_reason"] is None
    assert out["expansions_used"]
    assert "GSTR-1" in out["identifiers"][0].upper().replace(" ", "") or any(
        "gstr" in x.lower() for x in out["identifiers"] + out["expansions_used"]
    )


def test_query_rewrite_skips_greeting():
    assert should_rewrite("hello") is False
    out = expand_retrieval_query("hello")
    assert out["skipped_reason"]


def test_query_rewrite_skips_calc():
    assert should_rewrite("Calculate GST at 18% on 10000") is False


def test_legacy_rerank_regression_hans():
    query = "What is the invoice total / amount on the HANS Sumitron invoice?"
    hits = [
        {
            "score": 0.47,
            "base_score": 0.47,
            "document_id": 99,
            "chunk_id": 1,
            "page_number": 47,
            "relative_path": "raw/itr_downloads/2022-23/General/CBDT.pdf",
            "text": 'Sum of figure mentioned at column "Amount"',
        },
        {
            "score": 0.42,
            "base_score": 0.42,
            "document_id": 1,
            "chunk_id": 6,
            "page_number": 1,
            "relative_path": "sample_bot_hans_sumitron.pdf",
            "text": "Sub Total\n2,50,000.00\nTotal\n2,95,000.00\nBalance Due",
        },
    ]
    ranked = _rerank_hits(query, hits)
    assert "hans" in ranked[0]["relative_path"]
