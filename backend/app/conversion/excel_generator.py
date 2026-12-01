"""Build XLSX workbooks with openpyxl — no OpenAI."""

from __future__ import annotations

import re
from datetime import date, datetime
from decimal import Decimal
from io import BytesIO

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from app.conversion.accounting_validator import ValidationReport
from app.conversion.bank_validator import BankValidationReport
from app.conversion.table_extractor import ExtractedTable
from app.conversion.transaction_model import BankStatementResult, BankTransaction, StatementSummary

_HEADER_FILL = PatternFill("solid", fgColor="1F4E79")
_HEADER_FONT = Font(bold=True, color="FFFFFF")
_ALT_FILL = PatternFill("solid", fgColor="D6EAF8")
_THIN = Border(
    left=Side(style="thin", color="BFBFBF"),
    right=Side(style="thin", color="BFBFBF"),
    top=Side(style="thin", color="BFBFBF"),
    bottom=Side(style="thin", color="BFBFBF"),
)
_INR = '₹#,##0.00'
_DATE_FMT = "DD/MM/YYYY"


def build_bank_workbook(
    result: BankStatementResult,
    report: BankValidationReport,
    *,
    source_filename: str,
) -> bytes:
    """Professional multi-sheet bank statement workbook."""
    # All Transactions = genuine transactions only (never period/footer artefacts).
    txns = [
        t
        for t in result.transactions
        if getattr(t, "record_kind", "transaction") == "transaction"
        and getattr(t, "confidence_class", "") != "rejected_artefact"
    ]
    wb = Workbook()
    _sheet_summary(
        wb.active,
        result.summary,
        report,
        source_filename,
        result.profile_id,
        diagnostic_count=len(result.diagnostics or []),
    )
    _sheet_transactions(wb.create_sheet("All Transactions"), txns, kind="all")
    _sheet_transactions(
        wb.create_sheet("Debit Analysis"),
        [t for t in txns if t.withdrawal_amount],
        kind="debit",
    )
    _sheet_transactions(
        wb.create_sheet("Credit Analysis"),
        [t for t in txns if t.deposit_amount],
        kind="credit",
    )
    _sheet_validation(wb.create_sheet("Validation Report"), result, report)
    if result.source_verification:
        _sheet_source_verification(
            wb.create_sheet("Source Verification"), result.source_verification
        )
    else:
        from app.conversion.transaction_model import SourceVerificationReport

        _sheet_source_verification(
            wb.create_sheet("Source Verification"),
            SourceVerificationReport(
                status="source_verification_pending",
                source_pdf_available=False,
                warnings=["Source verification report not produced."],
            ),
        )
    _sheet_narration_change_audit(
        wb.create_sheet("Narration Change Audit"), result
    )
    _sheet_narration_reconstruction_audit(
        wb.create_sheet("Narration Reconstruction Audit"), result
    )
    if result.diagnostics:
        _sheet_diagnostics(wb.create_sheet("Diagnostics"), result)

    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def build_workbook(
    tables: list[ExtractedTable],
    report: ValidationReport,
    *,
    source_filename: str,
) -> bytes:
    """Generic (non-bank) fallback workbook — one sheet per extracted table."""
    wb = Workbook()
    default = wb.active
    default.title = "Summary"

    default["A1"] = "CA Agent PDF-to-Excel conversion"
    default["A1"].font = Font(bold=True)
    default["A2"] = f"Source: {source_filename}"
    default["A3"] = f"Validation status: {report.status}"
    default["A4"] = f"Tables: {report.table_count}"
    default["A5"] = f"Pages: {report.page_count}"
    default["A6"] = (
        "Figures are extracted locally. Do not treat this workbook as audit-verified "
        "without review, especially when status is needs_review."
    )

    used_names: set[str] = set()
    for t in tables:
        name = _sheet_name(t, used_names)
        ws = wb.create_sheet(title=name)
        ws["A1"] = f"Source page: {t.page_number}"
        ws["B1"] = f"Engine: {t.engine}"
        start_row = 3
        for ri, row in enumerate(t.rows):
            for ci, val in enumerate(row):
                # Preserve newlines in cells (do not merge txn lines silently)
                cell_val = val if isinstance(val, str) else str(val)
                cell = ws.cell(
                    row=start_row + ri,
                    column=ci + 1,
                    value=_maybe_number(cell_val),
                )
                if ri == 0:
                    cell.font = Font(bold=True)

    warn_ws = wb.create_sheet(title="Validation_Report")
    warn_ws["A1"] = "Warning"
    warn_ws["A1"].font = Font(bold=True)
    if report.warnings:
        for i, w in enumerate(report.warnings, start=2):
            warn_ws.cell(row=i, column=1, value=w)
    else:
        warn_ws["A2"] = "No warnings recorded."

    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _sheet_summary(
    ws,
    summary: StatementSummary,
    report: BankValidationReport,
    source_filename: str,
    profile_id: str,
    *,
    diagnostic_count: int = 0,
) -> None:
    ws.title = "Statement Summary"
    ws["A1"] = "Bank Statement Summary"
    ws["A1"].font = Font(bold=True, size=14, color="1F4E79")
    rows = [
        ("Source file", source_filename),
        ("Profile", profile_id),
        ("Bank name", summary.bank_name),
        ("Account holder", summary.account_holder),
        ("Account number", summary.account_number_masked),
        ("Account type", summary.account_type),
        ("IFSC", summary.ifsc),
        ("Branch", summary.branch),
        (
            "Statement period",
            _period(summary.period_from, summary.period_to),
        ),
        ("Opening balance", summary.opening_balance),
        ("Total withdrawals", report.total_debits),
        ("Total deposits", report.total_credits),
        ("Debit transaction count", report.debit_count),
        ("Credit transaction count", report.credit_count),
        ("Closing balance", summary.closing_balance),
        ("Extracted transactions", report.transaction_count),
        ("Diagnostic records", diagnostic_count),
        ("Validation status", report.status),
    ]
    for i, (label, value) in enumerate(rows, start=3):
        ws.cell(row=i, column=1, value=label).font = Font(bold=True)
        cell = ws.cell(row=i, column=2, value=_excel_value(value))
        if isinstance(value, Decimal):
            cell.number_format = _INR
    ws.column_dimensions["A"].width = 28
    ws.column_dimensions["B"].width = 40
    ws["A21"] = (
        "Do not treat this workbook as audit-verified without reviewing "
        "the Validation Report sheet."
    )
    ws["A21"].alignment = Alignment(wrap_text=True)
    ws.merge_cells("A21:B22")


