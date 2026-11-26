# Learning Log

## 2026-11-19 — Assignment 0 (Data inventory)

### Concepts

- **RAG does not train on 5GB files.** We inventory and later index chunks; the LLM answers from retrieved context.
- **Source of truth vs index:** originals stay under `DATA_ROOT`; Qdrant holds vectors; Postgres (later) holds registry/ACL.
- **Read-only inventory first:** know counts, sizes, dangerous types, and duplicates before any move or ingest.
- **Idempotency starts with hashing:** SHA-256 (for files ≤ 50 MB here) finds duplicate content so we index once.
- **Allowlists beat guesswork:** `.zip` installers are ~2.6 GB of noise and a security risk if executed.

### What the scan taught about this corpus

- Disk total ≈ 5.48 GB, but ~2.6 GB is non-ingestible ZIPs.
- Mega Audit PDFs (200–350+ MB) require page-streamed parsing later — never load whole file into RAM.
- Legacy Qdrant `rag_docs` is **768-d**; BGE-M3 dense is **1024-d** — do not reuse the old collection for a new model.
- Manifests/processed exist but are incomplete; treat as hints, not a finished pipeline.

### Issues / notes

- PowerShell quoting makes one-liner Python painful; prefer script files.
- Do not open `D:\data\qdrant_db` from multiple processes (`.lock` present).

### Next

- Mentor review of Assignment 0.
- Assignment 1 (after approval): Phase 1 infra — FastAPI `/health` + Docker Compose (Postgres, Redis, Qdrant server) without full ingest.

---

## 2026-11-19 — Assignment 1 (Infrastructure skeleton)

### Concepts

- **12-factor config:** paths and passwords come from env (`.env` / Compose `environment`), not hardcoded callsites. `DATA_ROOT` is the single knob for the corpus location.
- **Docker service DNS:** inside Compose, the API must use hostnames `postgres`, `redis`, `qdrant` — not `localhost` (localhost inside a container is the container itself).
- **Host vs container paths:** on Windows the corpus is `D:\data`; inside the API container it is mounted at `/data` with `DATA_ROOT=/data`.
- **Legacy Qdrant isolation:** `D:\data\qdrant_db` (768-d `rag_docs`) stays untouched. New Compose Qdrant uses a named volume so we never dual-open the same on-disk store.
- **Healthchecks:** Postgres/Redis/Qdrant readiness lets `api` start only after dependencies are usable (`depends_on` + conditions).

### What we verified

- `docker compose ps` — api, postgres (healthy), redis (healthy), qdrant up.
- `GET /health` — `status=ok`, `data_root_exists=true`.
- New Qdrant `/collections` is empty (expected for a fresh volume).

### Issues / notes

- Compose `env_file: .env` requires a real `.env` on disk (copy from `.env.example`).
- Pinning package versions in `requirements.txt` keeps image rebuilds reproducible.

### Next

### Next

- Assignment 2 completed: discovery API and PostgreSQL registry verified.


## 2026-11-20 — Assignment 2 (Discovery + PostgreSQL registry)

### Concepts

- **File discovery:** `discover_files()` walks through `DATA_ROOT` and identifies files for potential ingestion.
- **Allowlist and denylist:** Only approved extensions are eligible for processing. Denied files are never hashed or registered.
- **SHA-256 hashing:** Generates a content fingerprint to identify files with identical content.
- **Hash size limit:** Files larger than 50 MB are rejected before opening. Hashing reads eligible files in 1 MB blocks.
- **File classification:** Files are classified as `allow`, `deny`, or `skip`.
- **SQLAlchemy:** Provides Python models and database operations for interacting with PostgreSQL.
- **PostgreSQL registry:** Stores document metadata such as relative path, size, extension, content hash, and ingestion status. It does not store the original file contents.
- **Idempotency:** Registering the same relative path again returns the existing database record instead of creating a duplicate.
- **Dry-run:** Previews discovery results and classification counts without database writes.
- **Single-file registration:** Registers one eligible file with a valid hash when dry-run is disabled.

### What we implemented

- `app/ingest/constants.py` — allowed extensions, denied extensions, and skipped directories.
- `app/ingest/hashing.py` — SHA-256 hashing with a 50 MB limit.
- `app/ingest/domain_guess.py` — classification based on file paths.
- `app/ingest/discover.py` — directory traversal, file classification, and hashing.
- `app/models/document.py` — SQLAlchemy document model.
- `app/db.py` — database engine, session factory, and table initialization.
- `app/ingest/registry.py` — idempotent document registration.
- `POST /ingest/discover` — dry-run preview and single-file registration.

