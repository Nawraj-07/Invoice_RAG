# CA_AGENT — Final Ingestion and Retrieval Readiness Audit

**Audit mode:** READ-ONLY  
**Project root:** `D:\workspace\CA_AGENT`  
**Audited at (local):** 2026-11-23  
**Collections touched:** `CA_AGENT_chunks` only (Compose Qdrant). Legacy `rag_docs` / `D:\data\qdrant_db` were **not** opened.  
**Actions taken:** SQL `SELECT` only; Qdrant `get_collection` / `scroll` / `count` / `retrieve` only. No writes, deletes, upserts, ingest runs, OCR, ZIP extraction, Docker rebuilds, or secret changes.

---

## A. Executive summary

| Question | Verdict |
|----------|---------|
| Is the dataset fully ingested? | **No.** ~97.6% of registered docs are `embedded`, but 19 registered docs remain incomplete (1 chunked, 7 needs_ocr, 11 discovered non-PDF). Inventory-scale corpus still has duplicate/unregistered allowlisted PDFs outside the registry. |
| Is Qdrant consistent with PostgreSQL? | **No.** Qdrant has **140,202** points vs **137,830** Postgres chunks (**+2,372**). Root cause: **3,978 orphan** points (IDs absent from Postgres) minus **1,606** current chunk IDs missing from Qdrant. |
| Is retrieval ready? | **Mostly yes, with caveats.** Search uses the correct collection, model, and dimensions. Orphan vectors and two “embedded” docs with **zero** vectors can pollute or omit evidence. |
| Is the chatbot ready for testing? | **Conditionally yes** for smoke tests on the indexed PDF corpus. **Not** ready to claim full-corpus or OCR/non-PDF coverage. Prefer `dry_run` hit previews first; then limited live Ask. |

**Bottom line:** The RAG path (discover → parse → chunk → embed → Qdrant → `/chat`) is wired and largely populated for PDFs. Fix orphan vectors and finish the one pending embed (doc **496**) before treating results as production-trustworthy.

---

## B. Actual metrics

### B.1 PostgreSQL (verified)

| Metric | Count |
|--------|------:|
| Registered documents | **804** |
| `embedded` | **785** (97.6%) |
| `chunked` | **1** |
| `discovered` | **11** |
| `needs_ocr` | **7** |
| `document_pages` | **27,091** |
| `document_chunks` | **137,830** |
| Chunks on `embedded` docs | **137,146** |
| Chunks on non-embedded docs | **684** (all on doc 496) |
| Empty-text chunks (`char_count=0`) | **0** |
| Duplicate `relative_path` | **0** |
| Duplicate `(document_id, page_number, chunk_index)` | **0** |
| Duplicate `content_hash` groups among registered docs | **0** |
| Embedded docs with zero chunks | **0** |
| Embedded docs with zero pages | **0** |
| Chunk ID range | min **4**, max **171,921** (sequence last_value **171921** — gaps from re-chunk deletes) |

### B.2 Pages / chunks by status

| Status | Docs | Pages | Chunks |
|--------|-----:|------:|-------:|
| embedded | 785 | 26,489 | 137,146 |
| chunked | 1 | 172 | 684 |
| needs_ocr | 7 | 430 | 0 |
| discovered | 11 | 0 | 0 |

### B.3 Qdrant `CA_AGENT_chunks` (verified)

| Metric | Value |
|--------|-------|
| Points | **140,202** |
| Indexed vectors (approx) | 139,454 |
| Status | green |
| Vector size | **1536** |
| Distance | **Cosine** |
| Sample vector lengths | 1536, 1536, 1536 |
| Payload fields checked | `document_id`, `chunk_id`, `page_number`, `chunk_index`, `relative_path`, `text`, `char_count` — **no missing keys** on full scroll |
| Point `id` vs payload `chunk_id` mismatches | **0** |
| Points with unknown `document_id` | **0** |
| Configured collection (settings) | `CA_AGENT_chunks` |
| Configured model / dims | `text-embedding-3-small` / **1536** |

### B.4 Consistency arithmetic (the +2,372 discrepancy)

```
Qdrant points                 140,202
Postgres chunks               137,830
────────────────────────────────────
Net excess                      2,372

Orphan Qdrant point IDs
  (not in document_chunks)      3,978
Current Postgres chunk IDs
  missing from Qdrant           1,606
────────────────────────────────────
3,978 − 1,606                 = 2,372  ✓
```

### B.5 Embedding / chat config (code)

