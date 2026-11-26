"""Page-streamed PDF text extraction (bounded memory per page)."""

from __future__ import annotations

from pathlib import Path

import pymupdf


def extract_pdf_pages(absolute_path: Path) -> list[tuple[int, str]]:
    """Extract text page-by-page without concatenating the whole PDF in memory.

    Uses ``load_page(i)`` per page and closes the document in ``finally``.
    Per-page extraction errors are recorded as empty text; callers receive
    ``page_errors`` via ``extract_pdf_pages_with_errors``.
    """
    pages, _errors = extract_pdf_pages_with_errors(absolute_path)
    return pages


def extract_pdf_pages_with_errors(
    absolute_path: Path,
) -> tuple[list[tuple[int, str]], list[dict]]:
    """Return ``(pages, page_errors)`` using one-page-at-a-time loading.

    ``pages`` is ``[(page_number, text), ...]`` (1-based).
    ``page_errors`` lists ``{page_number, error}`` for failed pages.
    """
    if not absolute_path.exists():
        raise FileNotFoundError(f"PDF file not found: {absolute_path}")

    if not absolute_path.is_file():
        raise ValueError(f"Expected a file, received: {absolute_path}")

    if absolute_path.suffix.lower() != ".pdf":
        raise ValueError(f"Expected a PDF file, received: {absolute_path}")

    pdf = pymupdf.open(absolute_path)
    extracted_pages: list[tuple[int, str]] = []
    page_errors: list[dict] = []

    try:
        page_count = pdf.page_count
        for page_number in range(1, page_count + 1):
            try:
                page = pdf.load_page(page_number - 1)
                # Postgres text cannot store NUL (0x00) bytes from broken PDFs.
                page_text = (
                    page.get_text("text")
                    .replace("\x00", "")
                    .rstrip()
                )
                extracted_pages.append((page_number, page_text))
            except Exception as exc:  # noqa: BLE001 - record and continue
                page_errors.append(
                    {
                        "page_number": page_number,
                        "error": str(exc),
                    }
                )
                extracted_pages.append((page_number, ""))
    finally:
        pdf.close()

    if not extracted_pages and page_errors:
        raise ValueError(
            f"Failed to extract any pages from {absolute_path}: "
            f"{page_errors[0]['error']}"
        )

    return extracted_pages, page_errors
