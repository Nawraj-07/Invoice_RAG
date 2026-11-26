import uuid

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from app.core.config import settings
from app.db import SessionLocal, init_db
from app.ingest.discover import discover_files
from app.ingest.registry import register_file
from app.ingest.parse_pdf import extract_pdf_pages
from app.ingest.parse_service import parse_document
from app.models.document import Document
from app.ingest.chunking import chunk_pages
from app.ingest.chunk_service import chunk_document
from app.ingest.embed_service import embed_document
from app.chat.orchestrate import answer_question, preview_retrieval
from app.models.document_page import DocumentPage
from app.models.document_chunk import DocumentChunk
from app.document_intelligence.routes import router as document_intelligence_router
from app.document_intelligence.auth import AuthUser, get_db
from app.document_intelligence.access import require_document_access, resolve_accessible_document_ids
from app.document_intelligence.analysis import run_document_mode
from sqlalchemy.orm import Session

class DiscoverRequest(BaseModel):
    dry_run: bool = True
    # Default 1 avoids an accidental full-tree walk when limit is omitted.
    limit: int = Field(
        default=1,
        ge=1,
        le=settings.DISCOVER_MAX_LIMIT,
    )

class ParseRequest(BaseModel):
    document_id: int = Field(default=1, ge=1)
    dry_run: bool = True

class ChunkRequest(BaseModel):
    document_id: int = Field(default=1, ge=1)
    dry_run: bool = True

class EmbedRequest(BaseModel):
    document_id: int = Field(default=1, ge=1)
    dry_run: bool = True

class ChatHistoryItem(BaseModel):
    role: str = Field(pattern="^(user|assistant)$")
    content: str = Field(min_length=1, max_length=8000)


class ChatRequest(BaseModel):
    question: str = Field(min_length=1)
    limit: int = Field(default=3, ge=1, le=10)
    dry_run: bool = True
    history: list[ChatHistoryItem] = Field(default_factory=list)
    # Additive debug payload (hits/scores/embed query). Default off.
    debug: bool = False
    # Document Intelligence (optional). When document_ids/mode set → upload RAG.
    conversation_id: uuid.UUID | None = None
    document_ids: list[int] = Field(default_factory=list)
    client_id: int | None = None
    # ask | summarise | analyse | compare | risk
    mode: str | None = None

class IngestRunRequest(BaseModel):
    limit: int = Field(
        default=1,
        ge=1,
        le=settings.INGEST_RUN_MAX_LIMIT,
    )
    dry_run: bool = True
    wave_name: str = "sync_run"

class JobRequest(BaseModel):
    document_id: int = Field(ge=1)

app = FastAPI(title="CA_AGENT")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        # Docker Nginx frontend (host port 8080 → container :80)
        "http://localhost:8080",
        "http://127.0.0.1:8080",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(document_intelligence_router)

@app.on_event("startup")
def create_database_tables():
    init_db()
    # Ensure upload root exists (never touches D:\data).
    try:
        from app.document_intelligence.storage import upload_root

        upload_root()
    except Exception:
        pass

@app.get("/health")
def health_check():
    """Liveness/readiness snapshot for Assignment 1."""
    upload_ok = False
    try:
        upload_ok = settings.UPLOAD_ROOT.exists()
    except Exception:
        upload_ok = False
    return {
        "status": "ok",
        "service": "ca_agent",
        "data_root_set": settings.DATA_ROOT is not None,
        "data_root_exists": settings.DATA_ROOT.exists(),
        "data_root": str(settings.DATA_ROOT),
        "upload_root": str(settings.UPLOAD_ROOT),
        "upload_root_exists": upload_ok,
        "qdrant_upload_collection": settings.QDRANT_UPLOAD_COLLECTION,
    }

@app.post("/ingest/discover")
def ingest_discover(request: DiscoverRequest):

    discovered_files = discover_files(limit=request.limit)

    # Dry-run mode: preview only, no database writes
    if request.dry_run:

        counts = {
            "allow": sum(
                item.classification == "allow"
                for item in discovered_files
            ),
            "deny": sum(
                item.classification == "deny"
                for item in discovered_files
            ),
            "skip": sum(
                item.classification == "skip"
                for item in discovered_files
            ),
        }

        samples = [
            {
                "relative_path": item.relative_path,
                "classification": item.classification,
                "size_bytes": item.size_bytes,
                "extension": item.extension,
                "has_hash": item.content_hash is not None,
                "hash_skipped_reason": item.hash_skipped_reason,
            }
            for item in discovered_files[:5]
        ]

        return {
            "mode": "dry_run",
            "database_writes": False,
            "total_records": len(discovered_files),
            "classification_counts": counts,
            "samples": samples,
        }

    # Registration mode: select one eligible file
    found = next(
        (
            item
            for item in discovered_files
            if item.classification == "allow"
            and item.content_hash
        ),
        None,
    )

    if found is None:
        return {
            "mode": "registration",
            "message": "No eligible file with a valid hash was found.",
            "registered": False,
        }

    session = SessionLocal()

    try:
        document = register_file(found, session)

        return {
            "mode": "registration",
            "registered": True,
            "document": {
                "id": document.id,
                "relative_path": document.relative_path,
                "size_bytes": document.size_bytes,
                "extension": document.extension,
                "content_hash": document.content_hash,
                "ingest_status": document.ingest_status,
            },
        }

    finally:
        session.close()

