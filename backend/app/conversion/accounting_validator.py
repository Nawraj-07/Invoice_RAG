"""Accounting-oriented validation — warnings only; never rewrite values."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

from app.conversion.table_extractor import ExtractedTable

_NUM = re.compile(r"^-?\d+(\.\d+)?$")


@dataclass
class ValidationReport:
    status: str  # ok | needs_review | failed
    warnings: list[str] = field(default_factory=list)
    table_count: int = 0
    page_count: int = 0
    low_confidence_tables: int = 0

    def to_json(self) -> str:
        return json.dumps(
            {
                "status": self.status,
                "warnings": self.warnings[:200],
                "table_count": self.table_count,
                "page_count": self.page_count,
                "low_confidence_tables": self.low_confidence_tables,
            },
            ensure_ascii=False,
        )


def validate_tables(
    tables: list[ExtractedTable],
    *,
    page_count: int,
    inspect_warnings: list[str] | None = None,
) -> ValidationReport:
    warnings: list[str] = list(inspect_warnings or [])
    low = 0

    if not tables:
        return ValidationReport(
            status="failed",
            warnings=warnings + ["No tables could be extracted from the PDF."],
            table_count=0,
            page_count=page_count,
        )

    for t in tables:
        warnings.extend(t.warnings)
        if any("low-confidence" in w.lower() or "review" in w.lower() for w in t.warnings):
            low += 1
        if not t.rows:
            warnings.append(f"Empty table on page {t.page_number} index {t.table_index}.")
            low += 1
            continue
        widths = {len(r) for r in t.rows}
        if len(widths) > 1:
            warnings.append(
                f"Misaligned columns on page {t.page_number} table {t.table_index} "
                f"(row widths {sorted(widths)})."
            )
            low += 1
        # Rough numeric density check
        cells = [c for row in t.rows for c in row]
        nums = sum(1 for c in cells if _NUM.match((c or "").replace(",", "")))
        if cells and nums == 0 and t.engine.startswith("ocr"):
            warnings.append(
                f"OCR table on page {t.page_number} has no clear numeric cells."
            )
            low += 1
        # Subtotal keyword presence without matching numbers — warn only
        for row in t.rows:
            joined = " ".join(row).lower()
            if any(k in joined for k in ("total", "subtotal", "balance", "grand total")):
                row_nums = [c for c in row if _NUM.match((c or "").replace(",", ""))]
                if not row_nums:
                    warnings.append(
                        f"Total/subtotal label without clear amount on page {t.page_number}."
                    )

    status = "ok"
    if low or any("failed" in w.lower() for w in warnings):
        status = "needs_review"
    if len(tables) == 0:
        status = "failed"

    return ValidationReport(
        status=status,
        warnings=warnings[:200],
        table_count=len(tables),
        page_count=page_count,
        low_confidence_tables=low,
    )
