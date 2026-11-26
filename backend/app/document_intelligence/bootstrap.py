"""Single-use, concurrency-safe bootstrap registration."""

from __future__ import annotations

import logging
import secrets

from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import settings
from app.document_intelligence.auth import generate_api_key, hash_api_key
from app.models.bootstrap_state import BOOTSTRAP_STATE_ID, BootstrapState
from app.models.user import ApiKey, User

logger = logging.getLogger(__name__)


def ensure_bootstrap_row(session: Session) -> BootstrapState:
    row = session.get(BootstrapState, BOOTSTRAP_STATE_ID)
    if row is not None:
        return row
    session.execute(
        text(
            """
            INSERT INTO bootstrap_state (id, consumed_at, note)
            VALUES (:id, NULL, 'initialized')
            ON CONFLICT (id) DO NOTHING
            """
        ),
        {"id": BOOTSTRAP_STATE_ID},
    )
    session.flush()
    row = session.get(BootstrapState, BOOTSTRAP_STATE_ID)
    if row is None:
        raise HTTPException(status_code=500, detail="Bootstrap state unavailable.")
    return row


def verify_bootstrap_token_header(raw_header: str | None) -> None:
    """Validate token without consuming. Never logs the token."""
    expected = (settings.BOOTSTRAP_ADMIN_TOKEN or "").strip()
    if not expected:
        raise HTTPException(
            status_code=503,
            detail="Bootstrap disabled: set BOOTSTRAP_ADMIN_TOKEN.",
        )
    if not raw_header or not secrets.compare_digest(raw_header.strip(), expected):
        raise HTTPException(status_code=403, detail="Invalid bootstrap token.")


def bootstrap_is_consumed(session: Session) -> bool:
    row = ensure_bootstrap_row(session)
    return row.consumed_at is not None


def perform_bootstrap(
    session: Session,
    *,
    display_name: str,
    label: str,
    token_header: str | None,
) -> dict:
    """Atomically create the first admin user and consume bootstrap.

    Invalid tokens fail before lock/consume. Concurrent callers: only one wins.
    """
    # Reject bad tokens first — must not consume on failure.
    verify_bootstrap_token_header(token_header)

    # Lock singleton row for the transaction (concurrency-safe).
    ensure_bootstrap_row(session)
    locked = session.execute(
        text(
            """
            SELECT id, consumed_at
            FROM bootstrap_state
            WHERE id = :id
            FOR UPDATE
            """
        ),
        {"id": BOOTSTRAP_STATE_ID},
    ).mappings().first()
    if locked is None:
        raise HTTPException(status_code=500, detail="Bootstrap state unavailable.")
    if locked["consumed_at"] is not None:
        raise HTTPException(
            status_code=403,
            detail="Bootstrap already consumed. Use an existing API key.",
        )

    user = User(display_name=display_name, is_active=True)
    session.add(user)
    session.flush()
    raw = generate_api_key()
    session.add(
        ApiKey(
            user_id=user.id,
            key_hash=hash_api_key(raw),
            key_prefix=raw[:12],
            label=label,
        )
    )
    session.execute(
        text(
            """
            UPDATE bootstrap_state
            SET consumed_at = NOW(),
                consumed_by_user_id = :uid,
                note = 'consumed',
                updated_at = NOW()
            WHERE id = :id
              AND consumed_at IS NULL
            """
        ),
        {"uid": user.id, "id": BOOTSTRAP_STATE_ID},
    )
    session.commit()
    logger.info("Bootstrap completed for user_id=%s", user.id)
    return {
        "user_id": user.id,
        "display_name": user.display_name,
        "api_key": raw,
        "note": "Store the API key now; it will not be shown again. Bootstrap is now disabled.",
        "bootstrap_consumed": True,
    }


def create_user_as_authenticated(
    session: Session,
    *,
    actor_user_id: int,
    display_name: str,
    label: str,
) -> dict:
    """Recovery path: existing authenticated user creates another user + API key."""
    actor = session.get(User, actor_user_id)
    if actor is None or not actor.is_active:
        raise HTTPException(status_code=403, detail="Not authorised.")
    user = User(display_name=display_name, is_active=True)
    session.add(user)
    session.flush()
    raw = generate_api_key()
    session.add(
        ApiKey(
            user_id=user.id,
            key_hash=hash_api_key(raw),
            key_prefix=raw[:12],
            label=label,
        )
    )
    session.commit()
    logger.info(
        "User created by actor_user_id=%s new_user_id=%s",
        actor_user_id,
        user.id,
    )
    return {
        "user_id": user.id,
        "display_name": user.display_name,
        "api_key": raw,
        "note": "Store the API key now; it will not be shown again.",
        "created_by_user_id": actor_user_id,
    }
