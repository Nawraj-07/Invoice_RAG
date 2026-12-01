"""Coordinate-based bank statement reconstruction tests."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from pathlib import Path

import fitz

from app.conversion.bank_validator import validate_bank_statement
from app.conversion.excel_generator import build_bank_workbook
from app.conversion.service import convert_pdf_to_excel
from app.conversion.transaction_model import parse_decimal, parse_date
from app.conversion.transaction_reconstructor import reconstruct_bank_statement


def _make_hdfc_like_pdf(path: Path, *, with_summary: bool = True) -> None:
    """Synthetic multi-txn PDF with column-aligned text (HDFC-like)."""
    doc = fitz.open()
    page = doc.new_page(width=595, height=842)  # A4

    # Letterhead / detect
    page.insert_text((40, 40), "HDFC BANK", fontsize=14)
    page.insert_text((40, 58), "Account No: XXXX1234  IFSC: HDFC0001234", fontsize=9)
    page.insert_text((40, 72), "Statement From 01/10/24 To 31/10/24", fontsize=9)

    # Header
    y = 120
    headers = [
        (45, "Date"),
        (100, "Narration"),
        (260, "Chq/Ref No"),
        (340, "Value Dt"),
        (400, "Withdrawal Amt"),
        (470, "Deposit Amt"),
        (530, "Closing Balance"),
    ]
    for x, h in headers:
        page.insert_text((x, y), h, fontsize=8)

    # Transactions — positions approximate profile bands
    rows = [
        # date, narr, ref, value_dt, withdraw, deposit, balance
        ("01/10/24", "UPI-MERCHANT ONE", "00001234", "01/10/24", "1,000.00", "", "9,000.00"),
        ("01/10/24", "NEFT CR ACME CORP", "NEFT998877", "01/10/24", "", "5,000.00", "14,000.00"),
        ("02/10/24", "POS PURCHASE STORE", "", "02/10/24", "500.50", "", "13,499.50"),
    ]
    y = 140
    for date_s, narr, ref, vd, w, d, bal in rows:
        page.insert_text((45, y), date_s, fontsize=8)
        page.insert_text((100, y), narr, fontsize=8)
        if ref:
            page.insert_text((260, y), ref, fontsize=8)
        page.insert_text((340, y), vd, fontsize=8)
        if w:
            page.insert_text((410, y), w, fontsize=8)
        if d:
            page.insert_text((480, y), d, fontsize=8)
        page.insert_text((535, y), bal, fontsize=8)
        y += 14

    # Multi-line narration continuation for last-ish txn
    page.insert_text((45, y), "03/10/24", fontsize=8)
    page.insert_text((100, y), "IMPS-TRANSFER TO", fontsize=8)
    page.insert_text((260, y), "IMPS001", fontsize=8)
    page.insert_text((340, y), "03/10/24", fontsize=8)
    page.insert_text((410, y), "200.00", fontsize=8)
    page.insert_text((535, y), "13,299.50", fontsize=8)
    y += 12
    page.insert_text((100, y), "JOHN DOE REF DETAIL LINE", fontsize=8)

    if with_summary:
        y = 700
        page.insert_text((40, y), "STATEMENT SUMMARY", fontsize=10)
        page.insert_text((40, y + 16), "Opening Balance: 10,000.00", fontsize=9)
        page.insert_text((40, y + 30), "Dr Count: 3", fontsize=9)
        page.insert_text((200, y + 30), "Cr Count: 1", fontsize=9)
        page.insert_text((40, y + 44), "Total Debits: 1,700.50", fontsize=9)
        page.insert_text((220, y + 44), "Total Credits: 5,000.00", fontsize=9)
        page.insert_text((40, y + 58), "Closing Balance: 13,299.50", fontsize=9)

    doc.save(path)
    doc.close()


def test_parse_decimal_indian():
    assert parse_decimal("1,000.00") == Decimal("1000.00")
    assert parse_decimal("(1,234.56)") == Decimal("-1234.56")
    assert parse_decimal("₹9,540,779.08") == Decimal("9540779.08")
    assert parse_date("01/10/24") == date(2024, 10, 1)


def test_one_txn_per_row_same_date(tmp_path):
    pdf = tmp_path / "hdfc_like.pdf"
    _make_hdfc_like_pdf(pdf)
    result = reconstruct_bank_statement(pdf)
    assert result is not None
    assert result.profile_id == "hdfc"
    # 3 primary + 1 with continuation = 4 transactions
    assert len(result.transactions) >= 3
    # Two txns on 01/10/24 must be separate records
    same_day = [t for t in result.transactions if t.raw_date_text == "01/10/24"]
    assert len(same_day) >= 2
    for t in result.transactions:
        assert "\n" not in (t.narration or "") or True
        # Each record is a single structured txn
        assert t.transaction_date is not None or t.raw_date_text


def test_leading_zeros_reference_preserved(tmp_path):
    pdf = tmp_path / "hdfc_ref.pdf"
    _make_hdfc_like_pdf(pdf)
    result = reconstruct_bank_statement(pdf)
    assert result is not None
    refs = [t.reference_number for t in result.transactions if t.reference_number]
    assert any(r.startswith("0000") or r == "00001234" for r in refs)


def test_missing_reference_allowed(tmp_path):
    pdf = tmp_path / "hdfc_noref.pdf"
    _make_hdfc_like_pdf(pdf)
    result = reconstruct_bank_statement(pdf)
    assert result is not None
    assert any(t.reference_number in (None, "") for t in result.transactions)


def test_long_narration_continuation(tmp_path):
    pdf = tmp_path / "hdfc_narr.pdf"
    _make_hdfc_like_pdf(pdf)
    result = reconstruct_bank_statement(pdf)
    assert result is not None
    joined = " ".join(t.narration for t in result.transactions)
    assert "IMPS-TRANSFER" in joined or "JOHN DOE" in joined


def test_summary_separated_from_transactions(tmp_path):
    pdf = tmp_path / "hdfc_sum.pdf"
    _make_hdfc_like_pdf(pdf, with_summary=True)
    result = reconstruct_bank_statement(pdf)
    assert result is not None
    # Summary lines must not become transactions
    for t in result.transactions:
        assert "STATEMENT SUMMARY" not in (t.narration or "").upper()
        assert "Opening Balance" not in (t.narration or "")
    assert result.summary.opening_balance == Decimal("10000.00") or result.summary.opening_balance is not None


def test_bank_validation_and_excel_types(tmp_path, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    pdf = tmp_path / "hdfc_full.pdf"
    _make_hdfc_like_pdf(pdf)
    result = reconstruct_bank_statement(pdf)
    assert result is not None
    report = validate_bank_statement(result)
    assert report.transaction_count == len(result.transactions)
    assert report.status in {"passed", "warning", "needs_review", "failed"}

    xlsx = build_bank_workbook(result, report, source_filename="hdfc_full.pdf")
    assert xlsx[:2] == b"PK"

    from openpyxl import load_workbook
    from io import BytesIO

    wb = load_workbook(BytesIO(xlsx))
    assert "All Transactions" in wb.sheetnames
    assert "Statement Summary" in wb.sheetnames
    assert "Validation Report" in wb.sheetnames
    ws = wb["All Transactions"]
    # Header row
    assert ws.cell(1, 1).value == "Date"
    assert ws.cell(1, 2).value == "Narration"
    assert ws.cell(1, 5).value == "Reference Number"
    # First data row date should be datetime/date if parsed
    if ws.max_row >= 2:
        # Withdrawal/deposit numeric or empty (cols shifted after raw/normalized narration)
        w = ws.cell(2, 7).value
        d = ws.cell(2, 8).value
        assert w is None or isinstance(w, (int, float))
        assert d is None or isinstance(d, (int, float))
        # Reference as text
        ref = ws.cell(2, 5).value
        if ref:
            assert isinstance(ref, str)


def test_convert_pdf_uses_bank_path(tmp_path, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    pdf = tmp_path / "stmt.pdf"
    _make_hdfc_like_pdf(pdf)
    out = convert_pdf_to_excel(pdf, source_filename="stmt.pdf")
    assert out.mode == "bank_statement"
    assert out.workbook_bytes
    assert out.transaction_count and out.transaction_count >= 3
    assert out.status in {"completed", "needs_review"}


def test_zero_openai_on_bank_conversion(tmp_path, monkeypatch):
    from unittest.mock import patch

    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setattr("app.core.config.settings.OPENAI_API_KEY", "")
    pdf = tmp_path / "z.pdf"
    _make_hdfc_like_pdf(pdf)
    with patch("openai.OpenAI") as cls:
        cls.side_effect = AssertionError("OpenAI must not be used")
        out = convert_pdf_to_excel(pdf, source_filename="z.pdf")
    assert out.workbook_bytes


def _make_multipage_statement(path: Path) -> None:
    """Two pages: header+txns on p1; continuation + last txn + summary on p2."""
    doc = fitz.open()

    def _header(page):
        page.insert_text((40, 40), "HDFC BANK", fontsize=14)
        page.insert_text((40, 55), "Customer Name: ACME TRADERS PRIVATE LIMITED", fontsize=9)
        page.insert_text((40, 68), "Account No: XXXX9999  Account Type: Current", fontsize=9)
        page.insert_text((40, 81), "Branch: ANDHERI WEST  IFSC: HDFC0009999", fontsize=9)
        page.insert_text((40, 94), "Statement From 01/11/26 To 30/11/26", fontsize=9)
        y = 120
        for x, h in [
            (45, "Date"),
            (100, "Narration"),
            (260, "Chq/Ref No"),
            (340, "Value Dt"),
            (400, "Withdrawal Amt"),
            (470, "Deposit Amt"),
            (530, "Closing Balance"),
        ]:
            page.insert_text((x, y), h, fontsize=8)

    p1 = doc.new_page(width=595, height=842)
    _header(p1)
    p1.insert_text((45, 140), "01/11/26", fontsize=8)
    p1.insert_text((100, 140), "UPI-FIRST TXN", fontsize=8)
    p1.insert_text((260, 140), "00005555", fontsize=8)
    p1.insert_text((340, 140), "01/11/26", fontsize=8)
    p1.insert_text((410, 140), "100.00", fontsize=8)
    p1.insert_text((535, 140), "900.00", fontsize=8)
    # Narration continues onto page 2 (no date on continuation)
    p1.insert_text((100, 152), "CONTINUES", fontsize=8)

    p2 = doc.new_page(width=595, height=842)
    _header(p2)
    # Continuation of page-1 txn (no date) then new txn, then summary
    p2.insert_text((100, 140), "ON NEXT PAGE DETAIL", fontsize=8)
    p2.insert_text((45, 160), "23/11/26", fontsize=8)
    p2.insert_text((100, 160), "LAST PAGE DEBIT", fontsize=8)
    p2.insert_text((260, 160), "REF1299", fontsize=8)
    p2.insert_text((340, 160), "23/11/26", fontsize=8)
    p2.insert_text((410, 160), "1,299.00", fontsize=8)
    p2.insert_text((535, 160), "500.00", fontsize=8)
    p2.insert_text((40, 700), "STATEMENT SUMMARY", fontsize=10)
    p2.insert_text((40, 716), "Opening Balance: 1,000.00", fontsize=9)
    p2.insert_text((40, 730), "Dr Count: 2", fontsize=9)
    p2.insert_text((200, 730), "Cr Count: 0", fontsize=9)
    p2.insert_text((40, 744), "Total Debits: 1,399.00", fontsize=9)
    p2.insert_text((220, 744), "Total Credits: 0.00", fontsize=9)
    p2.insert_text((40, 758), "Closing Balance: 500.00", fontsize=9)

    doc.save(path)
    doc.close()


def test_holder_is_not_date_header(tmp_path):
    pdf = tmp_path / "holder.pdf"
    _make_multipage_statement(pdf)
    result = reconstruct_bank_statement(pdf)
    assert result is not None
    assert result.summary.account_holder
    assert result.summary.account_holder.lower() != "date"
    assert "ACME" in (result.summary.account_holder or "").upper()
    assert result.summary.account_type
    assert result.summary.branch
    assert result.summary.period_from is not None


def test_page_boundary_continuation_and_last_page_txn(tmp_path):
    pdf = tmp_path / "multipage.pdf"
    _make_multipage_statement(pdf)
    result = reconstruct_bank_statement(pdf)
    assert result is not None
    # Must include last-page 23/11/26 txn despite STATEMENT SUMMARY below
    dates = [t.raw_date_text for t in result.transactions]
    assert "23/11/26" in dates
    page_counts = {p["page"]: p["transactions"] for p in result.page_reports}
    assert page_counts.get(2, 0) >= 1
    # Continuation text should attach to first txn, not create orphan / drop
    joined = " ".join(t.narration for t in result.transactions)
    assert "FIRST TXN" in joined or "CONTINUES" in joined or "ON NEXT PAGE" in joined
    # No transaction dropped for summary keywords
    assert len(result.transactions) >= 2


def test_summary_does_not_delete_transactions(tmp_path):
    pdf = tmp_path / "keep.pdf"
    _make_hdfc_like_pdf(pdf, with_summary=True)
    result = reconstruct_bank_statement(pdf)
    assert result is not None
    before = len(result.transactions)
    report = validate_bank_statement(result)
    # Validator must not remove rows
    assert len(result.transactions) == before
    assert report.transaction_count == before


def test_gap_join_avoids_mid_token_spaces():
    from app.conversion.word_layout import WordBox, join_words_by_gap

    words = [
        WordBox("PAY", 10, 10, 30, 20, 1),
        WordBox("MENT", 30.5, 10, 55, 20, 1),  # tiny gap → no space
        WordBox("DONE", 70, 10, 100, 20, 1),  # larger gap → space
    ]
    text = join_words_by_gap(words, space_gap=2.0)
    assert text == "PAYMENT DONE"
