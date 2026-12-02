# CA Agent — Revised Architecture Report
## Feature: Self-Hosted PDF-to-Excel Conversion

**Status:** Architecture decisions approved; **implementation landed in repo (2026-11-28)**.  
**Date:** 2026-11-28 (updated with stakeholder decisions + implementation)  
**Evidence basis:** Live repository inspection under `D:\workspace\INVOICE_RAG`.  
**Companion plan:** Cursor plan `pdf_to_excel_plan_fc3e3293`.

### Implementation note

Code, Alembic revision `d80_001`, Dockerfile system packages, and conversion unit/zero-token tests are in the tree. Apply migration and rebuild images before production use:

```powershell
docker compose up -d --build
docker compose exec api alembic -c alembic.ini upgrade head
```

Firm RAG data, `D:\data`, and existing Qdrant collections were not modified.

---

## 0. Approved decisions (locked)

The following decisions are **approved in principle**. They supersede earlier open questions in this report. They are **not** permission to implement.

| # | Decision | Approved choice |
|---|---|---|
| 1 | Upload modes | `processing_mode=di\|conversion\|both`; **default `di`** |
| 2 | Attachment persistence | **Narrow** conversion job/output ↔ conversation/user-message links; no full chat redesign |
| 3 | Progress | **Polling** v1 (no WebSockets) |
| 4 | Scope | **Single-PDF** jobs in v1 |
| 5 | DI promotion | Explicit user action; reuse stored file; no auto-promote |
| 6 | Pilot data | 4 GST + 4 bank + 4 TB + 4 P&L + 4 BS; redacted/synthetic; ground-truth tables |
| 7 | Zero-token | Strengthened automated gates (see §5 / §18) |
| 8 | Reliability | Independent DI vs conversion jobs in `both`; idempotency; retry/stuck/cancel/cleanup |

### Mode semantics (approved)

| Mode | Behaviour |
|---|---|
| `di` (default) | Existing DI pipeline only. Preserve ask/summarise/analyse/compare/risk. |
| `conversion` | Local conversion pipeline only. **Never** OpenAI embeddings, DI processing task, or Qdrant writes. |
| `both` | Independently enqueue DI job **and** conversion job. Failure of one **must not** cancel the other. |

---

## 1. Executive summary

CA Agent already provides firm RAG, Document Intelligence (DI) uploads, Celery, API-key auth, client/conversation tenancy, and React chat with attachment chips. **PDF-to-Excel does not exist today.**

**Critical verified conflict:** every upload currently enqueues `process_uploaded_document`, which always calls OpenAI `embed_texts` and writes Qdrant `ca_agent_uploads`. A zero-token conversion engine alone is insufficient; **dual-path upload** is mandatory.

**Approved target architecture:**

1. Additive `processing_mode` on upload (default `di`).
2. Isolated `backend/app/conversion/` engine (PyMuPDF, pdfplumber, Camelot, Tesseract, pandas, openpyxl) — no OpenAI/Qdrant imports.
3. `conversion_jobs` + narrow attachment persistence + authenticated download.
4. Deterministic `/chat` conversion short-circuit before DI/LLM.
5. Explicit promote-to-DI endpoint for conversion-only stored sources.
6. Polling job status for stage / percent / errors / output attachment.

No implementation, installs, migrations, Docker, env, or data changes until **explicit implementation approval**.

---

## 2. Current architecture findings (verified)

### Stack (compose project `ca_agent`)

| Layer | Evidence |
|---|---|
| Frontend | `frontend/` React+Vite; Nginx `:8080` |
| API | FastAPI `backend/app/main.py` `:8000` |
| Worker / Beat | `docker-compose.yml` `worker`, `beat`; `backend/app/celery_app.py` |
| PostgreSQL 16 | External volume `rag_bot_postgres_storage`; DB `invoice_rag` |
| Redis 7 | Celery broker/backend |
| Qdrant | Firm `invoice_rag_chunks`; uploads `ca_agent_uploads` |
| Private uploads | `ca_agent_uploads_storage` → `/uploads` |
| Firm corpus | `D:/data` → `/data` **read-only** |
| ClamAV | Compose service; scanned inside DI pipeline only today |

### Chat today

- `POST /chat` in `main.py`.
- Attachments / `mode` → `run_document_mode` (OpenAI).
- Else → `answer_question` (often OpenAI; calc can be deterministic via `chat/router.py`).

