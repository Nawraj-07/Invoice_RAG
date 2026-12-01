"""Celery tasks wrapping parse/chunk/embed and full document pipeline."""

from __future__ import annotations

from celery.utils.log import get_task_logger

from app.celery_app import celery_app
from app.db import SessionLocal
from app.ingest.parse_service import parse_document
from app.ingest.chunk_service import chunk_document
from app.ingest.embed_service import embed_document
from app.ingest.run_service import run_ingest_batch
# Ensure all ORM tables (incl. tenancy FKs) are registered for worker tasks.
import app.models  # noqa: F401

logger = get_task_logger(__name__)


@celery_app.task(
    name="ca_agent.parse_document",
    bind=True,
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_kwargs={"max_retries": 3},
)
def parse_document_task(self, document_id: int) -> dict:
    session = SessionLocal()
    try:
        return parse_document(document_id, session)
    finally:
        session.close()


@celery_app.task(
    name="ca_agent.chunk_document",
    bind=True,
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_kwargs={"max_retries": 3},
)
def chunk_document_task(self, document_id: int) -> dict:
    session = SessionLocal()
    try:
        return chunk_document(document_id, session)
    finally:
        session.close()


@celery_app.task(
    name="ca_agent.embed_document",
    bind=True,
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_kwargs={"max_retries": 3},
)
def embed_document_task(self, document_id: int) -> dict:
    session = SessionLocal()
    try:
        return embed_document(document_id, session)
    finally:
        session.close()


@celery_app.task(
    name="ca_agent.ingest_document_pipeline",
    bind=True,
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_kwargs={"max_retries": 2},
)
def ingest_document_pipeline_task(self, document_id: int) -> dict:
    """Run parse → chunk → embed for one document."""
    session = SessionLocal()
    try:
        parse_result = parse_document(document_id, session)
        chunk_result = chunk_document(document_id, session)
        embed_result = embed_document(document_id, session)
        return {
            "document_id": document_id,
            "parsed": parse_result,
            "chunked": chunk_result,
            "embedded": embed_result,
        }
    finally:
        session.close()


@celery_app.task(name="ca_agent.ingest_wave", bind=True)
def ingest_wave_task(
    self,
    limit: int,
    dry_run: bool = False,
    wave_name: str = "celery_wave",
) -> dict:
    """Discover and process up to ``limit`` hashed allowlisted PDFs."""
    session = SessionLocal()
    try:
        logger.info(
            "ingest_wave limit=%s dry_run=%s wave=%s",
            limit,
            dry_run,
            wave_name,
        )
        return run_ingest_batch(
            limit=limit,
            dry_run=dry_run,
            session=session,
            wave_name=wave_name,
        )
    finally:
        session.close()


@celery_app.task(
    name="ca_agent.process_uploaded_document",
    bind=True,
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_kwargs={"max_retries": 2},
    soft_time_limit=600,
    time_limit=720,
)
def process_uploaded_document_task(self, document_id: int) -> dict:
    """Validate → extract → chunk → embed into ca_agent_uploads."""
    from app.document_intelligence.pipeline import process_uploaded_document

    session = SessionLocal()
    try:
        logger.info("process_uploaded_document id=%s", document_id)
        return process_uploaded_document(
            document_id,
            session,
            celery_task_id=getattr(self.request, "id", None),
        )
    finally:
        session.close()


@celery_app.task(
    name="ca_agent.purge_expired_uploads",
    bind=True,
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_kwargs={"max_retries": 3},
)
def purge_expired_uploads_task(self) -> dict:
    """Hourly retention sweep for expired uploaded documents."""
    from app.document_intelligence.retention import mark_expired_and_purge

    session = SessionLocal()
    try:
        result = mark_expired_and_purge(session, limit=100)
        logger.info("purge_expired_uploads purged=%s", result.get("purged"))
        return result
    finally:
        session.close()


@celery_app.task(
    name="ca_agent.convert_pdf_to_excel",
    bind=True,
    autoretry_for=(ConnectionError, TimeoutError, OSError),
    retry_backoff=True,
    retry_kwargs={"max_retries": 2},
    soft_time_limit=600,
    time_limit=720,
)
def convert_pdf_to_excel_task(self, job_id: int) -> dict:
    """Local PDF→Excel conversion — must not call OpenAI or Qdrant."""
    from app.conversion.job_service import run_conversion_job

    session = SessionLocal()
    try:
        logger.info("convert_pdf_to_excel job_id=%s", job_id)
        return run_conversion_job(session, job_id)
    finally:
        session.close()


@celery_app.task(
    name="ca_agent.mark_stuck_conversions",
    bind=True,
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_kwargs={"max_retries": 2},
)
def mark_stuck_conversions_task(self) -> dict:
    from app.conversion.job_service import mark_stuck_jobs

    session = SessionLocal()
    try:
        result = mark_stuck_jobs(session)
        logger.info("mark_stuck_conversions marked=%s", result.get("marked"))
        return result
    finally:
        session.close()
