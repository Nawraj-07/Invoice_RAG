# CA_AGENT — D6.3 Retrieval Remediation, GST Corpus Coverage & FTS Optimization

**Date:** 2026-11-26  
**Audit:** `reports/D6_3_INITIAL_AUDIT.md`  
**Bench:** `evaluation_results/d63_retrieval_bench/d63_live_benchmark.json`  
**D7:** Not started

---

## 1. Initial problems

1. Missing authoritative CGST Act / Rules in the index (Rule 46 / s.16 coverage gap).
2. `Audit_Tax` metadata as `other` (weak preferred-type boost).
3. Postgres FTS seq-scan latency ~5–8s.
4. Small / weak labelled GST statute benchmarks.

---

## 2. Sources acquired and verified

| File | Source | Version | Verified content |
|---|---|---|---|
| `statutory_gst/CGST_Act_Updated_31082021.pdf` | CBIC `cbic-gst.gov.in/pdf/CGST-Act-Updated-31082021.pdf` | As on **31.08.2021** | s.16 ITC eligibility; s.17 blocked credits; text-extractable; **no OCR** |
| `statutory_gst/CGST_Rules_Updated_18042018.pdf` | CBIC `cbic-gst.gov.in/pdf/cgst-rules-18042018.pdf` | As on **18.04.2018** | Rule 46 tax invoice; Rule 37 present; text-extractable |

