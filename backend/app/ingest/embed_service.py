"""Embed one document's chunks and upsert them into Qdrant."""

from __future__ import annotations

from qdrant_client.models import PointStruct
from sqlalchemy.orm import Session

from app.core.config import settings
from app.ingest.embed import embed_texts
from app.ingest.qdrant_store import (
    delete_points_for_document,
    ensure_collection,
    get_qdrant_client,
    list_points_for_document,
    upsert_chunk_points,
)
from app.ingest.doc_type import classify_doc_type
from app.models.document import Document
from app.models.document_chunk import DocumentChunk


def _qdrant_complete_for_document(
    client,
    document_id: int,
    *,
    expected_chunk_count: int,
) -> bool:
    """True when Qdrant already has one point per chunk under current embed config."""
    if expected_chunk_count < 1:
        return False
    try:
        points = list_points_for_document(client, document_id)
    except Exception:
        return False
    if len(points) != expected_chunk_count:
        return False
    for point in points:
        payload = point.get("payload") or {}
        model = payload.get("embedding_model")
        dims = payload.get("embedding_dims")
        # Legacy points without model metadata: treat as compatible if count matches.
        if model is not None and str(model) != settings.EMBEDDING_MODEL:
            return False
        if dims is not None and int(dims) != int(settings.EMBEDDING_DIMS):
            return False
    return True


def embed_document(
    document_id: int,
    session: Session,
    *,
    force: bool = False,
) -> dict:
    """Embed chunks for ``document_id`` and upsert into Qdrant.

    When ``force`` is False and the document is already ``embedded`` with a
    complete Qdrant point set matching current model/dims, skips OpenAI.

    Embeds first, then deletes existing Qdrant points for this document
    and upserts replacements so re-chunked IDs do not leave orphans and
    an OpenAI failure does not wipe prior vectors.

    Limitation: delete-then-upsert is still not fully transactional; a
    crash between delete and upsert can briefly leave zero points.

    Updates ``ingest_status`` to ``embedded`` only after a successful upsert.
    Uses Compose Qdrant via ``settings.QDRANT_URL`` / ``QDRANT_COLLECTION``;
    never touches legacy ``rag_docs``.
    """
    document = session.get(Document, document_id)

    if document is None:
        raise ValueError(f"Document {document_id} not found.")

    if document.ingest_status not in {"chunked", "embedded"}:
        raise ValueError(
            f"Cannot embed document with status: {document.ingest_status}"
        )

    chunks = (
        session.query(DocumentChunk)
        .filter(DocumentChunk.document_id == document_id)
        .order_by(DocumentChunk.page_number, DocumentChunk.chunk_index)
        .all()
    )

    if not chunks:
        raise ValueError(
            f"No chunks found for document {document_id}."
        )

    client = get_qdrant_client()
    ensure_collection(client)

    if (
        not force
        and document.ingest_status == "embedded"
        and _qdrant_complete_for_document(
            client, document_id, expected_chunk_count=len(chunks)
        )
    ):
        return {
            "document_id": document_id,
            "chunk_count": len(chunks),
            "collection": settings.QDRANT_COLLECTION,
            "embedding_model": settings.EMBEDDING_MODEL,
            "ingest_status": document.ingest_status,
            "skipped": True,
            "reason": "already_embedded_complete",
        }

    # Embed before deleting old points so an OpenAI failure does not
    # leave this document with zero vectors (Assignment 10 window).
    vectors = embed_texts([chunk.text for chunk in chunks])

    if len(vectors) != len(chunks):
        raise ValueError(
            f"Expected {len(chunks)} embedding(s), "
            f"received {len(vectors)}."
        )

    doc_type = document.doc_type or classify_doc_type(document.relative_path)
    if document.doc_type != doc_type:
        document.doc_type = doc_type

    points = [
        PointStruct(
            id=chunk.id,
            vector=vector,
            payload={
                "document_id": document_id,
                "chunk_id": chunk.id,
                "page_number": chunk.page_number,
                "chunk_index": chunk.chunk_index,
                "relative_path": document.relative_path,
                "doc_type": doc_type,
                "text": chunk.text,
                "char_count": chunk.char_count,
                "embedding_model": settings.EMBEDDING_MODEL,
                "embedding_dims": settings.EMBEDDING_DIMS,
            },
        )
        for chunk, vector in zip(chunks, vectors, strict=True)
    ]

    delete_points_for_document(client, document_id)
    upsert_chunk_points(client, points)

    try:
        document.ingest_status = "embedded"
        session.commit()
    except Exception:
        session.rollback()
        raise

    return {
        "document_id": document_id,
        "chunk_count": len(chunks),
        "collection": settings.QDRANT_COLLECTION,
        "embedding_model": settings.EMBEDDING_MODEL,
        "ingest_status": document.ingest_status,
        "skipped": False,
    }