@app.post("/ingest/parse")
def ingest_parse(request: ParseRequest):
    session = SessionLocal()

    try:
        document = session.get(Document, request.document_id)

        if document is None:
            raise HTTPException(
                status_code=404,
                detail="Document not found.",
            )

        if document.extension.lower() != ".pdf":
            raise HTTPException(
                status_code=400,
                detail="Only PDF documents can be parsed.",
            )

        if document.ingest_status not in {"discovered", "parsed"}:
            raise HTTPException(
                status_code=400,
                detail=f"Cannot parse document with status: {document.ingest_status}",
            )

        if request.dry_run:
            data_root = settings.DATA_ROOT.resolve()
            absolute_path = (
                data_root / document.relative_path
            ).resolve()

            if not absolute_path.is_relative_to(data_root):
                raise HTTPException(
                    status_code=400,
                    detail="Document path is outside DATA_ROOT.",
                )

            pages = extract_pdf_pages(absolute_path)

            return {
                "mode": "dry_run",
                "database_writes": False,
                "document_id": request.document_id,
                "page_count": len(pages),
                "total_chars": sum(
                    len(text) for _, text in pages
                ),
                "first_page_preview": (
                    pages[0][1][:200] if pages else ""
                ),
            }

        result = parse_document(
            request.document_id,
            session,
        )

        return {
            "mode": "registration",
            "database_writes": True,
            **result,
        }

    finally:
        session.close()

@app.post("/ingest/chunk")
def ingest_chunk(request: ChunkRequest):
    session = SessionLocal()

    try:
        document = session.get(Document, request.document_id)

        if document is None:
            raise HTTPException(
                status_code=404,
                detail="Document not found.",
            )

        if document.ingest_status not in {"parsed", "chunked"}:
            raise HTTPException(
                status_code=400,
                detail=(
                    "Document must have status 'parsed' or 'chunked'. "
                    f"Current status: {document.ingest_status}"
                ),
            )

        if request.dry_run:
            pages = (
                session.query(DocumentPage)
                .filter(
                    DocumentPage.document_id == request.document_id
                )
                .order_by(DocumentPage.page_number)
                .all()
            )

            if not pages:
                raise HTTPException(
                    status_code=400,
                    detail="No parsed pages found for this document.",
                )

            page_data = [
                (page.page_number, page.text)
                for page in pages
            ]

            chunks = chunk_pages(page_data)

            if not chunks:
                raise HTTPException(
                    status_code=400,
                    detail="No non-empty text available to chunk.",
                )

            return {
                "mode": "dry_run",
                "database_writes": False,
                "document_id": request.document_id,
                "page_count": len(pages),
                "chunk_count": len(chunks),
                "total_chars": sum(
                    chunk["char_count"] for chunk in chunks
                ),
                "first_chunk_preview": chunks[0]["text"][:120],
            }

        try:
            result = chunk_document(
                request.document_id,
                session,
            )
        except ValueError as exc:
            raise HTTPException(
                status_code=400,
                detail=str(exc),
            ) from exc

        return {
            "mode": "write",
            "database_writes": True,
            **result,
        }

    finally:
        session.close()


