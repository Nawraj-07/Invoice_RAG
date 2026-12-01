"""P0: firm-chat conversation ownership — offline, no OpenAI credits."""

from __future__ import annotations

import uuid
from unittest.mock import MagicMock, patch

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.chat.memory import load_persisted_history, persist_turn
from app.document_intelligence.access import require_conversation_access
from app.document_intelligence.auth import AuthUser, get_db
from app.main import app


def _mock_conversation(*, user_id: int):
    conv = MagicMock()
    conv.user_id = user_id
    return conv


def _message_row(*, role: str, content: str, id_: int = 1):
    row = MagicMock()
    row.id = id_
    row.role = role
    row.content = content
    return row


def _query_chain(rows: list):
    q = MagicMock()
    q.filter.return_value = q
    q.order_by.return_value = q
    q.limit.return_value = q
    q.all.return_value = rows
    return q


ANSWER_STUB = {
    "answer": "stub answer",
    "grounded": False,
    "model": "mock",
    "sources": [],
    "web_sources": [],
    "answer_type": "conversational",
    "answer_source": "conversational",
    "route": "conversational",
    "confidence": "high",
    "warnings": [],
    "hit_count": 0,
    "hits": [],
    "usage": {},
    "latency_ms": 1,
    "retrieval_skipped": True,
}


# --- Memory layer (defense in depth) -----------------------------------------


def test_owner_can_load_own_conversation():
    cid = uuid.uuid4()
    session = MagicMock()
    session.get.return_value = _mock_conversation(user_id=10)
    session.query.return_value = _query_chain(
        [_message_row(role="user", content="prior Q", id_=2)]
    )

    out = load_persisted_history(session, cid, user_id=10)
    assert out == [{"role": "user", "content": "prior Q"}]
    session.query.assert_called_once()


def test_user_b_cannot_load_user_a_conversation():
    cid = uuid.uuid4()
    session = MagicMock()
    session.get.return_value = _mock_conversation(user_id=1)

    with pytest.raises(HTTPException) as exc:
        load_persisted_history(session, cid, user_id=2)
    assert exc.value.status_code == 403
    session.query.assert_not_called()


def test_user_b_cannot_append_to_user_a_conversation(monkeypatch):
    monkeypatch.setattr(
        "app.chat.memory.settings.CONVERSATION_PERSIST_ENABLED", True
    )
    cid = uuid.uuid4()
    session = MagicMock()
    session.get.return_value = _mock_conversation(user_id=1)

    with pytest.raises(HTTPException) as exc:
        persist_turn(
            session,
            conversation_id=cid,
            role="user",
            content="attacker message",
            user_id=2,
        )
    assert exc.value.status_code == 403
    session.add.assert_not_called()
    session.commit.assert_not_called()


def test_invalid_conversation_id_returns_404_on_load():
    session = MagicMock()
    session.get.return_value = None
    with pytest.raises(HTTPException) as exc:
        load_persisted_history(session, uuid.uuid4(), user_id=1)
    assert exc.value.status_code == 404
    session.query.assert_not_called()


def test_invalid_conversation_id_returns_404_on_persist(monkeypatch):
    monkeypatch.setattr(
        "app.chat.memory.settings.CONVERSATION_PERSIST_ENABLED", True
    )
    session = MagicMock()
    session.get.return_value = None
    with pytest.raises(HTTPException) as exc:
        persist_turn(
            session,
            conversation_id=uuid.uuid4(),
            role="user",
            content="hello",
            user_id=1,
        )
    assert exc.value.status_code == 404
    session.add.assert_not_called()


def test_owner_can_persist_and_retrieve(monkeypatch):
    monkeypatch.setattr(
        "app.chat.memory.settings.CONVERSATION_PERSIST_ENABLED", True
    )
    cid = uuid.uuid4()
    session = MagicMock()
    session.get.return_value = _mock_conversation(user_id=7)

    persist_turn(
        session,
        conversation_id=cid,
        role="user",
        content="my question",
        user_id=7,
    )
    session.add.assert_called_once()
    session.commit.assert_called_once()

    # Query returns newest-first (id desc); load_persisted_history reverses to chrono.
    session.query.return_value = _query_chain(
        [
            _message_row(role="assistant", content="my answer", id_=2),
            _message_row(role="user", content="my question", id_=1),
        ]
    )
    history = load_persisted_history(session, cid, user_id=7)
    assert history[0]["content"] == "my question"
    assert history[1]["content"] == "my answer"