| Setting | Value |
|---------|-------|
| `EMBEDDING_MODEL` | `text-embedding-3-small` |
| `EMBEDDING_DIMS` | 1536 |
| `QDRANT_COLLECTION` | `CA_AGENT_chunks` |
| `CHAT_MODEL` | `gpt-4o-mini` |
| Frontend API | `VITE_API_URL=http://127.0.0.1:8001` → `POST /chat` |

### B.6 Corpus coverage (inventory vs registry)

From `docs/DATA_INVENTORY.md` (2026-11-19): ~**1,002** PDFs / ~**1,048** allowlisted files on disk; **312** ZIPs denied.

| Registry extension | Status | Count |
|--------------------|--------|------:|
| `.pdf` | embedded | 785 |
| `.pdf` | chunked | 1 |
| `.pdf` | needs_ocr | 7 |
| `.txt` | discovered | 8 |
| `.pptx` | discovered | 2 |
| `.xlsx` | discovered | 1 |

Registered PDFs total **793**. Remaining on-disk allowlisted PDFs are largely unexplained by this audit beyond known **hash-dedupe skips** during ingest waves (inventory had **30** duplicate hash groups). No live rediscovery was run (would walk `D:\data`).

---

## C. Problems found

### C1. Orphan Qdrant vectors after re-chunk / re-embed
- **Severity:** High
- **Evidence:** 3,978 Qdrant point IDs absent from `document_chunks`. **24** embedded docs have more Qdrant points than current Postgres chunks; **22** are exactly **2×** (classic “old IDs + new IDs”).
- **Affected (extras = q − pg):** 149(+758), 129(+437), 131(+395), 177(+391), 142(+321), 156(+214), 112(+190), 113(+187), 109(+134), 172(+115), 176(+104), 167(+101), 141(+90), 166(+89), 168(+80), 125(+77), 102(+62), 108(+53), 81(+36), 83(+33), 174(+24), 121(+22), 157(+10), 84(+7).
- **Cause (code history):** `chunk_document` deletes Postgres rows and inserts new IDs. Assignment 10 added `delete_points_for_document` before upsert, but orphans remain from earlier runs and/or incomplete deletes. Sample orphan payload still points at live embedded docs (e.g. doc 81, old chunk IDs 29507+).
- **Impact:** Retrieval can return stale chunk text that no longer exists in Postgres; citations may reference dead `chunk_id`s.
- **Recommended fix (do not run in this audit):** For each over-count `document_id`, call `delete_points_for_document` then re-`embed_document` (or delete only point IDs ∉ current chunk ID set). Verify `count(document_id) == chunk_count`.

### C2. Embedded documents with zero Qdrant points
- **Severity:** Critical (for those docs)
- **Evidence:**
  - Doc **1** `sample_bot_hans_sumitron.pdf` — status `embedded`, 3 chunks (IDs 4–6), **0** Qdrant points.
  - Doc **179** `raw/itr_downloads/2021-22/General/Instructions_ITR2_AY2021_22.pdf` — status `embedded`, **871** chunks, **0** Qdrant points.
- **Impact:** Status lies; these 874 chunks are invisible to `/chat` retrieval.
- **Recommended fix:** Re-run `embed_document` for IDs 1 and 179 (after API key health check). Do not trust `ingest_status` alone.

### C3. Pending chunked document not embedded
- **Severity:** High (single doc)
- **Evidence:** Doc **496** `raw/rbi_downloads/Notifications/Master_Directions/246MD.PDF` — `chunked`, 172 pages, **684** chunks, **0** Qdrant points. Accounts for 684 of the 1,606 missing chunk IDs.
- **Recommended fix:** `python backend/scripts/embed_pending.py` (or embed ID 496 only) once OpenAI auth is confirmed.

### C4. needs_ocr PDFs (empty text extraction)
- **Severity:** Medium (expected without OCR)
- **Evidence:** 7 docs, 430 pages, **all** `char_count=0`, 0 chunks. Includes mega Audit PDFs (e.g. Audit_0006 ~356 MB registered; pages recorded empty).
- **IDs:** 12, 37, 40, 41, 42, 43, 326.
- **Cause:** PyMuPDF text extract returns empty → `chunk_document` sets `needs_ocr`. No OCR pipeline exists.
- **Recommended fix:** Explicit OCR assignment (approval-gated); until then exclude from “full corpus ready” claims.

