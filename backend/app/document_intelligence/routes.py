"""HTTP routes for Document Intelligence tenancy, upload, and reports."""

from __future__ import annotations

import hashlib
import uuid
from datetime import datetime, timedelta, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.config import settings
from app.document_intelligence.access import (
    require_client_access,
    require_conversation_access,
    require_document_access,
    user_can_access_client,
)
from app.document_intelligence.analysis import run_document_mode
from app.document_intelligence.auth import (
    AuthUser,
    get_db,
    require_user,
)
from app.document_intelligence.malware import scan_file
from app.document_intelligence.retention import cascade_delete_uploaded_document, enforce_expiry_on_access
from app.document_intelligence.storage import resolve_stored_path, store_upload
from app.document_intelligence.validation import validate_batch_limits, validate_upload
from app.models.client import Client, ClientMember
from app.models.conversation import Conversation
from app.models.uploaded_document import (
    ConversationDocument,
    DocumentProcessingJob,
    UploadedDocument,
)
from app.models.user import ApiKey, User

router = APIRouter(tags=["document-intelligence"])


class BootstrapUserRequest(BaseModel):
    display_name: str = Field(min_length=1, max_length=255)
    label: str = Field(default="default", max_length=120)


class ClientCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    external_ref: str | None = Field(default=None, max_length=255)


class ConversationCreateRequest(BaseModel):
    title: str = Field(default="New chat", max_length=255)
    client_id: int | None = None


class ConversationRenameRequest(BaseModel):
    title: str = Field(min_length=1, max_length=255)


class ReportRequest(BaseModel):
    document_ids: list[int] = Field(min_length=1)
    mode: str = Field(default="analyse")
    question: str = Field(default="Provide an analysis report.")
    conversation_id: uuid.UUID | None = None
    client_id: int | None = None


def _expires_at() -> datetime:
    return datetime.now(timezone.utc) + timedelta(days=settings.UPLOAD_RETENTION_DAYS)


@router.post("/auth/bootstrap")
def bootstrap_user(
    body: BootstrapUserRequest,
    x_bootstrap_token: str | None = Header(default=None, alias="X-Bootstrap-Token"),
    session: Session = Depends(get_db),
):
    from app.document_intelligence.bootstrap import perform_bootstrap

    return perform_bootstrap(
        session,
        display_name=body.display_name,
        label=body.label,
        token_header=x_bootstrap_token,
    )


@router.get("/auth/bootstrap/status")
def bootstrap_status(session: Session = Depends(get_db)):
    from app.document_intelligence.bootstrap import bootstrap_is_consumed

    consumed = bootstrap_is_consumed(session)
    return {
        "bootstrap_consumed": consumed,
        "bootstrap_available": (not consumed)
        and bool((settings.BOOTSTRAP_ADMIN_TOKEN or "").strip()),
    }


@router.post("/auth/users")
def create_user(
    body: BootstrapUserRequest,
    user: AuthUser = Depends(require_user),
    session: Session = Depends(get_db),
):
    """Recovery / admin path: authenticated user creates another user + API key."""
    from app.document_intelligence.bootstrap import create_user_as_authenticated

    return create_user_as_authenticated(
        session,
        actor_user_id=user.id,
        display_name=body.display_name,
        label=body.label,
    )


@router.get("/me")
def me(user: AuthUser = Depends(require_user)):
    return {"id": user.id, "display_name": user.display_name}


@router.post("/clients")
def create_client(
    body: ClientCreateRequest,
    user: AuthUser = Depends(require_user),
    session: Session = Depends(get_db),
):
    client = Client(
        owner_user_id=user.id,
        name=body.name,
        external_ref=body.external_ref,
    )
    session.add(client)
    session.flush()
    session.add(
        ClientMember(client_id=client.id, user_id=user.id, role="owner")
    )
    session.commit()
    return {"id": client.id, "name": client.name, "external_ref": client.external_ref}


@router.get("/clients")
def list_clients(
    user: AuthUser = Depends(require_user),
    session: Session = Depends(get_db),
):
    owned = session.query(Client).filter(Client.owner_user_id == user.id).all()
    member_ids = [
        r[0]
        for r in session.query(ClientMember.client_id)
        .filter(ClientMember.user_id == user.id)
        .all()
    ]
    members = (
        session.query(Client).filter(Client.id.in_(member_ids)).all() if member_ids else []
    )
    by_id = {c.id: c for c in owned + members}
    return [
        {"id": c.id, "name": c.name, "external_ref": c.external_ref, "owner_user_id": c.owner_user_id}
        for c in by_id.values()
    ]


