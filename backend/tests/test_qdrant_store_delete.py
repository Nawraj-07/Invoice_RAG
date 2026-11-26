"""Unit tests for document-scoped Qdrant point deletion."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest
from qdrant_client.models import FieldCondition, Filter, FilterSelector, MatchValue

from app.ingest import qdrant_store


def test_delete_points_for_document_uses_collection_filter_and_wait():
    client = MagicMock()

    with patch.object(
        qdrant_store.settings,
        "QDRANT_COLLECTION",
        "invoice_rag_chunks",
    ):
        qdrant_store.delete_points_for_document(client, document_id=1)

    client.delete.assert_called_once()
    kwargs = client.delete.call_args.kwargs

    assert kwargs["collection_name"] == "invoice_rag_chunks"
    assert kwargs["wait"] is True

    selector = kwargs["points_selector"]
    assert isinstance(selector, FilterSelector)
    assert isinstance(selector.filter, Filter)
    assert len(selector.filter.must) == 1

    condition = selector.filter.must[0]
    assert isinstance(condition, FieldCondition)
    assert condition.key == "document_id"
    assert isinstance(condition.match, MatchValue)
    assert condition.match.value == 1


def test_delete_points_for_document_targets_only_given_id():
    client = MagicMock()

    with patch.object(
        qdrant_store.settings,
        "QDRANT_COLLECTION",
        "invoice_rag_chunks",
    ):
        qdrant_store.delete_points_for_document(client, document_id=42)

    condition = client.delete.call_args.kwargs["points_selector"].filter.must[0]
    assert condition.match.value == 42
    assert condition.match.value != 1


def test_delete_points_refuses_legacy_rag_docs():
    client = MagicMock()

    with patch.object(qdrant_store.settings, "QDRANT_COLLECTION", "rag_docs"):
        with pytest.raises(ValueError, match="rag_docs"):
            qdrant_store.delete_points_for_document(client, document_id=1)

    client.delete.assert_not_called()
