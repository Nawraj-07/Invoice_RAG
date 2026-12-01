"""Independent PDF↔Excel field-level verification — no OpenAI."""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from app.conversion.bank_profiles import detect_profile, get_profile
from app.conversion.bank_profiles import hdfc as _hdfc  # noqa: F401
from app.conversion.bank_profiles.base import BankProfile, ColumnBand
from app.conversion.transaction_model import (
    BankStatementResult,
    BankTransaction,
    FieldComparison,
    SourceVerificationReport,
    TransactionVerification,
    parse_date,
    parse_decimal,
)
from app.conversion.word_layout import (
    PageWords,
    WordBox,
    cluster_lines,
    extract_page_words,
    join_words_by_gap,
    line_text,
)

_DATE = re.compile(r"^\d{1,2}[/-]\d{1,2}[/-]\d{2,4}$")
_TOL = Decimal("0.01")


@dataclass
class _SourceRow:
    page: int
    date_token: str | None
    value_date_token: str | None
    narration: str
    reference: str | None
    withdrawal: Decimal | None
    deposit: Decimal | None
    balance: Decimal | None
    y0: float | None = None


def verify_against_source(
    path: Path,
    result: BankStatementResult,
) -> SourceVerificationReport:
    """Compare reconstructed transactions to independently extracted PDF rows."""
    path = Path(path)
    if not path.is_file() or path.suffix.lower() != ".pdf":
        return SourceVerificationReport(
            status="source_verification_pending",
            source_pdf_available=False,
            warnings=[
                "Original PDF unavailable — source verification cannot pass without "
                "independent PDF comparison."
            ],
        )

    try:
        source_rows = extract_source_rows(path, profile_id=result.profile_id)
    except Exception as exc:  # noqa: BLE001
        return SourceVerificationReport(
            status="source_verification_pending",
            source_pdf_available=False,
            warnings=[f"Source PDF unreadable for verification: {exc}"],
        )

    txns = [
        t
        for t in result.transactions
        if getattr(t, "record_kind", "transaction") == "transaction"
        and getattr(t, "confidence_class", "") != "rejected_artefact"
    ]

    report = SourceVerificationReport(
        status="passed",
        source_pdf_available=True,
        source_transaction_count=len(source_rows),
    )
    used_excel: set[int] = set()

    for si, src in enumerate(source_rows):
        ei = _match_excel(src, txns, used_excel)
        tv = TransactionVerification(
            source_index=si,
            excel_index=ei,
            source_page=src.page,
            reference=src.reference,
        )
        _fill_source_evidence(tv, src)
        if ei is None:
            report.unmatched_source_transactions += 1
            tv.overall = "mismatch"
            tv.field_results.append(
                FieldComparison(
                    field="match",
                    status="mismatch",
                    source_value=src.narration[:80],
                    reason="no_excel_match",
                    source_page=src.page,
                )
            )
            report.warnings.append(
                f"Unmatched source txn page {src.page}: {src.date_token} {src.narration[:60]}"
            )
            report.transactions.append(tv)
            continue

        used_excel.add(ei)
        excel = txns[ei]
        report.matched_transactions += 1
        _fill_excel_evidence(tv, excel)
        _compare_fields(src, excel, tv, report)
        report.transactions.append(tv)

    unexpected = [i for i in range(len(txns)) if i not in used_excel]
    report.unexpected_excel_transactions = len(unexpected)
    for i in unexpected:
        t = txns[i]
        report.warnings.append(
            f"Unexpected Excel txn page {t.source_page}: "
            f"{t.raw_date_text} ref={t.reference_number}"
        )
        # Evidence row for unexpected Excel txn (no PDF match)
        tv = TransactionVerification(
            source_index=-1,
            excel_index=i,
            source_page=t.source_page,
            reference=t.reference_number,
            overall="mismatch",
        )
        _fill_excel_evidence(tv, t)
        tv.field_results.append(
            FieldComparison(
                field="match",
                status="mismatch",
                excel_value=(t.narration or "")[:80],
                reason="no_source_match",
                source_page=t.source_page,
            )
        )
        report.transactions.append(tv)

    report.status = _overall(report)
    return report


