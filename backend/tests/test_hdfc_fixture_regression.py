"""Optional HDFC real-fixture regression — skips if PDF not present locally.

Expected values live only in the fixture JSON / this test — never in production code.
"""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path

import pytest

from app.conversion.bank_validator import validate_bank_statement
from app.conversion.service import convert_pdf_to_excel
from app.conversion.transaction_reconstructor import reconstruct_bank_statement

FIXTURE_DIR = Path(__file__).parent / "fixtures" / "conversion" / "hdfc"
PDF_PATH = FIXTURE_DIR / "statement.pdf"
EXPECTED_PATH = FIXTURE_DIR / "expected_summary.json"

# Documented HDFC sample expectations (tests only).
_DEFAULT_EXPECTED = {
    "transaction_count": 79,
    "debit_count": 49,
    "credit_count": 30,
    "total_debits": "9540779.08",
    "total_credits": "10010961.00",
    "opening_balance": "452663.77",
    "closing_balance": "922845.69",
}


@pytest.mark.skipif(not PDF_PATH.exists(), reason="HDFC fixture PDF not provided locally")
def test_hdfc_fixture_full_reconciliation():
    result = reconstruct_bank_statement(PDF_PATH)
    assert result is not None
    assert result.transactions, "Expected reconstructed transactions"

    for t in result.transactions:
        assert t.source_page and t.source_page >= 1
        assert t.raw_date_text or t.transaction_date

    # Page 6 must contribute at least one txn for the known sample layout
    page_counts = {p["page"]: p["transactions"] for p in result.page_reports}
    if result.page_reports and max(page_counts) >= 6:
        assert page_counts.get(6, 0) >= 1, "Page 6 must include the final transaction(s)"

    report = validate_bank_statement(result)
    # Never delete rows during validation
    assert report.transaction_count == len(result.transactions)

    out = convert_pdf_to_excel(PDF_PATH, source_filename=PDF_PATH.name)
    assert out.workbook_bytes
    assert out.mode == "bank_statement"

    expected = dict(_DEFAULT_EXPECTED)
    if EXPECTED_PATH.exists():
        expected.update(json.loads(EXPECTED_PATH.read_text(encoding="utf-8")))

    assert len(result.transactions) == expected["transaction_count"]
    assert report.debit_count == expected["debit_count"]
    assert report.credit_count == expected["credit_count"]
    assert report.total_debits == Decimal(expected["total_debits"])
    assert report.total_credits == Decimal(expected["total_credits"])

    if result.summary.opening_balance is not None:
        assert result.summary.opening_balance == Decimal(expected["opening_balance"])
    if result.summary.closing_balance is not None:
        assert result.summary.closing_balance == Decimal(expected["closing_balance"])

    # Holder must not be a table header label
    assert (result.summary.account_holder or "").strip().lower() not in {
        "date",
        "narration",
        "withdrawal",
        "deposit",
    }

    # Spot-check: every debit/credit amount present as Decimal or flagged
    for t in result.transactions:
        has_amt = t.withdrawal_amount is not None or t.deposit_amount is not None
        if not has_amt:
            assert t.validation_status in {"needs_review", "warning", "failed"}
