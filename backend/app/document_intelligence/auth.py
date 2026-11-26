"""API-key authentication for Document Intelligence tenancy."""

from __future__ import annotations

import hashlib
import secrets
from dataclasses import dataclass

from fastapi import Depends, Header, HTTPException
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db import SessionLocal
from app.models.user import ApiKey, User


@dataclass(frozen=True)
class AuthUser:
    id: int
    display_name: str
    api_key_id: int


def hash_api_key(raw_key: str) -> str:
    return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()


def generate_api_key() -> str:
    return f"cak_{secrets.token_urlsafe(32)}"


def get_db() -> Session:
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


def _extract_bearer(authorization: str | None) -> str | None:
    if not authorization:
        return None
    parts = authorization.strip().split(None, 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        return None
    return parts[1].strip() or None


def resolve_user_from_api_key(session: Session, raw_key: str) -> AuthUser:
    key_hash = hash_api_key(raw_key)
    row = (
        session.query(ApiKey, User)
        .join(User, User.id == ApiKey.user_id)
        .filter(ApiKey.key_hash == key_hash, ApiKey.revoked_at.is_(None))
        .first()
    )
    if row is None:
        raise HTTPException(status_code=401, detail="Invalid or revoked API key.")
    api_key, user = row
    if not user.is_active:
        raise HTTPException(status_code=401, detail="User is inactive.")
    return AuthUser(id=user.id, display_name=user.display_name, api_key_id=api_key.id)


_LOCAL_DEV_DISPLAY_NAME = "Local Developer"


def ensure_local_dev_user(session: Session) -> AuthUser:
    """Stable local user for AUTH_REQUIRED=false (Compose / desktop testing).

    Does not weaken production: only used when AUTH_REQUIRED is False and no
    Bearer key is provided. Ownership isolation still applies to this user.
    """
    user = (
        session.query(User)
        .filter(User.display_name == _LOCAL_DEV_DISPLAY_NAME)
        .first()
    )
    if user is None:
        user = User(display_name=_LOCAL_DEV_DISPLAY_NAME, is_active=True)
        session.add(user)
        session.flush()
        raw = generate_api_key()
        session.add(
            ApiKey(
                user_id=user.id,
                label="local-dev",
                key_prefix=raw[:12],
                key_hash=hash_api_key(raw),
            )
        )
        session.commit()
        session.refresh(user)

    api_key = (
        session.query(ApiKey)
        .filter(ApiKey.user_id == user.id, ApiKey.revoked_at.is_(None))
        .order_by(ApiKey.id.asc())
        .first()
    )
    if api_key is None:
        raw = generate_api_key()
        api_key = ApiKey(
            user_id=user.id,
            label="local-dev",
            key_prefix=raw[:12],
            key_hash=hash_api_key(raw),
        )
        session.add(api_key)
        session.commit()
        session.refresh(api_key)

    if not user.is_active:
        raise HTTPException(status_code=401, detail="User is inactive.")
    return AuthUser(id=user.id, display_name=user.display_name, api_key_id=api_key.id)


def require_user(
    authorization: str | None = Header(default=None),
    session: Session = Depends(get_db),
) -> AuthUser:
    raw = _extract_bearer(authorization)
    if raw:
        return resolve_user_from_api_key(session, raw)
    if settings.AUTH_REQUIRED:
        raise HTTPException(
            status_code=401,
            detail="Authorization Bearer API key required.",
        )
    return ensure_local_dev_user(session)


def optional_user(
    authorization: str | None = Header(default=None),
    session: Session = Depends(get_db),
) -> AuthUser | None:
    raw = _extract_bearer(authorization)
    if not raw:
        if settings.AUTH_REQUIRED:
            raise HTTPException(
                status_code=401,
                detail="Authorization Bearer API key required.",
            )
        return None
    return resolve_user_from_api_key(session, raw)


def require_bootstrap_token(
    x_bootstrap_token: str | None = Header(default=None, alias="X-Bootstrap-Token"),
) -> str:
    """Validate bootstrap header only (does not consume). Returns header value."""
    from app.document_intelligence.bootstrap import verify_bootstrap_token_header

    verify_bootstrap_token_header(x_bootstrap_token)
    return x_bootstrap_token or ""
