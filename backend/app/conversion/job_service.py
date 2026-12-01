"""Create / run / serialize conversion jobs using Postgres + private storage."""

from __future__ import annotations

import hashlib
import json
import logging
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy.orm import Session

from app.conversion.service import convert_pdf_to_excel
from app.core.config import settings
from app.document_intelligence.malware import scan_file
from app.document_intelligence.storage import (
    resolve_stored_path,
    safe_filename,
    store_upload,
)
from app.models.conversion_job import ConversationMessageAttachment, ConversionJob
from app.models.uploaded_document import ConversationDocument, UploadedDocument

logger = logging.getLogger(__name__)

ACTIVE_STATUSES = {
    "queued",
    "inspecting",
    "extracting",
    "reconstructing",
    "validating",
    "generating",
}


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def default_idempotency_key(source_document_id: int) -> str:
    return f"convert:{source_document_id}:default"


def _validation_summary(job: ConversionJob) -> dict | None:
    """Parse stored validation_report_json for UI — never invent values."""
    raw = job.validation_report_json
    if not raw:
        return None
    try:
        data = json.loads(raw)
    except (TypeError, ValueError, json.JSONDecodeError):
        return None
    if not isinstance(data, dict):
        return None
    quality = data.get("quality") if isinstance(data.get("quality"), dict) else {}
    dimensions = data.get("dimensions") if isinstance(data.get("dimensions"), dict) else {}
    recon = quality.get("narration_reconstruction") if isinstance(quality, dict) else {}
    if not isinstance(recon, dict):
        recon = {}
    return {
        "status": data.get("status"),
        "warnings": data.get("warnings") if isinstance(data.get("warnings"), list) else [],
        "checks": data.get("checks") if isinstance(data.get("checks"), list) else [],
        "transaction_count": data.get("transaction_count"),
        "debit_count": data.get("debit_count"),
        "credit_count": data.get("credit_count"),
        "total_debits": data.get("total_debits"),
        "total_credits": data.get("total_credits"),
        "financial_status": data.get("financial_status"),
        "source_verification_status": data.get("source_verification_status"),
        "reconstruction_status": data.get("reconstruction_status"),
        "normalization_confidence_status": data.get("normalization_confidence_status"),
        "manual_review_required": data.get("manual_review_required"),
        "warning_count": len(data.get("warnings") or [])
        if isinstance(data.get("warnings"), list)
        else 0,
        "narration_review_count": recon.get("needs_review"),
        "narration_reconstruction_count": recon.get("changes"),
        "dimensions": dimensions or None,
    }


def serialize_job(job: ConversionJob, session: Session | None = None) -> dict:
    output = None
    source_filename = None
    if session is not None:
        if job.output_document_id:
            out_doc = session.get(UploadedDocument, job.output_document_id)
            if out_doc is not None:
                output = {
                    "document_id": out_doc.id,
                    "filename": out_doc.original_filename,
                    "mime_type": out_doc.mime_type,
                    "size_bytes": out_doc.size_bytes,
                    "download_path": f"/documents/{out_doc.id}/download",
                }
        src = session.get(UploadedDocument, job.source_document_id)
        if src is not None:
            source_filename = src.original_filename
    return {
        "id": job.id,
        "status": job.status,
        "current_stage": job.current_stage,
        "progress_percent": job.progress_percent,
        "source_document_id": job.source_document_id,
        "source_filename": source_filename,
        "output_document_id": job.output_document_id,
        "conversation_id": str(job.conversation_id) if job.conversation_id else None,
        "validation_status": job.validation_status,
        "validation_summary": _validation_summary(job),
        "error_code": job.error_code,
        "error_message": job.error_message,
        "page_count": job.page_count,
        "text_pages": job.text_pages,
        "scanned_pages": job.scanned_pages,
        "retry_count": job.retry_count,
        "celery_task_id": job.celery_task_id,
        "output": output,
        "created_at": job.created_at.isoformat() if job.created_at else None,
        "started_at": job.started_at.isoformat() if job.started_at else None,
        "finished_at": job.finished_at.isoformat() if job.finished_at else None,
        "expires_at": job.expires_at.isoformat() if job.expires_at else None,
    }


