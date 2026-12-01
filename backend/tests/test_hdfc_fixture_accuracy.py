"""Regression: real 6-page HDFC fixture — zero data loss + narration accuracy."""

from __future__ import annotations

import json
import re
from datetime import date
from decimal import Decimal
from io import BytesIO
from pathlib import Path

import fitz
import pytest
from openpyxl import load_workbook

from app.conversion.bank_validator import validate_bank_statement
from app.conversion.excel_generator import build_bank_workbook
from app.conversion.transaction_model import BankTransaction
from app.conversion.transaction_reconstructor import reconstruct_bank_statement

FIXTURE = Path(__file__).parent / "fixtures" / "conversion" / "hdfc" / "statement.pdf"
EXPECTED = Path(__file__).parent / "fixtures" / "conversion" / "hdfc" / "expected_summary.json"


pytestmark = pytest.mark.skipif(not FIXTURE.exists(), reason="HDFC fixture PDF missing")


def _genuine(result):
    return [
        t
        for t in result.transactions
        if getattr(t, "record_kind", "transaction") == "transaction"
        and getattr(t, "confidence_class", "") != "rejected_artefact"
    ]


def test_hdfc_fixture_counts_and_totals():
    expected = json.loads(EXPECTED.read_text(encoding="utf-8"))
    result = reconstruct_bank_statement(FIXTURE)
    assert result is not None
    txns = _genuine(result)
    assert len(txns) == expected["transaction_count"]

    report = validate_bank_statement(result)
    assert report.debit_count == expected["debit_count"]
    assert report.credit_count == expected["credit_count"]
    assert report.total_debits == Decimal(expected["total_debits"])
    assert report.total_credits == Decimal(expected["total_credits"])
    assert result.summary.opening_balance == Decimal(expected["opening_balance"])
    assert result.summary.closing_balance == Decimal(expected["closing_balance"])
    assert report.status in {"passed", "warning"}


def test_hdfc_fixture_metadata():
    result = reconstruct_bank_statement(FIXTURE)
    assert result is not None
    s = result.summary
    assert s.account_holder and "GAURANG" in s.account_holder.upper()
    assert s.account_holder.upper().startswith("MR")
    assert "UPI" not in s.account_holder.upper()
    assert s.account_number_masked == "50100017080396"
    assert s.ifsc == "HDFC0000440"
    assert s.branch and "NARAINA" in s.branch.upper()
    assert s.account_type and "SAVINGS" in s.account_type.upper()
    assert s.period_from == date(2026, 11, 1)
    assert s.period_to == date(2026, 11, 23)
    assert s.opening_balance == Decimal("452663.77")
    assert s.closing_balance == Decimal("922845.69")


def test_hdfc_fixture_narration_prefixes_and_no_furniture():
    result = reconstruct_bank_statement(FIXTURE)
    assert result is not None
    txns = _genuine(result)
    narrations = [t.narration or "" for t in txns]

    joy = [n for n in narrations if "JOY" in n]
    assert joy, "UPI-JOY transaction missing"
    assert any(n.startswith("UPI-JOY") for n in joy), joy[0][:80]

    parv = [n for n in narrations if "PARVIOM" in n]
    assert parv
    assert any(n.startswith("UPI-PARVIOM") for n in parv), parv[0][:80]

    tata = [n for n in narrations if "TATACAPITAL" in n and "TATAAIG" not in n]
    assert tata
    assert "BranchCode" not in tata[0]
    assert "Registered" not in tata[0]
    assert "GSTN" not in tata[0].upper()

    for n in narrations:
        assert "BranchCode" not in n
        assert "Page No" not in n
        assert "Senapati Bapat" not in n


def test_hdfc_fixture_period_artefacts_not_in_transactions():
    result = reconstruct_bank_statement(FIXTURE)
    assert result is not None
    txns = _genuine(result)
    for t in txns:
        narr = (t.narration or "").lower()
        assert not narr.startswith("from")
        assert "statement of account" not in narr

    period_diags = [d for d in (result.diagnostics or []) if d.kind == "statement_period"]
    assert len(period_diags) == 6