@router.post("/conversations")
def create_conversation(
    body: ConversationCreateRequest,
    user: AuthUser = Depends(require_user),
    session: Session = Depends(get_db),
):
    if body.client_id is not None:
        require_client_access(session, user.id, body.client_id)
    conv = Conversation(
        id=uuid.uuid4(),
        user_id=user.id,
        client_id=body.client_id,
        title=body.title,
    )
    session.add(conv)
    session.commit()
    return {
        "id": str(conv.id),
        "title": conv.title,
        "client_id": conv.client_id,
    }


@router.get("/conversations")
def list_conversations(
    user: AuthUser = Depends(require_user),
    session: Session = Depends(get_db),
):
    rows = (
        session.query(Conversation)
        .filter(Conversation.user_id == user.id)
        .order_by(Conversation.updated_at.desc())
        .limit(100)
        .all()
    )
    return [
        {
            "id": str(c.id),
            "title": c.title,
            "client_id": c.client_id,
            "updated_at": c.updated_at.isoformat() if c.updated_at else None,
        }
        for c in rows
    ]


@router.patch("/conversations/{conversation_id}")
def rename_conversation(
    conversation_id: uuid.UUID,
    body: ConversationRenameRequest,
    user: AuthUser = Depends(require_user),
    session: Session = Depends(get_db),
):
    conv = require_conversation_access(session, user.id, conversation_id)
    conv.title = body.title
    session.commit()
    return {"id": str(conv.id), "title": conv.title}


def _serialize_doc(doc: UploadedDocument) -> dict:
    return {
        "id": doc.id,
        "scope": doc.scope,
        "processing_mode": getattr(doc, "processing_mode", None) or "di",
        "client_id": doc.client_id,
        "original_filename": doc.original_filename,
        "mime_type": doc.mime_type,
        "size_bytes": doc.size_bytes,
        "page_count": doc.page_count,
        "classification": doc.classification,
        "status": doc.status,
        "error_message": doc.error_message,
        "expires_at": doc.expires_at.isoformat() if doc.expires_at else None,
        "created_at": doc.created_at.isoformat() if doc.created_at else None,
    }


def _normalize_processing_mode(raw: str | None) -> str:
    mode = (raw or "di").strip().lower()
    if mode not in {"di", "conversion", "both"}:
        raise HTTPException(
            status_code=400,
            detail="processing_mode must be di, conversion, or both",
        )
    return mode


