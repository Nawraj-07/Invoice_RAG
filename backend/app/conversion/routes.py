"""FastAPI routes for PDF-to-Excel conversion jobs."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.conversion.job_service import (
    create_conversion_job,
    enqueue_conversion_job,
    list_conversion_jobs_for_owner,
    serialize_job,
)
from app.core.config import settings
from app.document_intelligence.access import (
    require_conversation_access,
    require_document_access,
)
from app.document_intelligence.auth import AuthUser, get_db, require_user
from app.models.conversion_job import ConversationMessageAttachment, ConversionJob
from app.models.uploaded_document import UploadedDocument

router = APIRouter(tags=["conversion"])


class ConversionCreateRequest(BaseModel):
    document_id: int = Field(ge=1)
    conversation_id: uuid.UUID | None = None
    client_message_key: str | None = Field(default=None, max_length=64)
    idempotency_key: str | None = Field(default=None, max_length=128)


def _ensure_pdf(doc: UploadedDocument) -> None:
    name = (doc.original_filename or "").lower()
    mime = (doc.mime_type or "").lower()
    if not (name.endswith(".pdf") or mime == "application/pdf"):
        raise HTTPException(status_code=400, detail="Only PDF documents can be converted.")
    if doc.classification == "conversion_output":
        raise HTTPException(status_code=400, detail="Cannot convert an Excel conversion output.")


@router.post("/conversions")
def start_conversion(
    body: ConversionCreateRequest,
    user: AuthUser = Depends(require_user),
    session: Session = Depends(get_db),
    idempotency_key_header: str | None = Header(default=None, alias="Idempotency-Key"),
):
    if not settings.PDF_CONVERSION_ENABLED:
        raise HTTPException(status_code=503, detail="PDF conversion is disabled.")

    doc = require_document_access(
        session,
        user.id,
        body.document_id,
        conversation_id=body.conversation_id,
    )
    _ensure_pdf(doc)
    if body.conversation_id is not None:
        require_conversation_access(session, user.id, body.conversation_id)

    key = body.idempotency_key or idempotency_key_header
    job, created = create_conversion_job(
        session,
        owner_user_id=user.id,
        source_document=doc,
        conversation_id=body.conversation_id,
        client_id=doc.client_id,
        idempotency_key=key,
        client_message_key=body.client_message_key,
    )
    session.commit()
    if created or not job.celery_task_id:
        enqueue_conversion_job(session, job)
    return {
        "created": created,
        "job": serialize_job(job, session),
        "answer": "Your PDF conversion has started.",
        "route": "pdf_conversion",
    }


@router.get("/conversions")
def list_conversions(
    limit: int = 50,
    user: AuthUser = Depends(require_user),
    session: Session = Depends(get_db),
):
    """List conversion jobs for the authenticated owner only."""
    if not settings.PDF_CONVERSION_ENABLED:
        raise HTTPException(status_code=503, detail="PDF conversion is disabled.")
    jobs = list_conversion_jobs_for_owner(
        session, owner_user_id=user.id, limit=limit
    )
    return {"jobs": [serialize_job(job, session) for job in jobs]}


@router.get("/conversions/{job_id}")
def get_conversion(
    job_id: int,
    user: AuthUser = Depends(require_user),
    session: Session = Depends(get_db),
):
    job = session.get(ConversionJob, job_id)
    if job is None or job.owner_user_id != user.id:
        raise HTTPException(status_code=404, detail="Conversion job not found.")
    return serialize_job(job, session)


@router.post("/conversions/{job_id}/cancel")
def cancel_conversion(
    job_id: int,
    user: AuthUser = Depends(require_user),
    session: Session = Depends(get_db),
):
    from datetime import datetime, timezone

    job = session.get(ConversionJob, job_id)
    if job is None or job.owner_user_id != user.id:
        raise HTTPException(status_code=404, detail="Conversion job not found.")
    if job.status in {"completed", "needs_review", "failed", "cancelled"}:
        return serialize_job(job, session)
    job.status = "cancelled"
    job.current_stage = "cancelled"
    job.cancelled_at = datetime.now(timezone.utc)
    job.error_code = "cancelled"
    job.error_message = "Cancelled by user."
    session.commit()
    return serialize_job(job, session)


@router.get("/conversations/{conversation_id}/conversion_attachments")
def list_conversion_attachments(
    conversation_id: uuid.UUID,
    user: AuthUser = Depends(require_user),
    session: Session = Depends(get_db),
):
    require_conversation_access(session, user.id, conversation_id)
    rows = (
        session.query(ConversationMessageAttachment)
        .filter(ConversationMessageAttachment.conversation_id == conversation_id)
        .order_by(ConversationMessageAttachment.id.asc())
        .all()
    )
    items = []
    for row in rows:
        doc = (
            session.get(UploadedDocument, row.uploaded_document_id)
            if row.uploaded_document_id
            else None
        )
        items.append(
            {
                "id": row.id,
                "role": row.role,
                "client_message_key": row.client_message_key,
                "conversion_job_id": row.conversion_job_id,
                "uploaded_document_id": row.uploaded_document_id,
                "label": row.label or (doc.original_filename if doc else None),
                "filename": doc.original_filename if doc else None,
                "size_bytes": doc.size_bytes if doc else None,
                "mime_type": doc.mime_type if doc else None,
                "download_path": (
                    f"/documents/{doc.id}/download" if doc is not None else None
                ),
                "created_at": row.created_at.isoformat() if row.created_at else None,
            }
        )
    return {"attachments": items}