@app.post("/chat")
def chat(
    request: ChatRequest,
    authorization: str | None = Header(default=None),
    session: Session = Depends(get_db),
):
    def _hit_payload(hits: list) -> list[dict]:
        return [
            {
                "score": hit["score"],
                "relative_path": hit.get("relative_path") or hit.get("filename"),
                "page_number": hit.get("page_number") or hit.get("page"),
                "chunk_id": hit.get("chunk_id"),
                "document_id": hit.get("document_id") or hit.get("uploaded_document_id"),
                "preview": (hit.get("text") or hit.get("snippet") or "")[:160],
            }
            for hit in hits
        ]

    uses_uploads = bool(request.document_ids) or bool(request.mode)
    auth_user: AuthUser | None = None
    if uses_uploads or settings.AUTH_REQUIRED:
        # Bearer required when AUTH_REQUIRED. When AUTH_REQUIRED is false,
        # fall back to the stable local-dev user so chat+upload works without
        # pasting a cak_ key in the UI (ownership still scoped to that user).
        from app.document_intelligence.auth import (
            ensure_local_dev_user,
            resolve_user_from_api_key,
        )

        if authorization and authorization.lower().startswith("bearer "):
            raw = authorization.split(None, 1)[1].strip()
            auth_user = resolve_user_from_api_key(session, raw)
        elif settings.AUTH_REQUIRED:
            raise HTTPException(
                status_code=401,
                detail="Authorization Bearer API key required.",
            )
        elif uses_uploads:
            auth_user = ensure_local_dev_user(session)

    # Document Intelligence modes — upload collection only (firm path untouched).
    if uses_uploads and auth_user is not None:
        doc_ids = list(request.document_ids or [])
        if not doc_ids and request.conversation_id is not None:
            doc_ids = resolve_accessible_document_ids(
                session,
                auth_user.id,
                scope="chat",
                conversation_id=request.conversation_id,
            )
        if not doc_ids and request.client_id is not None:
            doc_ids = resolve_accessible_document_ids(
                session,
                auth_user.id,
                scope="client",
                client_id=request.client_id,
            )
        for did in doc_ids:
            require_document_access(
                session,
                auth_user.id,
                did,
                conversation_id=request.conversation_id,
            )
        if request.dry_run:
            from app.document_intelligence.retrieve_uploads import search_upload_chunks

            hits = search_upload_chunks(
                request.question,
                document_ids=doc_ids,
                owner_user_id=auth_user.id,
                limit=request.limit,
                client_id=request.client_id,
                conversation_id=str(request.conversation_id)
                if request.conversation_id
                else None,
            )
            return {
                "mode": "dry_run",
                "database_writes": False,
                "question": request.question,
                "route": "uploaded_documents",
                "hit_count": len(hits),
                "hits": _hit_payload(hits),
                "answer_source": "uploaded_documents",
            }
        try:
            result = run_document_mode(
                session,
                mode=request.mode or "ask",
                question=request.question,
                document_ids=doc_ids,
                owner_user_id=auth_user.id,
                client_id=request.client_id,
                conversation_id=str(request.conversation_id)
                if request.conversation_id
                else None,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {
            "mode": "write",
            "database_writes": False,
            "question": request.question,
            "hit_count": len(result.get("sources") or []),
            "hits": _hit_payload(
                [
                    {
                        "score": s.get("score"),
                        "filename": s.get("path"),
                        "page_number": s.get("page"),
                        "document_id": s.get("document_id"),
                        "text": s.get("snippet"),
                    }
                    for s in (result.get("sources") or [])
                ]
            ),
            "answer": result.get("answer"),
            "grounded": result.get("grounded"),
            "sources": [
                {
                    "relative_path": s.get("path"),
                    "page_number": s.get("page"),
                    "score": s.get("score"),
                    "document_id": s.get("document_id"),
                }
                for s in (result.get("sources") or [])
            ],
            "web_sources": [],
            "answer_type": result.get("mode"),
            "answer_source": result.get("answer_source"),
            "route": "uploaded_documents",
            "warnings": result.get("warnings") or [],
            "calculation_details": result.get("calculation"),
            "document_mode": result.get("mode"),
            "vision_used": bool(result.get("vision_used")),
            "vision_model": result.get("vision_model"),
        }

    if request.dry_run:
        try:
            preview = preview_retrieval(
                request.question, limit=request.limit
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        payload = {
            "mode": "dry_run",
            "database_writes": False,
            "question": request.question,
            "route": preview["route"],
            "search_configured": preview["search_configured"],
            "hit_count": preview["hit_count"],
            "hits": _hit_payload(preview["hits"]),
        }
        if request.debug:
            payload["debug"] = {
                "query_language": preview.get("query_language"),
                "embed_query": preview.get("embed_query"),
                "retrieval": preview.get("retrieval_debug"),
                "route": preview.get("route"),
            }
        return payload

    try:
        history_payload = [
            {"role": item.role, "content": item.content}
            for item in (request.history or [])
        ]
        result = answer_question(
            request.question,
            limit=request.limit,
            history=history_payload,
            debug=request.debug,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    hits = result.pop("hits", []) or []
    response = {
        "mode": "write",
        "database_writes": False,
        "question": request.question,
        "hit_count": result.get("hit_count", len(hits)),
        "hits": _hit_payload(hits),
        "answer": result.get("answer"),
        "grounded": result.get("grounded"),
        "model": result.get("model"),
        "sources": result.get("sources") or [],
        "web_sources": result.get("web_sources") or [],
        "answer_type": result.get("answer_type"),
        "answer_source": result.get("answer_source"),
        "route": result.get("route"),
        "confidence": result.get("confidence"),
        "warnings": result.get("warnings") or [],
        "calculation_details": result.get("calculation_details"),
        "usage": result.get("usage"),
        "latency_ms": result.get("latency_ms"),
        "retrieval_skipped": result.get("retrieval_skipped"),
    }
    # Optional D4 field — older clients ignore unknown keys safely.
    if result.get("domain_context") is not None:
        response["domain_context"] = result["domain_context"]
    if "debug" in result:
        response["debug"] = result["debug"]
    return response


@app.post("/ingest/run")
def ingest_run(request: IngestRunRequest):
    from app.ingest.run_service import run_ingest_batch

    session = SessionLocal()
    try:
        try:
            return run_ingest_batch(
                limit=request.limit,
                dry_run=request.dry_run,
                session=session,
                wave_name=request.wave_name,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
    finally:
        session.close()


@app.get("/ingest/progress")
def list_ingest_progress(limit: int = 20):
    from app.models.ingest_progress import IngestProgress

    session = SessionLocal()
    try:
        rows = (
            session.query(IngestProgress)
            .order_by(IngestProgress.id.desc())
            .limit(max(1, min(limit, 100)))
            .all()
        )
        return {
            "items": [
                {
                    "id": row.id,
                    "wave_name": row.wave_name,
                    "status": row.status,
                    "limit_requested": row.limit_requested,
                    "total": row.total,
                    "completed": row.completed,
                    "skipped": row.skipped,
                    "failed": row.failed,
                    "detail_json": row.detail_json,
                }
                for row in rows
            ]
        }
    finally:
        session.close()


@app.post("/ingest/jobs/wave")
def enqueue_ingest_wave(request: IngestRunRequest):
    from app.tasks import ingest_wave_task

    task = ingest_wave_task.delay(
        request.limit,
        request.dry_run,
        request.wave_name,
    )
    return {
        "task_id": task.id,
        "job": "ingest_wave",
        "limit": request.limit,
        "dry_run": request.dry_run,
        "wave_name": request.wave_name,
    }


@app.post("/ingest/jobs/parse")
def enqueue_parse_job(request: JobRequest):
    from app.tasks import parse_document_task

    task = parse_document_task.delay(request.document_id)
    return {"task_id": task.id, "job": "parse", "document_id": request.document_id}


@app.post("/ingest/jobs/chunk")
def enqueue_chunk_job(request: JobRequest):
    from app.tasks import chunk_document_task

    task = chunk_document_task.delay(request.document_id)
    return {"task_id": task.id, "job": "chunk", "document_id": request.document_id}


@app.post("/ingest/jobs/embed")
def enqueue_embed_job(request: JobRequest):
    from app.tasks import embed_document_task

    task = embed_document_task.delay(request.document_id)
    return {"task_id": task.id, "job": "embed", "document_id": request.document_id}


@app.get("/ingest/jobs/{task_id}")
def get_job_status(task_id: str):
    from app.celery_app import celery_app

    result = celery_app.AsyncResult(task_id)
    payload = {
        "task_id": task_id,
        "status": result.status,
    }
    if result.successful():
        payload["result"] = result.result
    elif result.failed():
        payload["error"] = str(result.result)
    return payload


@app.post("/ingest/embed")
def ingest_embed(request: EmbedRequest):
    session = SessionLocal()

    try:
        document = session.get(Document, request.document_id)

        if document is None:
            raise HTTPException(
                status_code=404,
                detail="Document not found.",
            )

        if document.ingest_status not in {"chunked", "embedded"}:
            raise HTTPException(
                status_code=400,
                detail=(
                    "Document must have status 'chunked' or 'embedded'. "
                    f"Current status: {document.ingest_status}"
                ),
            )

        chunks = (
            session.query(DocumentChunk)
            .filter(DocumentChunk.document_id == request.document_id)
            .order_by(
                DocumentChunk.page_number,
                DocumentChunk.chunk_index,
            )
            .all()
        )

        if not chunks:
            raise HTTPException(
                status_code=400,
                detail="No chunks found for this document.",
            )

        if request.dry_run:
            return {
                "mode": "dry_run",
                "database_writes": False,
                "document_id": request.document_id,
                "chunk_count": len(chunks),
                "collection": settings.QDRANT_COLLECTION,
                "embedding_model": settings.EMBEDDING_MODEL,
                "embedding_dims": settings.EMBEDDING_DIMS,
            }

        try:
            result = embed_document(
                request.document_id,
                session,
            )
        except ValueError as exc:
            raise HTTPException(
                status_code=400,
                detail=str(exc),
            ) from exc

        return {
            "mode": "write",
            "database_writes": True,
            **result,
        }

    finally:
        session.close()