def list_conversion_jobs_for_owner(
    session: Session,
    *,
    owner_user_id: int,
    limit: int = 50,
) -> list[ConversionJob]:
    lim = max(1, min(int(limit), 100))
    return (
        session.query(ConversionJob)
        .filter(ConversionJob.owner_user_id == owner_user_id)
        .order_by(ConversionJob.created_at.desc())
        .limit(lim)
        .all()
    )


def find_job_by_idempotency(
    session: Session,
    *,
    owner_user_id: int,
    idempotency_key: str,
) -> ConversionJob | None:
    return (
        session.query(ConversionJob)
        .filter(
            ConversionJob.owner_user_id == owner_user_id,
            ConversionJob.idempotency_key == idempotency_key,
        )
        .order_by(ConversionJob.id.desc())
        .first()
    )


def create_conversion_job(
    session: Session,
    *,
    owner_user_id: int,
    source_document: UploadedDocument,
    conversation_id: uuid.UUID | None = None,
    client_id: int | None = None,
    idempotency_key: str | None = None,
    client_message_key: str | None = None,
) -> tuple[ConversionJob, bool]:
    """Return (job, created_new). Reuses active/completed jobs; resets failed ones."""
    key = idempotency_key or default_idempotency_key(source_document.id)
    existing = find_job_by_idempotency(
        session,
        owner_user_id=owner_user_id,
        idempotency_key=key,
    )
    if existing is not None:
        if existing.status in ACTIVE_STATUSES or existing.status in {
            "completed",
            "needs_review",
        }:
            return existing, False
        # Re-queue failed/cancelled job with same idempotency key.
        existing.status = "queued"
        existing.current_stage = "queued"
        existing.progress_percent = 0
        existing.retry_count = (existing.retry_count or 0) + 1
        existing.error_code = None
        existing.error_message = None
        existing.output_document_id = None
        existing.celery_task_id = None
        existing.started_at = None
        existing.finished_at = None
        existing.cancelled_at = None
        existing.conversation_id = conversation_id or existing.conversation_id
        existing.client_message_key = client_message_key or existing.client_message_key
        existing.expires_at = utcnow() + timedelta(days=settings.CONVERSION_RETENTION_DAYS)
        session.flush()
        return existing, True

    job = ConversionJob(
        owner_user_id=owner_user_id,
        client_id=client_id if client_id is not None else source_document.client_id,
        conversation_id=conversation_id,
        source_document_id=source_document.id,
        idempotency_key=key,
        status="queued",
        current_stage="queued",
        progress_percent=0,
        client_message_key=client_message_key,
        expires_at=utcnow() + timedelta(days=settings.CONVERSION_RETENTION_DAYS),
    )
    session.add(job)
    session.flush()
    return job, True


def enqueue_conversion_job(session: Session, job: ConversionJob) -> ConversionJob:
    from app.tasks import convert_pdf_to_excel_task

    async_result = convert_pdf_to_excel_task.delay(job.id)
    job.celery_task_id = async_result.id
    session.commit()
    return job


