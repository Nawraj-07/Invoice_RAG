"""Upload Qdrant isolation guards."""

from __future__ import annotations

import pytest

from app.core.config import settings
from app.ingest.qdrant_uploads import ownership_filter, upload_collection_name


def test_upload_collection_not_firm():
    name = upload_collection_name()
    assert name == "ca_agent_uploads"
    assert name != settings.QDRANT_COLLECTION
    assert name != "rag_docs"


def test_ownership_filter_requires_corpus_upload():
    f = ownership_filter(uploaded_document_ids=[1, 2])
    keys = [cond.key for cond in f.must]
    assert "corpus" in keys
    assert "uploaded_document_id" in keys


def test_upload_collection_refuses_firm_override(monkeypatch):
    monkeypatch.setattr(settings, "QDRANT_UPLOAD_COLLECTION", "invoice_rag_chunks")
    with pytest.raises(ValueError):
        upload_collection_name()