def _fill_source_evidence(tv: TransactionVerification, src: _SourceRow) -> None:
    tv.source_date = src.date_token
    tv.source_value_date = src.value_date_token
    tv.source_narration = src.narration
    tv.source_reference = src.reference
    tv.source_withdrawal = None if src.withdrawal is None else str(src.withdrawal)
    tv.source_deposit = None if src.deposit is None else str(src.deposit)
    tv.source_balance = None if src.balance is None else str(src.balance)
    tv.source_y0 = src.y0
    tv.source_evidence = f"pdf://page={src.page}/y0={src.y0}"


def _fill_excel_evidence(tv: TransactionVerification, excel: BankTransaction) -> None:
    tv.excel_date = excel.raw_date_text or (
        excel.transaction_date.isoformat() if excel.transaction_date else None
    )
    tv.excel_value_date = excel.raw_value_date_text or (
        excel.value_date.isoformat() if excel.value_date else None
    )
    tv.excel_narration = excel.reconstructed_narration or excel.narration
    tv.excel_reference = excel.reference_number
    tv.excel_withdrawal = (
        None if excel.withdrawal_amount is None else str(excel.withdrawal_amount)
    )
    tv.excel_deposit = None if excel.deposit_amount is None else str(excel.deposit_amount)
    tv.excel_balance = (
        None if excel.closing_balance is None else str(excel.closing_balance)
    )


def extract_source_rows(
    path: Path, *, profile_id: str | None = None
) -> list[_SourceRow]:
    """Independent coordinate extraction of date-anchored transaction rows."""
    path = Path(path)
    import fitz

    doc = fitz.open(path)
    try:
        n_pages = doc.page_count
        sample = ""
        for i in range(min(2, n_pages)):
            sample += doc.load_page(i).get_text("text") or ""
    finally:
        doc.close()

    profile = get_profile(profile_id) if profile_id else detect_profile(sample)
    if profile is None:
        profile = get_profile("hdfc")
    assert profile is not None

    rows: list[_SourceRow] = []
    bands: list[ColumnBand] | None = None
    open_row: _SourceRow | None = None
    last_narr_x1: float | None = None
    pending_glue = False

    for page_no in range(1, n_pages + 1):
        page = extract_page_words(path, page_no)
        lines = cluster_lines(page.words)
        page_bands = [
            ColumnBand(c.name, c.x0 * page.width, c.x1 * page.width)
            for c in profile.columns
        ]
        header_seen = False

        for line in lines:
            if not line:
                continue
            text = line_text(line)
            lower = text.lower()
            y_ratio = line[0].cy / page.height if page.height else 0

            if _header_hits(lower) >= 3 and "narration" in lower:
                bands = _bands_from_header(line, page.width, profile) or page_bands
                header_seen = True
                continue

            active = bands or page_bands
            if _is_furniture(lower, y_ratio, profile) or _is_summary_boundary(lower):
                # Close open txn before statement-summary / furniture — never glue
                # summary labels into the last narration (false SV warnings).
                if open_row is not None and _is_summary_boundary(lower):
                    rows.append(open_row)
                    open_row = None
                    pending_glue = False
                continue
            if re.match(r"(?i)^\s*from\s*:", text) or re.match(r"(?i)^\s*to\s*:", text):
                continue

            date_tok = _left_date(line, active)
            if date_tok:
                if open_row is not None:
                    rows.append(open_row)
                cells = _bucket(line, active, page.width)
                narr = (cells.get("narration") or "").strip()
                ref = _ref_from_cell(cells.get("reference") or "")
                open_row = _SourceRow(
                    page=page_no,
                    date_token=date_tok,
                    value_date_token=_first_date(cells.get("value_date") or ""),
                    narration=narr,
                    reference=ref,
                    withdrawal=parse_decimal(cells.get("withdrawal")),
                    deposit=parse_decimal(cells.get("deposit")),
                    balance=parse_decimal(cells.get("balance")),
                    y0=line[0].y0,
                )
                # If amounts landed only in balance, split
                if (
                    open_row.withdrawal is None
                    and open_row.deposit is None
                    and cells.get("balance")
                ):
                    parts = [
                        p
                        for p in re.split(r"\s+", cells["balance"])
                        if parse_decimal(p) is not None
                    ]
                    if len(parts) >= 2:
                        open_row.deposit = parse_decimal(parts[0])
                        open_row.balance = parse_decimal(parts[-1])
                last_narr_x1 = _right_edge(line, active)
                pending_glue = bool(last_narr_x1 and last_narr_x1 >= 200.0)
                header_seen = True
                continue

            if open_row is None:
                continue
            if y_ratio < profile.table_top_ratio or y_ratio >= 0.935:
                continue
            if not _narr_overlap(line, active):
                continue
            if _is_furniture(lower, y_ratio, profile) or _is_summary_boundary(lower):
                if _is_summary_boundary(lower):
                    rows.append(open_row)
                    open_row = None
                    pending_glue = False
                continue

            cont = _narr_only(line, active)
            if _is_summary_boundary(cont.lower()):
                rows.append(open_row)
                open_row = None
                pending_glue = False
                continue
            if not cont:
                continue
            if pending_glue or _heuristic_glue(open_row.narration, cont):
                open_row.narration = (open_row.narration or "") + cont
            else:
                open_row.narration = f"{(open_row.narration or '').strip()} {cont}".strip()
            last_narr_x1 = _right_edge(line, active)
            if last_narr_x1 and last_narr_x1 >= 200.0:
                pending_glue = True
            elif pending_glue and last_narr_x1 and last_narr_x1 < 130.0:
                pending_glue = True
            else:
                pending_glue = False

        if bands is None:
            bands = page_bands

    if open_row is not None:
        rows.append(open_row)
    return rows