### What we verified

- Discovery returned 7 records: 5 allow, 1 deny, and 1 skip.
- Oversized PDF was rejected with `over_size`.
- Dry-run returned `database_writes: false`.
- Single-file registration returned document ID `1`.
- Repeated registration did not create a duplicate.
- PostgreSQL independently confirmed exactly one document row.
- `GET /health` returned `status=ok` and `data_root_exists=true`.

### Important boundaries

- No bulk registration or full-corpus ingestion was performed.
- No OCR, text extraction, chunking, or embeddings were performed.
- No new Qdrant collection was created or populated.
- Original files under `D:\data` remain untouched.

### Next


## Assignment 3 — PDF Parsing and Page-Level Storage

### Objective
Extract text from one registered PDF and store it page by page in PostgreSQL.

### Implemented components
1. `document_page.py` — SQLAlchemy model for page-level text.
2. `parse_pdf.py` — extracts text using PyMuPDF.
3. `parse_service.py` — validates documents, manages database transactions, and saves extracted pages.
4. `main.py` — exposes POST `/ingest/parse`.

### Important concepts learned
- PyMuPDF for PDF text extraction.
- SQLAlchemy ForeignKey relationships.
- UniqueConstraint for preventing duplicate pages.
- Database transactions using commit and rollback.
- Path validation to restrict file access to DATA_ROOT.
- Dry-run versus write mode in APIs.

### Verification
- Document ID: 1
- PDF: sample_bot_hans_sumitron.pdf
- Pages extracted: 1
- Characters extracted: 1,154
- PostgreSQL page records: 1
- Document status: parsed
- Re-parsing tested: passed
- Duplicate records after re-parsing: none

### Scope boundaries
- Only document ID 1 was parsed.
- No OCR.
- No chunking or embeddings.
- No Qdrant writes.
- No full-corpus parsing.
- No writes under D:\data.

### Next assignment
Assignment 4 — Text chunking.

---

## Assignment 4 — Text chunking

### Objective
Split parsed page text into overlapping character chunks for embedding.

### Verified
- Chunk size 500 / overlap 100
- Document 1 → 3 chunks; status `chunked`
- Re-chunk idempotent

---

## Assignment 5 — Embeddings → Qdrant

### Objective
Embed document chunks into Compose Qdrant collection `CA_AGENT_chunks` (1536-d Cosine).

### Concepts
- OpenAI `text-embedding-3-small`
- Stable point ids = Postgres `document_chunks.id`
- Never touch legacy `rag_docs` / `D:\data\qdrant_db`
- Strip accidental quotes from `OPENAI_API_KEY` in settings

### Verified
- 3 points upserted; document status `embedded`
- Re-embed keeps point count at 3

---

## Assignment 6 — Retrieve + grounded answer

### Objective
`POST /chat`: embed question → Qdrant top-k → answer only from context.

### Verified
- Dry-run returns scored hits
- Write mode answers from sample invoice chunks with sources

---

## Assignment 7 — Gated scale ingest

### Objective
`POST /ingest/run` registers/parses/chunks/embeds up to 10 hashed allowlisted PDFs; skips `over_size`.

---

## Assignment 8 — Celery

### Objective
Background parse/chunk/embed via Redis broker; job enqueue + status endpoints; Compose `worker` service.

---

## Assignment 9 — React chat UI

### Objective
Minimal Vite/React UI asking `POST /chat` and showing answer + sources.

---

## Assignment 10 — Fix Qdrant orphan points

### Why orphans happen
Re-chunking deletes Postgres `document_chunks` rows and inserts new ones with **new primary keys**. Embeddings use `PointStruct(id=chunk.id)`. Upserting the new IDs leaves the **old point IDs** in Qdrant, so retrieval can return stale chunk text.

### How document-specific deletion works
`delete_points_for_document(client, document_id)` deletes only points in `settings.QDRANT_COLLECTION` whose payload `document_id` matches, using a Qdrant `Filter` + `FieldCondition` + `MatchValue`, with `wait=True`. Other documents are untouched. Legacy `rag_docs` is refused.

### Why delete before upsert
Clear this document's vectors first, then write the replacement set. That keeps the point count stable across re-embeds after re-chunk.

### Non-atomic limitation
Delete → embed → upsert is **not** one transaction. If OpenAI or upsert fails after deletion, this document may temporarily have **zero** vectors until a successful retry. We accept that window for Assignment 10; blue-green indexing is out of scope.