def test_hdfc_fixture_page6_withdrawal_1299():
    result = reconstruct_bank_statement(FIXTURE)
    assert result is not None
    txns = _genuine(result)
    hits = [
        t
        for t in txns
        if t.withdrawal_amount == Decimal("1299.00")
        or t.deposit_amount == Decimal("1299.00")
    ]
    assert len(hits) == 1
    assert hits[0].withdrawal_amount == Decimal("1299.00")
    assert hits[0].deposit_amount is None
    assert hits[0].source_page == 6
    assert "TIMESINTERNET" in (hits[0].narration or "")


def test_hdfc_fixture_running_balance_and_refs():
    result = reconstruct_bank_statement(FIXTURE)
    assert result is not None
    txns = _genuine(result)
    report = validate_bank_statement(result)
    rb = next(c for c in report.checks if c["name"] == "running_balance")
    assert rb["status"] == "passed"
    assert rb["mismatches"] == 0

    doc = fitz.open(FIXTURE)
    pdf_text = "\n".join(doc.load_page(i).get_text("text") or "" for i in range(doc.page_count))
    doc.close()
    import re

    pdf_refs = set(re.findall(r"\b0\d{15}\b", pdf_text))
    excel_refs = {t.reference_number for t in txns if t.reference_number}
    for ref in excel_refs:
        digits = re.sub(r"\D", "", ref)
        if len(digits) >= 12:
            assert any(digits in r or r in digits for r in pdf_refs) or digits in pdf_text.replace(
                " ", ""
            )


def test_hdfc_fixture_excel_sheets():
    result = reconstruct_bank_statement(FIXTURE)
    assert result is not None
    report = validate_bank_statement(result)
    xlsx = build_bank_workbook(result, report, source_filename="statement.pdf")
    wb = load_workbook(BytesIO(xlsx))
    assert "All Transactions" in wb.sheetnames
    assert "Debit Analysis" in wb.sheetnames
    assert "Credit Analysis" in wb.sheetnames
    assert "Diagnostics" in wb.sheetnames
    assert "Statement Summary" in wb.sheetnames
    assert "Source Verification" in wb.sheetnames
    assert "Narration Change Audit" in wb.sheetnames
    assert "Narration Reconstruction Audit" in wb.sheetnames
    assert "Validation Report" in wb.sheetnames
    recon_ws = wb["Narration Reconstruction Audit"]
    assert recon_ws.cell(1, 1).value == "Narration Reconstruction Audit"
    assert recon_ws.cell(4, 1).value == "Row #"
    assert recon_ws.max_row >= 5

    all_ws = wb["All Transactions"]
    assert all_ws.max_row == 80
    assert all_ws.cell(1, 2).value == "Narration"
    assert all_ws.cell(1, 3).value == "Raw Narration"
    assert all_ws.cell(1, 4).value == "Normalized Narration"
    debit_ws = wb["Debit Analysis"]
    credit_ws = wb["Credit Analysis"]
    assert debit_ws.max_row == 50
    assert credit_ws.max_row == 31

    summary = wb["Statement Summary"]
    values = {summary.cell(r, 1).value: summary.cell(r, 2).value for r in range(3, 20)}
    assert values.get("Account holder") and "GAURANG" in str(values["Account holder"]).upper()
    assert values.get("Opening balance") is not None
    assert values.get("Closing balance") is not None
    assert values.get("Statement period")


