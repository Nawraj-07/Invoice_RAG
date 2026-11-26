"""Unit tests for lexical/path reranking used by firm retrieval."""

from __future__ import annotations

from app.ingest.retrieve import _rerank_hits


def test_rerank_prefers_hans_invoice_over_itr_amount_pages():
    query = "What is the invoice total / amount on the HANS Sumitron invoice?"
    hits = [
        {
            "score": 0.47,
            "document_id": 99,
            "chunk_id": 1,
            "page_number": 47,
            "relative_path": (
                "raw/itr_downloads/2022-23/General/"
                "CBDT_e-Filing_ITR_6_Validation_Rules.pdf"
            ),
            "text": 'Sum of figure mentioned at column "Amount" if clause 43B',
        },
        {
            "score": 0.42,
            "document_id": 1,
            "chunk_id": 6,
            "page_number": 1,
            "relative_path": "sample_bot_hans_sumitron.pdf",
            "text": (
                "Sub Total\n2,50,000.00\nCGST9 (9%)\n22,500.00\n"
                "SGST9 (9%)\n22,500.00\nTotal\n2,95,000.00\nBalance Due"
            ),
        },
        {
            "score": 0.45,
            "document_id": 2,
            "chunk_id": 10,
            "page_number": 1,
            "relative_path": "sample_dl_format_hans_sumitron.pdf",
            "text": "HANS I TECH PVT LTD TAX INVOICE SUMITRON EXPORT",
        },
    ]

    ranked = _rerank_hits(query, hits)
    assert ranked[0]["relative_path"].startswith("sample_")
    assert "hans" in ranked[0]["relative_path"] or "sumitron" in ranked[0][
        "relative_path"
    ]


def test_rerank_boosts_gst_lines_for_tax_questions():
    query = "Is GST / tax shown on the Hans Sumitron invoice?"
    hits = [
        {
            "score": 0.59,
            "document_id": 50,
            "chunk_id": 1,
            "page_number": 24,
            "relative_path": "raw/itr_downloads/2023-24/General/ITR6.pdf",
            "text": "Central Goods & Service Tax (CGST) + State Goods",
        },
        {
            "score": 0.40,
            "document_id": 1,
            "chunk_id": 5,
            "page_number": 1,
            "relative_path": "sample_bot_hans_sumitron.pdf",
            "text": "Advertisement Charges 9% 22,500.00 CGST SGST Total In Words",
        },
    ]

    ranked = _rerank_hits(query, hits)
    assert ranked[0]["relative_path"] == "sample_bot_hans_sumitron.pdf"


def test_rerank_prefers_246md_filename_over_other_master_directions():
    query = (
        "From the indexed RBI Master Directions PDF (246MD), "
        "what topic does that Master Direction cover?"
    )
    hits = [
        {
            "score": 0.55,
            "document_id": 360,
            "chunk_id": 1,
            "page_number": 1,
            "relative_path": (
                "raw/rbi_downloads/Notifications/Master_Directions/"
                "02MD787706E669D641C090B415DBE22DEE29.PDF"
            ),
            "text": "This Master Direction incorporates updated guidelines",
        },
        {
            "score": 0.40,
            "document_id": 496,
            "chunk_id": 2,
            "page_number": 1,
            "relative_path": (
                "raw/rbi_downloads/Notifications/Master_Directions/246MD.PDF"
            ),
            "text": (
                "Reserve Bank of India (Local Area Banks – Miscellaneous) "
                "Directions, 2025"
            ),
        },
    ]

    ranked = _rerank_hits(query, hits)
    assert "246MD" in ranked[0]["relative_path"]