def test_di_require_conversation_access_unchanged():
    """Document Intelligence ownership helper semantics stay the same."""
    session = MagicMock()
    session.get.return_value = None
    with pytest.raises(HTTPException) as missing:
        require_conversation_access(session, user_id=1, conversation_id=uuid.uuid4())
    assert missing.value.status_code == 404

    session.get.return_value = _mock_conversation(user_id=5)
    with pytest.raises(HTTPException) as forbidden:
        require_conversation_access(session, user_id=9, conversation_id=uuid.uuid4())
    assert forbidden.value.status_code == 403

    owned = _mock_conversation(user_id=5)
    session.get.return_value = owned
    assert require_conversation_access(session, 5, uuid.uuid4()) is owned


# --- Firm /chat HTTP path ----------------------------------------------------


def _override_db(session: MagicMock):
    def fake_db():
        yield session

    app.dependency_overrides[get_db] = fake_db


def _clear_overrides():
    app.dependency_overrides.clear()


def test_missing_auth_cannot_access_persisted_history_when_auth_required(
    monkeypatch,
):
    monkeypatch.setattr("app.core.config.settings.AUTH_REQUIRED", True)
    monkeypatch.setattr("app.main.settings.AUTH_REQUIRED", True)
    monkeypatch.setattr("app.main.settings.CHAT_CACHE_ENABLED", False)
    monkeypatch.setattr("app.main.settings.PDF_CONVERSION_ENABLED", False)

    session = MagicMock()
    _override_db(session)
    try:
        client = TestClient(app)
        with patch("app.main.answer_question") as aq:
            aq.side_effect = AssertionError("must not answer before auth")
            res = client.post(
                "/chat",
                json={
                    "question": "follow up?",
                    "conversation_id": str(uuid.uuid4()),
                    "dry_run": False,
                },
            )
        assert res.status_code == 401
        session.query.assert_not_called()
    finally:
        _clear_overrides()


def test_user_b_chat_cannot_load_or_persist_user_a(monkeypatch):
    monkeypatch.setattr("app.core.config.settings.AUTH_REQUIRED", True)
    monkeypatch.setattr("app.main.settings.AUTH_REQUIRED", True)
    monkeypatch.setattr("app.main.settings.CHAT_CACHE_ENABLED", False)
    monkeypatch.setattr("app.main.settings.PDF_CONVERSION_ENABLED", False)
    monkeypatch.setattr(
        "app.chat.memory.settings.CONVERSATION_PERSIST_ENABLED", True
    )

    user_b = AuthUser(id=2, display_name="B", api_key_id=2)
    cid = uuid.uuid4()
    session = MagicMock()
    session.get.return_value = _mock_conversation(user_id=1)  # owned by A

    monkeypatch.setattr(
        "app.document_intelligence.auth.resolve_user_from_api_key",
        lambda session, raw: user_b,
    )
    _override_db(session)
    try:
        client = TestClient(app)
        with patch("app.main.answer_question") as aq:
            aq.side_effect = AssertionError("must not run for unauthorized memory")
            res = client.post(
                "/chat",
                headers={"Authorization": "Bearer cak_user_b"},
                json={
                    "question": "steal context?",
                    "conversation_id": str(cid),
                    "dry_run": False,
                },
            )
        assert res.status_code == 403
        session.add.assert_not_called()
    finally:
        _clear_overrides()


