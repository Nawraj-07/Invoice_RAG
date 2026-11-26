# Document Intelligence — Completion Report

**Date:** 2026-11-26  
**Scope:** CA_AGENT Document Intelligence Module (architecture decisions 1A + 2A)

## Decisions implemented

| Decision | Choice |
|----------|--------|
| Tenancy | 1A — `users`, `api_keys`, `clients`, `client_members`, `conversations` + Bearer API keys |
| Qdrant | 2A — dedicated collection `ca_agent_uploads` (1536-d Cosine); firm `invoice_rag_chunks` untouched |

## What shipped

### Backend
- New models + Alembic `d70_001` / `d70_002` / `d70_003` (tenancy, uploads, FTS)
- `UPLOAD_ROOT` writable volume (`ca_agent_uploads_storage`); `D:\data` remains read-only
- Upload validation (size, batch, MIME/magic, macro/archive deny, PDF page cap)
- ClamAV sidecar + `clamd` scan in processing pipeline
- Extraction: PDF (PyMuPDF), DOCX, XLSX, CSV, PPTX, JSON, images; PaddleOCR optional; Docling flag
- Async Celery `process_uploaded_document` + beat `purge_expired_uploads`
- Upload hybrid retrieve with mandatory `corpus=upload` + document-id filters
- Modes: ask / summarise / analyse (Decimal metrics) / compare / risk
- Routes: `/auth/bootstrap`, `/me`, `/clients`, `/conversations`, `/documents/*`, extended `/chat`

### Frontend
- Documents panel (API key, chat/client scope, modes, upload, status, delete, export)
- Composer Docs control + selected-doc banner
- Chat sends `document_ids` / `mode` / `conversation_id` when scoped

### Hard constraints respected
- No re-ingest of firm corpus
- No modification of `invoice_rag_chunks` contents
- No writes under `D:\data`
- Existing firm `/chat` path unchanged when no upload scope
- No LangGraph; reuse embed / chunk / Celery / OpenAI

## Apply migrations (ops)

```powershell
cd D:\workspace\INVOICE_RAG\backend
$env:DATABASE_URL = "postgresql+psycopg://rag:rag@localhost:5432/invoice_rag"
alembic -c alembic.ini upgrade head
```

Bootstrap a user (set `BOOTSTRAP_ADMIN_TOKEN` in `.env`):

```http
POST /auth/bootstrap
X-Bootstrap-Token: <token>
{ "display_name": "CA User" }
```

## Tests added

- `tests/test_document_intelligence_validation.py`
- `tests/test_document_intelligence_access.py`
- `tests/test_document_intelligence_qdrant.py`
- `tests/test_document_intelligence_storage.py`
- `tests/test_document_intelligence_auth.py`

Run with existing suite for D5/D6 regression:

```powershell
cd D:\workspace\INVOICE_RAG\backend
python -m pytest tests/test_document_intelligence_*.py tests/test_domain_*.py tests/test_evaluation_d5.py -q
```

## Notes / follow-ups
- PaddleOCR is optional at runtime (not pinned — heavy). OCR module degrades gracefully; enable by installing `paddleocr` / `paddlepaddle` in the worker image when needed.
- `DOCLING_ENABLED=false` by default.
- `AUTH_REQUIRED=false` by default so firm chat keeps working without a key; upload routes always require Bearer auth.
- ClamAV first start may take time to download virus DBs; set `CLAMAV_FAIL_OPEN=true` only for local smoke tests.