def _sheet_transactions(ws, transactions: list[BankTransaction], *, kind: str) -> None:
    headers = [
        "Date",
        "Narration",
        "Raw Narration",
        "Normalized Narration",
        "Reference Number",
        "Value Date",
        "Withdrawal",
        "Deposit",
        "Closing Balance",
        "Source Page",
        "Validation Status",
        "Reference Status",
    ]
    for col, h in enumerate(headers, start=1):
        cell = ws.cell(row=1, column=col, value=h)
        cell.fill = _HEADER_FILL
        cell.font = _HEADER_FONT
        cell.border = _THIN
        cell.alignment = Alignment(horizontal="center", wrap_text=True)

    for ri, t in enumerate(transactions, start=2):
        reconstructed = t.reconstructed_narration or t.narration
        values = [
            t.transaction_date,
            reconstructed,
            t.raw_narration or "",
            t.normalized_narration or "",
            t.reference_number if t.reference_number is not None else "",
            t.value_date,
            t.withdrawal_amount,
            t.deposit_amount,
            t.closing_balance,
            t.source_page,
            t.validation_status,
            t.reference_status or "",
        ]
        for ci, val in enumerate(values, start=1):
            cell = ws.cell(row=ri, column=ci, value=_excel_value(val))
            cell.border = _THIN
            if ri % 2 == 0:
                cell.fill = _ALT_FILL
            if ci in {2, 3, 4}:
                cell.alignment = Alignment(wrap_text=True, vertical="top")
            if ci in {1, 6} and isinstance(val, date):
                cell.number_format = _DATE_FMT
            if ci in {7, 8, 9} and isinstance(val, Decimal):
                cell.number_format = _INR
            if ci == 5:
                # Keep leading zeros — force text; blank when missing
                if val not in (None, ""):
                    cell.value = str(val)
                    cell.number_format = "@"
                else:
                    cell.value = "source_unavailable"

    ws.freeze_panes = "A2"
    last_col = get_column_letter(len(headers))
    ws.auto_filter.ref = f"A1:{last_col}{max(len(transactions) + 1, 1)}"
    widths = [12, 42, 36, 36, 18, 12, 14, 14, 16, 12, 14, 16]
    for i, w in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(i)].width = w
    for r in range(2, len(transactions) + 2):
        ws.row_dimensions[r].height = 36