def test_narration_accidental_splits_fixed():
    result = reconstruct_bank_statement(FIXTURE)
    assert result is not None
    joined = " ".join(t.narration or "" for t in _genuine(result))
    assert "PAYUAXIS" in joined.replace(" ", "")
    assert "PAYUAX IS" not in joined
    assert "OKHDFCBANK" in joined.replace(" ", "")
    assert "OKHDFCB ANK" not in joined
    assert "AXISBANK" in joined.replace(" ", "")
    assert "A XISBANK" not in joined
    assert "STOCKRODEO" in joined.replace(" ", "")
    assert "STOC K" not in joined
    assert "LIVERBIRDTECHNOLOGIES" in joined.replace(" ", "")
    assert "TECHNOL OGIES" not in joined
    # R BH split must not remain
    assert "R BHARGAVA CORPORATE" not in joined


def test_three_narration_representations_preserved():
    result = reconstruct_bank_statement(FIXTURE)
    assert result is not None
    sample = next(t for t in _genuine(result) if "PARVIOM" in (t.narration or ""))
    assert sample.raw_narration
    assert sample.reconstructed_narration or sample.narration
    assert sample.raw_narration_fragments
    # Raw must remain recoverable and not silently replaced by normalized
    assert sample.raw_narration_fragments[0]


def test_source_to_excel_field_verification():
    result = reconstruct_bank_statement(FIXTURE)
    assert result is not None
    sv = result.source_verification
    assert sv is not None
    assert sv.source_pdf_available is True
    assert sv.source_transaction_count == 79
    assert sv.matched_transactions == 79
    assert sv.unmatched_source_transactions == 0
    assert sv.unexpected_excel_transactions == 0
    assert sv.date_mismatches == 0
    assert sv.reference_mismatches == 0
    assert sv.withdrawal_mismatches == 0
    assert sv.deposit_mismatches == 0
    assert sv.balance_mismatches == 0
    assert sv.narration_mismatches == 0
    # Page-6 summary furniture must not create a false warning
    assert sv.status == "passed"
    assert not any(
        fr.reason == "ambiguous_substring_match"
        for tv in sv.transactions
        for fr in tv.field_results
        if fr.field == "narration"
    )
    # Evidence rows must exist for every compared transaction
    assert len(sv.transactions) >= 79
    for tv in sv.transactions:
        if tv.excel_index is None:
            continue
        assert tv.source_evidence
        assert tv.source_page is not None
        assert tv.overall == "match"
        assert tv.field_results
        assert {fr.field for fr in tv.field_results} >= {
            "transaction_date",
            "narration",
            "reference",
            "withdrawal",
            "deposit",
            "closing_balance",
        }

    report = validate_bank_statement(result)
    assert report.source_verification_status == "passed"
    assert report.financial_status == "passed"
    assert report.dimensions.get("source_verification") == "passed"
    assert report.normalization_confidence_status == "passed"
    assert report.dimensions.get("normalization_confidence") == "passed"
    assert report.reconstruction_status == "passed"
    assert report.dimensions.get("narration_reconstruction") == "passed"
    assert report.status in {"passed", "warning"}


