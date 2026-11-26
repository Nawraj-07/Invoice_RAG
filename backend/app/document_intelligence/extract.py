"""Text/table extraction for uploaded documents."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from pathlib import Path

logger = logging.getLogger(__name__)


@dataclass
class ExtractedPage:
    page_number: int
    text: str
    extra: dict = field(default_factory=dict)

    @property
    def char_count(self) -> int:
        return len(self.text or "")


def extract_pages(path: Path, mime_type: str) -> list[ExtractedPage]:
    ext = path.suffix.lower()
    if ext == ".pdf" or mime_type == "application/pdf":
        return _extract_pdf(path)
    if ext == ".docx":
        return _extract_docx(path)
    if ext == ".xlsx":
        return _extract_xlsx(path)
    if ext == ".csv":
        return _extract_csv(path)
    if ext == ".pptx":
        return _extract_pptx(path)
    if ext == ".json":
        return _extract_json(path)
    if ext in {".jpg", ".jpeg", ".png", ".webp", ".tiff", ".tif"}:
        return _extract_image(path)
    raise ValueError(f"No extractor for {ext}")


def _extract_pdf(path: Path) -> list[ExtractedPage]:
    import fitz

    from app.core.config import settings

    pages: list[ExtractedPage] = []
    doc = fitz.open(path)
    try:
        if getattr(doc, "is_encrypted", False) or getattr(doc, "needs_pass", False):
            try:
                auth = doc.authenticate("")
            except Exception:  # noqa: BLE001
                auth = 0
            if not auth:
                raise ValueError(
                    "Password-protected PDFs are not supported."
                )
        if doc.page_count > settings.UPLOAD_MAX_PDF_PAGES:
            raise ValueError(
                f"PDF exceeds {settings.UPLOAD_MAX_PDF_PAGES} pages."
            )
        for i in range(doc.page_count):
            page = doc.load_page(i)
            text = page.get_text("text") or ""
            if not text.strip() and settings.PADDLE_OCR_ENABLED:
                text = _ocr_pixmap(page)
            pages.append(ExtractedPage(page_number=i + 1, text=text))
    finally:
        doc.close()

    # Optional Docling for complex layouts (feature-flagged)
    from app.core.config import settings as cfg

    if cfg.DOCLING_ENABLED and pages and sum(p.char_count for p in pages) < 50:
        docling_pages = _try_docling(path)
        if docling_pages:
            return docling_pages
    return pages


def _ocr_pixmap(page) -> str:
    try:
        from app.document_intelligence.ocr import ocr_image_bytes

        pix = page.get_pixmap(dpi=200)
        return ocr_image_bytes(pix.tobytes("png"))
    except Exception as exc:  # noqa: BLE001
        logger.warning("OCR failed on PDF page: %s", exc)
        return ""


def _try_docling(path: Path) -> list[ExtractedPage] | None:
    try:
        from docling.document_converter import DocumentConverter

        converter = DocumentConverter()
        result = converter.convert(str(path))
        text = result.document.export_to_markdown()
        if not text.strip():
            return None
        return [ExtractedPage(page_number=1, text=text)]
    except Exception as exc:  # noqa: BLE001
        logger.warning("Docling failed: %s", exc)
        return None


def _extract_docx(path: Path) -> list[ExtractedPage]:
    from docx import Document

    doc = Document(str(path))
    parts: list[str] = []
    for para in doc.paragraphs:
        if para.text.strip():
            parts.append(para.text)
    for table in doc.tables:
        rows = []
        for row in table.rows:
            cells = [c.text.strip() for c in row.cells]
            rows.append(" | ".join(cells))
        if rows:
            parts.append("\n".join(rows))
    text = "\n".join(parts)
    return [ExtractedPage(page_number=1, text=text)]


def _extract_xlsx(path: Path) -> list[ExtractedPage]:
    from openpyxl import load_workbook

    wb = load_workbook(str(path), read_only=True, data_only=True)
    pages: list[ExtractedPage] = []
    for idx, sheet_name in enumerate(wb.sheetnames, start=1):
        ws = wb[sheet_name]
        lines: list[str] = [f"# Sheet: {sheet_name}"]
        tables: list[list[str]] = []
        for row in ws.iter_rows(values_only=True):
            cells = ["" if c is None else str(c) for c in row]
            if any(c.strip() for c in cells):
                lines.append(" | ".join(cells))
                tables.append(cells)
        pages.append(
            ExtractedPage(
                page_number=idx,
                text="\n".join(lines),
                extra={"sheet": sheet_name, "rows": tables[:500]},
            )
        )
    wb.close()
    return pages or [ExtractedPage(page_number=1, text="")]


def _extract_csv(path: Path) -> list[ExtractedPage]:
    import pandas as pd

    df = pd.read_csv(path, dtype=str, keep_default_na=False)
    text = df.to_csv(index=False)
    return [
        ExtractedPage(
            page_number=1,
            text=text,
            extra={"columns": list(df.columns), "row_count": int(len(df))},
        )
    ]


def _extract_pptx(path: Path) -> list[ExtractedPage]:
    from pptx import Presentation

    prs = Presentation(str(path))
    pages: list[ExtractedPage] = []
    for i, slide in enumerate(prs.slides, start=1):
        parts: list[str] = []
        for shape in slide.shapes:
            if hasattr(shape, "text") and shape.text:
                parts.append(shape.text)
        pages.append(ExtractedPage(page_number=i, text="\n".join(parts)))
    return pages or [ExtractedPage(page_number=1, text="")]


def _extract_json(path: Path) -> list[ExtractedPage]:
    raw = path.read_text(encoding="utf-8", errors="replace")
    try:
        parsed = json.loads(raw)
        text = json.dumps(parsed, indent=2, ensure_ascii=False)
    except json.JSONDecodeError:
        text = raw
    return [ExtractedPage(page_number=1, text=text)]


def _extract_image(path: Path) -> list[ExtractedPage]:
    from app.core.config import settings
    from app.document_intelligence.ocr import ocr_image_file

    if not settings.PADDLE_OCR_ENABLED:
        return [ExtractedPage(page_number=1, text="")]
    text = ocr_image_file(path)
    return [ExtractedPage(page_number=1, text=text)]
