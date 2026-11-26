# CA_AGENT — D6.3 Initial Audit

**Date:** 2026-11-26  
**Inputs:** D6.1 / D6.2 reports + live DB/Qdrant probes  
**Approvals in force:** CGST ingest · metadata backfill · GIN/tsvector · targeted re-index of new/affected docs

---

## 1. GST coverage

| Probe | Result |
|---|---|
| Paths with CGST / GST Act / GST Rules | **0** before D6.3 |
| `doc_type=statute` embedded | 344 (mostly RBI Master Directions / Acts — not CGST) |
| `doc_type=rules` embedded | 15 (RBI regulations — not CGST Rules) |
| `Audit_Tax/*` | 9 docs, all `doc_type=other` |
| Rule 46 outside bank GN | **0** chunks (D6.2) |

## 2. Source acquisition plan

| Document | URL | Status |
|---|---|---|
| CGST Act (CBIC as on 31.08.2021) | `https://cbic-gst.gov.in/pdf/CGST-Act-Updated-31082021.pdf` | **Acquired** · text extractable · s.16/s.17 present |
| CGST Rules (CBIC as on 18.04.2018) | `https://cbic-gst.gov.in/pdf/cgst-rules-18042018.pdf` | **Acquired** · Rule 46/37 present |
| GST Council Part A 01.06.2021 | page lists PDF; direct URL 404 | **Not acquired** — blocker noted; 2018 CBIC Rules used for Rule 46 coverage |

Storage: `D:\data\statutory_gst\` (new files only; originals untouched) + project copy under `statutory_sources/gst/` with `SOURCE_VERIFICATION.json`.

## 3. Metadata problem

- Path heuristic `classify_doc_type` never maps `Audit_Tax` → statute/rules.
- Soft preferred_doc_types ineffective for GST packs.
- Backfill must use **content/title evidence**, not path alone.

## 4. FTS architecture

- Query: `to_tsvector('english', text) @@ plainto_tsquery(...)` per call.
- Indexes: PK + `(document_id, page, chunk_index)` + `document_id` — **no GIN**.
- `EXPLAIN ANALYZE`: seq scan ~3.4s+; live `fts_ms` often 5–8s.
- No Alembic present today → introduce reversible SQL/Alembic migration for stored `tsvector` + GIN.

## 5. Ingest workflow (reuse)

`discover` / `register_file` / `parse_document` / `chunk_document` / `embed_document` under `DATA_ROOT=/data`.  
Targeted script will register only `statutory_gst/*.pdf` and run parse→chunk→embed for those IDs.

## 6. Risks & rollback

| Risk | Mitigation |
|---|---|
| Stale Act/Rules vs 2024–25 amendments | Document version dates; prefer CBIC HTML for deltas later |
| GIN migration lock time | CONCURRENTLY where possible; backup first |
| Metadata misclassification | Export before/after; content-based rules; rollback SQL |
| Qdrant payload drift | Update payloads only for touched document_ids |

Rollback: restore `documents.doc_type` from export; `DROP INDEX` + drop `search_tsv`; delete only new statutory document rows + their Qdrant points by `document_id` filter (not collection recreate).

## 7. Implementation order

1. Backup → 2. Ingest CGST PDFs → 3. Metadata backfill → 4. GIN/tsvector → 5. Wire FTS SQL → 6. Bench/tests → 7. Final report.