def test_normalization_never_splits_continuous_identifiers():
    """Blind regex must not invent spaces inside continuous identifiers."""
    result = reconstruct_bank_statement(FIXTURE)
    assert result is not None
    txns = _genuine(result)

    def compact(s: str) -> str:
        return re.sub(r"\s+", "", s or "")

    for t in txns:
        recon = t.reconstructed_narration or t.narration or ""
        norm = t.normalized_narration or ""
        assert t.raw_narration
        assert t.normalization_confidence == "high_confidence"
        # Identity preferred: letters unchanged; no invented boundaries
        assert compact(norm) == compact(recon)
        assert norm == recon or compact(norm) == compact(recon)
        for bad in ("RBH ARGAVA", "KUNZ ITEFOOD", "TAXY OGSOLUTION", "AMAY ZING"):
            assert bad not in (norm or "")

    # Named cases — compare against PDF-faithful reconstructed form, not old normalize
    expected_continuous = {
        "RBHARGAVA&ASSOCIATES": "RBHARGAVA&ASSOCIATES",
        "KUNZITEFOODSPRIVATELIMITED": "KUNZITEFOODSPRIVATELIMITED",
        "TAXYOGSOLUTIONSPRIVATELTD": "TAXYOGSOLUTIONSPRIVATELTD",
        "AMAYZINGVENTURES": "AMAYZINGVENTURES",
        "LIVERBIRDTECHNOLOGIES": "LIVERBIRDTECHNOLOGIES",
        "BHARGAVANEGOTIUMLIMITED": "BHARGAVANEGOTIUMLIMITED",
        "SHWETABHARGAVA": "SHWETABHARGAVA",
    }
    joined_norm = " ".join(t.normalized_narration or "" for t in txns)
    joined_compact = compact(joined_norm)
    for needle, _ in expected_continuous.items():
        assert needle in joined_compact, f"missing continuous form {needle}"

    assert "RBH ARGAVA" not in joined_norm
    assert "KUNZ ITE" not in joined_norm
    assert "TAXY OG" not in joined_norm
    assert "AMAY ZING VENTURES" not in joined_norm
    assert "LIVERBIRD TECHNOLOGIES" not in joined_norm
    assert "BHARGAVANEGOTIUM LIMITED" not in joined_norm

    rbh = next(t for t in txns if (t.reference_number or "").endswith("0576549801"))
    assert "RBH ARGAVA" not in (rbh.normalized_narration or "")
    assert compact(rbh.normalized_narration or "") == compact(
        rbh.reconstructed_narration or rbh.narration or ""
    )

    bhar = next(t for t in txns if "NEGOTIUM" in (t.narration or ""))
    assert "BHARGAVANEGOTIUM LIMITED" not in (bhar.normalized_narration or "") or (
        "BHARGAVANEGOTIUM LIMITED" in (bhar.reconstructed_narration or "")
    )

    # Audit empty when identity normalization
    assert result.narration_change_audit == []

    report = validate_bank_statement(result)
    assert report.normalization_confidence_status == "passed"
    nc = report.quality["normalization_confidence"]
    assert nc["unsupported_boundary_signals"] == 0
    assert nc["lost_characters"] == 0
    assert nc["unsafe_diffs"] == 0
    assert nc["empty_after_normalization"] == 0
    assert nc["unexplained_changes"] == 0

    xlsx = build_bank_workbook(result, report, source_filename="statement.pdf")
    wb = load_workbook(BytesIO(xlsx))
    audit = wb["Narration Change Audit"]
    assert audit.cell(5, 1).value == "No narration normalization changes recorded."

    sv_ws = wb["Source Verification"]
    assert sv_ws.cell(4, 2).value == "passed"  # Status
    # Evidence header present (not aggregates-only)
    assert any(
        sv_ws.cell(r, 1).value == "Source#" for r in range(1, 40)
    )


def test_source_verification_ignores_statement_summary_furniture():
    """Last-page STATEMENT SUMMARY must not pollute narration or force warning."""
    result = reconstruct_bank_statement(FIXTURE)
    assert result is not None
    sv = result.source_verification
    assert sv is not None
    assert sv.status == "passed"
    page6 = next(t for t in _genuine(result) if t.reference_number == "0000111262400117")
    assert "STATEMENT SUMMARY" not in (page6.reconstructed_narration or "").upper()
    assert "OPENINGBALANCE" not in (page6.reconstructed_narration or "").upper().replace(" ", "")
    tv = next(tv for tv in sv.transactions if tv.reference == "0000111262400117")
    narr = next(fr for fr in tv.field_results if fr.field == "narration")
    assert narr.status == "match"
    assert narr.reason != "ambiguous_substring_match"
    assert "STATEMENT SUMMARY" not in (narr.source_value or "").upper()


