# A14 — Missing Registration Investigation (READ-ONLY)

**Generated (UTC):** 2026-11-23T12:41:28.051265+00:00
**DATA_ROOT:** `D:\data`
**Unregistered allowlisted files:** **239** (PDF **209**, non-PDF **30**)

## 1. Summary

Compared a full filesystem allowlist walk (same rules as `discover.py`, **no writes**) against `documents.relative_path`.
For files ≤50MB, SHA-256 was computed and compared to existing `documents.content_hash` (SELECT only).
Files >50MB were **not** fully hashed.

## 2. Counts by extension

| Extension | Count |
|---|---:|
| `.pdf` | 209 |
| `.json` | 30 |

## 3. Counts by top directory

| Directory | Count |
|---|---:|
| `raw` | 239 |

### Subdirectory (top 15)

| Subdir | Count |
|---|---:|
| `raw/rbi_downloads` | 132 |
| `raw/itr_downloads` | 106 |
| `raw/ViewUploadFile 2.pdf` | 1 |

## 4. Size category

| Category | Count |
|---|---:|
| under_50mb | 239 |

HASH_MAX_BYTES = **52428800** (50 MB)

## 5. Exact reasons (categorized)

| primary_reason | Count |
|---|---:|
| `duplicate_content_hash_skipped_by_ingest` | 209 |
| `non_pdf_excluded_by_ingest_filter` | 30 |

### 5.1 Duplicate content hash (ingest skip)

**Count:** 209

Evidence from code (`backend/scripts/ingest_full_corpus.py`): after `discover_files(limit=None)`, PDFs whose `content_hash` is already in `seen_hashes` and whose `relative_path` differs from the existing document are counted as `skipped_dup` and **never call** `register_file`.

`register_file()` itself only dedupes by `relative_path` unique constraint — it does **not** skip by hash. The skip is ingest-script policy.

Sample (first 15):

- `raw/ViewUploadFile 2.pdf` → doc 14 `raw/ViewUploadFile (1).pdf`
- `raw/itr_downloads/2008-09/General/TAXPAYERS-CHARTER-hindi.pdf` → doc 37 `raw/itr_downloads/2007-08/General/TAXPAYERS-CHARTER-hindi.pdf`
- `raw/itr_downloads/2008-09/General/Vision-Mission-Document-Hindi.pdf` → doc 38 `raw/itr_downloads/2007-08/General/Vision-Mission-Document-Hindi.pdf`
- `raw/itr_downloads/2008-09/General/taxpayer-charter-english.pdf` → doc 36 `raw/itr_downloads/2007-08/General/taxpayer-charter-english.pdf`
- `raw/itr_downloads/2008-09/General/vision-mission-values-2020-07012011.pdf` → doc 39 `raw/itr_downloads/2007-08/General/vision-mission-values-2020-07012011.pdf`
- `raw/itr_downloads/2009-10/General/TAXPAYERS-CHARTER-hindi.pdf` → doc 37 `raw/itr_downloads/2007-08/General/TAXPAYERS-CHARTER-hindi.pdf`
- `raw/itr_downloads/2009-10/General/Vision-Mission-Document-Hindi.pdf` → doc 38 `raw/itr_downloads/2007-08/General/Vision-Mission-Document-Hindi.pdf`
- `raw/itr_downloads/2009-10/General/taxpayer-charter-english.pdf` → doc 36 `raw/itr_downloads/2007-08/General/taxpayer-charter-english.pdf`
- `raw/itr_downloads/2009-10/General/vision-mission-values-2020-07012011.pdf` → doc 39 `raw/itr_downloads/2007-08/General/vision-mission-values-2020-07012011.pdf`
- `raw/itr_downloads/2010-11/General/TAXPAYERS-CHARTER-hindi.pdf` → doc 37 `raw/itr_downloads/2007-08/General/TAXPAYERS-CHARTER-hindi.pdf`
- `raw/itr_downloads/2010-11/General/Vision-Mission-Document-Hindi.pdf` → doc 38 `raw/itr_downloads/2007-08/General/Vision-Mission-Document-Hindi.pdf`
- `raw/itr_downloads/2010-11/General/taxpayer-charter-english.pdf` → doc 36 `raw/itr_downloads/2007-08/General/taxpayer-charter-english.pdf`
- `raw/itr_downloads/2010-11/General/vision-mission-values-2020-07012011.pdf` → doc 39 `raw/itr_downloads/2007-08/General/vision-mission-values-2020-07012011.pdf`
- `raw/itr_downloads/2011-12/General/TAXPAYERS-CHARTER-hindi.pdf` → doc 37 `raw/itr_downloads/2007-08/General/TAXPAYERS-CHARTER-hindi.pdf`
- `raw/itr_downloads/2011-12/General/Vision-Mission-Document-Hindi.pdf` → doc 38 `raw/itr_downloads/2007-08/General/Vision-Mission-Document-Hindi.pdf`
- … and 194 more (see CSV)

### 5.2 Non-PDF allowlisted (ingest PDF-only filter)

**Count:** 30

