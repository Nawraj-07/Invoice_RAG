"""Per-page PDF classification: text vs scanned."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass
class PageInfo:
    page_number: int  # 1-based
    kind: str  # text | scanned
    char_count: int
    image_count: int
    width: float
    height: float


@dataclass
class InspectResult:
    page_count: int
    pages: list[PageInfo]
    text_pages: int
    scanned_pages: int


def inspect_pdf(path: Path, *, text_char_threshold: int = 40) -> InspectResult:
    import fitz

    doc = fitz.open(path)
    pages: list[PageInfo] = []
    try:
        for i in range(doc.page_count):
            page = doc.load_page(i)
            text = page.get_text("text") or ""
            chars = len(text.strip())
            images = page.get_images(full=True) or []
            kind = "text" if chars >= text_char_threshold else "scanned"
            rect = page.rect
            pages.append(
                PageInfo(
                    page_number=i + 1,
                    kind=kind,
                    char_count=chars,
                    image_count=len(images),
                    width=float(rect.width),
                    height=float(rect.height),
                )
            )
    finally:
        doc.close()

    text_n = sum(1 for p in pages if p.kind == "text")
    scanned_n = len(pages) - text_n
    return InspectResult(
        page_count=len(pages),
        pages=pages,
        text_pages=text_n,
        scanned_pages=scanned_n,
    )
