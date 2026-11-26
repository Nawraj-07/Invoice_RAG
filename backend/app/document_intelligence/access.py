"""Ownership and workspace permission checks for uploaded documents."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.client import Client, ClientMember
from app.models.conversation import Conversation
from app.models.uploaded_document import ConversationDocument, UploadedDocument


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def user_can_access_client(session: Session, user_id: int, client_id: int) -> bool:
    client = session.get(Client, client_id)
    if client is None:
        return False
    if client.owner_user_id == user_id:
        return True
    member = (
        session.query(ClientMember)
        .filter(
            ClientMember.client_id == client_id,
            ClientMember.user_id == user_id,
        )
        .first()
    )
    return member is not None


def require_client_access(session: Session, user_id: int, client_id: int) -> Client:
    client = session.get(Client, client_id)
    if client is None:
        raise HTTPException(status_code=404, detail="Client not found.")
    if not user_can_access_client(session, user_id, client_id):
        raise HTTPException(status_code=403, detail="Not authorised for this client.")
    return client


def require_conversation_access(
    session: Session,
    user_id: int,
    conversation_id: uuid.UUID,
) -> Conversation:
    conv = session.get(Conversation, conversation_id)
    if conv is None:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    if conv.user_id != user_id:
        raise HTTPException(status_code=403, detail="Not authorised for this conversation.")
    return conv


def is_expired(doc: UploadedDocument, *, now: datetime | None = None) -> bool:
    now = now or utcnow()
    expires = doc.expires_at
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=timezone.utc)
    return expires <= now


def require_document_access(
    session: Session,
    user_id: int,
    document_id: int,
    *,
    conversation_id: uuid.UUID | None = None,
    allow_expired: bool = False,
) -> UploadedDocument:
    doc = session.get(UploadedDocument, document_id)
    if doc is None:
        raise HTTPException(status_code=404, detail="Document not found.")

    if not allow_expired and (is_expired(doc) or doc.status == "expired"):
        raise HTTPException(status_code=410, detail="Document has expired.")

    if doc.owner_user_id == user_id:
        if doc.scope == "chat" and conversation_id is not None:
            link = (
                session.query(ConversationDocument)
                .filter(
                    ConversationDocument.uploaded_document_id == doc.id,
                    ConversationDocument.conversation_id == conversation_id,
                )
                .first()
            )
            if link is None:
                # Owner may still manage; conversation filter is for retrieval scope.
                pass
        return doc

    if doc.scope == "client" and doc.client_id is not None:
        if user_can_access_client(session, user_id, doc.client_id):
            return doc

    raise HTTPException(status_code=403, detail="Not authorised for this document.")


def resolve_accessible_document_ids(
    session: Session,
    user_id: int,
    *,
    scope: str | None = None,
    client_id: int | None = None,
    conversation_id: uuid.UUID | None = None,
    document_ids: list[int] | None = None,
) -> list[int]:
    """Return non-expired uploaded document IDs the user may use in retrieval."""
    now = utcnow()
    q = session.query(UploadedDocument).filter(
        UploadedDocument.status == "ready",
        UploadedDocument.expires_at > now,
    )

    if document_ids:
        q = q.filter(UploadedDocument.id.in_(document_ids))

    if scope == "chat" or conversation_id is not None:
        if conversation_id is None:
            return []
        require_conversation_access(session, user_id, conversation_id)
        linked = (
            session.query(ConversationDocument.uploaded_document_id)
            .filter(ConversationDocument.conversation_id == conversation_id)
            .subquery()
        )
        q = q.filter(
            UploadedDocument.scope == "chat",
            UploadedDocument.owner_user_id == user_id,
            UploadedDocument.id.in_(linked),
        )
    elif scope == "client" or client_id is not None:
        if client_id is None:
            return []
        require_client_access(session, user_id, client_id)
        q = q.filter(
            UploadedDocument.scope == "client",
            UploadedDocument.client_id == client_id,
        )
    else:
        # Default: own chat docs + client docs user can access
        member_client_ids = [
            r[0]
            for r in session.query(ClientMember.client_id)
            .filter(ClientMember.user_id == user_id)
            .all()
        ]
        owned_client_ids = [
            r[0]
            for r in session.query(Client.id).filter(Client.owner_user_id == user_id).all()
        ]
        all_client_ids = list(set(member_client_ids + owned_client_ids))
        from sqlalchemy import or_

        clauses = [UploadedDocument.owner_user_id == user_id]
        if all_client_ids:
            clauses.append(
                (UploadedDocument.scope == "client")
                & (UploadedDocument.client_id.in_(all_client_ids))
            )
        q = q.filter(or_(*clauses))

    return [row.id for row in q.all()]
