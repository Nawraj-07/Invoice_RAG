"""Bank-statement accounting validation — Decimal only; never rewrite amounts."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from decimal import Decimal

from app.conversion.transaction_model import BankStatementResult, BankTransaction, StatementSummary

TOLERANCE = Decimal("0.01")

_FURNITURE_NARR = re.compile(
    r"(?i)earmarked|uncleared funds|registered office|gstn|gstin|page\s*no|"
    r"hdfc bank limited|senapati bapat|computer generated|account branch|"
    r"contents of this statement"
)

# Narration-like orphans that must not be silently ignored.
_ORPHAN_NARRATION_REASONS = {"skipped_non_continuation", "unmatched_line"}
_STATUS_RANK = {
    "passed": 0,
    "warning": 1,
    "unavailable": 2,
    "source_verification_pending": 3,
    "needs_review": 3,
    "failed": 4,
}


@dataclass
class BankValidationReport:
    status: str  # passed | warning | failed | needs_review
    warnings: list[str] = field(default_factory=list)
    checks: list[dict] = field(default_factory=list)
    transaction_count: int = 0
    debit_count: int = 0
    credit_count: int = 0
    total_debits: Decimal | None = None
    total_credits: Decimal | None = None
    diagnostic_count: int = 0
    quality: dict = field(default_factory=dict)
    # Separated validation axes (A–E). Overall = worst relevant axis.
    dimensions: dict = field(default_factory=dict)
    financial_status: str = "passed"
    extraction_status: str = "passed"
    narration_status: str = "passed"
    metadata_status: str = "passed"
    source_verification_status: str = "unavailable"
    normalization_confidence_status: str = "passed"
    reconstruction_status: str = "passed"
    manual_review_required: bool = False

    def to_json(self) -> str:
        return json.dumps(
            {
                "status": self.status,
                "warnings": self.warnings[:300],
                "checks": self.checks[:100],
                "transaction_count": self.transaction_count,
                "debit_count": self.debit_count,
                "credit_count": self.credit_count,
                "total_debits": str(self.total_debits) if self.total_debits is not None else None,
                "total_credits": str(self.total_credits) if self.total_credits is not None else None,
                "diagnostic_count": self.diagnostic_count,
                "quality": self.quality,
                "dimensions": self.dimensions,
                "financial_status": self.financial_status,
                "extraction_status": self.extraction_status,
                "narration_status": self.narration_status,
                "metadata_status": self.metadata_status,
                "source_verification_status": self.source_verification_status,
                "normalization_confidence_status": self.normalization_confidence_status,
                "reconstruction_status": self.reconstruction_status,
                "manual_review_required": self.manual_review_required,
            },
            ensure_ascii=False,
        )


def _genuine_txns(result: BankStatementResult) -> list[BankTransaction]:
    return [
        t
        for t in result.transactions
        if getattr(t, "record_kind", "transaction") == "transaction"
        and getattr(t, "confidence_class", "") != "rejected_artefact"
    ]


# Known-bad identifier splits (historical blind regex). Flag when present in
# normalized but not in reconstructed.
_SUSPICIOUS_SPLIT_PATTERNS = [
    re.compile(r"\bRBH\s+ARGAVA", re.I),
    re.compile(r"\bKUNZ\s+ITE", re.I),
    re.compile(r"\bTAXY\s+OG", re.I),
    re.compile(r"\bAMAY\s+ZING\b", re.I),
    re.compile(r"\bLIVERBIRD\s+TECHNOLOGIES\b", re.I),
    re.compile(r"\bBHARGAVANEGOTIUM\s+LIMITED\b", re.I),
    re.compile(r"\bPRIVATE\s+LIMITED\b", re.I),
    re.compile(r"\bPVT\s+LTD\b", re.I),
]

_APPROVED_NORM_DECISIONS = {
    "collapse_whitespace",
    "identity:no_unsafe_boundary_rules",
}


def _compact_alnum(text: str | None) -> str:
    return re.sub(r"[^A-Za-z0-9@*&/\-]", "", text or "").upper()


def _validate_narration_transforms(
    txns: list[BankTransaction],
    warnings: list[str],
) -> dict:
    """Distinguish safe formatting from suspicious narration transforms."""
    needs_review_count = 0
    suspicious_splits = 0
    unsafe_diffs = 0
    lost_characters = 0
    empty_after_normalization = 0
    unexplained_changes = 0
    safe_formatting_changes = 0
    ref_mutations = 0

    for i, t in enumerate(txns):
        raw = (t.raw_narration or "").strip()
        recon = (t.reconstructed_narration or t.narration or "").strip()
        norm = (t.normalized_narration or "").strip()
        decisions = list(t.normalization_decisions or [])

        if recon and not norm:
            empty_after_normalization += 1
            needs_review_count += 1
            msg = f"Txn#{i + 1} page {t.source_page}: empty narration after normalization."
            warnings.append(msg)
            if t.validation_status == "passed":
                t.validation_status = "needs_review"
            continue

        # Lost characters between raw→recon→norm (alnum content must not shrink unexpectedly)
        raw_c, recon_c, norm_c = _compact_alnum(raw), _compact_alnum(recon), _compact_alnum(norm)
        if raw_c and recon_c and raw_c not in recon_c and recon_c not in raw_c:
            # Geometry glue may reorder wrap fragments; require mutual containment of core
            if len(recon_c) < len(raw_c) * 0.85:
                lost_characters += 1
                warnings.append(
                    f"Txn#{i + 1} page {t.source_page}: possible lost characters raw→reconstructed."
                )
        if recon_c and norm_c and recon_c != norm_c:
            lost_characters += 1
            unsafe_diffs += 1
            warnings.append(
                f"Txn#{i + 1} page {t.source_page}: character drift reconstructed→normalized."
            )
            if t.validation_status == "passed":
                t.validation_status = "needs_review"

        # Unexpected spaces inside identifiers (normalized invented splits)
        for pat in _SUSPICIOUS_SPLIT_PATTERNS:
            if pat.search(norm or "") and not pat.search(recon or ""):
                suspicious_splits += 1
                needs_review_count += 1
                warnings.append(
                    f"Txn#{i + 1} page {t.source_page}: suspicious word split "
                    f"in normalized narration ({pat.pattern})."
                )
                if t.validation_status == "passed":
                    t.validation_status = "needs_review"
                break

        if (t.normalization_confidence or "") == "needs_review":
            needs_review_count += 1

        if norm and recon and norm != recon:
            # Diff exists — classify safe vs unexplained
            only_ws = re.sub(r"\s+", "", recon) == re.sub(r"\s+", "", norm)
            approved = any(
                any(d.startswith(a) or d == a for a in _APPROVED_NORM_DECISIONS)
                for d in decisions
            ) or any(d.startswith("collapse_whitespace") for d in decisions)
            if only_ws and approved and (t.normalization_confidence or "") == "high_confidence":
                safe_formatting_changes += 1
            else:
                unexplained_changes += 1
                needs_review_count += 1
                warnings.append(
                    f"Txn#{i + 1} page {t.source_page}: unexplained normalization change."
                )
                if t.validation_status == "passed":
                    t.validation_status = "needs_review"

        # Reference must never be rewritten by narration logic
        if t.reference_number is not None and not isinstance(t.reference_number, str):
            ref_mutations += 1

    return {
        "needs_review_count": needs_review_count,
        "suspicious_splits": suspicious_splits,
        "unsafe_diffs": unsafe_diffs,
        "lost_characters": lost_characters,
        "empty_after_normalization": empty_after_normalization,
        "unexplained_changes": unexplained_changes,
        "safe_formatting_changes": safe_formatting_changes,
        "reference_mutations": ref_mutations,
    }


def _worst_status(*statuses: str) -> str:
    best = "passed"
    for s in statuses:
        if not s:
            continue
        if _STATUS_RANK.get(s, 0) > _STATUS_RANK.get(best, 0):
            best = s
    return best


def _orphan_narration_diagnostics(result: BankStatementResult) -> list:
    out = []
    for d in result.diagnostics or []:
        if (d.reason or "") not in _ORPHAN_NARRATION_REASONS:
            continue
        text = (d.text or "").strip()
        if not text or len(text) < 4:
            continue
        # Skip pure furniture/unknown noise already classified elsewhere
        if d.kind in {"page_header", "page_footer", "statement_period", "summary_record"}:
            continue
        # Footer crumbs / summary numeric rows are not narration orphans
        if d.y_ratio is not None and d.y_ratio >= 0.95:
            continue
        compact = re.sub(r"[^a-z0-9]+", "", text.lower())
        if any(
            n in compact
            for n in (
                "statement",
                "signature",
                "earmarked",
                "registered",
                "gstn",
                "openingbalance",
                "notrequire",
            )
        ):
            continue
        if re.fullmatch(r"[\d,.\s]+", text):
            continue
        out.append(d)
    return out


def validate_bank_statement(result: BankStatementResult) -> BankValidationReport:
    warnings: list[str] = list(result.warnings)
    checks: list[dict] = []
    txns = _genuine_txns(result)
    summary = result.summary
    diagnostic_count = len(result.diagnostics or [])

    if not txns:
        return BankValidationReport(
            status="failed",
            warnings=warnings + ["No transactions reconstructed."],
            checks=[{"name": "has_transactions", "status": "failed"}],
            diagnostic_count=diagnostic_count,
        )

    debit_n = 0
    credit_n = 0
    total_dr = Decimal("0")
    total_cr = Decimal("0")
    furniture_hits = 0
    empty_narr = 0
    missing_ref_n = 0

    for i, t in enumerate(txns):
        _validate_txn(t, i, warnings)
        if not (t.narration or "").strip():
            empty_narr += 1
        if _FURNITURE_NARR.search(t.narration or ""):
            furniture_hits += 1
            msg = f"Txn#{i + 1} page {t.source_page}: narration contains page furniture."
            warnings.append(msg)
            t.validation_warnings.append(msg)
            if t.validation_status == "passed":
                t.validation_status = "needs_review"
            t.confidence_class = "needs_review"

        if not (t.reference_number or "").strip():
            missing_ref_n += 1
            t.reference_status = "source_unavailable"
            msg = (
                f"Txn#{i + 1} page {t.source_page}: reference number "
                f"source_unavailable."
            )
            if msg not in warnings:
                warnings.append(msg)
            if msg not in t.validation_warnings:
                t.validation_warnings.append(msg)
            if t.validation_status == "passed":
                t.validation_status = "needs_review"
            t.confidence_class = "needs_review"
            t.review_reason = t.review_reason or "source_unavailable_reference"

        if t.withdrawal_amount is not None and t.withdrawal_amount != 0:
            debit_n += 1
            total_dr += t.withdrawal_amount
        if t.deposit_amount is not None and t.deposit_amount != 0:
            credit_n += 1
            total_cr += t.deposit_amount

    checks.append(
        {
            "name": "transaction_level",
            "status": "needs_review"
            if any(t.validation_status != "passed" for t in txns)
            else "passed",
            "needs_review_count": sum(
                1 for t in txns if t.validation_status == "needs_review"
            ),
        }
    )

    rb_status = _check_running_balances(txns, warnings, checks)
    sum_status = _check_statement_summary(
        summary,
        txns,
        debit_n,
        credit_n,
        total_dr,
        total_cr,
        warnings,
        checks,
    )

    orphans = _orphan_narration_diagnostics(result)
    orphan_n = len(orphans)
    for d in orphans[:50]:
        warnings.append(
            f"Orphaned narration fragment page {d.page}: {(d.text or '')[:120]}"
        )

    # Narration quality — empty cells alone must not imply 100% accuracy
    if furniture_hits:
        narr_status = "failed"
    elif empty_narr or orphan_n:
        narr_status = "needs_review"
    else:
        narr_status = "passed"
    checks.append(
        {
            "name": "narration_quality",
            "status": narr_status,
            "empty": empty_narr,
            "furniture_contaminated": furniture_hits,
            "orphaned_narration_fragments": orphan_n,
        }
    )

    # Reference coverage axis
    with_ref = sum(1 for t in txns if (t.reference_number or "").strip())
    ref_cov = round(with_ref / len(txns), 4) if txns else 0.0
    if missing_ref_n:
        ref_status = "needs_review"
        warnings.append(
            f"Reference coverage {ref_cov:.2%}: {missing_ref_n} transaction(s) "
            f"have source_unavailable reference."
        )
    else:
        ref_status = "passed"
    checks.append(
        {
            "name": "reference_coverage",
            "status": ref_status,
            "coverage": ref_cov,
            "missing": missing_ref_n,
        }
    )

    # Metadata completeness (Decimal 0 is a valid opening balance)
    meta_missing = []
    for label, val in (
        ("period", summary.period_from and summary.period_to),
        ("opening_balance", summary.opening_balance is not None),
        ("closing_balance", summary.closing_balance is not None),
        ("account_holder", summary.account_holder),
        ("account_number", summary.account_number_masked),
        ("ifsc", summary.ifsc),
        ("branch", summary.branch),
    ):
        if not val:
            meta_missing.append(label)
    meta_status = "unavailable" if meta_missing else "passed"
    if meta_missing:
        warnings.append(f"Metadata incomplete: {', '.join(meta_missing)}")
    checks.append(
        {
            "name": "metadata_completeness",
            "status": meta_status,
            "missing": meta_missing,
        }
    )

    period_arts = sum(
        1 for d in (result.diagnostics or []) if d.kind == "statement_period"
    )
    unexplained = sum(
        1
        for d in (result.diagnostics or [])
        if d.kind == "unknown"
        and (d.reason or "") in _ORPHAN_NARRATION_REASONS
    )
    if unexplained:
        extract_status = "needs_review"
        warnings.append(
            f"Extraction completeness: {unexplained} unexplained source "
            f"fragment(s) remain in diagnostics."
        )
    else:
        extract_status = "passed"
    checks.append(
        {
            "name": "extraction_completeness",
            "status": extract_status,
            "valid_transactions": len(txns),
            "diagnostic_records": diagnostic_count,
            "statement_period_artefacts": period_arts,
            "unexplained_source_fragments": unexplained,
        }
    )

    with_date = sum(1 for t in txns if t.transaction_date is not None)
    with_vd = sum(1 for t in txns if t.value_date is not None)
    with_amt = sum(
        1
        for t in txns
        if (t.withdrawal_amount is not None and t.withdrawal_amount != 0)
        or (t.deposit_amount is not None and t.deposit_amount != 0)
    )
    with_bal = sum(1 for t in txns if t.closing_balance is not None)
    quality = {
        "transaction_count": len(txns),
        "debit_count": debit_n,
        "credit_count": credit_n,
        "empty_narration": empty_narr,
        "furniture_contaminated_narration": furniture_hits,
        "orphaned_narration_fragments": orphan_n,
        "missing_reference_count": missing_ref_n,
        "metadata_missing": meta_missing,
        "diagnostic_count": diagnostic_count,
        "reference_coverage": ref_cov,
        "date_accuracy": round(with_date / len(txns), 4) if txns else 0.0,
        "value_date_accuracy": round(with_vd / len(txns), 4) if txns else 0.0,
        "amount_accuracy": round(with_amt / len(txns), 4) if txns else 0.0,
        "closing_balance_coverage": round(with_bal / len(txns), 4) if txns else 0.0,
        "statement_period_artefacts": period_arts,
        "unexplained_source_fragments": unexplained,
    }
    field_status = _worst_status(
        narr_status,
        ref_status,
        "passed" if with_amt == len(txns) else "needs_review",
    )
    checks.append(
        {
            "name": "field_level_quality",
            "status": field_status,
            "reference_coverage": quality["reference_coverage"],
            "date_accuracy": quality["date_accuracy"],
            "value_date_accuracy": quality["value_date_accuracy"],
            "amount_accuracy": quality["amount_accuracy"],
            "closing_balance_coverage": quality["closing_balance_coverage"],
            "orphaned_narration_fragments": orphan_n,
            "missing_reference_count": missing_ref_n,
        }
    )

    # --- Dimension A: Financial ---
    financial_status = _worst_status(rb_status, sum_status)
    checks.append({"name": "dimension_financial", "status": financial_status})

    # --- Dimension B: Extraction completeness ---
    extraction_status = _worst_status(extract_status, ref_status)
    checks.append({"name": "dimension_extraction", "status": extraction_status})

    # --- Dimension C: Narration reconstruction integrity ---
    uncertain = sum(
        1
        for t in txns
        if any("uncertain" in (d or "") for d in (t.normalization_decisions or []))
    )
    narration_status = narr_status
    if uncertain and narration_status == "passed":
        narration_status = "warning"
    missing_raw = sum(1 for t in txns if not (t.raw_narration or "").strip())
    missing_recon = sum(
        1 for t in txns if not (t.reconstructed_narration or t.narration or "").strip()
    )
    if missing_raw or missing_recon:
        narration_status = _worst_status(narration_status, "needs_review")
        warnings.append(
            f"Narration integrity: missing_raw={missing_raw} missing_reconstructed={missing_recon}."
        )

    recon_audit = list(getattr(result, "narration_reconstruction_audit", None) or [])
    recon_high = sum(1 for r in recon_audit if r.confidence == "high_confidence")
    recon_med = sum(1 for r in recon_audit if r.confidence == "medium_confidence")
    recon_low = sum(1 for r in recon_audit if r.confidence == "low_confidence")
    recon_review = sum(1 for r in recon_audit if r.review_status == "needs_review")
    unsupported_recon = sum(1 for r in recon_audit if not r.source_supported)
    if recon_low or unsupported_recon:
        reconstruction_status = "needs_review"
    elif recon_med:
        reconstruction_status = "warning"
    else:
        reconstruction_status = "passed"
    # Reconstruction review does not alter financial_status (kept separate).
    if reconstruction_status == "needs_review":
        warnings.append(
            f"Narration reconstruction needs review: low={recon_low} "
            f"unsupported_evidence={unsupported_recon} (financial extraction unchanged)."
        )
    quality["narration_integrity"] = {
        "missing_raw": missing_raw,
        "missing_reconstructed": missing_recon,
        "uncertain_reconstructions": uncertain,
    }
    quality["narration_reconstruction"] = {
        "changes": len(recon_audit),
        "high_confidence": recon_high,
        "medium_confidence": recon_med,
        "low_confidence": recon_low,
        "needs_review": recon_review,
        "unsupported_evidence": unsupported_recon,
    }
    checks.append(
        {
            "name": "dimension_narration",
            "status": narration_status,
            "uncertain_reconstructions": uncertain,
            "missing_raw": missing_raw,
            "missing_reconstructed": missing_recon,
        }
    )
    checks.append(
        {
            "name": "dimension_narration_reconstruction",
            "status": reconstruction_status,
            **quality["narration_reconstruction"],
        }
    )

    # --- Dimension C2: Normalization confidence + narration change checks ---
    narr_checks = _validate_narration_transforms(txns, warnings)
    needs_norm_review = narr_checks["needs_review_count"]
    unsupported_boundary = narr_checks["suspicious_splits"]
    unsafe_norm_diffs = narr_checks["unsafe_diffs"]
    lost_chars = narr_checks["lost_characters"]
    empty_after_norm = narr_checks["empty_after_normalization"]
    unexplained = narr_checks["unexplained_changes"]

    if unsafe_norm_diffs or lost_chars or empty_after_norm:
        normalization_confidence_status = "needs_review"
    elif needs_norm_review or unsupported_boundary or unexplained:
        normalization_confidence_status = "warning"
    else:
        normalization_confidence_status = "passed"
    if unsafe_norm_diffs or lost_chars or empty_after_norm or unsupported_boundary:
        warnings.append(
            "Narration normalization review: "
            f"unsafe_diffs={unsafe_norm_diffs} lost_chars={lost_chars} "
            f"suspicious_splits={unsupported_boundary} empty_after_norm={empty_after_norm}."
        )
    quality["normalization_confidence"] = {
        "needs_review_count": needs_norm_review,
        "unsupported_boundary_signals": unsupported_boundary,
        "unsafe_diffs": unsafe_norm_diffs,
        "lost_characters": lost_chars,
        "empty_after_normalization": empty_after_norm,
        "unexplained_changes": unexplained,
        "audit_rows": len(getattr(result, "narration_change_audit", None) or []),
        "safe_formatting_changes": narr_checks["safe_formatting_changes"],
    }
    checks.append(
        {
            "name": "dimension_normalization_confidence",
            "status": normalization_confidence_status,
            **quality["normalization_confidence"],
        }
    )
    checks.append(
        {
            "name": "narration_transform_checks",
            "status": normalization_confidence_status,
            **narr_checks,
        }
    )

    # --- Dimension D: Metadata ---
    metadata_status = meta_status if meta_status != "unavailable" else "needs_review"
    checks.append({"name": "dimension_metadata", "status": metadata_status})

    # --- Dimension E: Source verification (must use original PDF) ---
    sv = getattr(result, "source_verification", None)
    if sv is None:
        source_verification_status = "unavailable"
        warnings.append("Source verification report not available.")
    elif not getattr(sv, "source_pdf_available", True) or sv.status == "source_verification_pending":
        source_verification_status = "source_verification_pending"
        quality["source_verification"] = sv.to_dict()
        checks.append(
            {
                "name": "dimension_source_verification",
                "status": source_verification_status,
                "source_pdf_available": False,
            }
        )
        warnings.append(
            "Source verification pending — original PDF unavailable for comparison."
        )
    else:
        source_verification_status = sv.status
        quality["source_verification"] = sv.to_dict()
        checks.append(
            {
                "name": "dimension_source_verification",
                "status": source_verification_status,
                "matched": sv.matched_transactions,
                "unmatched_source": sv.unmatched_source_transactions,
                "unexpected_excel": sv.unexpected_excel_transactions,
                "narration_mismatches": sv.narration_mismatches,
                "reference_mismatches": sv.reference_mismatches,
                "evidence_rows": len(sv.transactions or []),
                "source_pdf_available": True,
            }
        )
        if source_verification_status not in {"passed", "warning"}:
            warnings.append(
                f"Source verification {source_verification_status}: "
                f"matched={sv.matched_transactions}/{sv.source_transaction_count}."
            )

    dimensions = {
        "financial": financial_status,
        "extraction_completeness": extraction_status,
        "narration_reconstruction": reconstruction_status,
        "narration_integrity": narration_status,
        "normalization_confidence": normalization_confidence_status,
        "metadata": metadata_status,
        "source_verification": source_verification_status,
    }

    overall = _worst_status(
        financial_status,
        extraction_status,
        narration_status,
        reconstruction_status,
        normalization_confidence_status,
        metadata_status,
        source_verification_status if source_verification_status != "unavailable" else "passed",
    )
    # Financial pass must never override narration / source-verification failure
    if narration_status in {"failed", "needs_review"} and overall == "passed":
        overall = narration_status
    if normalization_confidence_status in {"failed", "needs_review"} and _STATUS_RANK.get(
        overall, 0
    ) < _STATUS_RANK.get(normalization_confidence_status, 0):
        overall = normalization_confidence_status
    if source_verification_status in {"failed", "needs_review"} and _STATUS_RANK.get(
        overall, 0
    ) < _STATUS_RANK.get(source_verification_status, 0):
        overall = source_verification_status
    # Pending must not report as passed merely because Excel is internally consistent
    if source_verification_status == "source_verification_pending" and overall in {
        "passed",
        "warning",
        "unavailable",
    }:
        overall = "source_verification_pending"
    if overall == "passed" and (orphan_n or missing_ref_n or furniture_hits or empty_narr):
        overall = "needs_review"
    if overall == "passed" and warnings:
        overall = "warning"

    manual_review_required = (
        overall
        in {
            "needs_review",
            "failed",
            "source_verification_pending",
            "warning",
        }
        or reconstruction_status == "needs_review"
        or normalization_confidence_status == "needs_review"
        or recon_review > 0
        or source_verification_status
        in {"needs_review", "source_verification_pending", "warning"}
    )

    # Dedupe warnings while preserving order
    seen: set[str] = set()
    deduped: list[str] = []
    for w in warnings:
        if w in seen:
            continue
        seen.add(w)
        deduped.append(w)

    return BankValidationReport(
        status=overall,
        warnings=deduped[:300],
        checks=checks,
        transaction_count=len(txns),
        debit_count=debit_n,
        credit_count=credit_n,
        total_debits=total_dr,
        total_credits=total_cr,
        diagnostic_count=diagnostic_count,
        quality=quality,
        dimensions=dimensions,
        financial_status=financial_status,
        extraction_status=extraction_status,
        narration_status=narration_status,
        metadata_status=metadata_status,
        source_verification_status=source_verification_status,
        normalization_confidence_status=normalization_confidence_status,
        reconstruction_status=reconstruction_status,
        manual_review_required=manual_review_required,
    )


def _validate_txn(t: BankTransaction, index: int, warnings: list[str]) -> None:
    """Flag issues only — never delete or rewrite the transaction."""
    if t.transaction_date is None:
        t.validation_status = "needs_review"
        msg = f"Txn#{index + 1} page {t.source_page}: invalid date."
        t.validation_warnings.append(msg)
        warnings.append(msg)
    if not (t.narration or "").strip():
        t.validation_status = "needs_review"
        msg = f"Txn#{index + 1} page {t.source_page}: missing narration."
        if msg not in t.validation_warnings:
            t.validation_warnings.append(msg)
        warnings.append(msg)
    if (
        t.withdrawal_amount is not None
        and t.deposit_amount is not None
        and t.withdrawal_amount > 0
        and t.deposit_amount > 0
    ):
        t.validation_status = "needs_review"
        msg = f"Txn#{index + 1}: both withdrawal and deposit set."
        t.validation_warnings.append(msg)
        warnings.append(msg)
    if t.reference_number is not None and not isinstance(t.reference_number, str):
        t.reference_number = str(t.reference_number)
    if t.source_page is None or t.source_page < 1:
        t.validation_status = "needs_review"
        warnings.append(f"Txn#{index + 1}: missing source page.")


def _check_running_balances(
    txns: list[BankTransaction],
    warnings: list[str],
    checks: list[dict],
) -> str:
    mismatches = 0
    prev_bal: Decimal | None = None
    for i, t in enumerate(txns):
        if t.closing_balance is None:
            continue
        if prev_bal is not None:
            delta = Decimal("0")
            if t.deposit_amount:
                delta += t.deposit_amount
            if t.withdrawal_amount:
                delta -= t.withdrawal_amount
            expected = prev_bal + delta
            if abs(expected - t.closing_balance) > TOLERANCE:
                mismatches += 1
                msg = (
                    f"Running balance mismatch at txn#{i + 1} page {t.source_page}: "
                    f"expected {expected}, got {t.closing_balance}."
                )
                warnings.append(msg)
                t.validation_warnings.append(msg)
                if t.validation_status == "passed":
                    t.validation_status = "needs_review"
        prev_bal = t.closing_balance

    if mismatches == 0:
        status = "passed"
    elif mismatches <= 2:
        status = "warning"
    else:
        status = "failed"
    checks.append(
        {
            "name": "running_balance",
            "status": status,
            "mismatches": mismatches,
        }
    )
    return status


def _check_statement_summary(
    summary: StatementSummary,
    txns: list[BankTransaction],
    debit_n: int,
    credit_n: int,
    total_dr: Decimal,
    total_cr: Decimal,
    warnings: list[str],
    checks: list[dict],
) -> str:
    status = "passed"
    unavailable = 0

    def _cmp(name: str, expected, actual) -> None:
        nonlocal status, unavailable
        if expected is None:
            checks.append({"name": name, "status": "unavailable"})
            unavailable += 1
            return
        if actual is None:
            checks.append({"name": name, "status": "unavailable"})
            unavailable += 1
            return
        ok = actual == expected if isinstance(expected, int) else abs(actual - expected) <= TOLERANCE
        st = "passed" if ok else "failed"
        if st == "failed":
            status = "failed"
            warnings.append(f"{name}: statement={expected}, extracted={actual}")
        checks.append({"name": name, "status": st, "expected": str(expected), "actual": str(actual)})

    _cmp("debit_count", summary.debit_count, debit_n)
    _cmp("credit_count", summary.credit_count, credit_n)
    _cmp("total_debits", summary.total_debits, total_dr)
    _cmp("total_credits", summary.total_credits, total_cr)

    if (
        summary.opening_balance is not None
        and summary.total_credits is not None
        and summary.total_debits is not None
        and summary.closing_balance is not None
    ):
        expected_cb = (
            summary.opening_balance + summary.total_credits - summary.total_debits
        )
        ok = abs(expected_cb - summary.closing_balance) <= TOLERANCE
        checks.append(
            {
                "name": "statement_identity",
                "status": "passed" if ok else "failed",
                "expected_closing": str(expected_cb),
                "reported_closing": str(summary.closing_balance),
            }
        )
        if not ok:
            status = "failed"
            warnings.append(
                f"Statement identity failed: OB+CR-DR={expected_cb} vs CB={summary.closing_balance}"
            )
    else:
        checks.append({"name": "statement_identity", "status": "unavailable"})
        unavailable += 1

    last_bal = next(
        (t.closing_balance for t in reversed(txns) if t.closing_balance is not None),
        None,
    )
    if summary.closing_balance is not None and last_bal is not None:
        ok = abs(summary.closing_balance - last_bal) <= TOLERANCE
        checks.append(
            {
                "name": "last_balance_vs_closing",
                "status": "passed" if ok else "failed",
                "statement_closing": str(summary.closing_balance),
                "last_txn_balance": str(last_bal),
            }
        )
        if not ok:
            status = "failed"
            warnings.append(
                f"Last txn balance {last_bal} != statement closing {summary.closing_balance}"
            )
    else:
        checks.append({"name": "last_balance_vs_closing", "status": "unavailable"})

    return status
