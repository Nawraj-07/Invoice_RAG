"""Local PDF→Excel engine tests (no OpenAI / Qdrant)."""

from __future__ import annotations

from pathlib import Path

import fitz

from app.conversion.intent import detect_conversion_intent
from app.conversion.service import convert_pdf_to_excel


def _make_text_pdf(path: Path) -> None:
    doc = fitz.open()
    page = doc.new_page()
    # Simple ruled-like text table
    lines = [
        "Particulars          Amount",
        "Sales               1000.00",
        "Purchases            250.50",
        "Total               1250.50",
    ]
    y = 72
    for line in lines:
        page.insert_text((72, y), line, fontsize=11)
        y += 18
    doc.save(path)
    doc.close()


def test_convert_text_pdf_produces_xlsx(tmp_path, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    pdf = tmp_path / "sample.pdf"
    _make_text_pdf(pdf)
    result = convert_pdf_to_excel(pdf, source_filename="sample.pdf")
    assert result.status in {"completed", "needs_review"}
    assert result.workbook_bytes
    assert result.workbook_bytes[:2] == b"PK"  # zip/xlsx
    assert result.page_count == 1


def test_engine_modules_do_not_import_openai():
    import re

    import app.conversion.service as svc
    import app.conversion.table_extractor as te
    import app.conversion.ocr_service as ocr
    import app.conversion.excel_generator as eg

    import_re = re.compile(
        r"^\s*(from\s+openai\b|import\s+openai\b|from\s+qdrant|import\s+qdrant)",
        re.M,
    )
    for mod in (svc, te, ocr, eg):
        assert "openai" not in dir(mod)
        src = Path(mod.__file__).read_text(encoding="utf-8")
        assert import_re.search(src) is None


def test_intent_still_independent():
    assert detect_conversion_intent("Convert this PDF to Excel")
