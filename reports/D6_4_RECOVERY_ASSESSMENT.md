# CA_AGENT — D6.4 Recovery Assessment

**Date:** 2026-11-26  
**Scope:** Assess existing `reports/d63_backups/` and related rollback artifacts.  
**Not performed:** Full `document_chunks` dump, volume snapshot, or new massive backup job.

---

## 1. Inventory of existing backup artifacts

| Artifact | Path | Size (approx) | Purpose |
|---|---|---:|---|
| Documents CSV | `reports/d63_backups/documents_before.csv` | ~162 KB | Pre-D6.3 documents registry export |
| Documents data SQL | `reports/d63_backups/documents_data.sql` | ~340 KB | `documents` table data dump |
| Documents schema SQL | `reports/d63_backups/documents_schema.sql` | ~5 KB | `documents` table DDL |
| Metadata before | `reports/d63_backups/metadata_before_candidates.csv` | ~1 KB | Candidate doc_type snapshot |
| Metadata after | `reports/d63_backups/metadata_after_candidates.csv` | ~0.7 KB | Post-backfill candidate snapshot |
| Metadata report | `reports/d63_backups/metadata_backfill_report.json` | ~2.5 KB | Backfill decisions (0 promotions) |
| Metadata rollback SQL | `reports/d63_backups/metadata_rollback.sql` | 15 B | Empty transaction (`BEGIN; COMMIT;`) — no row updates to reverse |
| FTS migration SQL | `backend/migrations/d63_001_document_chunks_search_tsv.sql` | — | Forward GIN/`search_tsv` |
| FTS rollback SQL | `backend/migrations/d63_001_document_chunks_search_tsv_rollback.sql` | — | Drop index + drop generated column |
| Source PDFs | `statutory_sources/gst/` + `D:\data\statutory_gst\` | — | Verified CGST Act/Rules files for re-ingest |
| Provenance | `statutory_sources/gst/SOURCE_VERIFICATION.json` | — | URLs, version dates, verification notes |

---

## 2. Classification

### Verified recoverable

| Item | How |
|---|---|
| `documents` table schema | Restore from `documents_schema.sql` |
| `documents` row inventory (pre-D6.3 + context) | `documents_data.sql` / `documents_before.csv` |
| FTS schema change (`search_tsv` + GIN) | Reversible via `d63_001_document_chunks_search_tsv_rollback.sql` without deleting chunk rows |
| CGST Act / Rules **source files** | Present under project + `D:\data\statutory_gst\`; can re-ingest docs 807/808 via targeted ingest script |
| Metadata intent | Report shows **0** doc_type promotions; rollback SQL intentionally empty |

### Partially recoverable

| Item | Limitation |
|---|---|
| Documents **807 / 808** registry + chunks | Sources exist → **re-ingest** restores content; IDs may change unless re-inserted carefully. Existing DB rows/Qdrant points are not snapshotted as a point-in-time dump. |
| Qdrant payloads for 807/808 | Can be rebuilt by re-embedding after re-ingest; **no Qdrant snapshot** of those points exists in `d63_backups/` |
| Pre-D6.3 documents metadata | CSV/SQL cover `documents`, not chunk-level text or vectors |

### Missing backup coverage

| Item | Status |
|---|---|
| Full `document_chunks` table dump | **Not completed.** Large dump was cancelled intentionally; do not treat as done. |
| Full Postgres logical dump / base backup | Missing |
| Qdrant collection snapshot / volume backup of `rag_bot_qdrant_storage` | Not present under `reports/d63_backups/` |
| Redis state | Not backed up (ephemeral/task state; acceptable for retrieval corpus) |
| Point-in-time recovery runbook with tested restore drill | Not validated in D6.4 |

---

## 3. Can FTS migration be reversed?

**Yes**, at schema level:

```sql
-- from backend/migrations/d63_001_document_chunks_search_tsv_rollback.sql
DROP INDEX CONCURRENTLY IF EXISTS ix_document_chunks_search_tsv;
ALTER TABLE document_chunks DROP COLUMN IF EXISTS search_tsv;
```

Application FTS has a legacy `to_tsvector` fallback if the column is absent. Reversing FTS would restore D6.2-class FTS latency risk; it does **not** remove documents 807/808.

---

## 4. Can documents 807 and 808 be restored?

| Path | Feasible? | Notes |
|---|---|---|
| Re-ingest from verified PDFs | **Yes** | Preferred; sources + `SOURCE_VERIFICATION.json` available |
| Restore from `document_chunks` dump | **No** | Dump does not exist |
| Restore Qdrant points from backup file | **No** | No Qdrant snapshot in d63_backups |
| Recreate from `documents_data.sql` alone | **Partial** | Registry only; not chunks/embeddings |

---

## 5. Qdrant restoration documentation

- Live collection `invoice_rag_chunks` currently has **141,156** points (green).
- D6.3 added 3,326 points for docs 807–808 in place (no collection recreate).
- **No documented offline restore** of those points from `reports/d63_backups/`.
- Operational recovery = re-run targeted embed ingest against surviving Postgres chunk rows, or full re-ingest from PDF if chunks are lost.

---

## 6. Honesty statement on the cancelled dump

The attempted full `document_chunks` backup was **stopped on purpose** due to size/runtime.  
**It is not a completed full database backup.**  
Targeted document/metadata backups exist and are useful, but they are **not** sufficient alone for production disaster recovery of the retrieval corpus.

---

## 7. Recommended future backup strategy (targeted, non-blocking for D7)

1. **Nightly logical dump** of `documents` (already small) + incremental strategy for chunks.
2. **Chunk backup by document_id ranges** or `COPY ... WHERE document_id IN (...)` for newly ingested statute packs — avoid one monolithic dump.
3. **Qdrant snapshot** API / volume-consistent backup of `rag_bot_qdrant_storage` after major ingest waves.
4. Keep **source PDFs + provenance JSON** as the ground-truth recovery path for statutory packs.
5. Quarterly **restore drill** into a disposable compose project (never `docker compose down -v` on production volumes).

---

## 8. Verdict for D6.4 gate

Recovery coverage is **adequate for the scoped D6.3 changes** (FTS reversible; statute sources re-ingestible; metadata rollback N/A).  
Recovery coverage is **insufficient for full production corpus loss** (no chunks dump, no Qdrant snapshot).

This does **not** block starting D7 engineering, provided the limitation remains documented and a targeted backup plan is scheduled before production cutover.
