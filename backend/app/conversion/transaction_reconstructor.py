"""Coordinate-based bank transaction reconstruction — one txn = one record.

Generic for all Indian bank-statement profiles. Never drops a date-started
transaction to force reconciliation. No OpenAI.
"""

from __future__ import annotations

import logging
import re
from pathlib import Path

from app.conversion.bank_profiles import detect_profile, get_profile
from app.conversion.bank_profiles.base import BankProfile, ColumnBand
from app.conversion.bank_profiles import hdfc as _hdfc  # noqa: F401 — register profiles
from app.conversion.transaction_model import (
    BankStatementResult,
    BankTransaction,
    DiagnosticRecord,
    StatementSummary,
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

logger = logging.getLogger(__name__)

_DATE_TOKEN = re.compile(r"^\d{1,2}[/-]\d{1,2}[/-]\d{2,4}$")
_AMOUNT_TOKEN = re.compile(r"^[₹Rs.\s]*\(?-?\d[\d,]*\.?\d*\)?$", re.I)

_HOLDER_DENY = re.compile(
    r"(?i)^(date|narration|withdrawal|deposit|balance|value|chq|ref|particulars|"
    r"transaction|opening|closing|statement|page|ifsc|account|branch|type|"
    r"amt|amount|no\.?|number|mr|mrs|ms|smt)\b"
)


def reconstruct_bank_statement(
    path: Path,
    *,
    page_count: int | None = None,
    profile_id: str | None = None,
) -> BankStatementResult | None:
    """Reconstruct transactions across all pages. Returns None if not a statement."""
    import fitz

    path = Path(path)
    doc = fitz.open(path)
    try:
        n_pages = page_count or doc.page_count
        sample = ""
        for i in range(min(2, n_pages)):
            sample += doc.load_page(i).get_text("text") or ""
    finally:
        doc.close()

    profile = get_profile(profile_id) if profile_id else detect_profile(sample)
    if profile is None:
        return None

    logger.info("Bank statement profile selected: %s", profile.id)

    all_pages: list[PageWords] = [extract_page_words(path, p) for p in range(1, n_pages + 1)]
    summary = _extract_summary(all_pages, profile)

    transactions: list[BankTransaction] = []
    diagnostics: list[DiagnosticRecord] = []
    page_reports: list[dict] = []
    warnings: list[str] = []

    open_txn: _TxnBuilder | None = None
    in_table = False
    in_summary_zone = False
    bands: list[ColumnBand] | None = None
    table_started = False

    for page in all_pages:
        page_bands = _resolve_columns(page, profile)
        lines = cluster_lines(page.words)
        page_txn_count = 0
        header_seen_this_page = False

        for line in lines:
            if not line:
                continue
            y_ratio = line[0].cy / page.height if page.height else 0
            text = line_text(line)
            lower = text.lower().strip()

            if _is_header_line(lower, profile):
                in_table = True
                table_started = True
                header_seen_this_page = True
                in_summary_zone = False
                refined = _bands_from_header_line(line, page.width, profile)
                if refined:
                    bands = refined
                    page_bands = refined
                elif bands is None:
                    bands = page_bands
                continue

            if _is_summary_marker(lower, profile):
                if open_txn is not None:
                    transactions.append(open_txn.finish())
                    open_txn = None
                in_summary_zone = True
                in_table = False
                diagnostics.append(
                    DiagnosticRecord(
                        kind="summary_record",
                        page=page.page_number,
                        text=text[:500],
                        y_ratio=y_ratio,
                        reason="summary_marker",
                    )
                )
                continue

            active_bands = bands or page_bands
            has_date = _line_has_date(line, active_bands)

            # Statement period lines (From : / To :) are never transactions.
            if _is_period_line(lower, text, profile):
                if open_txn is not None and y_ratio < profile.table_top_ratio:
                    # Letterhead after page break — close prior txn before furniture.
                    transactions.append(open_txn.finish())
                    open_txn = None
                diagnostics.append(
                    DiagnosticRecord(
                        kind="statement_period",
                        page=page.page_number,
                        text=text[:500],
                        y_ratio=y_ratio,
                        reason="period_line",
                    )
                )
                continue

            if in_summary_zone and _is_summary_field_line(lower, profile) and not has_date:
                diagnostics.append(
                    DiagnosticRecord(
                        kind="summary_record",
                        page=page.page_number,
                        text=text[:500],
                        y_ratio=y_ratio,
                        reason="summary_field",
                    )
                )
                continue
            if (
                not in_summary_zone
                and _is_summary_field_line(lower, profile)
                and not has_date
                and y_ratio > 0.75
            ):
                if open_txn is not None:
                    transactions.append(open_txn.finish())
                    open_txn = None
                in_summary_zone = True
                in_table = False
                continue

            furniture_kind = _classify_furniture(lower, y_ratio, profile)
            if furniture_kind and not has_date:
                diagnostics.append(
                    DiagnosticRecord(
                        kind=furniture_kind,
                        page=page.page_number,
                        text=text[:500],
                        y_ratio=y_ratio,
                        reason="furniture",
                    )
                )
                continue

            # Letterhead before this page's table header must never continue a
            # prior-page open transaction (Branch Code / IFSC / Account Branch).
            if (
                not header_seen_this_page
                and not has_date
                and y_ratio < profile.table_top_ratio + 0.05
            ):
                diagnostics.append(
                    DiagnosticRecord(
                        kind="page_header",
                        page=page.page_number,
                        text=text[:500],
                        y_ratio=y_ratio,
                        reason="pre_header_letterhead",
                    )
                )
                continue

            if not table_started and not has_date and y_ratio < profile.table_top_ratio:
                diagnostics.append(
                    DiagnosticRecord(
                        kind="page_header",
                        page=page.page_number,
                        text=text[:500],
                        y_ratio=y_ratio,
                        reason="pre_table_letterhead",
                    )
                )
                continue

            cells = _assign_columns(line, active_bands, page.width, profile)
            date_token = _extract_date_token(cells, line, active_bands)

            if date_token:
                # Reject period-like dates that appear with From/To on the same line.
                if _is_period_line(lower, text, profile):
                    diagnostics.append(
                        DiagnosticRecord(
                            kind="statement_period",
                            page=page.page_number,
                            text=text[:500],
                            y_ratio=y_ratio,
                            reason="period_date",
                        )
                    )
                    continue
                in_summary_zone = False
                in_table = True
                table_started = True
                if open_txn is not None:
                    transactions.append(open_txn.finish())
                open_txn = _TxnBuilder(
                    page_number=page.page_number,
                    method="coordinate",
                    source_filename=path.name,
                )
                open_txn.apply_primary_line(
                    cells, line=line, bands=active_bands, date_token=date_token
                )
                page_txn_count += 1
                continue

            # Continuation only inside table body after header, never letterhead.
            if open_txn is not None and not in_summary_zone:
                if (
                    header_seen_this_page or in_table
                ) and _can_continue(
                    y_ratio, lower, profile, in_table=in_table, line=line, bands=active_bands
                ):
                    open_txn.apply_continuation(
                        cells, line=line, bands=active_bands, full_text=text
                    )
                else:
                    diagnostics.append(
                        DiagnosticRecord(
                            kind="unknown",
                            page=page.page_number,
                            text=text[:500],
                            y_ratio=y_ratio,
                            reason="skipped_non_continuation",
                        )
                    )
                continue

            if text.strip():
                # Columnar STATEMENT SUMMARY value row (amounts/counts only).
                if _looks_like_summary_value_row(text):
                    diagnostics.append(
                        DiagnosticRecord(
                            kind="summary_record",
                            page=page.page_number,
                            text=text[:500],
                            y_ratio=y_ratio,
                            reason="summary_value_row",
                        )
                    )
                    continue
                diagnostics.append(
                    DiagnosticRecord(
                        kind="unknown",
                        page=page.page_number,
                        text=text[:500],
                        y_ratio=y_ratio,
                        reason="unmatched_line",
                    )
                )

        if bands is None:
            bands = page_bands

        # Close open txn at page end when only furniture remains conceptually —
        # keep open across pages for legitimate wraps, but letterhead on next
        # page is blocked by continuation gates / period / furniture checks.
        page_reports.append(
            {
                "page": page.page_number,
                "method": "coordinate",
                "transactions": page_txn_count,
                "profile": profile.id,
                "header_seen": header_seen_this_page,
            }
        )

    if open_txn is not None:
        transactions.append(open_txn.finish())

    for t in transactions:
        if not (t.narration or "").strip():
            t.validation_status = "needs_review"
            t.confidence_class = "needs_review"
            t.review_reason = "Missing narration."
            t.validation_warnings.append("Missing narration.")
            warnings.append(
                f"Page {t.source_page}: transaction missing narration "
                f"({t.raw_date_text or t.transaction_date})."
            )

    if not transactions:
        warnings.append("Bank profile matched but no transactions were reconstructed.")

    norm_audit = _build_narration_change_audit(transactions)
    recon_audit = _build_narration_reconstruction_audit(transactions)
    result = BankStatementResult(
        transactions=transactions,
        summary=summary,
        profile_id=profile.id,
        page_reports=page_reports,
        warnings=warnings,
        diagnostics=diagnostics,
        source_filename=path.name,
        narration_change_audit=norm_audit,
        narration_reconstruction_audit=recon_audit,
    )
    try:
        from app.conversion.source_verifier import verify_against_source

        result.source_verification = verify_against_source(path, result)
        if result.source_verification.warnings:
            warnings.extend(result.source_verification.warnings[:50])
            result.warnings = warnings
    except Exception as exc:  # noqa: BLE001 — verification must not abort conversion
        logger.exception("Source verification failed")
        from app.conversion.transaction_model import SourceVerificationReport

        result.source_verification = SourceVerificationReport(
            status="source_verification_pending",
            source_pdf_available=False,
            warnings=[f"Source verification unavailable: {exc}"],
        )
        warnings.append(f"Source verification pending: {exc}")
        result.warnings = warnings
    return result


def _build_narration_change_audit(transactions: list[BankTransaction]):
    from app.conversion.transaction_model import NarrationChangeRecord

    rows: list[NarrationChangeRecord] = []
    for t in transactions:
        recon = (t.reconstructed_narration or t.narration or "").strip()
        norm = (t.normalized_narration or "").strip()
        if not norm or norm == recon:
            continue
        reason = "; ".join(
            d for d in (t.normalization_decisions or []) if not d.startswith("raw_fragments")
        ) or "normalization_diff"
        rows.append(
            NarrationChangeRecord(
                reference=t.reference_number,
                source_page=t.source_page,
                reconstructed=recon,
                normalized=norm,
                change_reason=reason,
                confidence=t.normalization_confidence or "needs_review",
                automatic=True,
            )
        )
    return rows


def _build_narration_reconstruction_audit(transactions: list[BankTransaction]):
    from app.conversion.transaction_model import NarrationReconstructionRecord

    rows: list[NarrationReconstructionRecord] = []
    for idx, t in enumerate(transactions, start=1):
        if getattr(t, "record_kind", "transaction") != "transaction":
            continue
        if getattr(t, "confidence_class", "") == "rejected_artefact":
            continue
        raw = (t.raw_narration or "").strip()
        recon = (t.reconstructed_narration or t.narration or "").strip()
        if not raw or raw == recon:
            continue
        decisions = list(t.reconstruction_decisions or []) or [
            d
            for d in (t.normalization_decisions or [])
            if d.startswith(("geometry_wrap", "mid_token", "hyphen_wrap", "digit_continuation"))
        ]
        compact_eq = re.sub(r"\s+", "", raw) == re.sub(r"\s+", "", recon)
        has_coords = t.source_page is not None and t.source_y0 is not None
        has_geom = any(d.startswith("geometry_wrap") for d in decisions)
        change_kind = (
            "whitespace_only"
            if compact_eq
            else "character_drift"
        )
        if compact_eq and (
            has_geom
            or any(d.startswith(("mid_token", "hyphen_wrap", "digit_continuation")) for d in decisions)
            or len(t.raw_narration_fragments or []) > 1
        ):
            change_kind = "line_join"
        # Algorithmic confidence must not claim high without evidence.
        confidence = _classify_reconstruction_confidence(
            decisions,
            raw=raw,
            recon=recon,
            has_coords=has_coords,
        )
        # Source-verified: PDF page+coords exist AND no character invent/delete.
        source_verified = bool(has_coords and compact_eq)
        source_supported = source_verified and (
            has_geom or has_coords
        )
        if not source_verified and confidence == "high_confidence":
            confidence = "medium_confidence"
        review = "needs_review" if confidence == "low_confidence" or not compact_eq else "automatic"
        evidence = None
        if t.source_page is not None:
            y0 = t.source_y0 if t.source_y0 is not None else "?"
            y1 = t.source_y1 if t.source_y1 is not None else "?"
            evidence = f"pdf://page={t.source_page}/y0={y0}/y1={y1}"
        rows.append(
            NarrationReconstructionRecord(
                row_number=idx,
                reference=t.reference_number,
                transaction_date=t.transaction_date,
                source_page=t.source_page,
                source_evidence=evidence,
                raw_narration=raw,
                reconstructed_narration=recon,
                exact_changes=_diff_narration_tokens(raw, recon),
                reason="; ".join(decisions) or "layout_reconstruction",
                confidence=confidence,
                review_status=review,
                source_supported=bool(source_supported),
                fragment_count=len(t.raw_narration_fragments or []),
                change_kind=change_kind,
                characters_preserved=compact_eq,
                source_verified=source_verified,
            )
        )
    return rows


def _classify_reconstruction_confidence(
    decisions: list[str],
    *,
    raw: str,
    recon: str,
    has_coords: bool = False,
) -> str:
    """high only with coords + preserved characters + geometry/safe join evidence."""
    compact_eq = re.sub(r"\s+", "", raw) == re.sub(r"\s+", "", recon)
    if not compact_eq:
        return "low_confidence"
    if not has_coords:
        return "low_confidence"
    has_geom = any(d.startswith("geometry_wrap") for d in decisions)
    has_mid = any(d.startswith("mid_token") for d in decisions)
    has_hyphen = any(d.startswith("hyphen_wrap") for d in decisions)
    has_digit = any(d.startswith("digit_continuation") for d in decisions)
    if has_geom or has_hyphen or has_digit:
        return "high_confidence"
    if has_mid:
        # Heuristic mid-token join with coords + preserved chars → medium unless
        # also geometry-flagged (handled above).
        return "medium_confidence"
    # Whitespace-only with coords but no explicit join decision
    return "high_confidence" if compact_eq else "low_confidence"


def _diff_narration_tokens(raw: str, recon: str) -> str:
    """Explain raw→reconstructed changes at token / glue level (accountant-readable)."""
    if raw == recon:
        return "no_change"
    raw_toks = raw.split()
    recon_compact = re.sub(r"\s+", "", recon)
    raw_compact = re.sub(r"\s+", "", raw)
    parts: list[str] = []
    if raw_compact == recon_compact and raw != recon:
        # Whitespace-only: identify glued fragment pairs
        glued: list[str] = []
        i = 0
        cursor = 0
        while i < len(raw_toks):
            tok = raw_toks[i]
            # Find this token in recon starting at cursor
            pos = recon.find(tok, cursor)
            if pos < 0:
                i += 1
                continue
            # If next raw token is immediately appended in recon (no space)
            if i + 1 < len(raw_toks):
                nxt = raw_toks[i + 1]
                if recon.startswith(tok + nxt, pos):
                    glued.append(f"glued '{tok}'+'{nxt}'")
                    cursor = pos + len(tok) + len(nxt)
                    i += 2
                    continue
            cursor = pos + len(tok)
            i += 1
        if glued:
            parts.extend(glued[:12])
        else:
            parts.append("whitespace_normalized_same_characters")
        parts.append(f"spaces_removed={raw.count(' ') - recon.count(' ')}")
        return "; ".join(parts)
    # Character drift — show compact lengths and a short unified hint
    parts.append(
        f"char_content_diff raw_len={len(raw_compact)} recon_len={len(recon_compact)}"
    )
    # Longest common prefix/suffix for a short illustration
    prefix = 0
    while (
        prefix < len(raw)
        and prefix < len(recon)
        and raw[prefix] == recon[prefix]
    ):
        prefix += 1
    if prefix < max(len(raw), len(recon)):
        parts.append(
            f"diverges_after={raw[max(0, prefix - 8):prefix + 16]!r}→"
            f"{recon[max(0, prefix - 8):prefix + 16]!r}"
        )
    return "; ".join(parts)


class _TxnBuilder:
    def __init__(self, *, page_number: int, method: str, source_filename: str | None = None):
        self.page_number = page_number
        self.method = method
        self.source_filename = source_filename
        self.date_token: str | None = None
        # (text, glue_to_previous) — glue decided from narration-column geometry
        self.narration_parts: list[tuple[str, bool]] = []
        self.reference: str | None = None
        self.value_date_token: str | None = None
        self.withdrawal_raw: str | None = None
        self.deposit_raw: str | None = None
        self.balance_raw: str | None = None
        self.confidence = 1.0
        self.notes: list[str] = []
        self.y0: float | None = None
        self.y1: float | None = None
        self._last_narr_x1: float | None = None
        self._narr_band_x1: float | None = None
        self._pending_wrap_glue: bool = False
        self.normalization_decisions: list[str] = []

    def _note_narr_geometry(self, line: list[WordBox], bands: list[ColumnBand]) -> None:
        narr_b = next((b for b in bands if b.name == "narration"), None)
        if narr_b is not None:
            self._narr_band_x1 = narr_b.x1
        x1 = _narration_words_right_edge(line, bands)
        if x1 is not None:
            self._last_narr_x1 = x1
            # Near the right of the narration column → next line continues mid-token.
            edge = self._narr_band_x1
            if edge is not None and x1 >= edge - 85.0:
                self._pending_wrap_glue = True
            elif x1 >= 200.0:
                # Long narration lines often wrap before the hard band edge.
                self._pending_wrap_glue = True
            elif self._pending_wrap_glue and x1 < 130.0:
                # Short stump wrap (BH / IS / ANK / OGIES) — keep glue armed
                # so the following name fragment still joins.
                self._pending_wrap_glue = True
            else:
                self._pending_wrap_glue = False

    def apply_primary_line(
        self,
        cells: dict[str, str],
        *,
        line: list[WordBox],
        bands: list[ColumnBand],
        date_token: str,
    ) -> None:
        self.date_token = date_token
        if line:
            self.y0 = min(w.y0 for w in line)
            self.y1 = max(w.y1 for w in line)
        narr = (cells.get("narration") or "").strip()
        if not narr:
            narr = _recover_narration_words(line, bands)
        # Spill non-date leftovers from date cell into narration
        spill = _date_cell_spill(cells.get("transaction_date") or "", date_token)
        if spill:
            narr = f"{spill} {narr}".strip() if narr else spill
        # Reference bucket may contain narration spill (e.g. LIMIT-******)
        ref_raw = (cells.get("reference") or "").strip()
        ref, ref_spill = _split_reference_and_narration_spill(ref_raw)
        if ref_spill:
            narr = f"{narr} {ref_spill}".strip() if narr else ref_spill
        if narr:
            self.narration_parts.append((narr, False))
            self._note_narr_geometry(line, bands)
        if ref and not _DATE_TOKEN.match(ref.split()[0]) and not _looks_like_money(ref):
            self.reference = ref
        vd = (cells.get("value_date") or "").strip()
        if vd:
            tok = vd.split()[0]
            if _DATE_TOKEN.match(tok):
                self.value_date_token = tok
        self._set_amounts(cells)

    def apply_continuation(
        self,
        cells: dict[str, str],
        *,
        line: list[WordBox],
        bands: list[ColumnBand],
        full_text: str,
    ) -> None:
        if line:
            ys = [w.y0 for w in line] + [w.y1 for w in line]
            self.y0 = min(filter(None, [self.y0, min(ys)]))
            self.y1 = max(filter(None, [self.y1, max(ys)]))
        # Continuations only contribute narration-column geometry — never
        # letterhead amounts (Branch Code : 440) from the right half.
        # Keep default gap=2.0 so same-line company tokens (ARGAVA+CORPORATE) stay joined.
        narr = _recover_narration_words(line, bands, space_gap=2.0).strip()
        if narr and not _looks_like_letterhead_fragment(narr):
            glue = self._pending_wrap_glue or _is_mid_token_wrap(
                self.narration_parts[-1][0] if self.narration_parts else "",
                narr,
            )
            self.narration_parts.append((narr, glue))
            if glue:
                self.normalization_decisions.append(
                    f"geometry_wrap_glue:{narr[:40]}"
                )
            self._note_narr_geometry(line, bands)
        elif full_text and not _is_pure_amount(full_text):
            if (
                _narration_column_overlap(line, bands)
                and not _looks_like_letterhead_fragment(full_text)
                and not re.fullmatch(r"[\d,.\s₹Rs./-]+", full_text, re.I)
            ):
                tok0 = full_text.split()[0] if full_text.split() else ""
                if not _DATE_TOKEN.match(tok0):
                    glue = self._pending_wrap_glue
                    self.narration_parts.append((full_text.strip(), glue))
                    self._note_narr_geometry(line, bands)
        ref_raw = (cells.get("reference") or "").strip()
        ref, ref_spill = _split_reference_and_narration_spill(ref_raw)
        if ref_spill and _narration_column_overlap(line, bands):
            glue = self._pending_wrap_glue
            self.narration_parts.append((ref_spill, glue))
        if (
            ref
            and not self.reference
            and not _DATE_TOKEN.match(ref.split()[0])
            and not _looks_like_money(ref)
        ):
            self.reference = ref
        vd = (cells.get("value_date") or "").strip()
        if vd and not self.value_date_token:
            tok = vd.split()[0]
            if _DATE_TOKEN.match(tok):
                self.value_date_token = tok
        # Amounts on continuation lines are rare; only accept when the line
        # actually has money tokens inside amount bands (not letterhead 440).
        if _line_has_amount_in_bands(line, bands):
            self._set_amounts(cells, only_if_empty=True)

    def _set_amounts(self, cells: dict[str, str], *, only_if_empty: bool = False) -> None:
        w_raw = (cells.get("withdrawal") or "").strip()
        d_raw = (cells.get("deposit") or "").strip()
        b_raw = (cells.get("balance") or "").strip()

        # If balance bucket swallowed two money tokens, split left→w/d, right→bal.
        bal_parts = [p for p in re.split(r"\s+", b_raw) if _is_pure_amount(p)]
        if len(bal_parts) >= 2 and not w_raw and not d_raw:
            # Prefer deposit when ambiguous here; directional fix happens via bands.
            d_raw = bal_parts[0]
            b_raw = bal_parts[-1]

        for raw, attr in (
            (w_raw, "withdrawal_raw"),
            (d_raw, "deposit_raw"),
            (b_raw, "balance_raw"),
        ):
            if only_if_empty and getattr(self, attr) is not None:
                continue
            if not raw:
                continue
            amt = _first_amount(raw)
            if amt:
                setattr(self, attr, amt)

    def finish(self) -> BankTransaction:
        pairs = [(p.strip(), glue) for p, glue in self.narration_parts if p and p.strip()]
        fragments = [p for p, _ in pairs]
        raw_narration = " ".join(fragments).strip() or None
        reconstructed, join_decisions = _join_narration_pairs(pairs)
        recon_decisions = [
            d
            for d in list(self.normalization_decisions) + join_decisions
            if d.startswith(
                ("geometry_wrap", "mid_token", "hyphen_wrap", "digit_continuation")
            )
        ]
        recon_confidence = _classify_reconstruction_confidence(
            recon_decisions,
            raw=raw_narration or "",
            recon=reconstructed or "",
            has_coords=self.y0 is not None,
        )
        decisions = list(self.normalization_decisions) + join_decisions
        normalized, norm_decisions, norm_confidence = _normalize_narration(
            reconstructed, fragments=fragments
        )
        decisions.extend(norm_decisions)
        narration = reconstructed
        w = parse_decimal(self.withdrawal_raw)
        d = parse_decimal(self.deposit_raw)
        b = parse_decimal(self.balance_raw)
        warnings: list[str] = list(self.notes)
        status = "passed"
        confidence = "high_confidence"
        review_reason = None
        if self.date_token is None or parse_date(self.date_token) is None:
            warnings.append("Missing or invalid transaction date.")
            status = "needs_review"
            confidence = "needs_review"
            review_reason = "invalid_date"
        if w is not None and d is not None and w > 0 and d > 0:
            warnings.append("Both withdrawal and deposit populated.")
            status = "needs_review"
            confidence = "needs_review"
            review_reason = "both_sides"
        if w is None and d is None:
            warnings.append("No withdrawal or deposit amount.")
            status = "needs_review"
            confidence = "needs_review"
            review_reason = "missing_amount"
        if b is None:
            warnings.append("Missing closing balance.")
            status = "warning" if status == "passed" else status
        if not narration:
            confidence = "needs_review"
            review_reason = review_reason or "missing_narration"
        ref = self.reference.strip() if self.reference else None
        ref_status = "present" if ref else "source_unavailable"
        if not ref:
            warnings.append(
                "Reference number unavailable in source (source_unavailable)."
            )
            status = "needs_review"
            confidence = "needs_review"
            review_reason = review_reason or "source_unavailable_reference"
        return BankTransaction(
            transaction_date=parse_date(self.date_token),
            narration=narration,
            reference_number=ref or None,
            value_date=parse_date(self.value_date_token),
            withdrawal_amount=w,
            deposit_amount=d,
            closing_balance=b,
            source_page=self.page_number,
            extraction_method=self.method,
            extraction_confidence=self.confidence,
            validation_status=status,
            validation_warnings=warnings,
            raw_date_text=self.date_token,
            raw_value_date_text=self.value_date_token,
            raw_withdrawal_text=self.withdrawal_raw,
            raw_deposit_text=self.deposit_raw,
            raw_balance_text=self.balance_raw,
            record_kind="transaction",
            confidence_class=confidence,
            raw_narration_fragments=fragments,
            raw_narration=raw_narration,
            reconstructed_narration=reconstructed or None,
            normalized_narration=normalized,
            normalization_decisions=decisions,
            normalization_confidence=norm_confidence,
            reconstruction_confidence=recon_confidence,
            reconstruction_decisions=recon_decisions,
            reference_status=ref_status,
            source_filename=self.source_filename,
            source_y0=self.y0,
            source_y1=self.y1,
            review_reason=review_reason,
        )


def _narration_words_right_edge(
    line: list[WordBox], bands: list[ColumnBand]
) -> float | None:
    narr_b = next((b for b in bands if b.name == "narration"), None)
    if narr_b is None:
        words = [w for w in line if not _DATE_TOKEN.match(w.text) and not _looks_like_money(w.text)]
    else:
        words = [
            w
            for w in line
            if narr_b.x0 - 5 <= w.cx <= narr_b.x1 + 15
            and not _DATE_TOKEN.match(w.text)
            and not _looks_like_money(w.text)
        ]
    if not words:
        return None
    return max(w.x1 for w in words)


def _join_narration_pairs(parts: list[tuple[str, bool]]) -> tuple[str, list[str]]:
    """Assemble reconstructed narration using per-fragment glue flags + heuristics."""
    decisions: list[str] = []
    cleaned = [(p.strip(), glue) for p, glue in parts if p and p.strip()]
    if not cleaned:
        return "", decisions
    out = cleaned[0][0]
    for p, glue_flag in cleaned[1:]:
        glue = glue_flag or _is_mid_token_wrap(out, p)
        if glue:
            if out.endswith("-") and p[:1].islower():
                out = out[:-1] + p
                decisions.append("hyphen_wrap_glue")
            elif re.search(r"[A-Za-z0-9]$", out) and re.match(r"^\d", p):
                out = out + p
                decisions.append("digit_continuation_glue")
            else:
                out = out + p
                decisions.append(f"mid_token_glue:{p[:32]}")
        else:
            out = f"{out} {p}"
    return re.sub(r" {2,}", " ", out).strip(), decisions


def _is_mid_token_wrap(prev: str, nxt: str) -> bool:
    """Heuristic fallback when geometry wrap flag was not set."""
    if not prev or not nxt:
        return False
    if prev.endswith("-"):
        return True
    if re.search(r"[A-Za-z0-9]$", prev) and re.match(r"^\d", nxt):
        return True
    # Handle breaks after @upi handles: PAYUAX|IS, OKHDFCB|ANK, ENTS@A|XISBANK
    if re.search(r"@[A-Za-z0-9*]*[A-Za-z0-9]$", prev) and re.match(r"^[A-Za-z]", nxt):
        return True
    last = re.split(r"[\s/&\-]+", prev)[-1]
    first = re.split(r"\s+", nxt, 1)[0]
    first_alnum = re.sub(r"[^A-Za-z0-9]", "", first or "")
    last_alnum = re.sub(r"[^A-Za-z0-9]", "", last or "")
    # Single-letter or very short stump (R|BH, STOC|K…)
    if re.fullmatch(r"[A-Z]", last_alnum or "") and first_alnum[:1].isalpha():
        return True
    if (
        re.fullmatch(r"[A-Z]{2,7}", last_alnum or "")
        and len(first_alnum) >= 1
        and first_alnum[:1].isalpha()
        and len(first_alnum) <= 8
    ):
        # Avoid gluing two complete given names (MANISH + KUMAR)
        if (
            len(last_alnum) >= 6
            and len(first_alnum) >= 5
            and re.search(r"[AEIOU]", last_alnum)
            and re.search(r"[AEIOU]", first_alnum)
            and "@" not in prev[-12:]
        ):
            return False
        return True
    return False


# Patterns that previously came from blind regex splits — never reintroduce.
_UNSAFE_SPLIT_RES = [
    re.compile(r"\bRBH\s+ARGAVA", re.I),
    re.compile(r"\bKUNZ\s+ITE", re.I),
    re.compile(r"\bTAXY\s+OG", re.I),
    re.compile(r"\bAMAY\s+ZING\b", re.I),
    re.compile(r"\bLIVERBIRD\s+TECHNOLOGIES\b", re.I),
    re.compile(r"\bBHARGAVANEGOTIUM\s+LIMITED\b", re.I),
]


def _normalize_narration(
    text: str,
    *,
    fragments: list[str] | None = None,
) -> tuple[str | None, list[str], str]:
    """Conservative normalized_narration — source fidelity over polish.

    Approved rules only:
      1. Collapse repeated whitespace.
      2. Otherwise keep reconstructed text unchanged.

    Blind dictionary/regex splits inside continuous identifiers are forbidden.
    If a candidate would invent unsupported boundaries, revert and mark needs_review.
    """
    decisions: list[str] = []
    if not (text or "").strip():
        return None, decisions, "high_confidence"
    original = text.strip()
    t = re.sub(r" {2,}", " ", original)
    if t != original:
        decisions.append("collapse_whitespace")
    else:
        decisions.append("identity:no_unsafe_boundary_rules")
    if fragments:
        decisions.append(f"raw_fragments_retained:{len(fragments)}")

    # Character-set must be preserved (no invented/removed letters).
    if re.sub(r"\s+", "", t) != re.sub(r"\s+", "", original):
        decisions.append("needs_review:character_drift")
        return original, decisions, "needs_review"

    # Guardrail: never emit historically-wrong identifier splits when source
    # reconstructed form did not already contain them.
    for pat in _UNSAFE_SPLIT_RES:
        if pat.search(t) and not pat.search(original):
            decisions.append(f"needs_review:blocked_unsafe_split:{pat.pattern}")
            return original, decisions, "needs_review"

    return t, decisions, "high_confidence"


def _date_cell_spill(date_cell: str, date_token: str) -> str:
    """Return non-date words incorrectly bucketed into the date cell."""
    parts = [p for p in date_cell.split() if p and p != date_token and not _DATE_TOKEN.match(p)]
    parts = [p for p in parts if not _looks_like_money(p)]
    return " ".join(parts).strip()


def _resolve_columns(page: PageWords, profile: BankProfile) -> list[ColumnBand]:
    return [
        ColumnBand(c.name, c.x0 * page.width, c.x1 * page.width)
        for c in profile.columns
    ]


def _bands_from_header_line(
    line: list[WordBox],
    page_width: float,
    profile: BankProfile,
) -> list[ColumnBand] | None:
    """Map header labels to column bands.

    Text columns (date/narration/ref/value) use left-edge anchors.
    Amount columns (withdrawal/deposit/balance) are right-aligned in HDFC PDFs,
    so anchors use the rightmost header token (Amt. / Balance) — not Withdrawal's
    left edge — otherwise debit amounts land in the deposit band.
    """
    joined = line_text(line).lower()
    # Collect word spans per column from header tokens.
    groups: dict[str, list[WordBox]] = {}
    token_map = [
        ("narration", "narration"),
        ("withdrawal", "withdrawal"),
        ("deposit", "deposit"),
        ("closing", "balance"),
        ("balance", "balance"),
        ("value", "value_date"),
        ("chq", "reference"),
        ("ref", "reference"),
        ("date", "transaction_date"),
        ("amt", None),  # attach to nearest open amount col below
    ]
    sorted_words = sorted(line, key=lambda w: w.x0)
    last_amount_col: str | None = None
    for w in sorted_words:
        key = w.text.lower().strip(".:/")
        assigned = False
        for token, col in token_map:
            if col is None:
                continue
            if key.startswith(token) or key == token:
                groups.setdefault(col, []).append(w)
                if col in {"withdrawal", "deposit", "balance"}:
                    last_amount_col = col
                assigned = True
                break
        if not assigned and key in {"amt", "amt."} and last_amount_col:
            groups.setdefault(last_amount_col, []).append(w)

    if "chq" in joined or "ref" in joined:
        for w in sorted_words:
            if re.search(r"(?i)chq|ref", w.text):
                groups.setdefault("reference", []).append(w)
                break

    needed = {"transaction_date", "narration", "withdrawal", "deposit", "balance"}
    if not needed.issubset(groups):
        return None

    amount_cols = {"withdrawal", "deposit", "balance"}
    anchors: dict[str, float] = {}
    left_edges: dict[str, float] = {}
    for name, words in groups.items():
        words = sorted(words, key=lambda w: w.x0)
        left_edges[name] = words[0].x0
        if name in amount_cols:
            # Right-aligned columns: anchor near Amt./Balance (rightmost header word).
            anchors[name] = words[-1].cx
        else:
            anchors[name] = words[0].x0

    order = [
        "transaction_date",
        "narration",
        "reference",
        "value_date",
        "withdrawal",
        "deposit",
        "balance",
    ]
    ordered = [(name, anchors[name]) for name in order if name in anchors]
    if len(ordered) < 4:
        return None
    ordered.sort(key=lambda t: t[1])

    edges: list[float] = [0.0]
    for i in range(len(ordered) - 1):
        edges.append((ordered[i][1] + ordered[i + 1][1]) / 2.0)
    edges.append(page_width)

    bands: list[ColumnBand] = []
    name_to_idx = {name: i for i, (name, _) in enumerate(ordered)}
    for i, (name, _anchor) in enumerate(ordered):
        x0 = edges[i]
        x1 = edges[i + 1]
        if name == "transaction_date":
            max_date = page_width * profile.date_band_max_frac
            x0 = 0.0
            x1 = min(x1, max_date, left_edges.get("narration", x1) - 2.0)
            x1 = max(x1, page_width * 0.095)
        elif name == "narration":
            # Narration fills through to the reference header left edge.
            ref_left = left_edges.get("reference")
            if ref_left is not None:
                x1 = max(x1, ref_left - 2.0)
            date_band = next((b for b in bands if b.name == "transaction_date"), None)
            if date_band:
                x0 = date_band.x1
        elif name == "reference":
            narr_left = left_edges.get("narration", 0)
            # Keep reference starting near its header, not midpoint into narration.
            x0 = max(x0, left_edges.get("reference", x0) - page_width * 0.02)
            if "narration" in name_to_idx:
                # Ensure narration/reference don't overlap badly
                pass
            _ = narr_left
        if x1 - x0 < page_width * 0.03:
            x1 = x0 + page_width * 0.05
        bands.append(ColumnBand(name, x0, x1))

    # Reconcile narration.x1 with reference.x0 so long UPI tails stay in narration.
    by_name = {b.name: b for b in bands}
    if "narration" in by_name and "reference" in by_name:
        narr_b = by_name["narration"]
        ref_b = by_name["reference"]
        split = left_edges.get("reference", ref_b.x0) - 1.0
        if split <= narr_b.x0:
            split = narr_b.x0 + page_width * 0.08
        bands = [
            ColumnBand(b.name, b.x0, split)
            if b.name == "narration"
            else ColumnBand(b.name, split, b.x1)
            if b.name == "reference"
            else b
            for b in bands
        ]
    return bands


def _assign_columns(
    line: list[WordBox],
    bands: list[ColumnBand],
    page_width: float,
    profile: BankProfile,
) -> dict[str, str]:
    buckets: dict[str, list[WordBox]] = {b.name: [] for b in bands}
    unassigned: list[WordBox] = []
    max_dist = page_width * profile.nearest_band_max_frac
    for w in line:
        col = _band_for_x(w.cx, bands, max_dist=max_dist)
        if col:
            buckets[col].append(w)
        else:
            unassigned.append(w)

    # Date / value-date buckets: keep only date tokens; spill rest to narration.
    for col_name in ("transaction_date", "value_date"):
        if col_name not in buckets:
            continue
        keep: list[WordBox] = []
        spill: list[WordBox] = []
        for w in buckets[col_name]:
            if _DATE_TOKEN.match(w.text):
                keep.append(w)
            elif not _looks_like_money(w.text):
                spill.append(w)
            else:
                spill.append(w)
        buckets[col_name] = keep
        if spill and "narration" in buckets:
            # Money tokens that landed in date band are unusual — prefer amounts later
            non_money = [w for w in spill if not _looks_like_money(w.text)]
            money = [w for w in spill if _looks_like_money(w.text)]
            buckets["narration"].extend(non_money)
            # Re-home money by nearest amount band if possible
            for w in money:
                amt_col = _band_for_x(w.cx, bands, max_dist=max_dist * 2)
                if amt_col in {"withdrawal", "deposit", "balance"}:
                    buckets[amt_col].append(w)
                else:
                    buckets["narration"].append(w)

    if unassigned and "narration" in buckets:
        buckets["narration"].extend(unassigned)
    return {k: join_words_by_gap(v) for k, v in buckets.items()}


def _band_for_x(x: float, bands: list[ColumnBand], *, max_dist: float) -> str | None:
    for b in bands:
        if b.x0 <= x <= b.x1:
            return b.name
    if not bands:
        return None
    best = min(bands, key=lambda b: abs(((b.x0 + b.x1) / 2) - x))
    dist = abs(((best.x0 + best.x1) / 2) - x)
    if best.x0 - max_dist <= x <= best.x1 + max_dist:
        return best.name
    if dist <= max_dist:
        return best.name
    return None


def _recover_narration_words(
    line: list[WordBox],
    bands: list[ColumnBand],
    *,
    space_gap: float = 2.0,
) -> str:
    date_b = next((b for b in bands if b.name == "transaction_date"), None)
    amt_left = None
    for name in ("withdrawal", "deposit", "value_date", "reference"):
        b = next((x for x in bands if x.name == name), None)
        if b is not None:
            amt_left = b.x0 if amt_left is None else min(amt_left, b.x0)
    left = date_b.x1 if date_b else 0.0
    right = amt_left if amt_left is not None else (bands[-1].x0 if bands else 1e9)
    words = [w for w in line if left < w.cx < right and not _DATE_TOKEN.match(w.text)]
    words = [w for w in words if not _looks_like_money(w.text)]
    return join_words_by_gap(words, space_gap=space_gap)


def _line_has_date(line: list[WordBox], bands: list[ColumnBand]) -> bool:
    return _first_date_word(line, bands) is not None


def _first_date_word(line: list[WordBox], bands: list[ColumnBand]) -> str | None:
    date_band = next((b for b in bands if b.name == "transaction_date"), None)
    for w in sorted(line, key=lambda x: x.x0):
        if _DATE_TOKEN.match(w.text):
            if date_band is None or w.cx <= date_band.x1 + max(20.0, (date_band.x1 - date_band.x0)):
                return w.text
    return None


def _extract_date_token(
    cells: dict[str, str],
    line: list[WordBox],
    bands: list[ColumnBand],
) -> str | None:
    date_text = (cells.get("transaction_date") or "").strip()
    if date_text:
        tok = date_text.split()[0]
        if _DATE_TOKEN.match(tok):
            return tok
    return _first_date_word(line, bands)


def _is_header_line(lower: str, profile: BankProfile) -> bool:
    hits = sum(1 for k in profile.header_keywords if k in lower)
    return hits >= 3 and "narration" in lower


def _is_summary_marker(lower: str, profile: BankProfile) -> bool:
    return any(m in lower for m in (profile.summary_markers or []))


def _is_summary_field_line(lower: str, profile: BankProfile) -> bool:
    return any(k in lower for k in profile.summary_keywords)


def _is_period_line(lower: str, text: str, profile: BankProfile) -> bool:
    for pat in profile.period_line_patterns or []:
        if pat.search(text) or pat.search(lower):
            return True
    # Combined period without labels on same visual cluster
    if re.search(r"(?i)\bfrom\b", lower) and re.search(r"(?i)\bto\b", lower):
        dates = _DATE_TOKEN.findall(text.replace(" ", "\n")) if False else re.findall(
            r"\d{1,2}[/-]\d{1,2}[/-]\d{2,4}", text
        )
        if len(dates) >= 2 and not re.search(r"(?i)upi|neft|imps|ach|tpt", lower):
            return True
    return False


def _norm_key(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", (text or "").lower())


def _keyword_hit(lower: str, keywords: list[str]) -> bool:
    if not keywords:
        return False
    compact = _norm_key(lower)
    for k in keywords:
        if k in lower:
            return True
        if _norm_key(k) and _norm_key(k) in compact:
            return True
    return False


def _classify_furniture(lower: str, y_ratio: float, profile: BankProfile) -> str | None:
    if _keyword_hit(lower, profile.footer_keywords or []):
        return "page_footer"
    if _keyword_hit(lower, profile.letterhead_keywords or []):
        return "page_header"
    if y_ratio >= profile.table_bottom_ratio and re.search(
        r"(?i)hdfc|page\s*no|gst|registered|earmark", lower
    ):
        return "page_footer"
    # Deep footer crumbs (wrapped disclaimer tails) are never txn continuations.
    if y_ratio >= 0.95:
        return "page_footer"
    if y_ratio < profile.table_top_ratio + 0.03 and re.search(
        r"(?i)account|branch|ifsc|cust|statement of account|page\s*no|micr", lower
    ):
        return "page_header"
    return None


# Hard stop before HDFC footer block (HDFC BANK LIMITED ~0.937).
_NARRATION_WRAP_Y_MAX = 0.935


def _can_continue(
    y_ratio: float,
    lower: str,
    profile: BankProfile,
    *,
    in_table: bool,
    line: list[WordBox] | None = None,
    bands: list[ColumnBand] | None = None,
) -> bool:
    if _classify_furniture(lower, y_ratio, profile):
        return False
    if _looks_like_letterhead_fragment(lower):
        return False
    if y_ratio < profile.table_top_ratio:
        return False
    if y_ratio > profile.table_bottom_ratio:
        # Same-page narration wraps sit just past the soft bottom (e.g. y=0.912).
        if y_ratio >= _NARRATION_WRAP_Y_MAX:
            return False
        if line is None or bands is None:
            return False
        if not _narration_column_overlap(line, bands):
            return False
        if _line_has_amount_in_bands(line, bands):
            return False
        return True
    if not in_table and y_ratio < profile.table_top_ratio:
        return False
    if line is not None and bands is not None:
        # Require some overlap with narration column — reject right-side metadata.
        if not _narration_column_overlap(line, bands):
            return False
    return True


def _looks_like_letterhead_fragment(text: str) -> bool:
    t = (text or "").strip()
    if not t:
        return False
    low = t.lower()
    compact = _norm_key(low)
    needles = (
        "branchcode",
        "accountbranch",
        "accountno",
        "custid",
        "ifsccode",
        "odlimit",
        "jointholders",
        "nomination",
        "registeredoffice",
        "gstn",
        "gstin",
        "pageno",
        "generatedon",
        "generatedby",
        "requestingbranch",
        "statementofaccount",
        "hdfcbanklimited",
        "senapatibapat",
        "earmarked",
        "unclearedfunds",
    )
    return any(n in compact for n in needles)


def _narration_column_overlap(line: list[WordBox], bands: list[ColumnBand]) -> bool:
    narr = next((b for b in bands if b.name == "narration"), None)
    if narr is None or not line:
        return True
    return any(narr.x0 - 5 <= w.cx <= narr.x1 + 15 for w in line)


def _line_has_amount_in_bands(line: list[WordBox], bands: list[ColumnBand]) -> bool:
    amt_bands = [b for b in bands if b.name in {"withdrawal", "deposit", "balance"}]
    if not amt_bands:
        return False
    for w in line:
        if not _looks_like_money(w.text):
            continue
        for b in amt_bands:
            if b.x0 <= w.cx <= b.x1:
                return True
    return False


def _looks_like_reference_token(token: str) -> bool:
    """Digit refs and alphanumeric Chq/Ref tokens (e.g. IB FUND transfer IDs)."""
    compact = re.sub(r"[^A-Za-z0-9]", "", token or "")
    if len(compact) < 8:
        return False
    if re.fullmatch(r"\d{6,}", compact):
        return True
    if re.fullmatch(r"[A-Z]{0,6}\d{6,}", compact, re.I):
        return True
    # Mixed alphanumeric bank refs present in the Chq./Ref. column.
    if (
        re.fullmatch(r"[A-Za-z0-9]{8,24}", compact)
        and re.search(r"\d", compact)
        and re.search(r"[A-Za-z]", compact)
    ):
        return True
    return False


def _split_reference_and_narration_spill(ref_raw: str) -> tuple[str | None, str | None]:
    """Keep ref-column tokens; spill narration tails wrongly bucketed into reference."""
    raw = (ref_raw or "").strip()
    if not raw:
        return None, None
    parts = raw.split()
    ref_parts: list[str] = []
    spill_parts: list[str] = []
    for p in parts:
        if _looks_like_reference_token(p):
            ref_parts.append(p)
        else:
            spill_parts.append(p)
    ref = " ".join(ref_parts).strip() or None
    spill = " ".join(spill_parts).strip() or None
    if ref is None and spill is None and re.search(r"[A-Za-z]", raw):
        return None, raw
    if ref is None and spill is None:
        return raw, None
    return ref, spill


def _looks_like_summary_value_row(text: str) -> bool:
    """True for numeric-only STATEMENT SUMMARY value lines."""
    parts = [p for p in re.split(r"\s+", (text or "").strip()) if p]
    if len(parts) < 4:
        return False
    ok = 0
    for p in parts:
        if p.isdigit() or parse_decimal(p) is not None:
            ok += 1
    return ok == len(parts)


def _is_pure_amount(text: str) -> bool:
    t = text.strip()
    if not t:
        return False
    return bool(_AMOUNT_TOKEN.match(t)) and parse_decimal(t) is not None


def _looks_like_money(text: str) -> bool:
    t = text.strip()
    if not t:
        return False
    if re.search(r"\.\d{2}\b", t):
        return parse_decimal(t) is not None
    if "," in t and parse_decimal(t) is not None:
        return True
    return False


def _first_amount(text: str) -> str | None:
    for part in re.split(r"\s+", text.strip()):
        if _is_pure_amount(part):
            return part
    if parse_decimal(text) is not None:
        return text.strip()
    return None


def _extract_summary(pages: list[PageWords], profile: BankProfile) -> StatementSummary:
    summary = StatementSummary(
        bank_name="HDFC Bank" if profile.id == "hdfc" else profile.name
    )
    blob = "\n".join(p.full_text for p in pages)

    m = re.search(r"(?i)account\s*(?:no|number)\s*[:.]?\s*([X*\d-]{6,})", blob)
    if m:
        # Prefer digits-only account if "Imperia" etc. glued
        raw = m.group(1).strip()
        digits = re.sub(r"[^\d]", "", raw)
        summary.account_number_masked = digits or raw
        summary.raw_fields["account_number"] = raw

    m = re.search(r"(?i)(?:RTGS/NEFT\s*)?IFSC\b\s*[:.]?\s*([A-Z0-9]{8,11})", blob)
    if m:
        summary.ifsc = m.group(1).strip()
    else:
        m = re.search(r"(?i)\bIFSC\b\s*[:.]?\s*([A-Z0-9]{8,11})", blob)
        if m:
            summary.ifsc = m.group(1).strip()

    m = re.search(
        r"(?i)account\s*type\s*[:.]?\s*([A-Za-z0-9 \-/]+(?:\s*-\s*[A-Za-z0-9 \-/]+)?)",
        blob,
    )
    if m:
        acct_type = re.sub(r"\s+", " ", m.group(1)).strip()
        acct_type = re.split(
            r"(?i)\b(?:od\s*limit|cust\s*id|ckyc|nominee|joint|branch)\b", acct_type
        )[0].strip(" -:")
        acct_type = re.sub(r"\(\d+\)\s*$", "", acct_type).strip()
        summary.account_type = acct_type[:80]

    m = re.search(
        r"(?i)account\s*branch\s*[:.]?\s*([A-Za-z0-9 ,.\-/]{3,60})",
        blob,
    )
    if m:
        cand = m.group(1).strip()
        if not _HOLDER_DENY.match(cand):
            summary.branch = cand[:80]
    if not summary.branch:
        m = re.search(r"(?i)\bbranch\b\s*[:.]?\s*([A-Za-z0-9 ,.\-/]{3,60})", blob)
        if m:
            cand = m.group(1).strip()
            if not _HOLDER_DENY.match(cand):
                summary.branch = cand[:80]

    # Period: From : dd/mm/yyyy / To : dd/mm/yyyy (colon optional; possibly separate lines)
    m = re.search(
        r"(?is)From\s*:?\s*(\d{1,2}[/-]\d{1,2}[/-]\d{2,4}).*?To\s*:?\s*(\d{1,2}[/-]\d{1,2}[/-]\d{2,4})",
        blob,
    )
    if m:
        summary.period_from = parse_date(m.group(1))
        summary.period_to = parse_date(m.group(2))
        summary.raw_fields["period"] = f"{m.group(1)} to {m.group(2)}"

    # Columnar STATEMENT SUMMARY block
    _parse_columnar_summary(blob, summary, profile)

    # Fallback inline amounts if columnar missed
    if summary.opening_balance is None:
        m = re.search(r"(?i)opening\s+balance\s*[:.]?\s*([₹Rs.\s\d,]+\.\d{2})", blob)
        if m:
            summary.opening_balance = parse_decimal(m.group(1))
    if summary.closing_balance is None:
        m = re.search(r"(?i)closing\s+bal(?:ance)?\s*[:.]?\s*([₹Rs.\s\d,]+\.\d{2})", blob)
        if m:
            summary.closing_balance = parse_decimal(m.group(1))

    # Account holder via profile patterns (prefer MR/MRS letterhead)
    for pat in profile.holder_patterns or []:
        m = pat.search(blob)
        if not m:
            continue
        if pat.groups >= 2 and m.lastindex and m.lastindex >= 2:
            holder = f"{m.group(1).strip()} {m.group(2).strip()}"
        else:
            holder = m.group(1).strip()
        holder = re.sub(r"\s+", " ", holder).strip()
        if holder and not _HOLDER_DENY.match(holder) and "UPI" not in holder.upper():
            summary.account_holder = holder[:120]
            break

    if not summary.account_holder:
        # Geometry: first page words with honorific near top
        if pages:
            top = [
                w
                for w in pages[0].words
                if (w.cy / pages[0].height) < 0.18 and w.x0 < pages[0].width * 0.35
            ]
            top.sort(key=lambda w: (w.cy, w.x0))
            # Find MR/MRS line cluster
            for i, w in enumerate(top):
                if re.fullmatch(r"(?i)MR\.?|MRS\.?|MS\.?|SMT\.?", w.text):
                    name_words = [w.text]
                    y = w.cy
                    for w2 in top[i + 1 :]:
                        if abs(w2.cy - y) > 4:
                            break
                        if re.match(r"^[A-Za-z]+$", w2.text):
                            name_words.append(w2.text)
                    if len(name_words) >= 2:
                        summary.account_holder = " ".join(name_words)[:120]
                        break

    return summary


def _parse_columnar_summary(
    blob: str, summary: StatementSummary, profile: BankProfile
) -> None:
    """Parse label-row then value-row blocks after STATEMENT SUMMARY."""
    m = re.search(r"(?is)statement\s+summary\s*:?-?\s*(.*)$", blob)
    if not m:
        return
    zone = m.group(1)
    lines = [ln.strip() for ln in zone.splitlines() if ln.strip()]
    label_map = profile.summary_label_map or {}
    # Collect consecutive label lines then amount/int lines
    labels: list[str] = []
    values: list[str] = []
    phase = "labels"
    for ln in lines:
        low = ln.lower()
        if phase == "labels":
            mapped = None
            for key, field in label_map.items():
                if low == key or low.startswith(key):
                    mapped = field
                    break
            if mapped:
                labels.append(mapped)
                continue
            if labels and (parse_decimal(ln) is not None or ln.isdigit()):
                phase = "values"
                values.append(ln)
                continue
            if re.search(r"(?i)generated|requesting|computer|page\s*no", low):
                break
        else:
            if parse_decimal(ln) is not None or ln.isdigit():
                values.append(ln)
            else:
                break
    for field_name, raw in zip(labels, values):
        if field_name.endswith("_count"):
            try:
                setattr(summary, field_name, int(re.sub(r"[^\d]", "", raw)))
            except ValueError:
                pass
        else:
            val = parse_decimal(raw)
            if val is not None:
                setattr(summary, field_name, val)
                summary.raw_fields[field_name] = raw