def test_source_verification_pending_when_pdf_unavailable(tmp_path):
    from app.conversion.source_verifier import verify_against_source
    from app.conversion.transaction_model import BankStatementResult, StatementSummary

    result = BankStatementResult(
        transactions=[
            BankTransaction(
                transaction_date=date(2026, 11, 15),
                narration="TEST",
                raw_narration="TEST",
                reconstructed_narration="TEST",
                normalized_narration="TEST",
                reference_number="0000000000000001",
                deposit_amount=Decimal("1.00"),
                closing_balance=Decimal("1.00"),
                source_page=1,
                reference_status="present",
            )
        ],
        summary=StatementSummary(
            opening_balance=Decimal("0"),
            closing_balance=Decimal("1"),
            total_credits=Decimal("1"),
            total_debits=Decimal("0"),
            credit_count=1,
            debit_count=0,
            account_holder="X",
            account_number_masked="****",
            ifsc="HDFC0000001",
            branch="Y",
            period_from=date(2026, 11, 1),
            period_to=date(2026, 11, 30),
        ),
        profile_id="hdfc",
    )
    missing = tmp_path / "gone.pdf"
    sv = verify_against_source(missing, result)
    assert sv.status == "source_verification_pending"
    assert sv.source_pdf_available is False
    result.source_verification = sv
    report = validate_bank_statement(result)
    assert report.source_verification_status == "source_verification_pending"
    assert report.dimensions.get("source_verification") == "source_verification_pending"
    assert report.status == "source_verification_pending"


def test_ib_fund_refs_match_pdf_geometry():
    """NBKW / NBWJ tokens sit in the Chq/Ref column of the PDF — not invented."""
    from app.conversion.word_layout import extract_page_words, cluster_lines, line_text

    page3 = extract_page_words(FIXTURE, 3)
    page4 = extract_page_words(FIXTURE, 4)
    p3 = "\n".join(line_text(L) for L in cluster_lines(page3.words))
    p4 = "\n".join(line_text(L) for L in cluster_lines(page4.words))
    assert "NBKW6IEDXIOPZMPW" in p3
    assert "NBWJRGQMQN01WOZV" in p4

    result = reconstruct_bank_statement(FIXTURE)
    assert result is not None
    ib = [
        t
        for t in _genuine(result)
        if "IBFUND" in (t.narration or "").replace(" ", "")
    ]
    assert {t.reference_number for t in ib} == {"NBKW6IEDXIOPZMPW", "NBWJRGQMQN01WOZV"}
    for t in ib:
        assert t.reference_status == "present"


def test_ib_fund_transfer_references_recovered_from_pdf():
    """Alphanumeric Chq/Ref tokens for IB FUND rows are present in PDF — not invented."""
    result = reconstruct_bank_statement(FIXTURE)
    assert result is not None
    txns = _genuine(result)
    ib = [
        t
        for t in txns
        if "IBFUND" in (t.narration or "").replace(" ", "")
        or "IBFUNDS" in (t.narration or "").replace(" ", "")
    ]
    assert len(ib) == 2
    refs = {t.reference_number for t in ib}
    assert "NBKW6IEDXIOPZMPW" in refs
    assert "NBWJRGQMQN01WOZV" in refs
    for t in ib:
        assert t.reference_status == "present"
        assert t.validation_status == "passed"
        assert "SHWETA" in (t.narration or "")
        assert "BHARGAVA" in (t.narration or "")
        # Raw fragments preserved separately from reconstructed narration
        assert t.raw_narration
        assert t.raw_narration_fragments