def _sheet_source_verification(ws, sv) -> None:
    ws["A1"] = "Source-to-Excel Field Verification"
    ws["A1"].font = Font(bold=True, size=14)
    ws["A2"] = (
        "Independent PDF comparison with per-transaction evidence. "
        "Financial totals alone do not imply source verification. "
        "Do not treat status as passed when the original PDF was unavailable."
    )
    rows = [
        ("Status", sv.status),
        ("Source PDF available", getattr(sv, "source_pdf_available", True)),
        ("Source transactions", sv.source_transaction_count),
        ("Matched transactions", sv.matched_transactions),
        ("Unmatched source transactions", sv.unmatched_source_transactions),
        ("Unexpected Excel transactions", sv.unexpected_excel_transactions),
        ("Date mismatches", sv.date_mismatches),
        ("Value-date mismatches", sv.value_date_mismatches),
        ("Narration mismatches", sv.narration_mismatches),
        ("Reference mismatches", sv.reference_mismatches),
        ("Withdrawal mismatches", sv.withdrawal_mismatches),
        ("Deposit mismatches", sv.deposit_mismatches),
        ("Balance mismatches", sv.balance_mismatches),
        ("Source-unavailable fields", sv.source_unavailable_fields),
        ("Evidence rows", len(sv.transactions or [])),
    ]
    for i, (label, val) in enumerate(rows, start=4):
        ws.cell(row=i, column=1, value=label).font = Font(bold=True)
        ws.cell(row=i, column=2, value=val)

    if not getattr(sv, "source_pdf_available", True) or sv.status == "source_verification_pending":
        note = 4 + len(rows) + 1
        ws.cell(row=note, column=1, value="PENDING").font = Font(bold=True, color="9C0006")
        ws.cell(
            row=note,
            column=2,
            value=(
                "; ".join(sv.warnings[:5])
                if sv.warnings
                else "Original PDF unavailable — verification cannot pass."
            ),
        )
        return

    # Full per-transaction evidence snapshot (every txn, not aggregates only)
    start = 4 + len(rows) + 2
    evidence_headers = [
        "Source#",
        "Excel#",
        "Page",
        "Source Evidence",
        "Overall",
        "Src Date",
        "Excel Date",
        "Src Value Date",
        "Excel Value Date",
        "Src Narration",
        "Excel Narration",
        "Src Reference",
        "Excel Reference",
        "Src Withdrawal",
        "Excel Withdrawal",
        "Src Deposit",
        "Excel Deposit",
        "Src Balance",
        "Excel Balance",
        "Field Statuses",
    ]
    for col, h in enumerate(evidence_headers, start=1):
        cell = ws.cell(row=start, column=col, value=h)
        cell.font = Font(bold=True)
        cell.fill = _HEADER_FILL
        cell.font = _HEADER_FONT

    r = start + 1
    for tv in sv.transactions or []:
        field_status = "; ".join(
            f"{fr.field}={fr.status}" for fr in (tv.field_results or [])
        )
        values = [
            tv.source_index,
            tv.excel_index,
            tv.source_page,
            tv.source_evidence,
            tv.overall,
            tv.source_date,
            tv.excel_date,
            tv.source_value_date,
            tv.excel_value_date,
            tv.source_narration,
            tv.excel_narration,
            tv.source_reference or tv.reference,
            tv.excel_reference,
            tv.source_withdrawal,
            tv.excel_withdrawal,
            tv.source_deposit,
            tv.excel_deposit,
            tv.source_balance,
            tv.excel_balance,
            field_status,
        ]
        for col, val in enumerate(values, start=1):
            cell = ws.cell(row=r, column=col, value=val)
            if col in {12, 13} and val is not None:
                cell.number_format = "@"
                cell.alignment = Alignment(wrap_text=True)
            if col in {10, 11}:
                cell.alignment = Alignment(wrap_text=True)
        r += 1

    if r == start + 1:
        ws.cell(row=r, column=1, value="No evidence rows — PDF comparison produced no transactions.")

    # Field-level detail (all statuses, including matches) for audit drill-down
    detail_start = r + 2
    ws.cell(row=detail_start, column=1, value="Field-level detail").font = Font(bold=True)
    detail_headers = [
        "Source#",
        "Excel#",
        "Page",
        "Reference",
        "Overall",
        "Field",
        "Status",
        "Source",
        "Excel",
        "Reason",
    ]
    for col, h in enumerate(detail_headers, start=1):
        cell = ws.cell(row=detail_start + 1, column=col, value=h)
        cell.font = Font(bold=True)
    dr = detail_start + 2
    for tv in sv.transactions or []:
        if not tv.field_results:
            ws.cell(row=dr, column=1, value=tv.source_index)
            ws.cell(row=dr, column=2, value=tv.excel_index)
            ws.cell(row=dr, column=3, value=tv.source_page)
            ws.cell(row=dr, column=4, value=tv.reference)
            ws.cell(row=dr, column=5, value=tv.overall)
            dr += 1
            continue
        for fr in tv.field_results:
            ws.cell(row=dr, column=1, value=tv.source_index)
            ws.cell(row=dr, column=2, value=tv.excel_index)
            ws.cell(row=dr, column=3, value=fr.source_page or tv.source_page)
            ws.cell(row=dr, column=4, value=tv.reference)
            ws.cell(row=dr, column=5, value=tv.overall)
            ws.cell(row=dr, column=6, value=fr.field)
            ws.cell(row=dr, column=7, value=fr.status)
            ws.cell(row=dr, column=8, value=fr.source_value)
            ws.cell(row=dr, column=9, value=fr.excel_value)
            ws.cell(row=dr, column=10, value=fr.reason)
            dr += 1

    widths = [10, 10, 8, 22, 12, 12, 12, 12, 12, 36, 36, 18, 18, 14, 14, 14, 14, 14, 14, 40]
    for i, w in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(i)].width = w