Evidence: `ingest_full_corpus.py` builds `pdfs = [item for item in discovered if classification=='allow' and extension=='.pdf']`. Allowlisted `.json`/`.txt`/etc. are discovered but never registered by that job. Wave/`run_service` paths also skip non-PDF at parse.

- `raw/itr_downloads/2021-22/General/ITR-1_2021-22_MainSchema_V1.6.json` (.json) — non_pdf_excluded_by_ingest_filter
- `raw/itr_downloads/2021-22/General/ITR-2_2021-22_MainSchema_V1.6.json` (.json) — non_pdf_excluded_by_ingest_filter
- `raw/itr_downloads/2021-22/General/ITR-3_2021-22_MainSchema_V1.7_0.json` (.json) — non_pdf_excluded_by_ingest_filter
- `raw/itr_downloads/2021-22/General/ITR-4_2021-22_MainSchema_V1.6_0.json` (.json) — non_pdf_excluded_by_ingest_filter
- `raw/itr_downloads/2021-22/General/ITR-4_2021-22_MainSchema_V1.6_1.json` (.json) — non_pdf_excluded_by_ingest_filter
- `raw/itr_downloads/2022-23/General/ITR-1_2022_Main_V1.2.json` (.json) — non_pdf_excluded_by_ingest_filter
- `raw/itr_downloads/2022-23/General/ITR-2_2022_Main_V1.2.json` (.json) — non_pdf_excluded_by_ingest_filter
- `raw/itr_downloads/2022-23/General/ITR-3_2022_Main_V1.3.json` (.json) — non_pdf_excluded_by_ingest_filter
- `raw/itr_downloads/2022-23/General/ITR-4_2022_Main_V1.2.json` (.json) — non_pdf_excluded_by_ingest_filter
- `raw/itr_downloads/2023-24/General/ITR-1_2023_Main_V1.2.json` (.json) — non_pdf_excluded_by_ingest_filter
- … and 20 more

### 5.3 Oversized (>50MB) — duplicate status NOT ESTABLISHED

**Count:** 0

These were not fully hashed. `hash_file()` would set `hash_skipped_reason='over_size'` and `content_hash=None`. Without a hash, `ingest_full_corpus` cannot skip them via `seen_hashes`; if they were still unregistered, they were likely never reached by a registration pass as a distinct path, or another process path skipped them. **Cannot assert duplicate-hash without hashing.**


### 5.4 Path normalization mismatches

**Count:** 0

None detected (NFC/NFD/case compare against registered paths).

### 5.5 Unknown / unexplained

**Count:** 0

None.

## 6. Could discovery limits cause this?

- `DISCOVER_MAX_LIMIT` (API): **2000**
- Allowlisted files on disk: **1043**
- API `POST /ingest/discover` would truncate: **False**
- `ingest_full_corpus.py` uses `discover_files(limit=None)`: **yes** — can enumerate all allow files
- Therefore: **API discovery is not safe as a complete inventory** if limit ≤ allow count, but **full-corpus script discovery is capable** of seeing all 1043 allowlisted files

Conclusion: The 239 gaps are **not** explained by `discover_files` hard-stopping mid-walk under `limit=None`. They are explained primarily by **hash dedupe skips** (PDFs) and **PDF-only registration filter** (non-PDFs).

## 7. Implementation inspection notes

| Component | Behavior |
|---|---|
| `discover_files()` | Classifies allow/deny/skip; hashes allow ≤50MB; `limit` caps **allow** count when set |
| `hash_file()` | SHA-256; skips with `over_size` if >50MB |
| `register_file()` | Insert by `relative_path`; IntegrityError → return existing; **no hash uniqueness** |
| `ingest_full_corpus.py` | `limit=None` discover → **PDF only** → skip if hash already seen |
| `/ingest/discover` | Uses `DiscoverRequest.limit` capped by `DISCOVER_MAX_LIMIT` |

## 8. Is current discovery safe for a future complete inventory?

- **Yes**, if using `discover_files(limit=None)` (or a limit ≥ allowlisted count).
- **No**, if relying on default/API discover with limit < 1043 (current max 2000 ≥ 1043 so API *can* request full allow set if limit raised to ≥1043; default limit=1 is not a full inventory).
- Complete **registration** still requires changing ingest policy: stop skipping duplicate hashes *or* register aliases; and register non-PDF if desired.

## 9. Recommended remediation (DO NOT EXECUTE)

1. **Accept hash-deduped PDFs as intentional** — document that only one path per `content_hash` is indexed; keep CSV mapping aliases → canonical doc id.
2. **Optional alias registry** — register duplicate-hash paths with status `duplicate_of:<id>` without re-embedding.
3. **Revisit oversized unregistered PDFs** — separately decide whether to stream-hash or force-register by path.
4. **Non-PDF allowlist** — either add parsers or narrow `ALLOWED_EXTENSIONS` to PDF until parsers exist.
5. **Do not** use limited `/ingest/discover` as proof of full coverage.

## 10. Artifacts

- CSV: `D:\workspace\CA_AGENT\reports\A14_unregistered_files.csv`
- JSON summary: `D:\workspace\CA_AGENT\reports\A14_investigation_summary.json`

No files were registered. No ingestion or Qdrant writes were performed.
