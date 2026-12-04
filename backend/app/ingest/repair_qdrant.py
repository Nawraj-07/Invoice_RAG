"""Controlled per-document Qdrant consistency repair (dry-run by default).

Compares PostgreSQL ``document_chunks`` to Qdrant ``invoice_rag_chunks`` (historical collection name for CA_AGENT) for
explicit document IDs only. Execution reuses ``embed_document`` (embed first,
then delete-by-document, then upsert). Never touches legacy ``rag_docs``.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Callable

from sqlalchemy.orm import Session

from app.core.config import settings
from app.ingest.embed_service import embed_document
from app.ingest.qdrant_store import (
    get_qdrant_client,
    list_points_for_document,
)
from app.models.document import Document
from app.models.document_chunk import DocumentChunk


REQUIRED_PAYLOAD_KEYS = (
    "document_id",
    "chunk_id",
    "page_number",
    "chunk_index",
    "relative_path",
    "text",
    "char_count",
)


@dataclass
class DocumentRepairReport:
    document_id: int
    relative_path: str | None = None
    postgres_status: str | None = None
    postgres_chunk_count: int = 0
    qdrant_point_count: int = 0
    missing_chunk_ids: list[int] = field(default_factory=list)
    orphan_point_ids: list[int] = field(default_factory=list)
    payload_issues: list[str] = field(default_factory=list)
    planned_action: str = "none"
    executed: bool = False
    success: bool = False
    error: str | None = None
    verification: dict | None = None

    def to_dict(self) -> dict:
        return asdict(self)


def _load_chunks(session: Session, document_id: int) -> list[DocumentChunk]:
    return (
        session.query(DocumentChunk)
        .filter(DocumentChunk.document_id == document_id)
        .order_by(DocumentChunk.page_number, DocumentChunk.chunk_index)
        .all()
    )


def inspect_document(
    session: Session,
    document_id: int,
    *,
    qdrant_lister: Callable[[int], list[dict]] | None = None,
) -> DocumentRepairReport:
    """Build a dry-run report for one document without writing."""
    document = session.get(Document, document_id)
    if document is None:
        raise ValueError(f"Document {document_id} not found.")

    if settings.QDRANT_COLLECTION == "rag_docs":
        raise ValueError("Refusing to access the legacy rag_docs collection.")

    chunks = _load_chunks(session, document_id)
    chunk_ids = {int(chunk.id) for chunk in chunks}

    if qdrant_lister is None:
        client = get_qdrant_client()
        points = list_points_for_document(client, document_id)
    else:
        points = qdrant_lister(document_id)

    point_ids = {int(point["id"]) for point in points}
    missing = sorted(chunk_ids - point_ids)
    orphans = sorted(point_ids - chunk_ids)

    payload_issues: list[str] = []
    for point in points:
        payload = point.get("payload") or {}
        for key in REQUIRED_PAYLOAD_KEYS:
            if key not in payload:
                payload_issues.append(
                    f"point {point['id']} missing payload key '{key}'"
                )
        payload_doc = payload.get("document_id")
        payload_chunk = payload.get("chunk_id")
        if payload_doc is not None and int(payload_doc) != document_id:
            payload_issues.append(
                f"point {point['id']} payload document_id={payload_doc} "
                f"!= {document_id}"
            )
        if payload_chunk is not None and int(payload_chunk) != int(point["id"]):
            payload_issues.append(
                f"point {point['id']} payload chunk_id={payload_chunk} "
                f"!= point id"
            )

    if not chunks:
        planned = "reject_no_chunks"
    elif missing or orphans or payload_issues or (
        document.ingest_status != "embedded"
    ):
        planned = "re_embed_via_embed_document"
    else:
        planned = "already_consistent"

    return DocumentRepairReport(
        document_id=document_id,
        relative_path=document.relative_path,
        postgres_status=document.ingest_status,
        postgres_chunk_count=len(chunks),
        qdrant_point_count=len(points),
        missing_chunk_ids=missing,
        orphan_point_ids=orphans,
        payload_issues=payload_issues,
        planned_action=planned,
    )


def verify_document_consistency(
    session: Session,
    document_id: int,
    *,
    qdrant_lister: Callable[[int], list[dict]] | None = None,
) -> dict:
    """Post-repair checks; raises ValueError on failure."""
    report = inspect_document(
        session,
        document_id,
        qdrant_lister=qdrant_lister,
    )
    document = session.get(Document, document_id)
    failures: list[str] = []

    if report.postgres_chunk_count == 0:
        failures.append("document has no PostgreSQL chunks")
    if report.qdrant_point_count != report.postgres_chunk_count:
        failures.append(
            f"qdrant_point_count={report.qdrant_point_count} != "
            f"postgres_chunk_count={report.postgres_chunk_count}"
        )
    if report.missing_chunk_ids:
        failures.append(
            f"missing chunk ids: {report.missing_chunk_ids[:20]}"
            + ("..." if len(report.missing_chunk_ids) > 20 else "")
        )
    if report.orphan_point_ids:
        failures.append(
            f"orphan point ids: {report.orphan_point_ids[:20]}"
            + ("..." if len(report.orphan_point_ids) > 20 else "")
        )
    if report.payload_issues:
        failures.append(
            f"payload issues: {report.payload_issues[:5]}"
            + ("..." if len(report.payload_issues) > 5 else "")
        )
    if document is not None and document.ingest_status != "embedded":
        failures.append(
            f"ingest_status is '{document.ingest_status}', expected 'embedded'"
        )

    result = {
        "ok": not failures,
        "failures": failures,
        "postgres_chunk_count": report.postgres_chunk_count,
        "qdrant_point_count": report.qdrant_point_count,
    }
    if failures:
        raise ValueError(
            f"Verification failed for document {document_id}: "
            + "; ".join(failures)
        )
    return result


def repair_document(
    session: Session,
    document_id: int,
    *,
    execute: bool,
    embed_fn: Callable[[int, Session], dict] | None = None,
    qdrant_lister: Callable[[int], list[dict]] | None = None,
) -> DocumentRepairReport:
    """Inspect one document; optionally re-embed and verify.

    Dry-run (``execute=False``) never calls embed or mutates Qdrant/Postgres
    status beyond the read-only inspect path.
    """
    report = inspect_document(
        session,
        document_id,
        qdrant_lister=qdrant_lister,
    )

    if report.planned_action == "reject_no_chunks":
        report.error = (
            f"Document {document_id} has no PostgreSQL chunks; "
            "refusing repair."
        )
        report.success = False
        return report

    if report.planned_action == "already_consistent":
        report.success = True
        report.verification = {
            "ok": True,
            "failures": [],
            "postgres_chunk_count": report.postgres_chunk_count,
            "qdrant_point_count": report.qdrant_point_count,
        }
        return report

    if not execute:
        report.success = True
        report.executed = False
        return report

    # Status must be chunked or embedded for embed_document.
    document = session.get(Document, document_id)
    if document is None:
        report.error = f"Document {document_id} not found."
        report.success = False
        return report

    if document.ingest_status not in {"chunked", "embedded"}:
        report.error = (
            f"Cannot repair document with status "
            f"'{document.ingest_status}'."
        )
        report.success = False
        return report

    try:
        # Always re-embed on explicit repair (do not skip complete docs).
        if embed_fn is None:
            embed_document(document_id, session, force=True)
        else:
            # Test doubles may only accept (document_id, session).
            try:
                embed_fn(document_id, session, force=True)
            except TypeError:
                embed_fn(document_id, session)
        report.executed = True
    except Exception as exc:  # noqa: BLE001 - surface and stop this doc
        session.rollback()
        report.executed = False
        report.success = False
        report.error = f"embed_document failed: {exc}"
        return report

    try:
        report.verification = verify_document_consistency(
            session,
            document_id,
            qdrant_lister=qdrant_lister,
        )
        # Refresh counts after successful repair.
        post = inspect_document(
            session,
            document_id,
            qdrant_lister=qdrant_lister,
        )
        report.postgres_status = post.postgres_status
        report.postgres_chunk_count = post.postgres_chunk_count
        report.qdrant_point_count = post.qdrant_point_count
        report.missing_chunk_ids = post.missing_chunk_ids
        report.orphan_point_ids = post.orphan_point_ids
        report.payload_issues = post.payload_issues
        report.success = True
    except ValueError as exc:
        report.success = False
        report.error = str(exc)
        report.verification = {
            "ok": False,
            "failures": [str(exc)],
        }

    return report


def repair_documents(
    session: Session,
    document_ids: list[int],
    *,
    execute: bool,
    embed_fn: Callable[[int, Session], dict] | None = None,
    qdrant_lister: Callable[[int], list[dict]] | None = None,
) -> list[DocumentRepairReport]:
    """Process only the explicit ID list, one document at a time.

    Stops further documents after the first executed repair that fails
    verification or embed (does not continue blindly).
    """
    if not document_ids:
        raise ValueError(
            "document_ids must be a non-empty explicit list; "
            "refusing to select documents automatically."
        )

    # Deduplicate while preserving order.
    seen: set[int] = set()
    ordered: list[int] = []
    for doc_id in document_ids:
        if doc_id in seen:
            continue
        seen.add(doc_id)
        ordered.append(doc_id)

    reports: list[DocumentRepairReport] = []
    for doc_id in ordered:
        try:
            report = repair_document(
                session,
                doc_id,
                execute=execute,
                embed_fn=embed_fn,
                qdrant_lister=qdrant_lister,
            )
        except Exception as exc:  # noqa: BLE001
            session.rollback()
            report = DocumentRepairReport(
                document_id=doc_id,
                planned_action="error",
                success=False,
                error=str(exc),
            )
        reports.append(report)

        if execute and report.executed and not report.success:
            break
        if execute and report.error and report.planned_action not in {
            "already_consistent",
            "reject_no_chunks",
        }:
            # Embed failure — stop so the operator can review.
            if report.executed is False and report.error.startswith(
                "embed_document failed"
            ):
                break

    return reports
