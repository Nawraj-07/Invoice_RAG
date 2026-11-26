"""Regression: entity scroll failures must not crash search_chunks."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from app.ingest import retrieve as retrieve_mod


def test_entity_document_hits_skips_failed_scroll():
    client = MagicMock()
    # No matching docs → empty without scroll
    with patch.object(retrieve_mod, "SessionLocal") as session_factory:
        session = MagicMock()
        session_factory.return_value = session
        session.execute.return_value.all.return_value = []
        out = retrieve_mod._entity_document_hits(client, "no entities here")
        assert out == []
        client.scroll.assert_not_called()


def test_search_chunks_survives_entity_failure():
    point = SimpleNamespace(
        id=1,
        score=0.91,
        payload={
            "chunk_id": 1,
            "document_id": 1,
            "relative_path": "a.pdf",
            "page_number": 1,
            "chunk_index": 0,
            "text": "working capital equals current assets minus current liabilities",
            "doc_type": "other",
        },
    )
    client = MagicMock()
    client.search.return_value = [point]

    with (
        patch.object(retrieve_mod, "get_qdrant_client", return_value=client),
        patch.object(retrieve_mod, "embed_texts", return_value=[[0.1, 0.2, 0.3]]),
        patch.object(
            retrieve_mod,
            "_entity_document_hits",
            side_effect=RuntimeError("scroll boom"),
        ),
        patch.object(retrieve_mod.settings, "HYBRID_FTS_ENABLED", False),
        patch.object(retrieve_mod.settings, "RETRIEVAL_LEXICAL_RERANK_ENABLED", False),
        patch.object(retrieve_mod.settings, "QUERY_REWRITE_ENABLED", False),
    ):
        hits = retrieve_mod.search_chunks("working capital", limit=3)
        assert hits
        assert hits[0]["relative_path"] == "a.pdf"
