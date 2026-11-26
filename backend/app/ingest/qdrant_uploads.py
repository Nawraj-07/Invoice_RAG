"""Qdrant helpers for the isolated upload collection ``ca_agent_uploads``."""

from __future__ import annotations

from qdrant_client import QdrantClient
from qdrant_client.models import (
    Distance,
    FieldCondition,
    Filter,
    FilterSelector,
    MatchAny,
    MatchValue,
    PayloadSchemaType,
    PointStruct,
    VectorParams,
)

from app.core.config import settings
from app.ingest.qdrant_store import get_qdrant_client

_UPSERT_BATCH_SIZE = 64

_INDEXED_FIELDS = (
    ("owner_user_id", PayloadSchemaType.INTEGER),
    ("client_id", PayloadSchemaType.INTEGER),
    ("conversation_id", PayloadSchemaType.KEYWORD),
    ("uploaded_document_id", PayloadSchemaType.INTEGER),
    ("scope", PayloadSchemaType.KEYWORD),
    ("corpus", PayloadSchemaType.KEYWORD),
)


def upload_collection_name() -> str:
    name = settings.QDRANT_UPLOAD_COLLECTION
    if not name or name in {"rag_docs", settings.QDRANT_COLLECTION}:
        raise ValueError(
            "QDRANT_UPLOAD_COLLECTION must be a dedicated collection "
            f"(got {name!r}); refusing firm/legacy collections."
        )
    return name


def ensure_upload_collection(client: QdrantClient | None = None) -> str:
    client = client or get_qdrant_client()
    name = upload_collection_name()
    if not client.collection_exists(collection_name=name):
        client.create_collection(
            collection_name=name,
            vectors_config=VectorParams(
                size=settings.EMBEDDING_DIMS,
                distance=Distance.COSINE,
            ),
        )
    else:
        info = client.get_collection(collection_name=name)
        vectors = info.config.params.vectors
        if not isinstance(vectors, VectorParams):
            raise ValueError(f"Upload collection '{name}' has unexpected vector config.")
        if vectors.size != settings.EMBEDDING_DIMS:
            raise ValueError(
                f"Upload collection '{name}' size {vectors.size} != {settings.EMBEDDING_DIMS}"
            )
        if vectors.distance != Distance.COSINE:
            raise ValueError(f"Upload collection '{name}' distance must be Cosine.")

    for field, schema in _INDEXED_FIELDS:
        try:
            client.create_payload_index(
                collection_name=name,
                field_name=field,
                field_schema=schema,
                wait=True,
            )
        except Exception:  # noqa: BLE001
            # Index may already exist
            pass
    return name


def upsert_upload_points(
    client: QdrantClient,
    points: list[PointStruct],
) -> None:
    name = ensure_upload_collection(client)
    if name == settings.QDRANT_COLLECTION:
        raise ValueError("Refusing to upsert uploads into firm collection.")
    if not points:
        return
    for start in range(0, len(points), _UPSERT_BATCH_SIZE):
        batch = points[start : start + _UPSERT_BATCH_SIZE]
        client.upsert(collection_name=name, points=batch, wait=True)


def delete_points_for_uploaded_document(
    client: QdrantClient,
    uploaded_document_id: int,
) -> None:
    name = upload_collection_name()
    if not client.collection_exists(collection_name=name):
        return
    client.delete(
        collection_name=name,
        points_selector=FilterSelector(
            filter=Filter(
                must=[
                    FieldCondition(
                        key="uploaded_document_id",
                        match=MatchValue(value=uploaded_document_id),
                    )
                ]
            )
        ),
        wait=True,
    )


def ownership_filter(
    *,
    owner_user_id: int | None = None,
    client_id: int | None = None,
    conversation_id: str | None = None,
    uploaded_document_ids: list[int] | None = None,
) -> Filter:
    """Mandatory isolation filter for upload retrieval."""
    must: list = [
        FieldCondition(key="corpus", match=MatchValue(value="upload")),
    ]
    if uploaded_document_ids is not None:
        if not uploaded_document_ids:
            # Match nothing
            must.append(
                FieldCondition(
                    key="uploaded_document_id",
                    match=MatchValue(value=-1),
                )
            )
        else:
            must.append(
                FieldCondition(
                    key="uploaded_document_id",
                    match=MatchAny(any=list(uploaded_document_ids)),
                )
            )
    if owner_user_id is not None:
        must.append(
            FieldCondition(
                key="owner_user_id",
                match=MatchValue(value=owner_user_id),
            )
        )
    if client_id is not None:
        must.append(
            FieldCondition(
                key="client_id",
                match=MatchValue(value=client_id),
            )
        )
    if conversation_id is not None:
        must.append(
            FieldCondition(
                key="conversation_id",
                match=MatchValue(value=str(conversation_id)),
            )
        )
    return Filter(must=must)
