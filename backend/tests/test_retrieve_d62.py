"""D6.2 retrieval precision / FTS safety unit tests (no live Qdrant)."""

from __future__ import annotations

from app.ingest.retrieve import (
    _filter_itc_offtopic_banking,
    _fts_identifier_tokens,
    _fts_query_text,
    _is_gst_statutory_query,
    _rerank_hits,
)


def test_fts_query_prefers_identifiers_over_prose():
    q = _fts_query_text(
        "Explain ITC eligibility under section 16 with firm document support",
        "Explain ITC eligibility under section 16 with firm document support",
    )
    low = q.lower()
    assert "section 16" in low or "itc" in low
    assert "explain" not in low
    assert "eligibility" not in low or "section" in low


def test_fts_identifiers_include_rule_46():
    idents = _fts_identifier_tokens(
        "What are the mandatory fields on a GST tax invoice under Rule 46?",
        "What are the mandatory fields on a GST tax invoice under Rule 46?",
    )
    joined = " ".join(idents).lower()
    assert "rule 46" in joined


def test_gst_statutory_detector_rule46_and_itc():
    assert _is_gst_statutory_query(
        "What are the mandatory fields on a GST tax invoice under Rule 46?"
    )
    assert _is_gst_statutory_query(
        "Explain ITC eligibility under section 16"
    )
    assert not _is_gst_statutory_query("How do I prepare a bank reconciliation?")


def test_bank_gn_filtered_for_rule46_but_kept_for_banking():
    hits = [
        {
            "chunk_id": 1,
            "relative_path": "raw/Rag/Guidance Note_Audit of Banks_2026.pdf",
            "text": "Rule 46 of the CGST Rules",
            "score": 0.9,
            "base_score": 0.9,
        },
        {
            "chunk_id": 2,
            "relative_path": "sample_bot_hans_sumitron.pdf",
            "text": "Tax Invoice GSTIN",
            "score": 0.8,
            "base_score": 0.8,
        },
    ]
    filtered = _filter_itc_offtopic_banking(
        "What are the mandatory fields on a GST tax invoice under Rule 46?",
        hits,
    )
    paths = [h["relative_path"] for h in filtered]
    assert all("Audit of Banks" not in p for p in paths)
    assert any("hans" in p.lower() for p in paths)

    banking = _filter_itc_offtopic_banking(
        "Guidance for banking audit nostro suspense",
        hits,
    )
    assert any("Audit of Banks" in h["relative_path"] for h in banking)

    cross = _filter_itc_offtopic_banking(
        "For a bank, how does GST Rule 46 interact with invoice documentation "
        "in the Guidance Note?",
        hits,
    )
    assert any("Audit of Banks" in h["relative_path"] for h in cross)


def test_bank_gn_filter_never_empties():
    hits = [
        {
            "chunk_id": 1,
            "relative_path": "raw/Rag/Guidance Note_Audit of Banks_2026.pdf",
            "text": "Rule 46",
            "score": 0.9,
            "base_score": 0.9,
        }
    ]
    out = _filter_itc_offtopic_banking("GST tax invoice under Rule 46", hits)
    assert len(out) == 1  # fallback keep


def test_path_boost_amplifies_when_preferred_types_absent():
    query = "ITC section 16 eligibility"
    hits = [
        {
            "chunk_id": 1,
            "score": 0.5,
            "base_score": 0.5,
            "relative_path": "Audit_Tax/Audit_Tax_0012.pdf",
            "doc_type": "other",
            "text": "input tax credit section 17(5)",
        },
        {
            "chunk_id": 2,
            "score": 0.55,
            "base_score": 0.55,
            "relative_path": "raw/itr_downloads/x.pdf",
            "doc_type": "other",
            "text": "section 16 salary",
        },
    ]
    ranked = _rerank_hits(
        query,
        hits,
        preferred_doc_types=["statute", "rules"],
        path_boost_substrings=["Audit_Tax"],
    )
    assert ranked[0]["chunk_id"] == 1


def test_rrf_still_exported():
    from app.ingest.retrieve import reciprocal_rank_fusion

    a = [{"chunk_id": 1, "score": 0.9, "base_score": 0.9, "text": "a"}]
    b = [{"chunk_id": 1, "score": 0.5, "base_score": 0.5, "text": "a"}]
    assert reciprocal_rank_fusion([a, b])[0]["chunk_id"] == 1
