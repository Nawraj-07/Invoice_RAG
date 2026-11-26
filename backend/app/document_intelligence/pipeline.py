"""Async processing pipeline for uploaded documents."""

from __future__ import annotations

import hashlib
import logging
from datetime import datetime, timezone

from qdrant_client.models import PointStruct
from sqlalchemy.orm import Session

from app.core.config import settings
from app.document_intelligence.classify import classify_document
from app.document_intelligence.extract import extract_pages
from app.document_intelligence.malware import scan_file
from app.document_intelligence.storage import resolve_stored_path
from app.ingest.chunking import chunk_pages
from app.ingest.embed import embed_texts
from app.ingest.qdrant_store import get_qdrant_client
from app.ingest.qdrant_uploads import (
    delete_points_for_uploaded_document,
    ensure_upload_collection,
    upsert_upload_points,
)
from app.models.uploaded_document import (
    ConversationDocument,
    DocumentProcessingJob,
    UploadedDocument,
    UploadedDocumentChunk,
    UploadedDocumentPage,
)

logger = logging.getLogger(__name__)


def _set_job(
    session: Session,
    doc_id: int,
    stage: str,
    status: str,
    *,
    error: str | None = None,
    celery_task_id: str | None = None,
) -> DocumentProcessingJob:
    job = DocumentProcessingJob(
        uploaded_document_id=doc_id,
        stage=stage,
        status=status,
        attempts=1,
        error=error,
        celery_task_id=celery_task_id,
    )
    session.add(job)
    session.flush()
    return job


def process_uploaded_document(
    document_id: int,
    session: Session,
    *,
    celery_task_id: str | None = None,
) -> dict:
    doc = session.get(UploadedDocument, document_id)
    if doc is None:
        raise ValueError(f"Uploaded document {document_id} not found.")

    if doc.status == "expired":
        return {"document_id": document_id, "status": "expired"}

    doc.status = "validating"
    session.commit()
    _set_job(session, document_id, "validate", "running", celery_task_id=celery_task_id)
    session.commit()

    try:
        path = resolve_stored_path(doc.stored_path)
        clean, scan_error = scan_file(path)
        if not clean:
            doc.status = "failed"
            doc.error_message = scan_error or "Malware scan failed"
            _set_job(session, document_id, "validate", "failed", error=doc.error_message)
            session.commit()
            return {"document_id": document_id, "status": "failed", "error": doc.error_message}

        data = path.read_bytes()
        doc.content_hash = hashlib.sha256(data).hexdigest()
        doc.status = "processing"
        session.commit()
        _set_job(session, document_id, "extract", "running", celery_task_id=celery_task_id)
        session.commit()

        pages = extract_pages(path, doc.mime_type)
        doc.page_count = len(pages)

        # Replace pages
        session.query(UploadedDocumentPage).filter(
            UploadedDocumentPage.uploaded_document_id == document_id
        ).delete()
        sample_parts: list[str] = []
        for page in pages:
            session.add(
                UploadedDocumentPage(
                    uploaded_document_id=document_id,
                    page_number=page.page_number,
                    text=page.text or "",
                    char_count=page.char_count,
                    extra_json=None if not page.extra else __import__("json").dumps(page.extra),
                )
            )
            if page.text:
                sample_parts.append(page.text[:2000])
        doc.classification = classify_document(
            filename=doc.original_filename,
            sample_text="\n".join(sample_parts),
        )
        session.commit()

        _set_job(session, document_id, "chunk", "running", celery_task_id=celery_task_id)
        session.commit()

        page_tuples = [(p.page_number, p.text or "") for p in pages]
        chunk_records = chunk_pages(page_tuples)
        session.query(UploadedDocumentChunk).filter(
            UploadedDocumentChunk.uploaded_document_id == document_id
        ).delete()
        session.commit()

        # Images with little/no OCR still reach Ready via a synthetic marker chunk
        # so chat can answer with the vision path (not OCR-only).
        if not chunk_records:
            from pathlib import Path as _Path

            from app.document_intelligence.vision import IMAGE_EXTENSIONS, is_image_document

            ext = _Path(doc.original_filename or "").suffix.lower()
            if is_image_document(doc) or ext in IMAGE_EXTENSIONS:
                placeholder = (
                    f"[Image attachment: {doc.original_filename}. "
                    "Little or no OCR text extracted; content available via vision.]"
                )
                chunk_records = [
                    {
                        "page_number": 1,
                        "chunk_index": 0,
                        "text": placeholder,
                        "start_char": 0,
                        "end_char": len(placeholder),
                        "char_count": len(placeholder),
                    }
                ]

        chunk_rows: list[UploadedDocumentChunk] = []
        for rec in chunk_records:
            row = UploadedDocumentChunk(
                uploaded_document_id=document_id,
                page_number=rec["page_number"],
                chunk_index=rec["chunk_index"],
                text=rec["text"],
                char_count=rec["char_count"],
            )
            session.add(row)
            chunk_rows.append(row)
        session.flush()

        if not chunk_rows:
            doc.status = "failed"
            doc.error_message = "No extractable text (OCR may be required)."
            _set_job(session, document_id, "chunk", "failed", error=doc.error_message)
            session.commit()
            return {"document_id": document_id, "status": "failed", "error": doc.error_message}

        _set_job(session, document_id, "embed", "running", celery_task_id=celery_task_id)
        session.commit()

        vectors = embed_texts([c.text for c in chunk_rows])
        client = get_qdrant_client()
        ensure_upload_collection(client)
        delete_points_for_uploaded_document(client, document_id)

        conversation_id = None
        if doc.scope == "chat":
            link = (
                session.query(ConversationDocument)
                .filter(ConversationDocument.uploaded_document_id == document_id)
                .first()
            )
            if link is not None:
                conversation_id = str(link.conversation_id)

        points: list[PointStruct] = []
        for row, vector in zip(chunk_rows, vectors, strict=True):
            point_id = row.id
            row.qdrant_point_id = point_id
            points.append(
                PointStruct(
                    id=point_id,
                    vector=vector,
                    payload={
                        "corpus": "upload",
                        "uploaded_document_id": document_id,
                        "chunk_id": row.id,
                        "page_number": row.page_number,
                        "chunk_index": row.chunk_index,
                        "filename": doc.original_filename,
                        "scope": doc.scope,
                        "client_id": doc.client_id,
                        "conversation_id": conversation_id,
                        "owner_user_id": doc.owner_user_id,
                        "text": row.text,
                        "char_count": row.char_count,
                    },
                )
            )
        upsert_upload_points(client, points)

        doc.status = "ready"
        doc.error_message = None
        _set_job(session, document_id, "embed", "succeeded", celery_task_id=celery_task_id)
        session.commit()
        return {
            "document_id": document_id,
            "status": "ready",
            "pages": len(pages),
            "chunks": len(chunk_rows),
            "classification": doc.classification,
        }
    except Exception as exc:  # noqa: BLE001
        logger.exception("Processing failed for upload %s", document_id)
        session.rollback()
        doc = session.get(UploadedDocument, document_id)
        if doc is not None:
            doc.status = "failed"
            doc.error_message = str(exc)[:2000]
            session.add(
                DocumentProcessingJob(
                    uploaded_document_id=document_id,
                    stage="pipeline",
                    status="failed",
                    attempts=1,
                    error=doc.error_message,
                    celery_task_id=celery_task_id,
                )
            )
            session.commit()
        return {"document_id": document_id, "status": "failed", "error": str(exc)}