### C5. Non-PDF allowlisted formats never parsed
- **Severity:** Medium
- **Evidence:** 11 `discovered` docs: 8 `.txt`, 2 `.pptx`, 1 `.xlsx`. `parse_document` raises `Only PDF documents can be parsed.` Allowlist in `constants.py` still includes txt/docx/xlsx/pptx/json.
- **Impact:** Company-law / municipal text and bank audit decks are registered but unavailable to RAG.
- **Recommended fix:** Add format-specific parsers, or narrow the allowlist to PDF until parsers exist.

### C6. Re-chunk orphans possible again on crash window
- **Severity:** Medium
- **Evidence:** `embed_service.py` documents: embed → `delete_points_for_document` → upsert; crash between delete and upsert can leave zero points. Status flips to `embedded` only after upsert, but orphans from **Postgres delete without Qdrant delete** still occur if chunk runs without a following successful embed cleanup.
- **Recommended fix:** Always delete-by-`document_id` before upsert after any re-chunk; add a consistency job comparing chunk IDs ↔ point IDs.

### C7. Weak / unfiltered retrieval for “no evidence”
- **Severity:** Medium
- **Evidence:** `search_chunks` always returns top-`limit` (default 3) with **no score threshold**. `answer_from_chunks` treats any non-empty hit list as grounded firm evidence. General-knowledge path only runs when hits are **empty** (almost never if the collection has points).
- **Impact:** Off-topic questions still get three weakly related chunks and a “grounded” answer.
- **Recommended fix:** Score floor and/or “insufficient evidence” branch before calling the grounded prompt.

### C8. Chat API default `dry_run=True`
- **Severity:** Low
- **Evidence:** `ChatRequest.dry_run: bool = True` in `main.py`. Frontend **Ask** sends `dry_run: false`; raw API clients that omit the field only get hit previews.
- **Recommended fix:** Document clearly; optional default flip after testing.

### C9. Partial missing current chunk IDs on some over-count docs
- **Severity:** Medium
- **Evidence:** 1,606 missing PG→Q IDs = 871 (doc 179) + 684 (doc 496) + 3 (doc 1) + **~48** others (aligned with partial gaps on docs that also retain orphans, e.g. historical 99/103 pattern). Net still over for those docs.
- **Recommended fix:** Same as C1 — delete-by-document + full re-embed.

### C10. Inventory vs registry gap not fully measured live
- **Severity:** Low (audit scope)
- **Evidence:** Inventory ~1,002 PDFs vs 793 registered PDFs. Full rediscovery was not run (read-only audit; expensive walk). Ingest scripts skip duplicate `content_hash`.
- **Recommended fix:** Optional read-only discover report comparing disk allowlist to `documents.relative_path` / hashes.

---

## D. Remaining ingestion work

### D.1 Must embed (text already chunked)

| ID | Path | Chunks | Pages |
|---:|------|-------:|------:|
| 496 | `raw/rbi_downloads/Notifications/Master_Directions/246MD.PDF` | 684 | 172 |

### D.2 Must re-embed (status embedded but 0 Qdrant points)

| ID | Path | Chunks |
|---:|------|-------:|
| 1 | `sample_bot_hans_sumitron.pdf` | 3 |
| 179 | `raw/itr_downloads/2021-22/General/Instructions_ITR2_AY2021_22.pdf` | 871 |

### D.3 Orphan cleanup + re-embed (24 docs with q > pg)

See list in **C1**. Priority: largest extras first (149, 129, 131, 177, …).

### D.4 needs_ocr (blocked without OCR)

| ID | Path | Pages | Size (bytes) |
|---:|------|------:|-------------:|
| 12 | `raw/Life of Assests_Depreciation_Pg.835-839.pdf` | 5 | 7,777,397 |
| 37 | `raw/itr_downloads/2007-08/General/TAXPAYERS-CHARTER-hindi.pdf` | 4 | 2,302,892 |
| 40 | `Audit_Tax/Audit_0003_FIXED3.pdf` | 26 | 78,276,818 |
| 41 | `Audit_Tax/Audit_0005_FIXED5.pdf` | 86 | 227,990,816 |
| 42 | `Audit_Tax/Audit_0006_FIXED6.pdf` | 126 | 373,352,575 |
| 43 | `Audit_Tax/Audit_0008_0001_FIXED1.pdf` | 98 | 310,093,376 |
| 326 | `raw/rbi_downloads/Legal_Framework/Regulations/Credit Information Companies Regulations, 2006.pdf` | 85 | 1,206,666 |

### D.5 discovered — no parser yet

