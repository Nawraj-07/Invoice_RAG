"""Hybrid retrieval against ca_agent_uploads with mandatory ownership filters."""

from __future__ import annotations

from qdrant_client.models import Filter, SearchParams

from app.core.config import settings
from app.db import SessionLocal
from app.ingest.embed import embed_texts
from app.ingest.qdrant_store import get_qdrant_client
from app.ingest.qdrant_uploads import ensure_upload_collection, ownership_filter, upload_collection_name
from app.models.uploaded_document import UploadedDocumentChunk


def _fts_upload_chunks(
    query: str,
    document_ids: list[int],
    *,
    limit: int,
) -> list[dict]:
    if not document_ids:
        return []
    session = SessionLocal()
    try:
        sql = """
            SELECT id, uploaded_document_id, page_number, chunk_index, text, char_count,
                   ts_rank(search_tsv, plainto_tsquery('english', :q)) AS rank
            FROM uploaded_document_chunks
            WHERE uploaded_document_id = ANY(:ids)
              AND search_tsv @@ plainto_tsquery('english', :q)
            ORDER BY rank DESC
            LIMIT :lim
        """
        try:
            rows = session.execute(
                __import__("sqlalchemy").text(sql),
                {"q": query, "ids": document_ids, "lim": limit},
            ).mappings().all()
        except Exception:
            # FTS column may be missing before Alembic d70_003
            rows = (
                session.query(UploadedDocumentChunk)
                .filter(UploadedDocumentChunk.uploaded_document_id.in_(document_ids))
                .limit(limit)
                .all()
            )
            return [
                {
                    "chunk_id": r.id,
                    "uploaded_document_id": r.uploaded_document_id,
                    "page_number": r.page_number,
                    "chunk_index": r.chunk_index,
                    "text": r.text,
                    "score": 0.0,
                    "source": "lexical_fallback",
                }
                for r in rows
                if query.lower() in (r.text or "").lower()
            ]
        return [
            {
                "chunk_id": row["id"],
                "uploaded_document_id": row["uploaded_document_id"],
                "page_number": row["page_number"],
                "chunk_index": row["chunk_index"],
                "text": row["text"],
                "score": float(row["rank"] or 0),
                "source": "fts",
            }
            for row in rows
        ]
    finally:
        session.close()


def _rrf(rank_lists: list[list[dict]], *, k: int = 60) -> list[dict]:
    scores: dict[int, float] = {}
    payload: dict[int, dict] = {}
    for ranked in rank_lists:
        for rank, item in enumerate(ranked, start=1):
            cid = int(item["chunk_id"])
            scores[cid] = scores.get(cid, 0.0) + 1.0 / (k + rank)
            payload[cid] = item
    ordered = sorted(scores.items(), key=lambda x: x[1], reverse=True)
    out = []
    for cid, score in ordered:
        item = dict(payload[cid])
        item["score"] = score
        item["source"] = "rrf"
        out.append(item)
    return out


def search_upload_chunks(
    query: str,
    *,
    document_ids: list[int],
    owner_user_id: int,
    limit: int = 6,
    client_id: int | None = None,
    conversation_id: str | None = None,
) -> list[dict]:
    """Retrieve upload chunks. Always filters by corpus=upload and document_ids."""
    if not query.strip() or not document_ids:
        return []

    client = get_qdrant_client()
    collection = ensure_upload_collection(client)
    assert collection == upload_collection_name()
    assert collection != settings.QDRANT_COLLECTION

    qfilter: Filter = ownership_filter(
        owner_user_id=None,  # document_ids already ACL-checked by caller
        client_id=client_id,
        conversation_id=conversation_id,
        uploaded_document_ids=document_ids,
    )

    vector = embed_texts([query.strip()])[0]
    dense = client.search(
        collection_name=collection,
        query_vector=vector,
        query_filter=qfilter,
        limit=max(limit * 5, 20),
        with_payload=True,
        search_params=SearchParams(hnsw_ef=64),
    )
    dense_hits = []
    for hit in dense:
        payload = hit.payload or {}
        dense_hits.append(
            {
                "chunk_id": int(payload.get("chunk_id") or hit.id),
                "uploaded_document_id": int(payload.get("uploaded_document_id")),
                "page_number": int(payload.get("page_number") or 0),
                "chunk_index": int(payload.get("chunk_index") or 0),
                "text": str(payload.get("text") or ""),
                "filename": str(payload.get("filename") or ""),
                "score": float(hit.score or 0),
                "source": "dense",
            }
        )

    fts_hits = _fts_upload_chunks(query, document_ids, limit=max(limit * 5, 20))
    # Attach filenames from dense map when possible
    fname = {h["chunk_id"]: h.get("filename") for h in dense_hits if h.get("filename")}
    for h in fts_hits:
        h["filename"] = fname.get(h["chunk_id"], "")

    if settings.HYBRID_RRF_ENABLED and fts_hits:
        fused = _rrf([dense_hits, fts_hits], k=settings.HYBRID_RRF_K)
    else:
        fused = dense_hits or fts_hits

    # Enrich filename from payload/DB if missing
    for item in fused[:limit]:
        if not item.get("filename"):
            item["filename"] = _filename_for_chunk(item["chunk_id"])
    return fused[:limit]


def _filename_for_chunk(chunk_id: int) -> str:
    session = SessionLocal()
    try:
        from app.models.uploaded_document import UploadedDocument

        row = (
            session.query(UploadedDocument.original_filename)
            .join(
                UploadedDocumentChunk,
                UploadedDocumentChunk.uploaded_document_id == UploadedDocument.id,
            )
            .filter(UploadedDocumentChunk.id == chunk_id)
            .first()
        )
        return row[0] if row else ""
    finally:
        session.close()