def test_owner_chat_loads_and_persists(monkeypatch):
    monkeypatch.setattr("app.core.config.settings.AUTH_REQUIRED", True)
    monkeypatch.setattr("app.main.settings.AUTH_REQUIRED", True)
    monkeypatch.setattr("app.main.settings.CHAT_CACHE_ENABLED", False)
    monkeypatch.setattr("app.main.settings.PDF_CONVERSION_ENABLED", False)
    monkeypatch.setattr(
        "app.chat.memory.settings.CONVERSATION_PERSIST_ENABLED", True
    )

    owner = AuthUser(id=42, display_name="Owner", api_key_id=42)
    cid = uuid.uuid4()
    session = MagicMock()
    session.get.return_value = _mock_conversation(user_id=42)
    session.query.return_value = _query_chain(
        [_message_row(role="user", content="Earlier GST question", id_=1)]
    )

    monkeypatch.setattr(
        "app.document_intelligence.auth.resolve_user_from_api_key",
        lambda session, raw: owner,
    )
    _override_db(session)
    try:
        client = TestClient(app)
        with patch("app.main.answer_question", return_value=dict(ANSWER_STUB)) as aq:
            res = client.post(
                "/chat",
                headers={"Authorization": "Bearer cak_owner"},
                json={
                    "question": "What about Rule 37?",
                    "conversation_id": str(cid),
                    "history": [],
                    "dry_run": False,
                },
            )
        assert res.status_code == 200, res.text
        # Merged history passed into orchestrate includes server prior turn.
        hist = aq.call_args.kwargs.get("history") or aq.call_args[1].get("history")
        if hist is None and aq.call_args.args:
            # positional: answer_question(question, limit=..., history=...)
            hist = aq.call_args.kwargs.get("history")
        assert hist is not None
        assert any("Earlier GST" in (m.get("content") or "") for m in hist)
        assert session.add.call_count >= 2  # user + assistant
    finally:
        _clear_overrides()


def test_stateless_firm_chat_without_conversation_id_still_works(monkeypatch):
    monkeypatch.setattr("app.core.config.settings.AUTH_REQUIRED", False)
    monkeypatch.setattr("app.main.settings.AUTH_REQUIRED", False)
    monkeypatch.setattr("app.main.settings.CHAT_CACHE_ENABLED", False)
    monkeypatch.setattr("app.main.settings.PDF_CONVERSION_ENABLED", False)

    session = MagicMock()
    _override_db(session)
    try:
        client = TestClient(app)
        with patch("app.main.answer_question", return_value=dict(ANSWER_STUB)) as aq:
            with patch("app.document_intelligence.auth.ensure_local_dev_user") as local:
                local.side_effect = AssertionError(
                    "stateless chat must not require local-dev identity"
                )
                res = client.post(
                    "/chat",
                    json={"question": "What is GST?", "dry_run": False},
                )
        assert res.status_code == 200, res.text
        assert res.json()["answer"] == "stub answer"
        aq.assert_called_once()
        session.add.assert_not_called()
    finally:
        _clear_overrides()


def test_auth_required_false_conversation_still_scoped_to_local_dev(monkeypatch):
    """AUTH_REQUIRED=false must bind memory to local-dev — not anonymous UUID access."""
    monkeypatch.setattr("app.core.config.settings.AUTH_REQUIRED", False)
    monkeypatch.setattr("app.main.settings.AUTH_REQUIRED", False)
    monkeypatch.setattr("app.main.settings.CHAT_CACHE_ENABLED", False)
    monkeypatch.setattr("app.main.settings.PDF_CONVERSION_ENABLED", False)

    local = AuthUser(id=99, display_name="Local Developer", api_key_id=99)
    cid = uuid.uuid4()
    session = MagicMock()
    # Conversation owned by someone else — must 403 even without AUTH_REQUIRED.
    session.get.return_value = _mock_conversation(user_id=1)

    monkeypatch.setattr(
        "app.document_intelligence.auth.ensure_local_dev_user",
        lambda session: local,
    )
    _override_db(session)
    try:
        client = TestClient(app)
        with patch("app.main.answer_question") as aq:
            aq.side_effect = AssertionError("must not answer")
            res = client.post(
                "/chat",
                json={
                    "question": "anon probe",
                    "conversation_id": str(cid),
                    "dry_run": False,
                },
            )
        assert res.status_code == 403
    finally:
        _clear_overrides()
