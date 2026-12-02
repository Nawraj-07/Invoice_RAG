import logging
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
from app.conversion.routes import router as conversion_router
from app.document_intelligence.auth import AuthUser, get_db
from app.document_intelligence.access import require_document_access, resolve_accessible_document_ids
from app.document_intelligence.analysis import run_document_mode
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)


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
    # Optional client-generated id for conversation turn idempotency (retries).
    # Not a dedupe key on message text — identical questions may use different ids.
    client_turn_id: str | None = Field(default=None, max_length=128)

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
        # Chatbot UI via gateway (host :8910) or direct compose frontend
        "http://localhost:8910",
        "http://127.0.0.1:8910",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(document_intelligence_router)
app.include_router(conversion_router)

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
    """Liveness plus best-effort dependency readiness probes."""
    upload_ok = False
    try:
        upload_ok = settings.UPLOAD_ROOT.exists()
    except Exception:
        upload_ok = False

    deps: dict = {}
    # Postgres
    try:
        from sqlalchemy import text

        with SessionLocal() as session:
            session.execute(text("SELECT 1"))
        deps["postgres"] = "ok"
    except Exception as exc:
        deps["postgres"] = f"error:{type(exc).__name__}"

    # Redis
    try:
        import redis

        r = redis.Redis.from_url(
            settings.REDIS_URL, socket_connect_timeout=0.5, socket_timeout=0.5
        )
        deps["redis"] = "ok" if r.ping() else "error"
    except Exception as exc:
        deps["redis"] = f"error:{type(exc).__name__}"

    # Qdrant
    try:
        from app.ingest.qdrant_store import get_qdrant_client

        client = get_qdrant_client()
        deps["qdrant"] = "ok" if client.get_collections() is not None else "error"
    except Exception as exc:
        deps["qdrant"] = f"error:{type(exc).__name__}"

    ready = all(v == "ok" for v in deps.values())
    return {
        "status": "ok" if ready else "degraded",
        "ready": ready,
        "service": "ca_agent",
        "data_root_set": settings.DATA_ROOT is not None,
        "data_root_exists": settings.DATA_ROOT.exists(),
        "data_root": str(settings.DATA_ROOT),
        "upload_root": str(settings.UPLOAD_ROOT),
        "upload_root_exists": upload_ok,
        "qdrant_upload_collection": settings.QDRANT_UPLOAD_COLLECTION,
        "dependencies": deps,
    }


class ChatFeedbackRequest(BaseModel):
    question: str = Field(min_length=1, max_length=8000)
    rating: str = Field(pattern="^(up|down)$")
    reason: str | None = Field(default=None, max_length=4000)
    route: str | None = None
    answer_source: str | None = None