def _match_excel(
    src: _SourceRow, txns: list[BankTransaction], used: set[int]
) -> int | None:
    # Prefer reference match
    if src.reference:
        for i, t in enumerate(txns):
            if i in used:
                continue
            if (t.reference_number or "") == src.reference:
                return i
    # Fallback: date + amounts + balance
    for i, t in enumerate(txns):
        if i in used:
            continue
        if parse_date(src.date_token) != t.transaction_date:
            continue
        if not _amt_eq(src.withdrawal, t.withdrawal_amount):
            continue
        if not _amt_eq(src.deposit, t.deposit_amount):
            continue
        if not _amt_eq(src.balance, t.closing_balance):
            continue
        return i
    return None


def _compare_fields(
    src: _SourceRow,
    excel: BankTransaction,
    tv: TransactionVerification,
    report: SourceVerificationReport,
) -> None:
    def add(field: str, src_v, excel_v, ok: bool, *, unavailable: bool = False, reason: str | None = None):
        if unavailable:
            st = "source_unavailable"
            report.source_unavailable_fields += 1
        elif ok:
            st = "match"
        else:
            st = "mismatch"
            tv.overall = "mismatch"
            _bump_mismatch(report, field)
            report.warnings.append(
                f"Page {src.page} ref={src.reference}: {field} mismatch "
                f"source={src_v!r} excel={excel_v!r}"
            )
        tv.field_results.append(
            FieldComparison(
                field=field,
                status=st,
                source_value=None if src_v is None else str(src_v),
                excel_value=None if excel_v is None else str(excel_v),
                reason=reason,
                source_page=src.page,
            )
        )

    add(
        "transaction_date",
        src.date_token,
        excel.raw_date_text or excel.transaction_date,
        parse_date(src.date_token) == excel.transaction_date,
    )
    src_vd = parse_date(src.value_date_token)
    if src.value_date_token is None and excel.value_date is None:
        add("value_date", None, None, True, unavailable=True, reason="absent_in_source")
    else:
        add(
            "value_date",
            src.value_date_token,
            excel.raw_value_date_text or excel.value_date,
            src_vd == excel.value_date,
        )

    # Narration: compare compact forms against exported reconstructed narration.
    # Strip statement-summary furniture that may still cling to independent source rows.
    src_narr_clean = _strip_summary_furniture(src.narration)
    src_c = _compact(src_narr_clean)
    excel_narr = excel.reconstructed_narration or excel.narration or ""
    excel_c = _compact(excel_narr)
    narr_reason: str | None = None
    if src_c and excel_c and src_c == excel_c:
        narr_ok = True
        if src_narr_clean != (src.narration or "").strip():
            narr_reason = "matched_after_stripping_summary_furniture"
    elif src_c and excel_c and (src_c in excel_c or excel_c in src_c):
        # Genuine containment ambiguity (not explainable as summary furniture)
        narr_ok = True
        narr_reason = "ambiguous_substring_match"
        if tv.overall == "match":
            tv.overall = "needs_review"
    else:
        norm_c = _compact(excel.normalized_narration or "")
        if src_c and norm_c and (src_c == norm_c or src_c in norm_c or norm_c in src_c):
            narr_ok = True
            narr_reason = "matched_via_normalized"
        else:
            narr_ok = False
    add("narration", src_narr_clean or src.narration, excel_narr, narr_ok, reason=narr_reason)

    if src.reference is None and not excel.reference_number:
        add(
            "reference",
            None,
            None,
            True,
            unavailable=True,
            reason="absent_in_source",
        )
    else:
        add(
            "reference",
            src.reference,
            excel.reference_number,
            (src.reference or "") == (excel.reference_number or ""),
        )

    add(
        "withdrawal",
        src.withdrawal,
        excel.withdrawal_amount,
        _amt_eq(src.withdrawal, excel.withdrawal_amount),
    )
    add(
        "deposit",
        src.deposit,
        excel.deposit_amount,
        _amt_eq(src.deposit, excel.deposit_amount),
    )
    add(
        "closing_balance",
        src.balance,
        excel.closing_balance,
        _amt_eq(src.balance, excel.closing_balance),
    )

    if tv.overall != "mismatch" and any(
        f.status == "source_unavailable" for f in tv.field_results
    ):
        tv.overall = "needs_review"


