"""Text-page table extraction via Camelot and pdfplumber (no OpenAI)."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path

logger = logging.getLogger(__name__)


@dataclass
class ExtractedTable:
    page_number: int
    table_index: int
    rows: list[list[str]]
    engine: str
    warnings: list[str] = field(default_factory=list)


def extract_tables_from_text_page(
    path: Path,
    page_number: int,
) -> list[ExtractedTable]:
    """Try Camelot Lattice → Stream → pdfplumber for one 1-based page."""
    tables = _try_camelot(path, page_number, flavor="lattice")
    if tables:
        return tables
    tables = _try_camelot(path, page_number, flavor="stream")
    if tables:
        return tables
    return _try_pdfplumber(path, page_number)


def _try_camelot(path: Path, page_number: int, *, flavor: str) -> list[ExtractedTable]:
    try:
        import camelot
    except Exception as exc:  # noqa: BLE001
        logger.debug("Camelot unavailable: %s", exc)
        return []

    try:
        result = camelot.read_pdf(
            str(path),
            pages=str(page_number),
            flavor=flavor,
        )
    except Exception as exc:  # noqa: BLE001
        logger.info("Camelot %s failed page %s: %s", flavor, page_number, exc)
        return []

    out: list[ExtractedTable] = []
    for idx, table in enumerate(result):
        try:
            df = table.df
            rows = [[_cell(v) for v in row] for row in df.values.tolist()]
            if not rows or _mostly_empty(rows):
                continue
            out.append(
                ExtractedTable(
                    page_number=page_number,
                    table_index=idx,
                    rows=rows,
                    engine=f"camelot_{flavor}",
                )
            )
        except Exception as exc:  # noqa: BLE001
            logger.warning("Camelot table parse error: %s", exc)
    return out


def _try_pdfplumber(path: Path, page_number: int) -> list[ExtractedTable]:
    try:
        import pdfplumber
    except Exception as exc:  # noqa: BLE001
        logger.warning("pdfplumber unavailable: %s", exc)
        return []

    out: list[ExtractedTable] = []
    try:
        with pdfplumber.open(path) as pdf:
            if page_number < 1 or page_number > len(pdf.pages):
                return []
            page = pdf.pages[page_number - 1]
            found = page.extract_tables() or []
            for idx, raw in enumerate(found):
                rows = [[_cell(c) for c in (row or [])] for row in raw]
                if not rows or _mostly_empty(rows):
                    continue
                out.append(
                    ExtractedTable(
                        page_number=page_number,
                        table_index=idx,
                        rows=rows,
                        engine="pdfplumber",
                    )
                )
            if not out:
                # Fallback: line-split text as a single-column sheet so pages are not dropped.
                text = page.extract_text() or ""
                lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
                if lines:
                    out.append(
                        ExtractedTable(
                            page_number=page_number,
                            table_index=0,
                            rows=[[ln] for ln in lines],
                            engine="pdfplumber_text",
                            warnings=["No grid table detected; exported as text lines."],
                        )
                    )
    except Exception as exc:  # noqa: BLE001
        logger.warning("pdfplumber failed page %s: %s", page_number, exc)
    return out


def _cell(value: object) -> str:
    """Preserve embedded newlines — flattening them merges multiple txn lines."""
    if value is None:
        return ""
    return str(value).replace("\r\n", "\n").replace("\r", "\n").strip()


def _mostly_empty(rows: list[list[str]]) -> bool:
    cells = [c for row in rows for c in row]
    if not cells:
        return True
    nonempty = sum(1 for c in cells if c.strip())
    return nonempty == 0