@app.post("/chat/feedback")
def chat_feedback(request: ChatFeedbackRequest):
    """Optional thumbs up/down capture for eval mining (P5-A6)."""
    from app.models.chat_feedback import ChatFeedback

    session = SessionLocal()
    try:
        row = ChatFeedback(
            question=request.question.strip(),
            rating=request.rating,
            reason=(request.reason or None),
            route=request.route,
            answer_source=request.answer_source,
        )
        session.add(row)
        session.commit()
        return {"ok": True, "id": row.id}
    finally:
        session.close()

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

    # Deterministic PDF→Excel short-circuit — zero OpenAI tokens.
    from app.conversion.intent import detect_conversion_intent

    if settings.PDF_CONVERSION_ENABLED and detect_conversion_intent(request.question):
        from app.document_intelligence.auth import (
            ensure_local_dev_user,
            resolve_user_from_api_key,
        )
        from app.conversion.job_service import (
            create_conversion_job,
            enqueue_conversion_job,
            serialize_job,
        )
        from app.models.uploaded_document import UploadedDocument

        if authorization and authorization.lower().startswith("bearer "):
            raw = authorization.split(None, 1)[1].strip()
            auth_user = resolve_user_from_api_key(session, raw)
        elif settings.AUTH_REQUIRED:
            raise HTTPException(
                status_code=401,
                detail="Authorization Bearer API key required.",
            )
        else:
            auth_user = ensure_local_dev_user(session)

        if not request.document_ids:
            return {
                "mode": "write" if not request.dry_run else "dry_run",
                "database_writes": False,
                "question": request.question,
                "hit_count": 0,
                "hits": [],
                "answer": (
                    "Attach exactly one PDF, then ask me to convert it to Excel. "
                    "No OpenAI conversion is used — conversion runs locally."
                ),
                "grounded": False,
                "sources": [],
                "web_sources": [],
                "answer_type": "pdf_conversion",
                "answer_source": "pdf_conversion",
                "route": "pdf_conversion",
                "warnings": ["missing_pdf_attachment"],
            }

        pdf_ids: list[int] = []
        for did in request.document_ids:
            require_document_access(
                session,
                auth_user.id,
                did,
                conversation_id=request.conversation_id,
            )
            doc = session.get(UploadedDocument, did)
            if doc is None:
                continue
            name = (doc.original_filename or "").lower()
            mime = (doc.mime_type or "").lower()
            if name.endswith(".pdf") or mime == "application/pdf":
                if doc.classification != "conversion_output":
                    pdf_ids.append(did)
        if len(pdf_ids) != 1:
            raise HTTPException(
                status_code=400,
                detail=(
                    "Conversion requires exactly one PDF document id "
                    f"(received {len(pdf_ids)} PDF source(s))."
                ),
            )
        if request.dry_run:
            return {
                "mode": "dry_run",
                "database_writes": False,
                "question": request.question,
                "hit_count": 0,
                "hits": [],
                "answer": "Dry run: would start local PDF→Excel conversion.",
                "route": "pdf_conversion",
                "answer_type": "pdf_conversion",
                "answer_source": "pdf_conversion",
                "warnings": [],
                "source_document_id": pdf_ids[0],
            }
        source = session.get(UploadedDocument, pdf_ids[0])
        assert source is not None
        job, created = create_conversion_job(
            session,
            owner_user_id=auth_user.id,
            source_document=source,
            conversation_id=request.conversation_id,
            client_id=request.client_id or source.client_id,
        )
        session.commit()
        if created or not job.celery_task_id:
            enqueue_conversion_job(session, job)
        payload = serialize_job(job, session)
        return {
            "mode": "write",
            "database_writes": True,
            "question": request.question,
            "hit_count": 0,
            "hits": [],
            "answer": "Your PDF conversion has started.",
            "grounded": False,
            "sources": [],
            "web_sources": [],
            "answer_type": "pdf_conversion",
            "answer_source": "pdf_conversion",
            "route": "pdf_conversion",
            "warnings": [],
            "conversion_job_id": job.id,
            "conversion": payload,
            "created_conversion_job": created,
        }

    # Identity required for uploads, AUTH_REQUIRED, or firm conversation memory.
    # Possession of conversation_id alone is never enough for load/persist.
    needs_identity = (
        uses_uploads
        or settings.AUTH_REQUIRED
        or request.conversation_id is not None
    )
    if needs_identity:
        # Bearer required when AUTH_REQUIRED. When AUTH_REQUIRED is false,
        # fall back to the stable local-dev user so chat+upload / memory works
        # without pasting a cak_ key (ownership still scoped to that user).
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
        else:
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

    cache_hit = None
    try:
        history_payload = [
            {"role": item.role, "content": item.content}
            for item in (request.history or [])
        ]
        # Optional server-side memory merge when conversation_id is present.
        # Fail closed: authenticated owner only (UUID is not proof of ownership).
        if request.conversation_id is not None:
            from sqlalchemy.exc import SQLAlchemyError

            from app.chat.memory import (
                load_persisted_history,
                merge_history,
                persist_turn,
            )

            if auth_user is None:
                raise HTTPException(
                    status_code=401,
                    detail="Authorization Bearer API key required.",
                )
            try:
                persisted = load_persisted_history(
                    session,
                    request.conversation_id,
                    user_id=auth_user.id,
                )
            except HTTPException:
                # Preserve 401/403/404 from ownership helpers.
                raise
            except SQLAlchemyError as exc:
                # DB failures must not be misrepresented as missing conversations.
                logger.exception(
                    "conversation history load failed conversation_id=%s",
                    request.conversation_id,
                )
                raise HTTPException(
                    status_code=503,
                    detail="Conversation store unavailable.",
                ) from exc
            history_payload = merge_history(history_payload, persisted)

        # Exact-match cache (skipped for debug / uploads / when disabled).
        cache_hit = None
        if (
            settings.CHAT_CACHE_ENABLED
            and not request.debug
            and not uses_uploads
        ):
            from app.chat.cache import cache_key, get_cached_answer, set_cached_answer

            key = cache_key(
                request.question,
                limit=request.limit,
                history=history_payload,
                conversation_id=(
                    str(request.conversation_id)
                    if request.conversation_id is not None
                    else None
                ),
            )
            cached = get_cached_answer(key)
            if cached:
                cached = {
                    **cached,
                    "mode": "write",
                    "database_writes": False,
                    "question": request.question,
                    "hits": [],
                    "cache_hit": True,
                    "latency_ms": cached.get("latency_ms") or 0,
                }
                return cached
            cache_hit = key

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
        "cache_hit": False,
    }
    # Optional D4 field — older clients ignore unknown keys safely.
    if result.get("domain_context") is not None:
        response["domain_context"] = result["domain_context"]
    if "debug" in result:
        response["debug"] = result["debug"]

    if request.conversation_id is not None:
        from sqlalchemy.exc import SQLAlchemyError

        from app.chat.memory import persist_turn

        if auth_user is None:
            raise HTTPException(
                status_code=401,
                detail="Authorization Bearer API key required.",
            )
        try:
            persist_turn(
                session,
                conversation_id=request.conversation_id,
                role="user",
                content=request.question,
                user_id=auth_user.id,
                client_turn_id=request.client_turn_id,
            )
            persist_turn(
                session,
                conversation_id=request.conversation_id,
                role="assistant",
                content=str(response.get("answer") or ""),
                user_id=auth_user.id,
                client_turn_id=request.client_turn_id,
            )
        except HTTPException:
            raise
        except SQLAlchemyError as exc:
            logger.exception(
                "conversation persist failed conversation_id=%s",
                request.conversation_id,
            )
            raise HTTPException(
                status_code=503,
                detail="Conversation store unavailable.",
            ) from exc

    if cache_hit and settings.CHAT_CACHE_ENABLED and not request.debug:
        from app.chat.cache import set_cached_answer

        set_cached_answer(cache_hit, response)

    return response


