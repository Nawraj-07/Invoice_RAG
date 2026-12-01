"""30-day retention: access-time expiry + scheduled cascade purge."""

from __future__ import annotations

import logging
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.document_intelligence.storage import delete_document_files
from app.ingest.qdrant_store import get_qdrant_client
from app.ingest.qdrant_uploads import delete_points_for_uploaded_document
from app.models.uploaded_document import (
    ConversationDocument,
    DocumentProcessingJob,
    UploadedDocument,
    UploadedDocumentChunk,
    UploadedDocumentPage,
)

logger = logging.getLogger(__name__)


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def cascade_delete_uploaded_document(session: Session, document_id: int) -> dict:
    """Remove file, pages, chunks, Qdrant points, jobs, and conversation links."""
    doc = session.get(UploadedDocument, document_id)
    if doc is None:
        return {"document_id": document_id, "deleted": False, "reason": "missing"}

    user_id = doc.owner_user_id
    try:
        client = get_qdrant_client()
        delete_points_for_uploaded_document(client, document_id)
    except Exception as exc:  # noqa: BLE001
        logger.warning("Qdrant purge failed for %s: %s", document_id, exc)

    delete_document_files(user_id, document_id)

    try:
        from app.models.conversion_job import ConversationMessageAttachment, ConversionJob

        session.query(ConversationMessageAttachment).filter(
            ConversationMessageAttachment.uploaded_document_id == document_id
        ).delete(synchronize_session=False)
        # Clear output FK then delete jobs that used this doc as source
        session.query(ConversionJob).filter(
            ConversionJob.output_document_id == document_id
        ).update({ConversionJob.output_document_id: None}, synchronize_session=False)
        session.query(ConversionJob).filter(
            ConversionJob.source_document_id == document_id
        ).delete(synchronize_session=False)
    except Exception as exc:  # noqa: BLE001
        logger.warning("Conversion cleanup failed for %s: %s", document_id, exc)

    session.query(ConversationDocument).filter(
        ConversationDocument.uploaded_document_id == document_id
    ).delete(synchronize_session=False)
    session.query(DocumentProcessingJob).filter(
        DocumentProcessingJob.uploaded_document_id == document_id
    ).delete(synchronize_session=False)
    session.query(UploadedDocumentChunk).filter(
        UploadedDocumentChunk.uploaded_document_id == document_id
    ).delete(synchronize_session=False)
    session.query(UploadedDocumentPage).filter(
        UploadedDocumentPage.uploaded_document_id == document_id
    ).delete(synchronize_session=False)
    session.delete(doc)
    session.commit()
    return {"document_id": document_id, "deleted": True}


def mark_expired_and_purge(session: Session, *, limit: int = 100) -> dict:
    now = utcnow()
    due = (
        session.query(UploadedDocument)
        .filter(
            UploadedDocument.expires_at <= now,
            UploadedDocument.status != "expired",
        )
        .limit(limit)
        .all()
    )
    # Also purge already-marked expired leftovers
    expired_marked = (
        session.query(UploadedDocument)
        .filter(UploadedDocument.status == "expired")
        .limit(limit)
        .all()
    )

    results = []
    for doc in due:
        doc.status = "expired"
        session.commit()
        results.append(cascade_delete_uploaded_document(session, doc.id))

    for doc in expired_marked:
        # re-fetch may be gone
        still = session.get(UploadedDocument, doc.id)
        if still is not None:
            results.append(cascade_delete_uploaded_document(session, still.id))

    return {"purged": len(results), "results": results}


def enforce_expiry_on_access(session: Session, doc: UploadedDocument) -> bool:
    """If expired, mark + enqueue conceptual purge. Returns True if expired."""
    expires = doc.expires_at
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=timezone.utc)
    if expires > utcnow() and doc.status != "expired":
        return False
    if doc.status != "expired":
        doc.status = "expired"
        session.commit()
    try:
        cascade_delete_uploaded_document(session, doc.id)
    except Exception as exc:  # noqa: BLE001
        logger.warning("Immediate purge failed for %s: %s", doc.id, exc)
    return True