def _bump_mismatch(report: SourceVerificationReport, field: str) -> None:
    if field == "transaction_date":
        report.date_mismatches += 1
    elif field == "value_date":
        report.value_date_mismatches += 1
    elif field == "narration":
        report.narration_mismatches += 1
    elif field == "reference":
        report.reference_mismatches += 1
    elif field == "withdrawal":
        report.withdrawal_mismatches += 1
    elif field == "deposit":
        report.deposit_mismatches += 1
    elif field == "closing_balance":
        report.balance_mismatches += 1


def _overall(report: SourceVerificationReport) -> str:
    if (
        report.unmatched_source_transactions
        or report.unexpected_excel_transactions
        or report.date_mismatches
        or report.withdrawal_mismatches
        or report.deposit_mismatches
        or report.balance_mismatches
        or report.reference_mismatches
    ):
        return "needs_review" if report.matched_transactions else "failed"
    if report.narration_mismatches:
        return "needs_review"
    if report.source_unavailable_fields:
        return "warning"
    # Ambiguous narration substring matches are identified on evidence rows;
    # they do not fail verification when amounts/refs/dates already match.
    if any(tv.overall == "needs_review" for tv in report.transactions):
        return "warning"
    return "passed"


def _amt_eq(a: Decimal | None, b: Decimal | None) -> bool:
    if a is None and b is None:
        return True
    if a is None or b is None:
        # Treat 0 and None as equivalent for empty amount columns
        if (a is None and b == 0) or (b is None and a == 0):
            return True
        return False
    return abs(a - b) <= _TOL


