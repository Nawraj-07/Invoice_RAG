# Implementation Plan

## Status overview

| Phase / assignment | Status |
|--------------------|--------|
| Phase 0 — Architecture + inventory | Complete |
| Assignment 0 — Read-only data inventory | Complete |
| Assignment 1 — Infra skeleton (FastAPI, Compose) | Complete |
| Assignment 2 — Discovery + PostgreSQL registry | Complete |
| Assignment 3 — PDF parse + page storage | Complete |
| Assignment 4 — Text chunking | Complete |
| Assignment 5 — Embeddings → Qdrant | Complete |
| Assignment 6 — Retrieve + grounded chat | Complete |
| Assignment 7 — Gated scale ingest | Complete (limit ≤ 10) |
| Assignment 8 — Celery workers | Complete |
| Assignment 9 — React chat UI | Complete |
| Assignment 10 — Qdrant orphan delete | Complete |
| Assignment 11 — API/DB safety (ports, discover cap, register race) | Complete |
| Assignment 12 — Fresh inventory + eligibility | Complete |
| Assignment 13 — Page-streamed PDF parse | Complete |
| Assignment 14 — Batch embed + Celery waves | Complete (embed resume needs valid API key) |
| Progressive waves 10→50 | Complete for allowlisted PDFs (embed resume done) |
| Full-corpus PDF ingest | Complete — ~786 embedded; 7 needs_ocr; 11 non-PDF discovered |
| Assignment A12 — Safe Qdrant consistency repair | Implemented (dry-run script + tests); **execute gated** |
| Phase 2 — Ingestion | Near-complete for PDFs; Qdrant orphan repair pending approval |

---

## Assignment checklists

### Assignment 1 — Infra
- [x] FastAPI `GET /health`
- [x] Docker Compose: api, postgres, redis, qdrant
- [x] `DATA_ROOT` read-only mount

### Assignment 2 — Discovery + registry
- [x] Allow/deny/skip discovery + SHA-256 (≤ 50 MB)
- [x] `documents` table + idempotent register
- [x] `POST /ingest/discover`

### Assignment 3 — Parse
- [x] PyMuPDF page extract → `document_pages`
- [x] `POST /ingest/parse`

### Assignment 4 — Chunk
- [x] 500/100 character chunks → `document_chunks`
- [x] `POST /ingest/chunk`

### Assignment 5 — Embed
- [x] OpenAI `text-embedding-3-small` (1536-d)
- [x] Collection `CA_AGENT_chunks` (Cosine)
- [x] `POST /ingest/embed`
- [x] Legacy `rag_docs` refused

### Assignment 6 — Chat
- [x] `search_chunks` + `answer_from_chunks`
- [x] `POST /chat` dry-run + grounded answer

### Assignment 7 — Scale (gated)
- [x] Removed hard `document_id == 1` locks
- [x] `POST /ingest/run` with `limit` 1..10
- [x] Skips `over_size` / non-hash allow files

### Assignment 8 — Celery
- [x] `app/celery_app.py` + `app/tasks.py`
- [x] Compose `worker` service
- [x] `POST /ingest/jobs/{parse,chunk,embed}` + `GET /ingest/jobs/{task_id}`

### Assignment 9 — Frontend
- [x] Vite + React + TS chat UI in `frontend/`
- [x] Calls `POST /chat`

### Assignment 10 — Qdrant orphans
- [x] `delete_points_for_document` before upsert
- [x] Re-embed doc 1 keeps exact point count 3

### Assignment 11 — API/DB safety
- [x] Port convention documented (Docker 8000 / local 8001 / `VITE_API_URL`)
- [x] Discover `limit` 1..100 (default 1)
- [x] `register_file` IntegrityError race handling
- [x] `/ingest/run` limit still 1..10

---

## Port convention

| Mode | API URL |
|------|---------|
| Docker Compose (host) | `http://127.0.0.1:8000` |
| Local uvicorn | `http://127.0.0.1:8001` |
| Frontend | set `VITE_API_URL` (see `frontend/.env.example`) |

Internal Compose service port remains `8000` inside the `api` container.

---

## Verification commands

```powershell
cd d:\workspace\CA_AGENT
docker compose ps

# Local uvicorn (Assignment mentor path)
Invoke-RestMethod http://127.0.0.1:8001/health

# Docker-published API
Invoke-RestMethod http://127.0.0.1:8000/health

Invoke-RestMethod http://127.0.0.1:6333/collections/CA_AGENT_chunks
```

```powershell
cd frontend
copy .env.example .env.development   # if needed; defaults to :8001
npm install
npm run dev
```

---

## Assignment A12 — Qdrant consistency repair (gated execute)

- [x] Inspect embed/qdrant path (point ID = chunk ID; embed-before-delete)
- [x] `repair_qdrant_documents.py` dry-run by default; `--execute` required to write
- [x] Explicit `--ids` only (no auto full-corpus select)
- [x] Per-doc verify: counts, missing IDs, orphans, payload
- [x] Unit tests with mocks
- [ ] Mentor-approved `--execute` on audit target IDs (not run yet)

Dry-run (safe):

```powershell
cd d:\workspace\CA_AGENT
$env:PYTHONPATH="backend"
.\.venv\Scripts\python.exe backend\scripts\repair_qdrant_documents.py --ids 1,179,496,149,129,131,177,142,156,112,113,109,172,176,167,141,166,168,125,102,108,81,83,174,121,157,84
```

Execute (only after explicit approval):

```powershell
.\.venv\Scripts\python.exe backend\scripts\repair_qdrant_documents.py --ids 1,179,496,149,129,131,177,142,156,112,113,109,172,176,167,141,166,168,125,102,108,81,83,174,121,157,84 --execute
```

---

## Still gated / later

- A12 `--execute` orphan/zero-vector repair (awaiting approval)
- OCR for image-only pages (`needs_ocr`)
- Non-PDF parsers (txt/pptx/xlsx)
- Moving ZIPs to quarantine (needs explicit approval)
- Score threshold / hybrid retrieval
- Local BGE-M3 instead of OpenAI embeddings
