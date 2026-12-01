"""Qdrant helpers for CA_AGENT chunk vectors.

Creates/validates only ``settings.QDRANT_COLLECTION``. Never touches legacy
``rag_docs`` or ``D:\\data\\qdrant_db``.
"""

from __future__ import annotations

from qdrant_client import QdrantClient
from qdrant_client.models import (
    Distance,
    FieldCondition,
    Filter,
    FilterSelector,
    MatchValue,
    PointStruct,
    VectorParams,
)

from app.core.config import settings

_qdrant_client: QdrantClient | None = None
_qdrant_url: str | None = None


def get_qdrant_client() -> QdrantClient:
    """Return a shared client pointed at ``settings.QDRANT_URL``."""
    global _qdrant_client, _qdrant_url
    if _qdrant_client is None or _qdrant_url != settings.QDRANT_URL:
        _qdrant_client = QdrantClient(url=settings.QDRANT_URL)
        _qdrant_url = settings.QDRANT_URL
    return _qdrant_client


def reset_qdrant_client() -> None:
    """Test helper to clear the singleton."""
    global _qdrant_client, _qdrant_url
    _qdrant_client = None
    _qdrant_url = None


def ensure_collection(client: QdrantClient) -> None:
    """Create the target collection or verify size/distance match.

    Missing collection → create with ``EMBEDDING_DIMS`` and Cosine.
    Existing collection → require size == ``EMBEDDING_DIMS`` (1536) and Cosine.
    Never reads or writes the legacy ``rag_docs`` collection.
    """
    if settings.QDRANT_COLLECTION == "rag_docs":
        raise ValueError("Refusing to access the legacy rag_docs collection.")

    name = settings.QDRANT_COLLECTION

    if not client.collection_exists(collection_name=name):
        client.create_collection(
            collection_name=name,
            vectors_config=VectorParams(
                size=settings.EMBEDDING_DIMS,
                distance=Distance.COSINE,
            ),
        )
        return

    info = client.get_collection(collection_name=name)
    vectors = info.config.params.vectors

    if not isinstance(vectors, VectorParams):
        raise ValueError(
            f"Collection '{name}' uses named/complex vectors; "
            f"expected a single unnamed VectorParams config."
        )

    if vectors.size != settings.EMBEDDING_DIMS:
        raise ValueError(
            f"Collection '{name}' has vector size {vectors.size}, "
            f"expected {settings.EMBEDDING_DIMS}. "
            "Do not reuse a mismatched collection (including legacy rag_docs)."
        )

    if vectors.distance != Distance.COSINE:
        raise ValueError(
            f"Collection '{name}' uses distance {vectors.distance}, "
            f"expected {Distance.COSINE}."
        )


def delete_points_for_document(
    client: QdrantClient,
    document_id: int,
) -> None:
    """Delete Qdrant points whose payload ``document_id`` matches.

    Only affects ``settings.QDRANT_COLLECTION``. Never touches ``rag_docs``.
    Other documents' points are left unchanged.
    """
    if settings.QDRANT_COLLECTION == "rag_docs":
        raise ValueError("Refusing to access the legacy rag_docs collection.")

    client.delete(
        collection_name=settings.QDRANT_COLLECTION,
        points_selector=FilterSelector(
            filter=Filter(
                must=[
                    FieldCondition(
                        key="document_id",
                        match=MatchValue(value=document_id),
                    )
                ]
            )
        ),
        wait=True,
    )


# Qdrant default JSON body limit is 32 MiB; keep batches well under that.
_UPSERT_BATCH_SIZE = 64


def list_points_for_document(
    client: QdrantClient,
    document_id: int,
) -> list[dict]:
    """Return point id + payload fields for one ``document_id`` (read-only).

    Scrolls ``settings.QDRANT_COLLECTION`` only. Never touches ``rag_docs``.
    Each item is ``{"id": int, "payload": dict}``.
    """
    if settings.QDRANT_COLLECTION == "rag_docs":
        raise ValueError("Refusing to access the legacy rag_docs collection.")

    point_filter = Filter(
        must=[
            FieldCondition(
                key="document_id",
                match=MatchValue(value=document_id),
            )
        ]
    )
    results: list[dict] = []
    next_offset = None

    while True:
        points, next_offset = client.scroll(
            collection_name=settings.QDRANT_COLLECTION,
            scroll_filter=point_filter,
            limit=256,
            offset=next_offset,
            with_payload=True,
            with_vectors=False,
        )
        for point in points:
            results.append(
                {
                    "id": int(point.id),
                    "payload": dict(point.payload or {}),
                }
            )
        if next_offset is None:
            break

    return results


def upsert_chunk_points(
    client: QdrantClient,
    points: list[PointStruct],
) -> None:
    """Upsert chunk points into ``settings.QDRANT_COLLECTION`` (wait=True).

    Upserts in batches so large documents do not exceed Qdrant's JSON
    payload limit (~32 MiB).
    """
    if settings.QDRANT_COLLECTION == "rag_docs":
        raise ValueError("Refusing to access the legacy rag_docs collection.")

    if not points:
        return

    for start in range(0, len(points), _UPSERT_BATCH_SIZE):
        batch = points[start : start + _UPSERT_BATCH_SIZE]
        client.upsert(
            collection_name=settings.QDRANT_COLLECTION,
            points=batch,
            wait=True,
        )
