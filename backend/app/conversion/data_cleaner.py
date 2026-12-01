"""Normalise extracted cells without inventing financial values."""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.conversion.table_extractor import ExtractedTable

_INDIAN_NUM = re.compile(
    r"^\(?-?(?:₹|Rs\.?\s*)?(\d{1,3}(?:,\d{2})+(?:\.\d+)?|\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)\)?$"
)
_BRACKET_NEG = re.compile(r"^\((.+)\)$")


@dataclass
class CleanResult:
    table: ExtractedTable
    warnings: list[str]


def clean_table(table: ExtractedTable) -> CleanResult:
    warnings: list[str] = list(table.warnings)
    cleaned_rows: list[list[str]] = []
    for row in table.rows:
        cleaned_rows.append([_clean_cell(c, warnings) for c in row])

    # Drop fully empty trailing columns
    if cleaned_rows:
        col_count = max(len(r) for r in cleaned_rows)
        keep = []
        for ci in range(col_count):
            if any((r[ci] if ci < len(r) else "").strip() for r in cleaned_rows):
                keep.append(ci)
        if keep and len(keep) < col_count:
            cleaned_rows = [[(r[ci] if ci < len(r) else "") for ci in keep] for r in cleaned_rows]

    # Detect repeated header rows (same as first row)
    if len(cleaned_rows) > 2:
        header = cleaned_rows[0]
        deduped = [cleaned_rows[0]]
        removed = 0
        for row in cleaned_rows[1:]:
            if row == header:
                removed += 1
                continue
            deduped.append(row)
        if removed:
            warnings.append(
                f"Removed {removed} repeated header row(s) on page {table.page_number}."
            )
            cleaned_rows = deduped

    out = ExtractedTable(
        page_number=table.page_number,
        table_index=table.table_index,
        rows=cleaned_rows,
        engine=table.engine,
        warnings=warnings,
    )
    return CleanResult(table=out, warnings=warnings)


def _clean_cell(raw: str, warnings: list[str]) -> str:
    text = (raw or "").replace("\xa0", " ").strip()
    if not text:
        return ""
    # Preserve original when normalisation is uncertain; only light tidy.
    m = _BRACKET_NEG.match(text.replace(" ", ""))
    candidate = text
    if m and _looks_numeric(m.group(1)):
        # Accounting convention: (123) → -123 display hint kept as negative form
        inner = m.group(1).replace(",", "")
        try:
            candidate = f"-{inner}"
        except Exception:  # noqa: BLE001
            return text
    elif _looks_numeric(text.replace("₹", "").replace("Rs.", "").replace("Rs", "").strip()):
        # Strip currency symbols but keep digits/separators meaning intact as plain number string
        stripped = re.sub(r"^(₹|Rs\.?\s*)", "", text).strip()
        candidate = stripped.replace(",", "")
        if not re.fullmatch(r"-?\d+(\.\d+)?", candidate):
            return text  # uncertain — preserve original
    return candidate


def _looks_numeric(text: str) -> bool:
    t = text.replace(" ", "")
    if _INDIAN_NUM.match(t) or _INDIAN_NUM.match(f"({t})") or re.fullmatch(r"-?\d+(\.\d+)?", t):
        return True
    return bool(re.fullmatch(r"-?\d{1,3}(,\d{3})+(\.\d+)?", t))