def _sheet_narration_reconstruction_audit(ws, result: BankStatementResult) -> None:
    ws["A1"] = "Narration Reconstruction Audit"
    ws["A1"].font = Font(bold=True, size=14)
    ws["A2"] = (
        "Records where raw_narration differs from reconstructed_narration. "
        "Typical cause: PDF wraps a company/UPI token across lines; geometry glue "
        "rejoins them. Differences are not automatically errors."
    )
    headers = [
        "Row #",
        "Reference",
        "Date",
        "Source Page",
        "Source Evidence",
        "Raw Narration",
        "Reconstructed Narration",
        "Exact Changes",
        "Change Kind",
        "Reason",
        "Confidence",
        "Review Status",
        "Characters Preserved",
        "Source Verified",
        "Supported by PDF Evidence",
        "Fragment Count",
    ]
    for col, h in enumerate(headers, start=1):
        cell = ws.cell(row=4, column=col, value=h)
        cell.font = _HEADER_FONT
        cell.fill = _HEADER_FILL
        cell.alignment = Alignment(wrap_text=True, horizontal="center")

    audit = list(result.narration_reconstruction_audit or [])
    if not audit:
        ws.cell(row=5, column=1, value="No narration reconstruction changes recorded.")
        ws.cell(
            row=6,
            column=1,
            value="raw_narration == reconstructed_narration for all transactions.",
        )
    else:
        for i, row in enumerate(audit, start=5):
            ws.cell(row=i, column=1, value=row.row_number)
            ref_cell = ws.cell(row=i, column=2, value=row.reference)
            ref_cell.number_format = "@"
            date_cell = ws.cell(row=i, column=3, value=_excel_value(row.transaction_date))
            if row.transaction_date is not None:
                date_cell.number_format = _DATE_FMT
            ws.cell(row=i, column=4, value=row.source_page)
            ws.cell(row=i, column=5, value=row.source_evidence)
            ws.cell(row=i, column=6, value=row.raw_narration).alignment = Alignment(
                wrap_text=True
            )
            ws.cell(row=i, column=7, value=row.reconstructed_narration).alignment = (
                Alignment(wrap_text=True)
            )
            ws.cell(row=i, column=8, value=row.exact_changes).alignment = Alignment(
                wrap_text=True
            )
            ws.cell(row=i, column=9, value=getattr(row, "change_kind", ""))
            ws.cell(row=i, column=10, value=row.reason).alignment = Alignment(
                wrap_text=True
            )
            ws.cell(row=i, column=11, value=row.confidence)
            ws.cell(row=i, column=12, value=row.review_status)
            ws.cell(
                row=i,
                column=13,
                value="Yes" if getattr(row, "characters_preserved", True) else "No",
            )
            ws.cell(
                row=i,
                column=14,
                value="Yes" if getattr(row, "source_verified", False) else "No",
            )
            ws.cell(
                row=i,
                column=15,
                value="Yes" if row.source_supported else "No — review",
            )
            ws.cell(row=i, column=16, value=row.fragment_count)
            ws.row_dimensions[i].height = 48

    # Summary counts for accountants
    summary_row = 5 + max(len(audit), 1) + 2
    high = sum(1 for r in audit if r.confidence == "high_confidence")
    med = sum(1 for r in audit if r.confidence == "medium_confidence")
    low = sum(1 for r in audit if r.confidence == "low_confidence")
    review_n = sum(1 for r in audit if r.review_status == "needs_review")
    source_verified_n = sum(1 for r in audit if getattr(r, "source_verified", False))
    ws.cell(row=summary_row, column=1, value="Summary").font = Font(bold=True)
    ws.cell(row=summary_row + 1, column=1, value="Reconstruction changes")
    ws.cell(row=summary_row + 1, column=2, value=len(audit))
    ws.cell(row=summary_row + 2, column=1, value="High confidence")
    ws.cell(row=summary_row + 2, column=2, value=high)
    ws.cell(row=summary_row + 3, column=1, value="Medium confidence")
    ws.cell(row=summary_row + 3, column=2, value=med)
    ws.cell(row=summary_row + 4, column=1, value="Low confidence")
    ws.cell(row=summary_row + 4, column=2, value=low)
    ws.cell(row=summary_row + 5, column=1, value="Source-verified (coords + chars)")
    ws.cell(row=summary_row + 5, column=2, value=source_verified_n)
    ws.cell(row=summary_row + 6, column=1, value="Needs manual review")
    ws.cell(row=summary_row + 6, column=2, value=review_n)

    ws.freeze_panes = "A5"
    if audit:
        last = get_column_letter(len(headers))
        ws.auto_filter.ref = f"A4:{last}{4 + len(audit)}"
    for i, w in enumerate(
        [8, 18, 12, 10, 28, 42, 42, 36, 14, 28, 16, 14, 14, 14, 18, 12], start=1
    ):
        ws.column_dimensions[get_column_letter(i)].width = w


