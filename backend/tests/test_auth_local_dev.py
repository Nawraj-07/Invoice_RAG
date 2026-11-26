"""Local-dev auth fallback when AUTH_REQUIRED is false."""

from __future__ import annotations

from unittest.mock import patch

from app.document_intelligence.auth import ensure_local_dev_user, require_user
from app.db import SessionLocal


def test_ensure_local_dev_user_is_stable():
    session = SessionLocal()
    try:
        a = ensure_local_dev_user(session)
        b = ensure_local_dev_user(session)
        assert a.id == b.id
        assert a.display_name == "Local Developer"
    finally:
        session.close()


def test_require_user_falls_back_when_auth_not_required():
    session = SessionLocal()
    try:
        with patch("app.document_intelligence.auth.settings.AUTH_REQUIRED", False):
            user = require_user(authorization=None, session=session)
            assert user.id > 0
            assert user.display_name == "Local Developer"
    finally:
        session.close()