### Document Intelligence today

- `POST /documents/upload` **always** `process_uploaded_document_task.delay(doc.id)`.
- Pipeline: malware → extract → chunk → **embed (OpenAI)** → Qdrant → `ready`.
- Single document `status` field: `uploaded|validating|processing|ready|failed|expired`.
- No `processing_mode` column today.
- No promote-to-DI API today.
- ClamAV runs inside DI task — **not** as a standalone pre-step usable by conversion-only without DI.

### Gaps

| Capability | Repo status |
|---|---|
| PDF→Excel | Absent |
| Conversion-only upload | Absent |
| Binary download endpoint | Absent |
| Camelot / pdfplumber / Tesseract | Not in requirements/Dockerfile |
| `ConversationMessage` writes | Table exists; **no app writers** |
| Chat history | Frontend localStorage |
| Assistant download chips | Absent |

---

## 3. Reusable components

| Component | Path | Role |
|---|---|---|
| Auth | `document_intelligence/auth.py` | Bearer / local-dev |
| Access | `document_intelligence/access.py` | Ownership / conversation / client |
| Storage | `document_intelligence/storage.py` | PDF + XLSX under `/uploads/{user}/{id}/` |
| Malware | `document_intelligence/malware.py` | Must be callable outside full DI for conversion-only / shared pre-scan |
| Validation | `document_intelligence/validation.py` | Size/page limits |
| Upload ORM | `models/uploaded_document.py` | Source + Excel output rows |
| `ConversationDocument` | same | Link files to conversation |
| Retention | `retention.py` + beat purge | Extend for conversion artifacts |
| Celery patterns | `tasks.py`, `celery_app.py` | Time limits, retries, beat |
| Deterministic intent | `chat/router.py`, `chat/calc.py` | Pattern for conversion phrases |
| Libs present | `pymupdf`, `pandas`, `openpyxl`, `Pillow` | Reuse |
| UI shell | `App.tsx`, composer, attachments, `documentsApi.ts` | Extend minimally |
| Regression tests | `backend/tests/test_document_intelligence_*.py`, D2–D6 suites | Must stay green |

---

## 4. Two-path upload architecture (approved)

```text
POST /documents/upload  (+ processing_mode, default=di)
  → auth, validate, store UploadedDocument
  → malware pre-scan (shared; see remaining questions)
  → branch:

di:
  → enqueue process_uploaded_document_task ONLY

conversion:
  → do NOT enqueue DI
  → enqueue convert_pdf_to_excel (or queue after scan)
  → never embed / never Qdrant

both:
  → enqueue DI task AND conversion task independently
  → separate job rows / statuses
  → DI failure ≠ cancel conversion; conversion failure ≠ cancel DI
```

### Document status vs job status

`UploadedDocument.status` today is DI-centric (`ready` = embedded). Under dual-path:

- Persist `processing_mode` on the document (new column) for audit/replay.
- **DI readiness** continues to use existing status machine for ask/summarise paths.
- **Conversion progress** lives primarily on `conversion_jobs` (stage, percent, status).
- For `conversion`-only docs: use a non-DI terminal/store status such as `stored` or keep `uploaded` after successful scan — **must not** imply Qdrant readiness. Frontend must not require DI `ready` to start/finish conversion.
- For `both`: document may become DI `ready` while conversion is still running (or vice versa). UI reads both DI status endpoint and conversion job endpoint.

### Promote to DI (approved)

Explicit endpoint, e.g. `POST /documents/{id}/promote-to-di`:

1. Auth + ownership / client access.
2. Reject if expired.
3. Reject duplicate if already `ready` or DI job running (idempotent no-op or 409 with clear body).
4. Reuse `stored_path`; **no re-upload**.
5. Enqueue existing `process_uploaded_document_task` only.
6. Never auto-promote after conversion.

---

## 5. Zero OpenAI usage — mandatory gates

### Runtime guarantees

1. `processing_mode=conversion` never enqueues `process_uploaded_document_task`.
2. Conversion Celery task / `app.conversion.*` never import or call OpenAI, `embed_texts`, vision, analysis, or Qdrant clients.
3. Clear conversion phrases use deterministic intent only; **ordinary document questions must not enter conversion**.
4. Ask / Summarise / Analyse / Compare / Risk unchanged when not conversion-intent.
5. Conversion worker must succeed with **no OpenAI API key** configured for that process.