def _sheet_narration_change_audit(ws, result: BankStatementResult) -> None:
    ws["A1"] = "Narration Change Audit"
    ws["A1"].font = Font(bold=True, size=14)
    ws["A2"] = (
        "Normalization audit only: reconstructed_narration → normalized_narration. "
        "For raw → reconstructed wrap/glue changes see 'Narration Reconstruction Audit'. "
        "Identity normalization yields an empty sheet here."
    )
    headers = [
        "Reference",
        "Source Page",
        "Reconstructed Narration",
        "Normalized Narration",
        "Change Reason",
        "Confidence",
        "Automatic / Needs Review",
    ]
    for col, h in enumerate(headers, start=1):
        cell = ws.cell(row=4, column=col, value=h)
        cell.font = _HEADER_FONT
        cell.fill = _HEADER_FILL

    audit = list(result.narration_change_audit or [])
    if not audit:
        # Also scan live for any residual diffs not pre-built
        for t in result.transactions or []:
            recon = (t.reconstructed_narration or t.narration or "").strip()
            norm = (t.normalized_narration or "").strip()
            if norm and norm != recon:
                from app.conversion.transaction_model import NarrationChangeRecord

                audit.append(
                    NarrationChangeRecord(
                        reference=t.reference_number,
                        source_page=t.source_page,
                        reconstructed=recon,
                        normalized=norm,
                        change_reason="; ".join(t.normalization_decisions or []) or "diff",
                        confidence=t.normalization_confidence or "needs_review",
                        automatic=t.normalization_confidence == "high_confidence",
                    )
                )

    if not audit:
        ws.cell(row=5, column=1, value="No narration normalization changes recorded.")
        ws.cell(
            row=6,
            column=1,
            value="normalized_narration == reconstructed_narration for all transactions.",
        )
    else:
        for i, row in enumerate(audit, start=5):
            ws.cell(row=i, column=1, value=row.reference).number_format = "@"
            ws.cell(row=i, column=2, value=row.source_page)
            ws.cell(row=i, column=3, value=row.reconstructed).alignment = Alignment(
                wrap_text=True
            )
            ws.cell(row=i, column=4, value=row.normalized).alignment = Alignment(
                wrap_text=True
            )
            ws.cell(row=i, column=5, value=row.change_reason)
            ws.cell(row=i, column=6, value=row.confidence)
            ws.cell(
                row=i,
                column=7,
                value="automatic" if row.automatic else "needs_review",
            )

    for i, w in enumerate([18, 12, 48, 48, 36, 16, 20], start=1):
        ws.column_dimensions[get_column_letter(i)].width = w