def _compact(text: str | None) -> str:
    return re.sub(r"[^A-Za-z0-9@*]", "", text or "").upper()


def _header_hits(lower: str) -> int:
    keys = ["date", "narration", "chq", "ref", "value", "withdrawal", "deposit", "balance"]
    return sum(1 for k in keys if k in lower)


_SUMMARY_BOUNDARY_RE = re.compile(
    r"(?i)statement\s*summary|account\s*summary|transaction\s*summary|"
    r"opening\s*balance|closing\s*bal(?:ance)?|dr\s*count|cr\s*count"
)


def _is_summary_boundary(lower: str) -> bool:
    """True for post-table summary blocks that must not join the last txn."""
    if not lower:
        return False
    compact = re.sub(r"[^a-z0-9]", "", lower)
    markers = (
        "statementsummary",
        "accountsummary",
        "transactionsummary",
        "openingbalance",
        "closingbal",
        "drcount",
        "crcount",
    )
    return any(m in compact for m in markers) or bool(_SUMMARY_BOUNDARY_RE.search(lower))


def _strip_summary_furniture(text: str | None) -> str:
    if not text:
        return ""
    # Cut at first summary marker if a verifier previously glued it on.
    cut = re.split(
        r"(?i)\s*STATEMENT\s*SUMMARY|\s*Opening\s*Balance|\s*OpeningBalance",
        text,
        maxsplit=1,
    )[0]
    return cut.strip()


def _is_furniture(lower: str, y_ratio: float, profile: BankProfile) -> bool:
    for k in (profile.footer_keywords or []) + (profile.letterhead_keywords or []):
        if k in lower or re.sub(r"[^a-z0-9]", "", k) in re.sub(r"[^a-z0-9]", "", lower):
            return True
    if _is_summary_boundary(lower):
        return True
    if y_ratio >= 0.95:
        return True
    return False


def _left_date(line: list[WordBox], bands: list[ColumnBand]) -> str | None:
    date_b = next((b for b in bands if b.name == "transaction_date"), None)
    for w in sorted(line, key=lambda x: x.x0):
        if _DATE.match(w.text):
            if date_b is None or w.cx <= date_b.x1 + 25:
                return w.text
            break
    return None


def _first_date(text: str) -> str | None:
    for p in text.split():
        if _DATE.match(p):
            return p
    return None


def _bands_from_header(
    line: list[WordBox], page_width: float, profile: BankProfile
) -> list[ColumnBand] | None:
    from app.conversion.transaction_reconstructor import _bands_from_header_line

    return _bands_from_header_line(line, page_width, profile)


def _bucket(
    line: list[WordBox], bands: list[ColumnBand], page_width: float
) -> dict[str, str]:
    from app.conversion.transaction_reconstructor import _assign_columns

    profile = get_profile("hdfc")
    assert profile is not None
    return _assign_columns(line, bands, page_width, profile)


def _ref_from_cell(raw: str) -> str | None:
    from app.conversion.transaction_reconstructor import _split_reference_and_narration_spill

    ref, _spill = _split_reference_and_narration_spill(raw)
    return ref


def _right_edge(line: list[WordBox], bands: list[ColumnBand]) -> float | None:
    from app.conversion.transaction_reconstructor import _narration_words_right_edge

    return _narration_words_right_edge(line, bands)


def _narr_overlap(line: list[WordBox], bands: list[ColumnBand]) -> bool:
    from app.conversion.transaction_reconstructor import _narration_column_overlap

    return _narration_column_overlap(line, bands)


def _narr_only(line: list[WordBox], bands: list[ColumnBand]) -> str:
    from app.conversion.transaction_reconstructor import _recover_narration_words

    return _recover_narration_words(line, bands, space_gap=2.0).strip()


def _heuristic_glue(prev: str, nxt: str) -> bool:
    from app.conversion.transaction_reconstructor import _is_mid_token_wrap

    return _is_mid_token_wrap(prev or "", nxt or "")