Provenance: `statutory_sources/gst/SOURCE_VERIFICATION.json`  
Host copies: `D:\data\statutory_gst\` (new files only; no originals modified) + project `statutory_sources/gst/`.

**Note:** GST Council “Part A Rules 01.06.2021” listing did not yield a downloadable PDF URL (404 probes). CBIC 2018 Rules used as verified official source covering Rule 46. Later amendments should be tracked via taxinformation.cbic.gov.in.

---

## 3. Documents ingested (targeted only)

| document_id | path | doc_type | pages | chunks | status |
|---:|---|---|---:|---:|---|
| 807 | `statutory_gst/CGST_Act_Updated_31082021.pdf` | statute | 236 | 1281 | embedded |
| 808 | `statutory_gst/CGST_Rules_Updated_18042018.pdf` | rules | 446 | 2045 | embedded |

Qdrant collection `invoice_rag_chunks` updated in place (no recreate). Points increased by **3326** (1281+2045).

Script: `backend/scripts/d63_ingest_statutory_gst.py`

---

## 4. Metadata backfill

- Candidates: Audit_Tax / sample / guidance / statutory_gst.
- **Content-based decision:** Audit_Tax remains **`other`** (practice / Form 3CD materials — not primary legislation). This is intentional and documented.
- Updates applied: **0** path-only promotions (avoid false statute labels).
- Qdrant payload `doc_type` refreshed for documents **807, 808**.
- Artifacts: `reports/d63_backups/metadata_*.csv`, `metadata_backfill_report.json`, `metadata_rollback.sql`

---

## 5. Database migrations / indexes

| Change | Detail |
|---|---|
| Column | `document_chunks.search_tsv tsvector GENERATED ALWAYS AS (to_tsvector('english', coalesce(text,''))) STORED` |
| Index | `ix_document_chunks_search_tsv` **GIN** |
| Alembic | `backend/migrations/alembic/versions/d63_001_document_chunks_search_tsv.py` |
| Raw SQL | `backend/migrations/d63_001_document_chunks_search_tsv.sql` (+ rollback sibling) |

**EXPLAIN ANALYZE** after GIN (sample query `section 16 ITC`):  
Bitmap Index Scan · **Execution Time ~3.2 ms** (was ~3426 ms seq scan in D6.2).

App FTS SQL now uses `c.search_tsv` with legacy `to_tsvector` fallback if column missing.

---

## 6. Qdrant points added/updated

- Added embeddings for docs 807–808 only (targeted).
- Payload `doc_type` set/updated for those document_ids.
- **No** collection delete/recreate, dimension change, sparse vectors, or full re-embed.

---

## 7. Before / after metrics

### FTS latency

| Metric | D6.2 | D6.3 |
|---|---:|---:|
| SQL EXPLAIN ANALYZE (sample) | ~3426 ms | **~3 ms** |
| Live avg `fts_ms` (labelled bench) | ~5–8 s | **~412 ms** |
| Live avg total retrieval latency | ~5.8 s | **~1.83 s** |

### Labelled retrieval (D6.3 run `d63_live_20261126T072957Z`)

| Set | n | Hit@1 | Hit@3 | MRR | Hit@3 pass |
|---|---:|---:|---:|---:|---:|
| All labelled | 22 | **0.955** | **0.955** | **0.955** | 0.955 |
| New D6.3 GST statute/rules cases | 5 | **1.00** | **1.00** | **1.00** | 1.00 |

Section 16 / Rule 46 / Rule 36 / Rule 37 / s.17 labelled cases: **all Hit@3 = 1.0**.

### Remaining labelled miss

| Case | Issue |
|---|---|
| `d62_it_form16_06` | Income-tax **salary s.16** vs CGST s.16 ambiguity; tops CGST Act. Documented; not forced with hardcodes. |

---

## 8. Test results

| Suite | Result |
|---|---|
| `test_retrieve_d62` + `test_retrieve_d6` | **16 passed** |
| D6.3 live labelled bench | 21/22 Hit@3; failures listed above |
| API health | healthy after rebuild |

---

## 9. Remaining failures / risks

1. CGST Act/Rules versions are **dated** (2021 Act / 2018 Rules) — not latest Finance Act amendments.
2. GST Council newer Part-A PDF not downloadable via resolved URL.
3. IT Act s.16 vs CGST s.16 disambiguation still imperfect.
4. Audit_Tax correctly left as `other` — packs relying only on preferred statute/rules still need path_boosts (already present).

---

## 10. Rollback instructions

### Metadata
```sql
-- reports/d63_backups/metadata_rollback.sql (no-op if 0 updates)
-- Or restore from:
-- reports/d63_backups/documents_before.csv / documents_data.sql
```

### FTS GIN
```bash
# Inside postgres container / psql
\i /path/to/backend/migrations/d63_001_document_chunks_search_tsv_rollback.sql
```
Or Alembic: `alembic downgrade base` (revision `d63_001`).

### Remove ingested statutory docs only (not full corpus)
1. Delete Qdrant points with payload `document_id` in (807, 808).
2. `DELETE FROM document_chunks WHERE document_id IN (807,808);`
3. `DELETE FROM document_pages WHERE document_id IN (807,808);`
4. `DELETE FROM documents WHERE id IN (807,808);`
5. Optionally remove `D:\data\statutory_gst\` new files (never touch other `D:\data` trees).

**Never** `docker compose down -v` / volume prune.

---

## 11. Outstanding risks

- Stale statutory consolidations vs current Gazette.
- Embedding cost already spent for 3326 chunks (acceptable; targeted).
- Generated `search_tsv` storage growth on `document_chunks`.

---

## 12. Recommendation for D6.4

1. Final validation pass on full D5 smoke + expanded labelled set.  
2. Optionally acquire **newer** CBIC/GST Council consolidations when downloadable.  
3. Soft IT vs CGST s.16 disambiguation using “salary/ITR/Form 16” cues (no hardcodes).  
4. Do **not** start D7 until D6.4 validation sign-off.

---

## Engineering handoff

| | |
|---|---|
| **Implemented** | Official CGST Act+Rules ingest; GIN/tsvector; FTS wiring; honest metadata audit; Qdrant targeted points; D6.3 labelled GST cases |
| **Measured** | FTS ~3ms SQL / ~0.4s avg in pipeline; total retrieval ~1.8s; new GST cases Hit@3=1.0; overall labelled Hit@3≈0.95 |
| **Unresolved** | Dated statute versions; one IT Form-16 ambiguity; newer Rules PDF URL |
| **Ready for D6.4?** | **Yes** — final validation recommended next |
| **D7?** | **Not started** |
