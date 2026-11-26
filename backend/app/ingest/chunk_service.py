from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.ingest.chunking import chunk_pages
from app.models.document import Document
from app.models.document_page import DocumentPage
from app.models.document_chunk import DocumentChunk


def chunk_document(document_id: int, session: Session) -> dict:
    document = session.get(Document, document_id)

    if document is None:
        raise ValueError(f"Document {document_id} not found.")

    if document.ingest_status not in {"parsed", "chunked"}:
        raise ValueError(
            f"Cannot chunk document with status: {document.ingest_status}"
        )

    pages = (
        session.query(DocumentPage)
        .filter(DocumentPage.document_id == document_id)
        .order_by(DocumentPage.page_number)
        .all()
    )

    if not pages:
        raise ValueError(
            f"No parsed pages found for document {document_id}."
        )

    page_data = [
        (page.page_number, page.text)
        for page in pages
    ]

    chunks = chunk_pages(page_data)

    if not chunks:
        # Likely scanned/image PDF — no OCR in this pipeline yet.
        document.ingest_status = "needs_ocr"
        session.commit()
        return {
            "document_id": document_id,
            "page_count": len(pages),
            "chunk_count": 0,
            "total_chars": 0,
            "ingest_status": document.ingest_status,
        }

    try:
        # Replace old chunks so repeated runs do not create duplicates.
        session.execute(
            delete(DocumentChunk).where(
                DocumentChunk.document_id == document_id
            )
        )
        # Flush delete before insert so unique (document_id, page, index)
        # is free within this transaction (Postgres checks eagerly).
        session.flush()

        chunk_records = [
            DocumentChunk(
                document_id=document_id,
                **chunk,
            )
            for chunk in chunks
        ]

        session.add_all(chunk_records)

        document.ingest_status = "chunked"

        session.commit()

        return {
            "document_id": document_id,
            "page_count": len(pages),
            "chunk_count": len(chunks),
            "total_chars": sum(
                chunk["char_count"] for chunk in chunks
            ),
            "ingest_status": document.ingest_status,
        }

    except Exception:
        session.rollback()
        raise