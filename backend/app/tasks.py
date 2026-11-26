"""Celery tasks wrapping parse/chunk/embed and full document pipeline."""

from __future__ import annotations

from celery.utils.log import get_task_logger

from app.celery_app import celery_app
from app.db import SessionLocal
from app.ingest.parse_service import parse_document
from app.ingest.chunk_service import chunk_document
from app.ingest.embed_service import embed_document
from app.ingest.run_service import run_ingest_batch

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