### Automated tests must prove (conversion-only)

1. No OpenAI API request.  
2. No embedding generation.  
3. No Qdrant write.  
4. No DI processing task enqueued.  
5. No accidental LLM call through `/chat` for clear conversion phrases.  
6. Conversion succeeds when conversion worker has no OpenAI API key.

### Intent non-goals

Do **not** convert on vague asks like “what is in this PDF?” or “summarise this statement” — those remain DI/LLM paths.

---

## 6. PDF inspection and extraction

Engine interface (framework-free):

`convert_pdf(path, options) → ConversionResult(workbook, tables, page_reports, validation_report, status)`

Workflow: inspect → classify per page → extract/reconstruct → quality → normalise → accounting validate → XLSX → verify.

**Text pages:** Camelot Lattice → Stream → pdfplumber → warn if empty.  
**Scanned:** render → Tesseract (+ orientation when available) → coordinate table reconstruction.  
**Mixed:** per-page; never whole-doc from page 1.  
**v1:** single source PDF per job.

DI keeps optional PaddleOCR; conversion uses Tesseract as specified.

---

## 7. Accounting validation

Warn-only financial checks; never rewrite figures to force reconcile.

Cover numeric formats (incl. Indian grouping, bracket negatives), table integrity, multi-page continuity, subtotals, optional debit/credit and bank balance checks.

Workbook includes `Validation_Report` sheet. Job outcomes: `completed` | `needs_review` | `failed`.

---

## 8. Conversion job lifecycle and reliability (approved)

### Stages / statuses

`queued` → `inspecting` → `extracting` → `reconstructing` → `validating` → `generating` → (`completed` | `needs_review` | `failed`) ; also `cancelled`.

Poll payload: `status`, `current_stage`, `progress_percent`, `error_*`, `output` attachment when done.

### `both` mode independence

| Rule | Behaviour |
|---|---|
| Enqueue | Separate Celery tasks; separate job records (DI `document_processing_jobs` + `conversion_jobs`) |
| Failure | One failure does not revoke/cancel the other |
| Status API | Clients observe DI doc status and conversion job status separately |
| Retries | Each pipeline has its own retry policy |

### Idempotency and duplicates

- `idempotency_key` on `conversion_jobs` (unique per owner+source+key or equivalent).
- Repeat “convert this PDF” against same source while job active/recently completed → return existing job, do not spawn duplicates unnecessarily.
- Promote-to-DI checks for in-flight / already-ready DI processing.

### Retryable vs non-retryable (defined for implementation)

| Class | Examples |
|---|---|
| Retryable | Transient Redis/DB blips, temporary ClamAV unavailable (if fail-closed policy allows retry), worker soft timeout mid-page with clean checkpoint policy, OCR engine transient crash |
| Non-retryable | Encrypted PDF, unsupported type, malware hit, validation rejected upload, page/size over limit, corrupt PDF unreadable, auth/ownership errors |

### Crash recovery / stuck jobs / cancel / cleanup

- Status transitions persisted in Postgres before/after stages.
- Beat sweeper: `running` older than threshold → `failed` (`error_code=stuck`).
- Cancel: set `cancelled`; worker checks between pages; delete partial output if not published.
- Temp OCR images always cleaned in `finally`.
- Expired outputs purged with upload retention extension.
- Worker restart: unfinished jobs either resumed safely (if stage markers allow) or marked failed for explicit retry — **prefer fail-safe mark + optional manual/API retry over silent double-write**.

---

## 9. Database schema proposal (not executed)

### `conversion_jobs`

Fields as previously proposed, including: ownership FKs, `source_document_id`, `output_document_id`, `conversation_id`, `idempotency_key`, `status`, `current_stage`, `progress_percent`, `retry_count`, `error_code`, `error_message`, `validation_status`, bounded `validation_report_json`, `output_checksum`, timestamps, `expires_at`, `cancelled_at`, `celery_task_id`.

Do **not** store full tables/XLSX in JSON.

### Narrow attachment persistence (approved)

Table e.g. `conversation_message_attachments`:

