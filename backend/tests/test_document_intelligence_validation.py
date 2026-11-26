"""Unit tests for upload validation and financial Decimal metrics."""

from __future__ import annotations

from decimal import Decimal

from app.document_intelligence.analysis import compute_financial_metrics, extract_amounts
from app.document_intelligence.validation import validate_batch_limits, validate_upload


def test_reject_exe_by_extension():
    result = validate_upload(filename="malware.exe", data=b"MZ\x90\x00fake")
    assert result.ok is False
    assert "Rejected" in (result.error or "") or "Unsupported" in (result.error or "")


def test_reject_macro_enabled():
    result = validate_upload(filename="book.xlsm", data=b"PK\x03\x04fake")
    assert result.ok is False


def test_reject_zip_archive():
    result = validate_upload(filename="docs.zip", data=b"PK\x03\x04")
    assert result.ok is False


def test_pdf_magic_mismatch():
    result = validate_upload(filename="a.pdf", data=b"not a pdf")
    assert result.ok is False
    assert "signature" in (result.error or "").lower()


def test_valid_pdf_small(tmp_path=None):
    import fitz

    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 72), "Invoice total Rs. 1,250.00")
    data = doc.tobytes()
    doc.close()
    result = validate_upload(filename="invoice.pdf", data=data)
    assert result.ok is True
    assert result.mime_type == "application/pdf"
    assert result.page_count == 1


def test_batch_limits():
    assert validate_batch_limits([1] * 11) is not None
    assert validate_batch_limits([10]) is None


def test_extract_amounts_and_metrics():
    amounts = extract_amounts("Total Rs. 1,250.50 and INR 10.00")
    assert Decimal("1250.50") in amounts
    metrics = compute_financial_metrics(["Amount 100", "Amount 50.5"])
    assert metrics["amount_count"] >= 2
    assert Decimal(metrics["sum"]) == Decimal("100") + Decimal("50.5")
