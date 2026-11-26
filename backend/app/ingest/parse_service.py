
from __future__ import annotations

import time

from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.core.config import settings
from app.ingest.parse_pdf import extract_pdf_pages_with_errors
from app.models.document import Document
from app.models.document_chunk import DocumentChunk
from app.models.document_page import DocumentPage


def parse_document(document_id: int, session: Session) -> dict:
    """Parse a registered PDF into ``document_pages`` (page-streamed).

    Records per-page errors without aborting the whole document when some
    pages succeed. Sets ``ingest_status`` to ``parsed`` or ``parse_failed``.
    """
    document = session.get(Document, document_id)

    if document is None:
        raise ValueError(f"Document {document_id} not found.")

    if document.extension.lower() != ".pdf":
        raise ValueError("Only PDF documents can be parsed.")

    if document.ingest_status not in {"discovered", "parsed", "parse_failed"}:
        raise ValueError(
            f"Cannot parse document with status: {document.ingest_status}"
        )

    data_root = settings.DATA_ROOT.resolve()
    absolute_path = (data_root / document.relative_path).resolve()

    if not absolute_path.is_relative_to(data_root):
        raise ValueError("Document path is outside DATA_ROOT.")

    started = time.perf_counter()
    try:
        pages, page_errors = extract_pdf_pages_with_errors(absolute_path)
    except Exception as exc:
        document.ingest_status = "parse_failed"
        session.commit()
        raise ValueError(f"Parse failed for document {document_id}: {exc}") from exc

    duration_ms = int((time.perf_counter() - started) * 1000)

    try:
        session.execute(
            delete(DocumentChunk).where(
                DocumentChunk.document_id == document_id
            )
        )
        session.execute(
            delete(DocumentPage).where(
                DocumentPage.document_id == document_id
            )
        )
        # Flush deletes before insert so unique keys are free within
        # this transaction (Postgres checks eagerly).
        session.flush()

        page_records = []
        for page_number, text in pages:
            clean = (text or "").replace("\x00", "")
            page_records.append(
                DocumentPage(
                    document_id=document_id,
                    page_number=page_number,
                    text=clean,
                    char_count=len(clean),
                )
            )

        session.add_all(page_records)
        document.ingest_status = "parsed"
        session.commit()

        empty_pages = sum(1 for _, text in pages if not text)

        return {
            "document_id": document_id,
            "page_count": len(pages),
            "total_chars": sum(len(text) for _, text in pages),
            "empty_pages": empty_pages,
            "page_errors": page_errors,
            "duration_ms": duration_ms,
            "ingest_status": document.ingest_status,
        }

    except Exception:
        session.rollback()
        raise