- Links `conversation_id` + client `user_message_key` (frontend message id) + `conversion_job_id` + optional `uploaded_document_id` (output) + role/label timestamps.
- Purpose: after refresh/reopen, backend can list conversion attachments for the conversation without redesigning all chat storage.
- Optional: write a short assistant row into existing unused `conversation_messages` **only for conversion status turns** — still not a full chat sync.

### `uploaded_documents` additive columns (proposed)

- `processing_mode` (`di|conversion|both`)
- Possibly `di_status` remains `status` as today; avoid dual competing meanings without clear docs.

Alembic additive revision only — **do not run until implementation approval**.

---

## 10. Chatbot integration and polling (approved)

1. Deterministic conversion intent in `/chat` **before** DI/LLM.  
2. Immediate “conversion started” + `conversion_job_id`.  
3. Frontend polls `GET /conversions/{id}` on a sensible interval (e.g. 1.5–3s while active; backoff when stable).  
4. Update stage copy from `current_stage` / `progress_percent`.  
5. On completion: show downloadable Excel via secure download; persist attachment link server-side.  
6. Non-conversion document questions keep existing DI/firm behaviour.

No WebSockets in v1.

---

## 11. Secure download

New `GET /documents/{id}/download`: authz, expiry, path containment under `UPLOAD_ROOT`, stream file, never expose disk paths.

---

## 12. Storage and retention

- Source PDF and output XLSX in existing private upload volume.  
- Output `UploadedDocument` with `classification=conversion_output`, never auto-DI.  
- Retention aligned with upload days; purge jobs + files.  
- `D:\data` untouched.

---

## 13. Dependencies (install only after implementation approval)

**Present:** pymupdf, pandas, openpyxl, Pillow, Celery, ClamAV integration.  
**Pip later:** pdfplumber, camelot-py, opencv-python-headless, pytesseract.  
**Apt later:** tesseract-ocr, tesseract-ocr-eng, ghostscript, OpenCV runtime libs.  
**Forbidden:** paid converters, LangGraph, OpenAI inside conversion.

---

## 14. Performance

Page-by-page; page/file caps; OCR DPI caps; conservative Celery concurrency; per-user concurrent conversion limit; dedicated queue optional later. Single-PDF v1.

---

## 15. Testing and acceptance

### Pilot structure (approved)

| Type | Count |
|---|---:|
| GST returns | 4 |
| Bank statements | 4 |
| Trial balances | 4 |
| P&L | 4 |
| Balance sheets | 4 |
| **Total** | **20** |

Prefer redacted/synthetic PDFs. Manually verified ground-truth tables for accuracy scoring.

### Required suites

Conversion (text/scanned/mixed/rotated/multi-page), **zero-token gates (§5)**, reliability (duplicate, restart, retry, timeout, cancel, refresh), security (IDOR, malware, limits), regression (chat, RAG, D2–D6, DI modes, default `di` upload still embeds).

### Acceptance highlights

- Conversion-only path: downloadable XLSX + all six zero-token proofs.  
- `both`: independent failure.  
- Promote-to-DI explicit and idempotent.  
- Attachments visible after refresh/reopen via backend.  
- Ask/Summarise/Analyse/Compare/Risk unchanged.

---

## 16. Risks and limitations

Camelot needs Ghostscript; OCR table rebuild is heuristic; Indian formats need careful parsers; single `status` field ambiguity under `both` must be designed carefully; extraction will not be audit-perfect — `needs_review` is a first-class outcome.

---

## 17. Implementation phases (post–implementation approval only)

| Phase | Scope |
|---|---|
| **0** | `processing_mode`, shared malware pre-scan decision, skip DI for conversion, promote-to-DI, zero-token automated gates |
| **1** | Text PDF engine + unit tests |
| **2** | Tesseract/Docker + scanned/mixed + validation report |
| **3** | `conversion_jobs`, Celery, download, idempotency, both-mode independence |
| **4** | `/chat` intent, polling UX, narrow attachment persistence |
| **5** | 20-doc pilot, security/reliability/regression |

---

## 18. Files to create or modify (future)

**Create:** `backend/app/conversion/*`, `models/conversion_job.py`, attachment persistence model, Alembic revision, `tests/test_conversion_*.py`, frontend conversion API helpers, pilot fixtures under e.g. `backend/tests/fixtures/conversion/` (synthetic).

