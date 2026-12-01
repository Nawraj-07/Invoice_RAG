"""Orchestrate local PDF → Excel conversion (framework-free)."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import fitz

from app.conversion.accounting_validator import ValidationReport, validate_tables
from app.conversion.bank_validator import BankValidationReport, validate_bank_statement
from app.conversion.data_cleaner import clean_table
from app.conversion.excel_generator import build_bank_workbook, build_workbook
from app.conversion.ocr_service import ocr_page_words
from app.conversion.pdf_inspector import inspect_pdf
from app.conversion.table_extractor import ExtractedTable, extract_tables_from_text_page
from app.conversion.table_reconstruction import reconstruct_tables_from_ocr
from app.conversion.transaction_reconstructor import reconstruct_bank_statement
from app.core.config import settings

logger = logging.getLogger(__name__)

ProgressCallback = Callable[[str, int], None]


@dataclass
class ConversionResult:
    workbook_bytes: bytes | None
    report: ValidationReport | BankValidationReport
    tables: list[ExtractedTable] = field(default_factory=list)
    page_count: int = 0
    text_pages: int = 0
    scanned_pages: int = 0
    status: str = "failed"  # completed | needs_review | failed
    error_code: str | None = None
    error_message: str | None = None
    mode: str = "generic"  # generic | bank_statement
    transaction_count: int | None = None


def convert_pdf_to_excel(
    path: Path,
    *,
    source_filename: str,
    progress: ProgressCallback | None = None,
    cancel_check: Callable[[], bool] | None = None,
) -> ConversionResult:
    """Convert a PDF to XLSX using local libraries only."""

    def _progress(stage: str, pct: int) -> None:
        if progress:
            progress(stage, pct)

    def _cancelled() -> bool:
        return bool(cancel_check and cancel_check())

    path = Path(path)
    early = _precheck(path)
    if early is not None:
        return early

    if _cancelled():
        return ConversionResult(
            workbook_bytes=None,
            report=ValidationReport(status="failed", warnings=["Cancelled."]),
            status="cancelled",
            error_code="cancelled",
            error_message="Conversion cancelled.",
        )

    _progress("inspecting", 10)
    inspection = inspect_pdf(path)

    # Prefer bank-statement coordinate reconstruction when profile matches.
    _progress("extracting", 25)
    bank = reconstruct_bank_statement(path, page_count=inspection.page_count)
    if bank is not None and bank.transactions:
        _progress("validating", 75)
        bank_report = validate_bank_statement(bank)
        _progress("generating", 90)
        try:
            workbook = build_bank_workbook(
                bank,
                bank_report,
                source_filename=source_filename,
            )
        except Exception as exc:  # noqa: BLE001
            logger.exception("Bank Excel generation failed")
            return ConversionResult(
                workbook_bytes=None,
                report=bank_report,
                page_count=inspection.page_count,
                text_pages=inspection.text_pages,
                scanned_pages=inspection.scanned_pages,
                status="failed",
                error_code="excel_generation_failed",
                error_message=str(exc)[:2000],
                mode="bank_statement",
                transaction_count=len(bank.transactions),
            )
        status = _map_bank_status(bank_report.status)
        _progress(status, 100)
        return ConversionResult(
            workbook_bytes=workbook,
            report=bank_report,
            page_count=inspection.page_count,
            text_pages=inspection.text_pages,
            scanned_pages=inspection.scanned_pages,
            status=status,
            mode="bank_statement",
            transaction_count=len(bank.transactions),
            error_message="; ".join(bank_report.warnings[:3]) if status == "failed" else None,
            error_code="validation_failed" if status == "failed" else None,
        )

    if bank is not None and not bank.transactions:
        logger.info(
            "Bank profile matched but no txns; falling back to generic extraction."
        )

    # Generic page-wise Camelot/pdfplumber / OCR path
    all_tables: list[ExtractedTable] = []
    page_warnings: list[str] = []
    total = max(inspection.page_count, 1)

    for i, page in enumerate(inspection.pages):
        if _cancelled():
            return ConversionResult(
                workbook_bytes=None,
                report=ValidationReport(status="failed", warnings=["Cancelled."]),
                status="cancelled",
                error_code="cancelled",
                error_message="Conversion cancelled.",
                page_count=inspection.page_count,
                text_pages=inspection.text_pages,
                scanned_pages=inspection.scanned_pages,
            )

        pct = 15 + int(55 * (i / total))
        if page.kind == "text":
            _progress("extracting", pct)
            tables = extract_tables_from_text_page(path, page.page_number)
        else:
            _progress("reconstructing", pct)
            ocr = ocr_page_words(path, page.page_number)
            page_warnings.extend(ocr.warnings)
            tables = reconstruct_tables_from_ocr(ocr)
            if not tables and ocr.words:
                page_warnings.append(
                    f"Could not reconstruct table structure on scanned page {page.page_number}."
                )

        for t in tables:
            cleaned = clean_table(t)
            all_tables.append(cleaned.table)
            page_warnings.extend(cleaned.warnings)

    _progress("validating", 80)
    report = validate_tables(
        all_tables,
        page_count=inspection.page_count,
        inspect_warnings=page_warnings,
    )

    if report.status == "failed" or not all_tables:
        return ConversionResult(
            workbook_bytes=None,
            report=report,
            tables=all_tables,
            page_count=inspection.page_count,
            text_pages=inspection.text_pages,
            scanned_pages=inspection.scanned_pages,
            status="failed",
            error_code="extraction_failed",
            error_message="; ".join(report.warnings[:3]) or "Extraction failed.",
            mode="generic",
        )

    _progress("generating", 90)
    try:
        workbook = build_workbook(
            all_tables,
            report,
            source_filename=source_filename,
        )
    except Exception as exc:  # noqa: BLE001
        logger.exception("Excel generation failed")
        return ConversionResult(
            workbook_bytes=None,
            report=report,
            tables=all_tables,
            page_count=inspection.page_count,
            text_pages=inspection.text_pages,
            scanned_pages=inspection.scanned_pages,
            status="failed",
            error_code="excel_generation_failed",
            error_message=str(exc)[:2000],
            mode="generic",
        )

    status = "needs_review" if report.status == "needs_review" else "completed"
    # Generic path: warnings ⇒ needs_review (never silent success)
    if report.warnings and status == "completed":
        status = "needs_review"
    _progress(status, 100)
    return ConversionResult(
        workbook_bytes=workbook,
        report=report,
        tables=all_tables,
        page_count=inspection.page_count,
        text_pages=inspection.text_pages,
        scanned_pages=inspection.scanned_pages,
        status=status,
        mode="generic",
    )


def _map_bank_status(status: str) -> str:
    if status == "passed":
        return "completed"
    if status in {"warning", "needs_review"}:
        return "needs_review"
    if status == "failed":
        # Still produce workbook with needs_review so user can download + inspect
        return "needs_review"
    return "needs_review"


def _precheck(path: Path) -> ConversionResult | None:
    if not path.exists():
        return ConversionResult(
            workbook_bytes=None,
            report=ValidationReport(status="failed", warnings=["Source PDF missing."]),
            status="failed",
            error_code="missing_file",
            error_message="Source PDF not found.",
        )

    size = path.stat().st_size
    if size > settings.CONVERSION_MAX_FILE_BYTES:
        return ConversionResult(
            workbook_bytes=None,
            report=ValidationReport(status="failed", warnings=["File too large."]),
            status="failed",
            error_code="file_too_large",
            error_message=f"PDF exceeds {settings.CONVERSION_MAX_FILE_BYTES} bytes.",
        )

    try:
        doc = fitz.open(path)
        try:
            if getattr(doc, "is_encrypted", False) or getattr(doc, "needs_pass", False):
                try:
                    auth = doc.authenticate("")
                except Exception:  # noqa: BLE001
                    auth = 0
                if not auth:
                    return ConversionResult(
                        workbook_bytes=None,
                        report=ValidationReport(
                            status="failed",
                            warnings=["Password-protected PDFs are not supported."],
                        ),
                        status="failed",
                        error_code="encrypted_pdf",
                        error_message="Password-protected PDFs are not supported.",
                    )
            if doc.page_count > settings.CONVERSION_MAX_PDF_PAGES:
                return ConversionResult(
                    workbook_bytes=None,
                    report=ValidationReport(status="failed", warnings=["Too many pages."]),
                    status="failed",
                    error_code="too_many_pages",
                    error_message=(
                        f"PDF exceeds {settings.CONVERSION_MAX_PDF_PAGES} pages."
                    ),
                )
        finally:
            doc.close()
    except Exception as exc:  # noqa: BLE001
        return ConversionResult(
            workbook_bytes=None,
            report=ValidationReport(status="failed", warnings=[str(exc)]),
            status="failed",
            error_code="unreadable_pdf",
            error_message=str(exc)[:2000],
        )
    return None