def test_orphaned_narration_fragments_recovered_by_geometry():
    """Four page-bottom wraps previously skipped_non_continuation must attach."""
    result = reconstruct_bank_statement(FIXTURE)
    assert result is not None
    txns = _genuine(result)
    joined = " ".join(t.narration or "" for t in txns)

    # Page 2: UPI-SACHIN …668211705868 wrap
    assert "@OKAXIS-UTIB0002801-668211705868-UPI" in joined
    # Page 3: TAXY… + OG SOLUTIONS…
    taxy = next(t for t in txns if (t.reference_number or "").endswith("0186320467"))
    assert "TAXY" in (taxy.narration or "")
    assert "SOLUTIONS" in (taxy.narration or "")
    # Page 4: …RBH + ARGAVA&ASSOCIATES
    rbh = next(t for t in txns if (t.reference_number or "").endswith("0576549801"))
    assert "ARGAVA" in (rbh.narration or "") and "ASSOCIATES" in (rbh.narration or "")
    # Page 5: MANISH …YESB00 + 00593…PAYTM
    manish = next(t for t in txns if "MANISH" in (t.narration or ""))
    assert "YESB0000593" in (manish.narration or "").replace(" ", "")
    assert "PAYTM" in (manish.narration or "")

    # Must not remain as skipped orphans
    leftover = [
        d
        for d in (result.diagnostics or [])
        if d.reason == "skipped_non_continuation"
        and any(
            s in (d.text or "")
            for s in (
                "OKAXIS-UTIB0002801-668211705868",
                "OGSOLUTION",
                "ARGAVA&ASSOCIATES",
                "00593-319763654477",
            )
        )
    ]
    assert leftover == []


def test_narration_preservation_raw_and_reconstructed():
    result = reconstruct_bank_statement(FIXTURE)
    assert result is not None
    txns = _genuine(result)
    # Spacing examples: mid-token wraps reconstructed without spurious BHAR GAVA split
    bhar = [t for t in txns if "NEGOTIUM" in (t.narration or "")]
    assert bhar
    assert any("BHARGAVANEGOTIUM" in (t.narration or "") for t in bhar)
    assert all(t.raw_narration_fragments for t in bhar)
    # Empty narration cells are not enough to claim 100% accuracy — check quality keys exist
    report = validate_bank_statement(result)
    assert "orphaned_narration_fragments" in report.quality
    assert report.quality["empty_narration"] == 0
    # Do not equate empty==0 with perfect narration if orphans existed; here orphans==0 after recovery
    assert report.quality["orphaned_narration_fragments"] == 0


def test_narration_reconstruction_audit_tracks_raw_to_reconstructed():
    result = reconstruct_bank_statement(FIXTURE)
    assert result is not None
    txns = _genuine(result)
    pages = {}
    for t in txns:
        pages[t.source_page] = pages.get(t.source_page, 0) + 1
    assert pages == {1: 15, 2: 18, 3: 15, 4: 15, 5: 15, 6: 1}

    audit = result.narration_reconstruction_audit
    assert len(audit) >= 1
    # Every audit row must explain a real raw≠reconstructed change
    for row in audit:
        assert row.raw_narration != row.reconstructed_narration
        assert row.source_page is not None
        assert row.source_evidence
        assert row.exact_changes
        assert row.confidence in {
            "high_confidence",
            "medium_confidence",
            "low_confidence",
        }
        assert row.review_status in {"automatic", "needs_review"}

    high = sum(1 for r in audit if r.confidence == "high_confidence")
    med = sum(1 for r in audit if r.confidence == "medium_confidence")
    low = sum(1 for r in audit if r.confidence == "low_confidence")
    review_n = sum(1 for r in audit if r.review_status == "needs_review")
    assert high + med + low == len(audit)
    # High confidence requires source coords + preserved characters (not algo-only)
    for row in audit:
        assert row.source_page is not None
        assert row.source_evidence
        if row.confidence == "high_confidence":
            assert row.characters_preserved is True
            assert row.source_verified is True
            assert "y0=" in (row.source_evidence or "")
        assert row.change_kind in {"line_join", "whitespace_only", "character_drift"}
        if row.change_kind != "character_drift":
            assert row.characters_preserved is True

    source_verified_n = sum(1 for r in audit if r.source_verified)
    assert source_verified_n == sum(
        1 for r in audit if r.characters_preserved and r.source_page is not None
    )

    # Named wrap examples must appear in reconstruction audit (not only norm audit)
    joined_raw = " ".join(r.raw_narration for r in audit)
    joined_recon = " ".join(r.reconstructed_narration for r in audit)
    assert "AMAY ZING" in joined_raw or "AMAYZING" in joined_recon.replace(" ", "")
    assert "KUNZITEFOODSPRIVATELIMITED" in joined_recon.replace(" ", "")
    assert "RBHARGAVA" in joined_recon.replace(" ", "")

    report = validate_bank_statement(result)
    assert report.financial_status == "passed"
    assert report.quality["narration_reconstruction"]["changes"] == len(audit)
    assert report.quality["narration_reconstruction"]["high_confidence"] == high
    assert report.quality["narration_reconstruction"]["low_confidence"] == low
    assert report.quality["narration_reconstruction"]["needs_review"] == review_n
    # Normalization audit remains separate / empty under identity policy
    assert result.narration_change_audit == []

    xlsx = build_bank_workbook(result, report, source_filename="statement.pdf")
    wb = load_workbook(BytesIO(xlsx))
    assert "Narration Reconstruction Audit" in wb.sheetnames
    assert wb["All Transactions"].max_row == 80


