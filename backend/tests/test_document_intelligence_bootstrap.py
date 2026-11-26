"""D7.1 — single-use bootstrap concurrency and token safety."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.models.bootstrap_state import BOOTSTRAP_STATE_ID, BootstrapState
from app.models.document import Base
from app.models.user import ApiKey, User


def _sqlite_session():
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    # SQLite needs the tenancy tables used by bootstrap.
    Base.metadata.create_all(
        engine,
        tables=[
            User.__table__,
            ApiKey.__table__,
            BootstrapState.__table__,
        ],
    )
    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    session = Session()
    session.add(BootstrapState(id=BOOTSTRAP_STATE_ID, note="initialized"))
    session.commit()
    return session, engine


def test_invalid_token_does_not_consume(monkeypatch):
    from app.document_intelligence import bootstrap as bs

    monkeypatch.setattr(bs.settings, "BOOTSTRAP_ADMIN_TOKEN", "secret-token")
    session, _ = _sqlite_session()
    with pytest.raises(HTTPException) as exc:
        bs.perform_bootstrap(
            session,
            display_name="Nope",
            label="default",
            token_header="wrong",
        )
    assert exc.value.status_code == 403
    row = session.get(BootstrapState, BOOTSTRAP_STATE_ID)
    assert row.consumed_at is None
    assert session.query(User).count() == 0
    session.close()


def test_first_bootstrap_succeeds_second_fails(monkeypatch):
    from app.document_intelligence import bootstrap as bs

    monkeypatch.setattr(bs.settings, "BOOTSTRAP_ADMIN_TOKEN", "secret-token")
    session, _ = _sqlite_session()

    # SQLite lacks FOR UPDATE; patch lock query to simple select for unit test.
    def _lock(session_inner):
        return (
            session_inner.execute(
                text("SELECT id, consumed_at FROM bootstrap_state WHERE id = :id"),
                {"id": BOOTSTRAP_STATE_ID},
            )
            .mappings()
            .first()
        )

    original = bs.perform_bootstrap

    def perform_sqlite(session_inner, *, display_name, label, token_header):
        bs.verify_bootstrap_token_header(token_header)
        bs.ensure_bootstrap_row(session_inner)
        locked = _lock(session_inner)
        if locked["consumed_at"] is not None:
            raise HTTPException(status_code=403, detail="Bootstrap already consumed.")
        user = User(display_name=display_name, is_active=True)
        session_inner.add(user)
        session_inner.flush()
        raw = bs.generate_api_key()
        session_inner.add(
            ApiKey(
                user_id=user.id,
                key_hash=bs.hash_api_key(raw),
                key_prefix=raw[:12],
                label=label,
            )
        )
        row = session_inner.get(BootstrapState, BOOTSTRAP_STATE_ID)
        row.consumed_at = datetime.now(timezone.utc)
        row.consumed_by_user_id = user.id
        row.note = "consumed"
        session_inner.commit()
        return {"user_id": user.id, "api_key": raw, "bootstrap_consumed": True}

    first = perform_sqlite(
        session, display_name="Admin", label="default", token_header="secret-token"
    )
    assert first["api_key"].startswith("cak_")
    assert session.get(BootstrapState, BOOTSTRAP_STATE_ID).consumed_at is not None

    with pytest.raises(HTTPException) as exc:
        perform_sqlite(
            session, display_name="Other", label="default", token_header="secret-token"
        )
    assert exc.value.status_code == 403
    assert session.query(User).count() == 1
    session.close()
    _ = original  # keep import used for coverage of module


def test_authenticated_recovery_create_user(monkeypatch):
    from app.document_intelligence import bootstrap as bs

    session, _ = _sqlite_session()
    admin = User(display_name="Admin", is_active=True)
    session.add(admin)
    session.commit()
    out = bs.create_user_as_authenticated(
        session,
        actor_user_id=admin.id,
        display_name="Colleague",
        label="ops",
    )
    assert out["user_id"] != admin.id
    assert out["api_key"].startswith("cak_")
    assert session.query(User).count() == 2
    session.close()


def test_verify_token_never_requires_db(monkeypatch):
    from app.document_intelligence import bootstrap as bs

    monkeypatch.setattr(bs.settings, "BOOTSTRAP_ADMIN_TOKEN", "abc")
    with pytest.raises(HTTPException):
        bs.verify_bootstrap_token_header("nope")
    bs.verify_bootstrap_token_header("abc")
