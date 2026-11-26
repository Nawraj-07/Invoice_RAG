# CA_AGENT — Production Architecture Audit (Phase 1)

**Date:** 2026-11-21  
**Scope:** Read-only inspection of A1–A9 code, docs, and Compose.  
**No full-corpus ingest was run.**

---

## Verdict

A1–A9 form a **working gated learning pipeline** (one sample PDF → 3 chunks → chat).  
They are **not** yet a production system for ~5.48 GB / ~1,048 allowlisted files.

Treat “assignments complete” as: **path proven**, not **corpus ready**.

```text
D:\data (read-only)
   → discover/register (Postgres)
   → parse pages (Postgres)
   → chunk (Postgres)
   → embed (Qdrant CA_AGENT_chunks)
   → retrieve + grounded /chat
   → React UI
```

---

## 1. Completed components (genuinely implemented)

| Area | Location | Proven at |
|------|----------|-----------|
| Compose stack (api, postgres, redis, qdrant, worker) | `docker-compose.yml` | Local |
| Config via env | `backend/app/core/config.py` | Local |
| Discovery allow/deny/skip + SHA-256 ≤50MB | `ingest/discover.py`, `hashing.py` | Small limits |
| Document registry (unique `relative_path`) | `models/document.py`, `registry.py` | Doc id=1 |
| PDF parse → `document_pages` | `parse_pdf.py`, `parse_service.py` | Doc id=1 |
| Chunk 500/100 → `document_chunks` | `chunking.py`, `chunk_service.py` | 3 chunks |
| Embed OpenAI 1536-d → `CA_AGENT_chunks` | `embed*.py`, `qdrant_store.py` | 3 points |
| Refuse legacy `rag_docs` | `qdrant_store.py` | Code guard |
| Retrieve + grounded answer | `retrieve.py`, `answer.py`, `POST /chat` | Sample Q&A |
| Gated batch `limit` 1..10 | `run_service.py`, `POST /ingest/run` | Dry-run |
| Celery parse/chunk/embed jobs | `celery_app.py`, `tasks.py` | Embed job SUCCESS |
| React chat UI | `frontend/src/App.tsx` | Minimal |
| ZIP denied (not hashed/registered) | `constants.py` | Policy only |

Hard `document_id == 1` locks: **removed**. Soft defaults `document_id=1` remain on parse/chunk/embed request models.

---

## 2. Incomplete / not production-ready

| Item | Status |
|------|--------|
| Full-corpus ingest | Gated at limit ≤10; never approved for full run |
| Page-streamed mega PDFs (200–350+ MB) | `pymupdf.open` loads whole file |
| Non-PDF parsers (txt/docx/xlsx/pptx/json) | Allowlisted in discovery; **parse rejects non-PDF** |
| OCR for scanned pages | Not implemented |
| ZIP quarantine moves | Denied only; no filesystem moves |
| Domain metadata in pipeline | `domain_guess.py` unused |
| Alembic migrations | `create_all` on startup only |
| Auth on API | None |
| Structured logging / progress metrics | Essentially absent |
| Hybrid search / rerank / chat history | Not implemented |
| Firm vs general answer labelling | Partial (`grounded` flag is weak) |
| Frontend job dashboard | Not implemented |
| LangChain (mentioned in ARCHITECTURE.md) | Not in requirements / unused |

---

## 3. Problems found (priority)

### P0 — must fix before wider ingest

1. **Orphan Qdrant points on re-chunk**  
   Re-chunk deletes Postgres rows and inserts **new IDs**. Embed upserts new point IDs. Old points remain → stale retrieval.

2. **API port mismatch**  
   Compose publishes **8000**; frontend/docs default **8001**. Easy broken UI unless `VITE_API_URL` is set.

3. **`POST /ingest/discover` uncapped `limit`**  
   Batch run is capped; discover is not — can hash a huge walk on one HTTP call.

4. **No auth** on ingest/chat/jobs — unsafe if exposed beyond localhost.

5. **Duplicate content double-index**  
   `content_hash` indexed but not unique; 30 duplicate groups in inventory can become multiple vectors.

### P1 — scale / ops

6. Sync `/ingest/run` does parse+chunk+embed in the API process (Celery not used by batch).  
7. Single OpenAI embedding call with all chunk texts — will break on large docs.  
8. Celery tasks lack retries, time limits, idempotent job keys.  
9. Concurrent register race (select-then-insert without IntegrityError handling).  
10. Qdrant image `latest`; Redis no persistent volume for broker durability assumptions.

### P2 — product quality

11. `grounded=True` whenever hits exist, even if the model says “I don’t know.”  
12. Empty PDF pages stored; no `needs_ocr` status.  
13. No dependency health in `/health` (Postgres/Redis/Qdrant).  
14. ARCHITECTURE.md out of date (claims LangChain).

---

## 4. Recommended fix order (mentor sequence)

| Assignment | Focus | Why first |
|------------|-------|-----------|
| **10** | Delete Qdrant points by `document_id` before re-embed; stable cleanup | Prevents corrupt index when reprocessing |
| **11** | Align ports + cap discover limit + harden register IntegrityError | Safety / operability |
| **12** | Refresh read-only inventory (Phase 2) + status taxonomy (`skipped_zip`, `over_size`, `parse_failed`, …) | Know the corpus before scale |
| **13** | Page-streamed PDF parse for large files + error recording | Unlocks Audit_Tax safely |
| **14** | Batch embeddings + OpenAI retries; Celery-driven pipeline | Scale without melting API |
| **15** | Chunking metadata upgrade (domain, heading, source_type) | Better retrieval |
| **16** | Chat: firm vs general labelling + citations + history | Trustworthy answers |
| **17** | Frontend: sources, history, ingest dashboard | Operability |
| **18** | Test suite + progressive batch dry-runs | Acceptance |

**Still requiring explicit approval:** full-corpus run, ZIP extraction, OCR, moves under `D:\data`.

---

## 5. Full-scale ingestion plan (outline only — not started)

1. Refresh inventory (read-only).  
2. Register allowlisted files with hash; record deny/skip/over_size with reasons.  
3. Dedupe by `content_hash` (index canonical path once; link aliases).  
4. Parse small PDFs first; stream mega Audit PDFs separately.  
5. Skip/flag image-only pages as `needs_ocr` (no OCR until approved).  
6. Chunk → embed via Celery with batching, backoff, progress table.  
7. Dry-run report: counts eligible / skipped / failed → **human approval**.  
8. Only then raise limits and process the corpus in waves (e.g. 10 → 50 → 200).

Safety unchanged: `D:\data` read-only; never touch `rag_docs` / `qdrant_db`; never auto-unzip.

---

## 6. Dataset snapshot (from Assignment 0 inventory, 2026-11-19)

| Metric | Value |
|--------|------:|
| Total files | 1,364 |
| Total size | 5.48 GB |
| Allowlisted extensions | ~1,048 |
| ZIP (do not ingest) | 312 (~2.60 GB) |
| PDFs | 1,002 |
| Duplicate hash groups (≤50MB) | 30 |
| Mega Audit PDFs | Several 200–350+ MB |

Phase 2 should **refresh** this scan before any bulk register.

---

## 7. Gate

No full-corpus ingestion until:

1. P0 fixes (Assignments 10–11) verified  
2. Fresh inventory + dry-run processing plan approved by you  
3. Explicit go-ahead for batch size beyond 10
