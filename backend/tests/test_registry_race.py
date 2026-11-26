"""Tests for idempotent document registration under unique conflicts."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest
from sqlalchemy.exc import IntegrityError

from app.ingest.discover import DiscoveredFile
from app.ingest.registry import register_file
from app.models.document import Document


def _allow_file(path: str = "sample.pdf") -> DiscoveredFile:
    return DiscoveredFile(
        relative_path=path,
        size_bytes=100,
        extension=".pdf",
        classification="allow",
        content_hash="abc123",
        hash_skipped_reason=None,
    )


def test_register_file_returns_existing_without_insert():
    existing = Document(
        id=7,
        relative_path="sample.pdf",
        size_bytes=100,
        extension=".pdf",
        content_hash="abc123",
        hash_skipped_reason=None,
        ingest_status="embedded",
    )
    session = MagicMock()
    session.scalar.return_value = existing

    result = register_file(_allow_file(), session)

    assert result is existing
    assert result.ingest_status == "embedded"
    session.add.assert_not_called()
    session.commit.assert_not_called()


def test_register_file_rejects_non_allow():
    session = MagicMock()
    denied = DiscoveredFile(
        relative_path="x.zip",
        size_bytes=10,
        extension=".zip",
        classification="deny",
        content_hash=None,
        hash_skipped_reason=None,
    )
    with pytest.raises(ValueError, match="deny"):
        register_file(denied, session)


def test_register_file_handles_integrity_error_race():
    raced = Document(
        id=9,
        relative_path="sample.pdf",
        size_bytes=100,
        extension=".pdf",
        content_hash="abc123",
        hash_skipped_reason=None,
        ingest_status="discovered",
    )
    session = MagicMock()
    # First SELECT: miss; after IntegrityError + rollback: hit.
    session.scalar.side_effect = [None, raced]
    session.commit.side_effect = IntegrityError(
        "INSERT",
        {},
        Exception("duplicate key value violates unique constraint"),
    )

    result = register_file(_allow_file(), session)

    assert result is raced
    assert result.ingest_status == "discovered"
    session.rollback.assert_called()
    session.add.assert_called_once()
