"""Normalized bank-statement transaction model — Decimal amounts only."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any


_AMOUNT_RE = re.compile(
    r"^[₹Rs.\s]*\(?-?\d{1,3}(?:,\d{2})+(?:\.\d+)?\)?$"
    r"|^[₹Rs.\s]*\(?-?\d{1,3}(?:,\d{3})+(?:\.\d+)?\)?$"
    r"|^[₹Rs.\s]*\(?-?\d+(?:\.\d+)?\)?$",
    re.I,
)


def parse_decimal(raw: str | None) -> Decimal | None:
    """Parse Indian/Western amount strings to Decimal. None if empty/ambiguous."""
    if raw is None:
        return None
    text = str(raw).replace("\xa0", " ").strip()
    if not text or text in {"-", "—", "–"}:
        return None
    neg = False
    if text.startswith("(") and text.endswith(")"):
        neg = True
        text = text[1:-1].strip()
    text = re.sub(r"^(₹|Rs\.?)\s*", "", text, flags=re.I).strip()
    text = text.replace(",", "")
    if text.startswith("-"):
        neg = True
        text = text[1:].strip()
    try:
        value = Decimal(text)
    except (InvalidOperation, ValueError):
        return None
    return -value if neg else value


def parse_date(raw: str | None) -> date | None:
    if not raw:
        return None
    text = str(raw).strip()
    for fmt in ("%d/%m/%y", "%d/%m/%Y", "%d-%m-%y", "%d-%m-%Y", "%d.%m.%y", "%d.%m.%Y"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


# transaction | statement_period | page_header | page_footer | summary_record | unknown
RecordKind = str
# high_confidence | needs_review | rejected_artefact
ConfidenceClass = str


@dataclass
class BankTransaction:
    transaction_date: date | None
    narration: str
    reference_number: str | None = None
    value_date: date | None = None
    withdrawal_amount: Decimal | None = None
    deposit_amount: Decimal | None = None
    closing_balance: Decimal | None = None
    source_page: int = 1
    extraction_method: str = "coordinate"
    extraction_confidence: float = 1.0
    validation_status: str = "passed"  # passed | warning | failed | needs_review
    validation_warnings: list[str] = field(default_factory=list)
    raw_date_text: str | None = None
    raw_value_date_text: str | None = None
    raw_withdrawal_text: str | None = None
    raw_deposit_text: str | None = None
    raw_balance_text: str | None = None
    record_kind: RecordKind = "transaction"
    confidence_class: ConfidenceClass = "high_confidence"
    raw_narration_fragments: list[str] = field(default_factory=list)
    raw_narration: str | None = None
    reconstructed_narration: str | None = None  # geometry-assembled; narration mirrors this
    normalized_narration: str | None = None
    normalization_decisions: list[str] = field(default_factory=list)
    normalization_confidence: str = "high_confidence"  # high_confidence | needs_review
    reconstruction_confidence: str = "high_confidence"  # high | medium | low
    reconstruction_decisions: list[str] = field(default_factory=list)
    reference_status: str | None = None  # present | source_unavailable
    source_filename: str | None = None
    source_y0: float | None = None
    source_y1: float | None = None
    review_reason: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "transaction_date": self.transaction_date.isoformat() if self.transaction_date else None,
            "narration": self.narration,
            "raw_narration": self.raw_narration,
            "reconstructed_narration": self.reconstructed_narration,
            "normalized_narration": self.normalized_narration,
            "normalization_decisions": list(self.normalization_decisions),
            "normalization_confidence": self.normalization_confidence,
            "reference_number": self.reference_number,
            "reference_status": self.reference_status,
            "value_date": self.value_date.isoformat() if self.value_date else None,
            "withdrawal_amount": str(self.withdrawal_amount) if self.withdrawal_amount is not None else None,
            "deposit_amount": str(self.deposit_amount) if self.deposit_amount is not None else None,
            "closing_balance": str(self.closing_balance) if self.closing_balance is not None else None,
            "source_page": self.source_page,
            "extraction_method": self.extraction_method,
            "extraction_confidence": self.extraction_confidence,
            "validation_status": self.validation_status,
            "validation_warnings": list(self.validation_warnings),
            "record_kind": self.record_kind,
            "confidence_class": self.confidence_class,
            "raw_narration_fragments": list(self.raw_narration_fragments),
        }


@dataclass
class FieldComparison:
    field: str
    status: str  # match | mismatch | source_unavailable
    source_value: str | None = None
    excel_value: str | None = None
    reason: str | None = None
    source_page: int | None = None


@dataclass
class TransactionVerification:
    source_index: int
    excel_index: int | None
    source_page: int | None
    reference: str | None
    field_results: list[FieldComparison] = field(default_factory=list)
    overall: str = "match"  # match | mismatch | needs_review
    # Full evidence snapshot (PDF source vs Excel) for auditability
    source_date: str | None = None
    source_value_date: str | None = None
    source_narration: str | None = None
    source_reference: str | None = None
    source_withdrawal: str | None = None
    source_deposit: str | None = None
    source_balance: str | None = None
    source_y0: float | None = None
    source_evidence: str | None = None
    excel_date: str | None = None
    excel_value_date: str | None = None
    excel_narration: str | None = None
    excel_reference: str | None = None
    excel_withdrawal: str | None = None
    excel_deposit: str | None = None
    excel_balance: str | None = None


@dataclass
class NarrationChangeRecord:
    """Normalization audit: reconstructed → normalized."""

    reference: str | None
    source_page: int | None
    reconstructed: str
    normalized: str
    change_reason: str
    confidence: str
    automatic: bool


@dataclass
class NarrationReconstructionRecord:
    """Reconstruction audit: raw → reconstructed (layout/wrap glue)."""

    row_number: int
    reference: str | None
    transaction_date: date | None
    source_page: int | None
    source_evidence: str | None
    raw_narration: str
    reconstructed_narration: str
    exact_changes: str
    reason: str
    confidence: str  # high_confidence | medium_confidence | low_confidence
    review_status: str  # automatic | needs_review
    source_supported: bool
    fragment_count: int = 0
    # Independent evidence (not "algorithm finished")
    change_kind: str = "unknown"  # line_join | whitespace_only | character_drift
    characters_preserved: bool = True
    source_verified: bool = False  # True only when PDF coords + character fidelity hold


@dataclass
class SourceVerificationReport:
    """Independent PDF↔Excel field-level comparison (not totals-only)."""

    status: str  # passed | warning | needs_review | failed | source_verification_pending
    source_transaction_count: int = 0
    matched_transactions: int = 0
    unmatched_source_transactions: int = 0
    unexpected_excel_transactions: int = 0
    date_mismatches: int = 0
    value_date_mismatches: int = 0
    narration_mismatches: int = 0
    reference_mismatches: int = 0
    withdrawal_mismatches: int = 0
    deposit_mismatches: int = 0
    balance_mismatches: int = 0
    source_unavailable_fields: int = 0
    source_pdf_available: bool = True
    transactions: list[TransactionVerification] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "source_pdf_available": self.source_pdf_available,
            "source_transaction_count": self.source_transaction_count,
            "matched_transactions": self.matched_transactions,
            "unmatched_source_transactions": self.unmatched_source_transactions,
            "unexpected_excel_transactions": self.unexpected_excel_transactions,
            "date_mismatches": self.date_mismatches,
            "value_date_mismatches": self.value_date_mismatches,
            "narration_mismatches": self.narration_mismatches,
            "reference_mismatches": self.reference_mismatches,
            "withdrawal_mismatches": self.withdrawal_mismatches,
            "deposit_mismatches": self.deposit_mismatches,
            "balance_mismatches": self.balance_mismatches,
            "source_unavailable_fields": self.source_unavailable_fields,
            "evidence_rows": len(self.transactions),
            "warnings": list(self.warnings[:200]),
        }


@dataclass
class DiagnosticRecord:
    """Non-transaction / unmatched source fragment retained for audit."""

    kind: RecordKind
    page: int
    text: str
    y_ratio: float | None = None
    reason: str | None = None
    method: str = "coordinate"


@dataclass
class StatementSummary:
    bank_name: str | None = None
    account_holder: str | None = None
    account_number_masked: str | None = None
    account_type: str | None = None
    ifsc: str | None = None
    branch: str | None = None
    period_from: date | None = None
    period_to: date | None = None
    opening_balance: Decimal | None = None
    closing_balance: Decimal | None = None
    total_debits: Decimal | None = None
    total_credits: Decimal | None = None
    debit_count: int | None = None
    credit_count: int | None = None
    raw_fields: dict[str, str] = field(default_factory=dict)


@dataclass
class BankStatementResult:
    transactions: list[BankTransaction]
    summary: StatementSummary
    profile_id: str
    page_reports: list[dict[str, Any]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    diagnostics: list[DiagnosticRecord] = field(default_factory=list)
    source_filename: str | None = None
    source_verification: SourceVerificationReport | None = None
    narration_change_audit: list[NarrationChangeRecord] = field(default_factory=list)
    narration_reconstruction_audit: list[NarrationReconstructionRecord] = field(
        default_factory=list
    )
