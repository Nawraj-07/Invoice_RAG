"""D6 citation: claim support checked across all chunks for a path/page."""

from __future__ import annotations

from app.chat.citations import validate_claim_citations


def test_citation_accepts_if_any_page_chunk_supports_claim():
    answer = (
        "- Seller is HANS I TECH on the invoice "
        "(sample_bot_hans_sumitron.pdf, p.1)"
    )
    hits = [
        {
            "relative_path": "sample_bot_hans_sumitron.pdf",
            "page_number": 1,
            "text": "Header only — company logo",
            "chunk_id": 1,
        },
        {
            "relative_path": "sample_bot_hans_sumitron.pdf",
            "page_number": 1,
            "text": "Seller HANS I TECH PVT LTD TAX INVOICE",
            "chunk_id": 2,
        },
    ]
    cleaned, warnings, supported = validate_claim_citations(
        answer, hits, enabled=True, require_claim_relevance=True
    )
    assert supported is True
    assert "irrelevant_citation" not in " ".join(warnings)
    assert "HANS" in cleaned
