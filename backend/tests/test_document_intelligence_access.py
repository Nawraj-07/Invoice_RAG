"""Access-control and expiry gate tests (in-memory SQLite-style via mocks)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from fastapi import HTTPException

from app.document_intelligence.access import is_expired, require_document_access


def test_is_expired_true():
    doc = SimpleNamespace(
        expires_at=datetime.now(timezone.utc) - timedelta(days=1),
        status="ready",
    )
    assert is_expired(doc) is True


def test_is_expired_false():
    doc = SimpleNamespace(
        expires_at=datetime.now(timezone.utc) + timedelta(days=10),
        status="ready",
    )
    assert is_expired(doc) is False


def test_require_document_access_owner():
    session = MagicMock()
    doc = SimpleNamespace(
        id=1,
        owner_user_id=7,
        scope="chat",
        client_id=None,
        status="ready",
        expires_at=datetime.now(timezone.utc) + timedelta(days=5),
    )
    session.get.return_value = doc
    out = require_document_access(session, 7, 1)
    assert out is doc


def test_require_document_access_forbidden():
    session = MagicMock()
    doc = SimpleNamespace(
        id=1,
        owner_user_id=7,
        scope="chat",
        client_id=None,
        status="ready",
        expires_at=datetime.now(timezone.utc) + timedelta(days=5),
    )
    session.get.return_value = doc
    with pytest.raises(HTTPException) as exc:
        require_document_access(session, 99, 1)
    assert exc.value.status_code == 403


def test_require_document_access_expired():
    session = MagicMock()
    doc = SimpleNamespace(
        id=1,
        owner_user_id=7,
        scope="chat",
        client_id=None,
        status="ready",
        expires_at=datetime.now(timezone.utc) - timedelta(hours=1),
    )
    session.get.return_value = doc
    with pytest.raises(HTTPException) as exc:
        require_document_access(session, 7, 1)
    assert exc.value.status_code == 410