@router.post("/documents/upload")
async def upload_documents(
    files: Annotated[list[UploadFile], File()],
    scope: Annotated[str, Form()] = "chat",
    client_id: Annotated[int | None, Form()] = None,
    conversation_id: Annotated[uuid.UUID | None, Form()] = None,
    processing_mode: Annotated[str, Form()] = "di",
    user: AuthUser = Depends(require_user),
    session: Session = Depends(get_db),
):
    scope = (scope or "chat").lower()
    if scope not in {"chat", "client"}:
        raise HTTPException(status_code=400, detail="scope must be chat or client")
    mode = _normalize_processing_mode(processing_mode)
    if not files:
        raise HTTPException(status_code=400, detail="No files provided")

    # Read all first for batch limits
    payloads: list[tuple[UploadFile, bytes]] = []
    sizes: list[int] = []
    for f in files:
        data = await f.read()
        sizes.append(len(data))
        payloads.append((f, data))
    batch_err = validate_batch_limits(sizes)
    if batch_err:
        raise HTTPException(status_code=400, detail=batch_err)

    if scope == "client":
        if client_id is None:
            raise HTTPException(status_code=400, detail="client_id required for client scope")
        require_client_access(session, user.id, client_id)
    if scope == "chat":
        if conversation_id is None:
            raise HTTPException(
                status_code=400, detail="conversation_id required for chat scope"
            )
        require_conversation_access(session, user.id, conversation_id)

    from app.tasks import process_uploaded_document_task

    created = []
    for upload, data in payloads:
        filename = upload.filename or "upload.bin"
        result = validate_upload(
            filename=filename,
            data=data,
            declared_mime=upload.content_type,
        )
        if not result.ok:
            raise HTTPException(status_code=400, detail=f"{filename}: {result.error}")

        if mode in {"conversion", "both"}:
            lower = filename.lower()
            if not lower.endswith(".pdf") and result.mime_type != "application/pdf":
                raise HTTPException(
                    status_code=400,
                    detail=f"{filename}: conversion modes require a PDF.",
                )

        doc = UploadedDocument(
            owner_user_id=user.id,
            client_id=client_id if scope == "client" else None,
            scope=scope,
            processing_mode=mode,
            original_filename=filename,
            stored_path="",  # set after id
            mime_type=result.mime_type,
            size_bytes=len(data),
            page_count=result.page_count,
            content_hash=hashlib.sha256(data).hexdigest(),
            status="uploaded",
            expires_at=_expires_at(),
        )
        session.add(doc)
        session.flush()

        path = store_upload(
            user_id=user.id,
            document_id=doc.id,
            original_filename=filename,
            data=data,
        )
        doc.stored_path = str(path)

        # Shared malware pre-scan before branching (malware fail blocks both paths).
        clean, scan_error = scan_file(path)
        if not clean:
            doc.status = "failed"
            doc.error_message = scan_error or "Malware scan failed"
            session.commit()
            raise HTTPException(
                status_code=400,
                detail=f"{filename}: {doc.error_message}",
            )

        if scope == "chat" and conversation_id is not None:
            session.add(
                ConversationDocument(
                    conversation_id=conversation_id,
                    uploaded_document_id=doc.id,
                )
            )

        di_job_id = None
        di_task_id = None
        conversion_job_id = None
        conversion_task_id = None

        if mode in {"di", "both"}:
            job = DocumentProcessingJob(
                uploaded_document_id=doc.id,
                stage="queue",
                status="pending",
                attempts=0,
            )
            session.add(job)
            session.commit()
            async_result = process_uploaded_document_task.delay(doc.id)
            job.celery_task_id = async_result.id
            di_job_id = job.id
            di_task_id = async_result.id
            session.commit()
        else:
            # conversion-only: stored after clean scan; never enqueue DI.
            # Conversion jobs start from chat /conversions — not at upload time —
            # so attach → type "Convert to Excel" → Send is the one pathway.
            doc.status = "stored"
            session.commit()

        # "both": store for convert AND enqueue DI; conversion still starts on chat.
        # Do not auto-enqueue conversion on upload (avoids racing the chat UX).

        created.append(
            {
                **_serialize_doc(doc),
                "job_id": di_job_id,
                "task_id": di_task_id,
                "conversion_job_id": conversion_job_id,
                "conversion_task_id": conversion_task_id,
            }
        )

    return {"documents": created}


@router.get("/documents")
def list_documents(
    scope: str | None = None,
    client_id: int | None = None,
    conversation_id: uuid.UUID | None = None,
    user: AuthUser = Depends(require_user),
    session: Session = Depends(get_db),
):
    q = session.query(UploadedDocument).filter(
        UploadedDocument.status != "expired",
    )
    if scope:
        q = q.filter(UploadedDocument.scope == scope)
    if client_id is not None:
        require_client_access(session, user.id, client_id)
        q = q.filter(UploadedDocument.client_id == client_id)
    elif conversation_id is not None:
        require_conversation_access(session, user.id, conversation_id)
        linked = (
            session.query(ConversationDocument.uploaded_document_id)
            .filter(ConversationDocument.conversation_id == conversation_id)
            .subquery()
        )
        q = q.filter(
            UploadedDocument.owner_user_id == user.id,
            UploadedDocument.id.in_(linked),
        )
    else:
        q = q.filter(UploadedDocument.owner_user_id == user.id)

    docs = q.order_by(UploadedDocument.created_at.desc()).limit(200).all()
    out = []
    for doc in docs:
        if enforce_expiry_on_access(session, doc):
            continue
        # re-check still present
        still = session.get(UploadedDocument, doc.id)
        if still is not None:
            out.append(_serialize_doc(still))
    return {"documents": out}


@router.get("/documents/{document_id}")
def get_document(
    document_id: int,
    user: AuthUser = Depends(require_user),
    session: Session = Depends(get_db),
):
    doc = require_document_access(session, user.id, document_id)
    if enforce_expiry_on_access(session, doc):
        raise HTTPException(status_code=410, detail="Document has expired.")
    jobs = (
        session.query(DocumentProcessingJob)
        .filter(DocumentProcessingJob.uploaded_document_id == document_id)
        .order_by(DocumentProcessingJob.id.desc())
        .limit(10)
        .all()
    )
    return {
        "document": _serialize_doc(doc),
        "jobs": [
            {
                "id": j.id,
                "stage": j.stage,
                "status": j.status,
                "error": j.error,
                "celery_task_id": j.celery_task_id,
            }
            for j in jobs
        ],
    }