def _sheet_diagnostics(ws, result: BankStatementResult) -> None:
    ws["A1"] = "Diagnostics — non-transaction source fragments"
    ws["A1"].font = Font(bold=True, size=14)
    headers = ["Kind", "Page", "Y ratio", "Reason", "Text"]
    for col, h in enumerate(headers, start=1):
        cell = ws.cell(row=3, column=col, value=h)
        cell.font = Font(bold=True)
    for i, d in enumerate(result.diagnostics or [], start=4):
        ws.cell(row=i, column=1, value=d.kind)
        ws.cell(row=i, column=2, value=d.page)
        ws.cell(row=i, column=3, value=d.y_ratio)
        ws.cell(row=i, column=4, value=d.reason)
        ws.cell(row=i, column=5, value=d.text)
    ws.column_dimensions["A"].width = 18
    ws.column_dimensions["B"].width = 8
    ws.column_dimensions["C"].width = 10
    ws.column_dimensions["D"].width = 22
    ws.column_dimensions["E"].width = 70


def _sheet_validation(ws, result: BankStatementResult, report: BankValidationReport) -> None:
    ws["A1"] = "Validation Report"
    ws["A1"].font = Font(bold=True, size=14)
    ws["A3"] = "Overall status"
    ws["B3"] = report.status
    ws["A4"] = "Financial validation"
    ws["B4"] = getattr(report, "financial_status", "")
    ws["A5"] = "Transaction completeness"
    ws["B5"] = getattr(report, "extraction_status", "")
    ws["A6"] = "Narration reconstruction integrity"
    ws["B6"] = getattr(report, "reconstruction_status", "")
    ws["A7"] = "Narration normalization integrity"
    ws["B7"] = getattr(report, "normalization_confidence_status", "")
    ws["A8"] = "Narration field integrity"
    ws["B8"] = getattr(report, "narration_status", "")
    ws["A9"] = "Metadata validation"
    ws["B9"] = getattr(report, "metadata_status", "")
    ws["A10"] = "Source verification"
    ws["B10"] = getattr(report, "source_verification_status", "")
    ws["A11"] = "Manual review required"
    ws["B11"] = "Yes" if getattr(report, "manual_review_required", False) else "No"
    ws["A12"] = "Transactions extracted"
    ws["B12"] = report.transaction_count
    ws["A13"] = "Diagnostic records"
    ws["B13"] = len(result.diagnostics or [])
    ws["A14"] = (
        "Axes are independent. Financial pass does not imply narration or source "
        "verification passed. Reconstruction review does not rewrite amounts. "
        "source_verification_pending means the original PDF was unavailable."
    )

    ws["A16"] = "Page"
    ws["B16"] = "Method"
    ws["C16"] = "Transactions"
    for cell in (ws["A16"], ws["B16"], ws["C16"]):
        cell.font = Font(bold=True)
    for i, pr in enumerate(result.page_reports, start=17):
        ws.cell(row=i, column=1, value=pr.get("page"))
        ws.cell(row=i, column=2, value=pr.get("method"))
        ws.cell(row=i, column=3, value=pr.get("transactions"))

    start = 17 + len(result.page_reports) + 2
    ws.cell(row=start, column=1, value="Checks").font = Font(bold=True)
    ws.cell(row=start + 1, column=1, value="Name")
    ws.cell(row=start + 1, column=2, value="Status")
    ws.cell(row=start + 1, column=3, value="Detail")
    for i, chk in enumerate(report.checks, start=start + 2):
        ws.cell(row=i, column=1, value=chk.get("name"))
        ws.cell(row=i, column=2, value=chk.get("status"))
        detail = {k: v for k, v in chk.items() if k not in {"name", "status"}}
        ws.cell(row=i, column=3, value=str(detail) if detail else "")

    wstart = start + 2 + len(report.checks) + 2
    ws.cell(row=wstart, column=1, value="Warnings").font = Font(bold=True)
    if report.warnings:
        for i, w in enumerate(report.warnings, start=wstart + 1):
            ws.cell(row=i, column=1, value=w)
    else:
        ws.cell(row=wstart + 1, column=1, value="No warnings recorded.")

    # Field-level quality + completeness — financial totals must not hide narration damage
    note_row = wstart + 2 + max(len(report.warnings), 1)
    ws.cell(row=note_row, column=1, value="Field-level quality").font = Font(bold=True)
    q = report.quality or {}
    nr = q.get("narration_reconstruction") or {}
    q_rows = [
        ("Reference coverage", q.get("reference_coverage")),
        ("Missing reference count", q.get("missing_reference_count")),
        ("Date accuracy", q.get("date_accuracy")),
        ("Value-date accuracy", q.get("value_date_accuracy")),
        ("Amount accuracy", q.get("amount_accuracy")),
        ("Closing-balance coverage", q.get("closing_balance_coverage")),
        ("Empty narration", q.get("empty_narration")),
        ("Furniture-contaminated narration", q.get("furniture_contaminated_narration")),
        ("Orphaned narration fragments", q.get("orphaned_narration_fragments")),
        ("Unexplained source fragments", q.get("unexplained_source_fragments")),
        ("Statement-period artefacts", q.get("statement_period_artefacts")),
        ("Reconstruction changes", nr.get("changes")),
        ("Reconstruction high confidence", nr.get("high_confidence")),
        ("Reconstruction medium confidence", nr.get("medium_confidence")),
        ("Reconstruction low confidence", nr.get("low_confidence")),
        ("Reconstruction needs review", nr.get("needs_review")),
    ]
    for i, (label, val) in enumerate(q_rows):
        ws.cell(row=note_row + 1 + i, column=1, value=label)
        ws.cell(row=note_row + 1 + i, column=2, value=val)
    end = note_row + 1 + len(q_rows)
    ws.cell(row=end, column=1, value="Note")
    ws.cell(
        row=end,
        column=2,
        value=(
            "Transactions are never deleted to force reconciliation. "
            "Correct debit/credit totals do not imply narration integrity — "
            "review Diagnostics and needs_review rows against the PDF."
        ),
    )

    ws.column_dimensions["A"].width = 28
    ws.column_dimensions["B"].width = 18
    ws.column_dimensions["C"].width = 60


def _excel_value(value):
    if value is None:
        return None
    if isinstance(value, Decimal):
        return float(value)  # openpyxl numeric; source of truth was Decimal
    if isinstance(value, (date, datetime)):
        return value
    return value


def _period(a: date | None, b: date | None) -> str | None:
    if a and b:
        return f"{a.isoformat()} to {b.isoformat()}"
    if a:
        return a.isoformat()
    if b:
        return b.isoformat()
    return None


def _sheet_name(table: ExtractedTable, used: set[str]) -> str:
    base = f"p{table.page_number}_t{table.table_index + 1}"
    base = re.sub(r"[\[\]\*\:\?\/\\]", "_", base)[:28]
    name = base
    n = 2
    while name.lower() in used:
        name = f"{base}_{n}"[:31]
        n += 1
    used.add(name.lower())
    return name


def _maybe_number(value: str):
    text = (value or "").strip()
    if not text:
        return ""
    # Keep multi-line content (do not flatten into one visual blob beyond cell text)
    if "\n" in text:
        return text
    if re.fullmatch(r"-?\d+", text):
        try:
            return int(text)
        except ValueError:
            return text
    if re.fullmatch(r"-?\d+\.\d+", text):
        try:
            return float(text)
        except ValueError:
            return text
    return text
