"""Exact query-embed cache and skip-re-embed guards (no quality regressions)."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from app.core.config import settings
from app.ingest import embed as embed_mod
from app.ingest.embed_service import embed_document


@pytest.fixture(autouse=True)
def _reset_embed_cache(monkeypatch):
    monkeypatch.setattr(settings, "QUERY_EMBED_CACHE_ENABLED", True)
    monkeypatch.setattr(settings, "QUERY_EMBED_CACHE_MAX_ENTRIES", 64)
    monkeypatch.setattr(settings, "OPENAI_API_KEY", "sk-test")
    monkeypatch.setattr(settings, "EMBEDDING_MODEL", "text-embedding-3-small")
    monkeypatch.setattr(settings, "EMBEDDING_DIMS", 3)
    embed_mod.clear_embed_cache()
    yield
    embed_mod.clear_embed_cache()


def test_exact_query_embed_cache_avoids_second_api_call():
    fake_vector = [0.1, 0.2, 0.3]
    create = MagicMock(
        return_value=SimpleNamespace(
            data=[SimpleNamespace(index=0, embedding=fake_vector)],
            usage=SimpleNamespace(total_tokens=7),
        )
    )
    client = SimpleNamespace(embeddings=SimpleNamespace(create=create))

    with patch.object(embed_mod, "get_openai_client", return_value=client):
        first = embed_mod.embed_texts(["same retrieval query"])
        second = embed_mod.embed_texts(["same retrieval query"])

    assert first == [fake_vector]
    assert second == [fake_vector]
    assert create.call_count == 1
    stats = embed_mod.embed_cache_stats()
    assert stats["hits"] == 1
    assert stats["misses"] == 1


def test_different_query_text_misses_cache():
    create = MagicMock(
        side_effect=[
            SimpleNamespace(
                data=[SimpleNamespace(index=0, embedding=[1.0, 0.0, 0.0])],
                usage=SimpleNamespace(total_tokens=3),
            ),
            SimpleNamespace(
                data=[SimpleNamespace(index=0, embedding=[0.0, 1.0, 0.0])],
                usage=SimpleNamespace(total_tokens=4),
            ),
        ]
    )
    client = SimpleNamespace(embeddings=SimpleNamespace(create=create))

    with patch.object(embed_mod, "get_openai_client", return_value=client):
        a = embed_mod.embed_texts(["query a"])
        b = embed_mod.embed_texts(["query b"])

    assert a != b
    assert create.call_count == 2


def test_embed_document_skips_when_already_complete(monkeypatch):
    monkeypatch.setattr(settings, "QDRANT_COLLECTION", "invoice_rag_chunks")
    monkeypatch.setattr(settings, "EMBEDDING_MODEL", "text-embedding-3-small")
    monkeypatch.setattr(settings, "EMBEDDING_DIMS", 1536)

    document = SimpleNamespace(
        id=9,
        relative_path="x.pdf",
        ingest_status="embedded",
        doc_type="guidance_note",
    )
    chunk = SimpleNamespace(
        id=101,
        page_number=1,
        chunk_index=0,
        text="hello",
        char_count=5,
    )
    session = MagicMock()
    session.get.return_value = document
    session.query.return_value.filter.return_value.order_by.return_value.all.return_value = [
        chunk
    ]

    points = [
        {
            "id": 101,
            "payload": {
                "document_id": 9,
                "embedding_model": "text-embedding-3-small",
                "embedding_dims": 1536,
            },
        }
    ]

    with (
        patch("app.ingest.embed_service.get_qdrant_client", return_value=MagicMock()),
        patch("app.ingest.embed_service.ensure_collection"),
        patch(
            "app.ingest.embed_service.list_points_for_document",
            return_value=points,
        ),
        patch("app.ingest.embed_service.embed_texts") as embed_texts,
    ):
        result = embed_document(9, session, force=False)

    assert result["skipped"] is True
    assert result["reason"] == "already_embedded_complete"
    embed_texts.assert_not_called()


def test_embed_document_force_reembeds(monkeypatch):
    monkeypatch.setattr(settings, "QDRANT_COLLECTION", "invoice_rag_chunks")
    monkeypatch.setattr(settings, "EMBEDDING_MODEL", "text-embedding-3-small")
    monkeypatch.setattr(settings, "EMBEDDING_DIMS", 3)

    document = SimpleNamespace(
        id=9,
        relative_path="x.pdf",
        ingest_status="embedded",
        doc_type="guidance_note",
    )
    chunk = SimpleNamespace(
        id=101,
        page_number=1,
        chunk_index=0,
        text="hello",
        char_count=5,
    )
    session = MagicMock()
    session.get.return_value = document
    session.query.return_value.filter.return_value.order_by.return_value.all.return_value = [
        chunk
    ]

    with (
        patch("app.ingest.embed_service.get_qdrant_client", return_value=MagicMock()),
        patch("app.ingest.embed_service.ensure_collection"),
        patch(
            "app.ingest.embed_service.list_points_for_document",
            return_value=[{"id": 101, "payload": {}}],
        ),
        patch(
            "app.ingest.embed_service.embed_texts",
            return_value=[[0.1, 0.2, 0.3]],
        ) as embed_texts,
        patch("app.ingest.embed_service.delete_points_for_document"),
        patch("app.ingest.embed_service.upsert_chunk_points"),
    ):
        result = embed_document(9, session, force=True)

    assert result.get("skipped") is False
    embed_texts.assert_called_once()