@router.get("/documents/{document_id}/status")
def document_status(
    document_id: int,
    user: AuthUser = Depends(require_user),
    session: Session = Depends(get_db),
):
    doc = require_document_access(session, user.id, document_id, allow_expired=True)
    if enforce_expiry_on_access(session, doc):
        return {"id": document_id, "status": "expired"}
    return {
        "id": doc.id,
        "status": doc.status,
        "error_message": doc.error_message,
        "classification": doc.classification,
        "page_count": doc.page_count,
    }


@router.delete("/documents/{document_id}")
def delete_document(
    document_id: int,
    user: AuthUser = Depends(require_user),
    session: Session = Depends(get_db),
):
    doc = require_document_access(session, user.id, document_id, allow_expired=True)
    if doc.owner_user_id != user.id and not (
        doc.client_id and user_can_access_client(session, user.id, doc.client_id)
    ):
        raise HTTPException(status_code=403, detail="Not authorised to delete.")
    result = cascade_delete_uploaded_document(session, document_id)
    return result


@router.get("/documents/{document_id}/download")
def download_document(
    document_id: int,
    user: AuthUser = Depends(require_user),
    session: Session = Depends(get_db),
):
    doc = require_document_access(session, user.id, document_id)
    if enforce_expiry_on_access(session, doc):
        raise HTTPException(status_code=410, detail="Document has expired.")
    try:
        path = resolve_stored_path(doc.stored_path)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not path.exists():
        raise HTTPException(status_code=404, detail="File missing from storage.")
    return FileResponse(
        path=path,
        media_type=doc.mime_type or "application/octet-stream",
        filename=doc.original_filename,
    )


@router.post("/documents/{document_id}/promote-to-di")
def promote_document_to_di(
    document_id: int,
    user: AuthUser = Depends(require_user),
    session: Session = Depends(get_db),
):
    """Explicit action: enqueue existing stored file into Document Intelligence."""
    from app.tasks import process_uploaded_document_task

    doc = require_document_access(session, user.id, document_id)
    if enforce_expiry_on_access(session, doc):
        raise HTTPException(status_code=410, detail="Document has expired.")
    if doc.classification == "conversion_output":
        # Allow promoting Excel into DI for Q&A — reuse file, no re-upload.
        pass
    if doc.status == "ready":
        return {
            "document": _serialize_doc(doc),
            "promoted": False,
            "reason": "already_ready",
        }
    if doc.status in {"validating", "processing"}:
        return {
            "document": _serialize_doc(doc),
            "promoted": False,
            "reason": "already_processing",
        }
    if doc.status == "failed" and not doc.stored_path:
        raise HTTPException(status_code=400, detail="Document has no stored file.")

    running = (
        session.query(DocumentProcessingJob)
        .filter(
            DocumentProcessingJob.uploaded_document_id == document_id,
            DocumentProcessingJob.status.in_(["pending", "running"]),
        )
        .first()
    )
    if running is not None:
        return {
            "document": _serialize_doc(doc),
            "promoted": False,
            "reason": "job_in_flight",
            "job_id": running.id,
        }

    job = DocumentProcessingJob(
        uploaded_document_id=doc.id,
        stage="queue",
        status="pending",
        attempts=0,
    )
    session.add(job)
    # Keep processing_mode audit trail; promotion is explicit DI enqueue.
    if doc.processing_mode == "conversion":
        doc.processing_mode = "both"
    session.commit()
    async_result = process_uploaded_document_task.delay(doc.id)
    job.celery_task_id = async_result.id
    session.commit()
    return {
        "document": _serialize_doc(doc),
        "promoted": True,
        "job_id": job.id,
        "task_id": async_result.id,
    }


@router.post("/documents/report")
def export_report(
    body: ReportRequest,
    user: AuthUser = Depends(require_user),
    session: Session = Depends(get_db),
):
    for did in body.document_ids:
        require_document_access(
            session,
            user.id,
            did,
            conversation_id=body.conversation_id,
        )
    result = run_document_mode(
        session,
        mode=body.mode,
        question=body.question,
        document_ids=body.document_ids,
        owner_user_id=user.id,
        client_id=body.client_id,
        conversation_id=str(body.conversation_id) if body.conversation_id else None,
    )
    return {
        "format": "markdown",
        "content": result.get("answer") or "",
        "meta": result,
    }