def test_validation_status_reflects_worst_axis_not_just_totals(monkeypatch):
    """Financial pass must not hide missing refs or orphaned narration fragments."""
    result = reconstruct_bank_statement(FIXTURE)
    assert result is not None
    report_ok = validate_bank_statement(result)
    assert report_ok.quality["reference_coverage"] == 1.0
    assert report_ok.financial_status == "passed"
    assert report_ok.status in {"passed", "warning"}

    # Simulate one source_unavailable reference
    txns = _genuine(result)
    victim = txns[0]
    victim.reference_number = None
    victim.reference_status = "source_unavailable"
    victim.validation_status = "passed"  # stale; validator must downgrade
    report_bad_ref = validate_bank_statement(result)
    assert report_bad_ref.quality["missing_reference_count"] >= 1
    assert report_bad_ref.status == "needs_review"
    ref_check = next(c for c in report_bad_ref.checks if c["name"] == "reference_coverage")
    assert ref_check["status"] == "needs_review"
    assert any("source_unavailable" in w for w in report_bad_ref.warnings)
    assert victim.validation_status == "needs_review"

    # Simulate orphaned narration fragment in diagnostics
    from app.conversion.transaction_model import DiagnosticRecord

    result.diagnostics = list(result.diagnostics or []) + [
        DiagnosticRecord(
            kind="unknown",
            page=2,
            text="@OKAXIS-UTIB0002801-668211705868-UPI",
            y_ratio=0.912,
            reason="skipped_non_continuation",
        )
    ]
    # Restore ref so only orphan axis fails
    victim.reference_number = "0000000000000001"
    victim.reference_status = "present"
    victim.validation_status = "passed"
    report_orphan = validate_bank_statement(result)
    narr = next(c for c in report_orphan.checks if c["name"] == "narration_quality")
    assert narr["status"] == "needs_review"
    assert narr["orphaned_narration_fragments"] >= 1
    assert report_orphan.status == "needs_review"
    assert any("Orphaned narration fragment" in w for w in report_orphan.warnings)


def test_missing_reference_never_invented():
    """When a txn truly has no ref token, mark source_unavailable — do not fabricate."""
    t = BankTransaction(
        transaction_date=date(2026, 11, 15),
        narration="SYNTHETIC WITHOUT REF",
        reference_number=None,
        deposit_amount=Decimal("1.00"),
        closing_balance=Decimal("1.00"),
        source_page=1,
        reference_status="source_unavailable",
    )
    from app.conversion.transaction_model import BankStatementResult, StatementSummary

    result = BankStatementResult(
        transactions=[t],
        summary=StatementSummary(
            opening_balance=Decimal("0"),
            closing_balance=Decimal("1"),
            total_credits=Decimal("1"),
            total_debits=Decimal("0"),
            credit_count=1,
            debit_count=0,
        ),
        profile_id="hdfc",
        diagnostics=[],
    )
    report = validate_bank_statement(result)
    assert t.reference_number is None
    assert t.reference_status == "source_unavailable"
    assert t.validation_status == "needs_review"
    assert report.status == "needs_review"