**Modify:** upload routes (mode branching), optional thin shared scan helper, `config.py`, `requirements.txt`, `Dockerfile`, `celery_app.py`/`tasks.py`, `main.py` chat short-circuit, `retention.py`, minimal frontend App/types/attachments/documentsApi, `models/__init__.py`.

**Untouched:** firm RAG collections/data, D2–D6 behaviour, default DI semantics, `D:\data`, auth redesign, full chat rewrite.

### Change-impact notes

| Change | Why | Risk | Test |
|---|---|---|---|
| `processing_mode` on upload | Zero-token conversion-only | Medium if default drifts | Default still DI+embed; conversion skips DI task |
| Promote endpoint | Explicit DI later | Low–medium duplicate jobs | Idempotent promote tests |
| `/chat` short-circuit | Native convert UX | High if over-broad intent | Phrase allow/deny lists; DI modes unchanged |
| Download | Missing today | IDOR/path traversal | Access + containment tests |
| Narrow attachments | Survive refresh | Low if scoped | Reopen conversation lists output |

---

## 19. Remaining technical questions / repo conflicts

These do **not** reopen the approved product decisions; they need a short design choice at implementation kickoff (or your pre-implementation clarification).

### Conflicts still true in the repository

1. Upload always enqueues DI — must change under Phase 0.  
2. No download endpoint.  
3. No conversion stack in image.  
4. Chat history localStorage-only; `conversation_messages` unused.  
5. Frontend gates send on DI `ready` and sends `mode=ask` with attachments.  
6. ClamAV currently only inside DI pipeline — conversion-only has no scan unless we extract a shared pre-scan.

### Open technical choices (need confirmation or implementer default)

| # | Question | Suggested default if you want zero more meetings |
|---|---|---|
| T1 | Where does malware scan run for `conversion` / `both`? | **Shared synchronous or short `validate_upload_task` before branching**; DI pipeline can skip re-scan if recent clean flag set |
| T2 | Exact `UploadedDocument.status` values for conversion-only terminal state | Prefer new `stored` after clean scan; DI `ready` reserved for embedded |
| T3 | For `both`, if DI fails malware, should conversion still run? | **No** — malware failure is shared pre-condition; after clean scan, pipelines are independent |
| T4 | Idempotency key source | Hash(`source_document_id` + normalised options); optional client `Idempotency-Key` header |
| T5 | Polling interval | 2s while `queued/running/*ing`; stop on terminal status |
| T6 | Pilot PDF ownership | Repo adds **synthetic** generators first; replace with your redacted samples when available |
| T7 | Associate attachment to “user message” without full message sync | Persist `client_message_key` from frontend message id at conversion start |
| T8 | Celery queue | Same default queue v1; optional `conversion` queue later |
| T9 | Alembic vs `init_db` | Follow existing DI pattern: Alembic revision + ensure models imported; do not auto-migrate on API start |
| T10 | Conversion of multi-attachment chats | v1: require exactly one PDF source document id; error if ambiguous |

**No remaining product-direction questions** from §0 — those are locked.

---

## 20. Explicit non-actions until implementation approval

- Do not modify source code.  
- Do not install packages.  
- Do not run migrations.  
- Do not change Docker Compose / Dockerfile / `.env`.  
- Do not touch Postgres data, Qdrant, or `D:\data`.  

---

## 21. Updated implementation plan (awaiting explicit implementation approval)

1. **Phase 0 — Dual path + gates + promote**  
   Form field `processing_mode`; branch enqueue; shared malware pre-scan; promote-to-DI; automated zero-token proofs; frontend status gating for conversion-only.

2. **Phase 1 — Text engine**  
   Inspector + Camelot/pdfplumber + excel + validation report skeleton; unit tests on synthetic text PDFs.

3. **Phase 2 — OCR path**  
   Dockerfile apt (tesseract, ghostscript); reconstruction; mixed-page tests.

4. **Phase 3 — Jobs / download / reliability**  
   Schema+migration (proposal→execute only when approved); Celery task; idempotency; stuck sweeper; cancel; `both` independence; download endpoint.

5. **Phase 4 — Chat + narrow persistence**  
   Deterministic intent; polling UX; attachment rows; reopen/refresh visibility.

6. **Phase 5 — Pilot + hardening**  
   20-doc structure (synthetic first); accuracy vs ground truth; security/reliability/regression.

**Stop here until you explicitly approve implementation.**