@app.post("/chat/stream")
def chat_stream(request: ChatRequest):
    """SSE streaming wrapper. Emits answer tokens after full generation.

    Firm grounding still completes before tokens are streamed (safe).
    Non-stream clients should keep using POST /chat.
    """
    from fastapi.responses import StreamingResponse
    import json as _json

    if not settings.CHAT_STREAMING_ENABLED:
        raise HTTPException(status_code=400, detail="Streaming disabled.")

    def _gen():
        # Reuse non-stream path for correctness; stream the finished answer.
        # This improves time-to-first-byte for clients that paint progressively
        # without changing grounding behaviour.
        try:
            # Local call of chat() would recurse; invoke answer path directly.
            history_payload = [
                {"role": item.role, "content": item.content}
                for item in (request.history or [])
            ]
            result = answer_question(
                request.question,
                limit=request.limit,
                history=history_payload,
                debug=False,
            )
        except ValueError as exc:
            yield f"event: error\ndata: {_json.dumps({'detail': str(exc)})}\n\n"
            return

        answer = str(result.get("answer") or "")
        meta = {
            "route": result.get("route"),
            "grounded": result.get("grounded"),
            "usage": result.get("usage"),
            "latency_ms": result.get("latency_ms"),
            "sources": result.get("sources") or [],
            "confidence": result.get("confidence"),
        }
        yield f"event: meta\ndata: {_json.dumps(meta, default=str)}\n\n"
        # Chunk roughly by words for progressive UI paint.
        words = answer.split(" ")
        buf: list[str] = []
        for w in words:
            buf.append(w)
            if len(buf) >= 8:
                chunk = " ".join(buf) + " "
                buf = []
                yield f"event: token\ndata: {_json.dumps({'text': chunk})}\n\n"
        if buf:
            yield f"event: token\ndata: {_json.dumps({'text': ' '.join(buf)})}\n\n"
        yield f"event: done\ndata: {_json.dumps({'ok': True})}\n\n"

    return StreamingResponse(_gen(), media_type="text/event-stream")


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