def run_conversion_job(session: Session, job_id: int) -> dict:
    job = session.get(ConversionJob, job_id)
    if job is None:
        raise ValueError(f"Conversion job {job_id} not found.")
    if job.status == "cancelled":
        return serialize_job(job, session)
    if job.status in {"completed", "needs_review"} and job.output_document_id:
        return serialize_job(job, session)

    source = session.get(UploadedDocument, job.source_document_id)
    if source is None:
        job.status = "failed"
        job.error_code = "missing_source"
        job.error_message = "Source document missing."
        job.finished_at = utcnow()
        session.commit()
        return serialize_job(job, session)

    path = resolve_stored_path(source.stored_path)
    clean, scan_error = scan_file(path)
    if not clean:
        job.status = "failed"
        job.error_code = "malware"
        job.error_message = scan_error or "Malware scan failed"
        job.finished_at = utcnow()
        session.commit()
        return serialize_job(job, session)

    job.status = "inspecting"
    job.current_stage = "inspecting"
    job.progress_percent = 5
    job.started_at = job.started_at or utcnow()
    session.commit()

    def progress(stage: str, pct: int) -> None:
        # Refresh job for cancel flag
        session.refresh(job)
        if job.status == "cancelled":
            return
        job.current_stage = stage
        job.status = stage if stage in ACTIVE_STATUSES else job.status
        if stage in {"completed", "needs_review", "failed"}:
            job.status = stage
        elif stage in ACTIVE_STATUSES:
            job.status = stage
        job.progress_percent = max(0, min(100, pct))
        session.commit()

    def cancel_check() -> bool:
        session.refresh(job)
        return job.status == "cancelled"

    result = convert_pdf_to_excel(
        path,
        source_filename=source.original_filename,
        progress=progress,
        cancel_check=cancel_check,
    )

    session.refresh(job)
    if job.status == "cancelled":
        job.finished_at = utcnow()
        session.commit()
        return serialize_job(job, session)

    job.page_count = result.page_count
    job.text_pages = result.text_pages
    job.scanned_pages = result.scanned_pages
    job.validation_status = result.report.status
    job.validation_report_json = result.report.to_json()

    if result.status in {"failed", "cancelled"} or not result.workbook_bytes:
        job.status = "failed" if result.status != "cancelled" else "cancelled"
        job.current_stage = job.status
        job.progress_percent = 100
        job.error_code = result.error_code
        job.error_message = result.error_message
        job.finished_at = utcnow()
        session.commit()
        return serialize_job(job, session)

    checksum = hashlib.sha256(result.workbook_bytes).hexdigest()
    out_name = _output_filename(source.original_filename)
    out_doc = UploadedDocument(
        owner_user_id=job.owner_user_id,
        client_id=job.client_id,
        scope=source.scope,
        processing_mode="conversion",
        original_filename=out_name,
        stored_path="",
        mime_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        size_bytes=len(result.workbook_bytes),
        page_count=None,
        content_hash=checksum,
        classification="conversion_output",
        status="ready",
        expires_at=job.expires_at or (utcnow() + timedelta(days=settings.CONVERSION_RETENTION_DAYS)),
    )
    session.add(out_doc)
    session.flush()

    stored = store_upload(
        user_id=job.owner_user_id,
        document_id=out_doc.id,
        original_filename=out_name,
        data=result.workbook_bytes,
    )
    out_doc.stored_path = str(stored)

    if job.conversation_id is not None:
        exists = (
            session.query(ConversationDocument)
            .filter(
                ConversationDocument.conversation_id == job.conversation_id,
                ConversationDocument.uploaded_document_id == out_doc.id,
            )
            .first()
        )
        if exists is None:
            session.add(
                ConversationDocument(
                    conversation_id=job.conversation_id,
                    uploaded_document_id=out_doc.id,
                )
            )
        session.add(
            ConversationMessageAttachment(
                conversation_id=job.conversation_id,
                role="assistant",
                client_message_key=job.client_message_key,
                conversion_job_id=job.id,
                uploaded_document_id=out_doc.id,
                label=out_name,
            )
        )

    job.output_document_id = out_doc.id
    job.output_checksum = checksum
    job.status = result.status
    job.current_stage = result.status
    job.progress_percent = 100
    job.error_code = None
    job.error_message = None
    job.finished_at = utcnow()
    session.commit()
    return serialize_job(job, session)


def _output_filename(source_name: str) -> str:
    stem = Path(source_name).stem or "converted"
    safe = safe_filename(f"{stem}.xlsx")
    if not safe.lower().endswith(".xlsx"):
        safe = f"{safe}.xlsx"
    return safe


def mark_stuck_jobs(session: Session) -> dict:
    cutoff = utcnow() - timedelta(minutes=settings.CONVERSION_STUCK_MINUTES)
    rows = (
        session.query(ConversionJob)
        .filter(
            ConversionJob.status.in_(list(ACTIVE_STATUSES)),
            ConversionJob.updated_at < cutoff,
        )
        .all()
    )
    for job in rows:
        job.status = "failed"
        job.current_stage = "failed"
        job.error_code = "stuck"
        job.error_message = "Conversion job marked stuck by sweeper."
        job.finished_at = utcnow()
    session.commit()
    return {"marked": len(rows)}