| ID | Ext | Path |
|---:|-----|------|
| 10 | .pptx | `raw/HARYANA MUNICIPAL ACCOUNT CODE, 2025 Rajesh Manocha CAO (2) - Copy.pptx` |
| 11 | .txt | `raw/haryana_municipal_grants_ch14.txt` |
| 13 | .txt | `raw/mohua_ulb_accounting_framework.txt` |
| 16 | .txt | `raw/official/MCA_section_135_csr.txt` |
| 17 | .pptx | `raw/Rag/BANK AUDIT 2026_presentation.pptx` |
| 18 | .xlsx | `raw/Rag/Bank_Branch_Audit_SA_Checklist_Template.xlsx` |
| 21 | .txt | `raw/Rag/company_law.txt` |
| 22 | .txt | `raw/Rag/company_law1.txt` |
| 23 | .txt | `raw/Rag/Compnay_law_V2.txt` |
| 28 | .txt | `raw/Rag/scraped_content.txt` |
| 29 | .txt | `raw/Rag/scraped_content_2.txt` |

### D.6 Parsing / chunking implementation notes (no code changes)

- **PDF parse:** page-streamed via PyMuPDF (`load_page` per page); NUL bytes stripped; per-page errors recorded as empty text.
- **Large PDFs:** streamed parse exists; mega Audit files registered but yield empty text → `needs_ocr`.
- **Chunking:** fixed 500 / overlap 100 characters, per page; not semantic/hierarchical.
- **Reprocess hazard:** Postgres chunk rows replaced; Qdrant orphans if delete-by-document does not run or fails.

---

## E. Retrieval readiness

| Check | Status |
|-------|--------|
| Frontend calls `POST {API_URL}/chat` | **Pass** (`App.tsx`, port 8001 via `.env.development`) |
| Query embedding = same model/dims as index | **Pass** (`embed_texts` → `text-embedding-3-small` / 1536) |
| Search collection | **Pass** `CA_AGENT_chunks` (refuses `rag_docs`) |
| Payload includes text + path + page | **Pass** |
| Grounded system prompt | **Pass** (“only provided context…”) |
| Empty-hit general knowledge path | **Pass** in code; **rarely reached** with a full index (see C7) |
| Sources traceable to path/page/chunk_id | **Pass** for current points; **stale** for orphan IDs |
| Score threshold / rerank / hybrid sparse | **Missing** |
| Domain / ACL filters | **Missing** |
| Chat history / sessions | **Missing** |
| Consistency of all embedded docs in Qdrant | **Fail** (C1, C2) |
| Non-PDF + OCR coverage | **Fail** (D.4, D.5) |

**Chatbot wiring:** Ready for testing against the ~785 embedded PDFs, knowing answers may cite orphan chunks and will miss docs 1, 179, 496 until re-embedded.

---

## F. Recommended execution plan (smallest safe sequence)

Do **not** start a full-corpus re-ingest. Sequence:

1. **Verify OpenAI auth** (read-only models/embeddings ping). Stop if 401.
2. **Embed pending:** document **496** via `embed_pending.py` or targeted embed.
3. **Repair zero-vector “embedded” docs:** re-embed **1** and **179**.
4. **Orphan cleanup (Assignment next):** for each of the 24 over-count docs — `delete_points_for_document(document_id)` then `embed_document` — or a dedicated script that deletes point IDs not in current `document_chunks`. Re-measure until `points_count == 137830 + newly_embedded`.
5. **Smoke retrieval:** `POST /chat` with `dry_run=true` on known invoice/RBI questions; confirm hit paths/pages.
6. **Limited live Ask** (`dry_run=false`) on 3–5 questions; inspect `grounded` / sources.
7. **Defer:** OCR (7 docs), non-PDF parsers (11 docs), score threshold / hybrid search, full disk rediscovery.

---

## Appendix — Code paths reviewed

| Area | Files |
|------|-------|
| Models | `backend/app/models/document.py`, `document_page.py`, `document_chunk.py` |
| Parse | `parse_pdf.py`, `parse_service.py` |
| Chunk | `chunking.py`, `chunk_service.py` |
| Embed | `embed.py`, `embed_service.py`, `qdrant_store.py` |
| Scripts | `ingest_full_corpus.py`, `embed_pending.py`, `run_service.py` |
| Chat | `retrieve.py`, `answer.py`, `main.py` (`/chat`) |
| Frontend | `frontend/src/App.tsx`, `apiConfig.ts`, `.env.development` |

---

## Appendix — Audit commands (reference)

Read-only only: SQLAlchemy/`text()` SELECTs; `QdrantClient.get_collection`, `scroll`, `count`, `retrieve`. No mutating Qdrant or SQL statements were issued.