---

## Assignment 11 — API and database safety

### Port convention
- **Docker Compose host port:** `8000` → container `8000` (unchanged; no rebuild required).
- **Local uvicorn (mentor):** `8001`.
- **Frontend:** `VITE_API_URL` only (`frontend/src/apiConfig.ts`).  
  `.env.development` → `http://127.0.0.1:8001`.  
  For Docker API use `http://127.0.0.1:8000`.  
- CORS still allows `http://localhost:5173` and `http://127.0.0.1:5173`.

### Discover limit
`DiscoverRequest.limit` default **1**, range **1..DISCOVER_MAX_LIMIT (100)**.  
Choice: 100 is above `/ingest/run`’s max of 10 (useful previews) but far below ~1,048 allowlisted files, so one HTTP call cannot hash the whole tree.

### Registration race
`register_file` still SELECTs first, then on concurrent insert catches `IntegrityError`, rolls back, and returns the existing row **without** changing `ingest_status` or metadata. Unique `relative_path` stays enforced.

### Remaining limitations
- No API auth yet.
- Frontend throws at startup if `VITE_API_URL` is missing (copy `.env.example`).

---

## Assignment 12 — Fresh inventory + eligibility

- Re-scanned `D:\data` read-only (1,364 files / 5.48 GB).
- Report: [`docs/ELIGIBILITY_REPORT.md`](ELIGIBILITY_REPORT.md) + refreshed `inventory_scan_raw.json`.
- Taxonomy: `eligible_hashed`, `over_size`, `skipped_zip`, `duplicate_hash`, `needs_ocr`, `parse_failed`.

---

## Assignment 13 — Page-streamed PDF parse

- `extract_pdf_pages_with_errors` uses `load_page(i)` per page; closes in `finally`.
- Per-page errors recorded; parse duration tracked.
- Verified mega Audit PDF opens with 126 pages without loading full text into one string.

---

## Assignment 14 — Batch embed + Celery waves

- `embed_texts` batches (`EMBED_BATCH_SIZE`) with exponential backoff on rate/timeouts.
- `INGEST_RUN_MAX_LIMIT=50`, `DISCOVER_MAX_LIMIT=200`.
- `ingest_progress` table + `GET /ingest/progress` + `POST /ingest/jobs/wave`.
- Celery: pipeline + wave tasks with autoretry.
- Hash dedupe skips duplicate `content_hash` paths.

### Wave results (2026-11-23)

- Dry-run + write waves **10** and **50** ran.
- Registered ~39 docs; **~8,904 chunks** in Postgres.
- Embedding blocked by **invalid OpenAI API key (401)**; Qdrant briefly emptied when delete-before-embed ran then failed — **fixed** by embedding *before* delete+upsert.
- Resume embeds: `python backend/scripts/embed_pending.py` after fixing `.env` key (no quotes).

---

## 2026-11-23 — Assignment A12 (Safe Qdrant consistency repair)

### Concepts

- **Postgres is the chunk ID authority.** Qdrant point IDs must equal current `document_chunks.id` values; payload must carry matching `document_id` / `chunk_id`.
- **Re-chunk without delete-by-document leaves orphans.** Old point IDs survive while new IDs are upserted → `q > pg` (often ~2×).
- **Status can lie.** `ingest_status=embedded` with zero Qdrant points means retrieval misses those chunks.
- **Controlled repair:** never auto-select the corpus; require explicit `--ids` and `--execute`. Default is dry-run inspect only.
- **Reuse embed-first service:** `embed_document` embeds before `delete_points_for_document` + upsert so OpenAI failures do not wipe existing vectors.

### What we implemented

- `app/ingest/repair_qdrant.py` — inspect / verify / repair one explicit ID list.
- `app/ingest/qdrant_store.list_points_for_document` — read-only scroll by `document_id`.
- `scripts/repair_qdrant_documents.py` — CLI dry-run unless `--execute`.
- Tests in `tests/test_repair_qdrant.py` (mocked Qdrant/OpenAI).

### Audit targets (`docs/FINAL_READINESS_AUDIT.md`)

- 24 over-count docs (C1): 149,129,131,177,142,156,112,113,109,172,176,167,141,166,168,125,102,108,81,83,174,121,157,84
- Zero-vector embedded (C2): 1, 179
- Pending chunked (C3): 496

### Safety

- Do **not** run `--execute` until mentor approval.
- Never touch `rag_docs` or `D:\data\qdrant_db`.

