# A16 — OCR Suitability Assessment (READ-ONLY)

**Generated (UTC):** 2026-11-23T12:46:57.661044+00:00
**Scope:** documents with `ingest_status='needs_ocr'` (**7** files)
**DATA_ROOT:** `D:\data`

## 1. Overall findings

These PDFs were marked `needs_ocr` because **PyMuPDF text extraction produced no chunkable text** (`chunk_document` sets `needs_ocr` when `chunk_pages` returns no chunks). Postgres typically has page rows with **empty text** / `char_count=0` and **zero chunks**.

This assessment samples pages with PyMuPDF (text + image counts only). **No OCR was run. No document text content is quoted.**

- Content mix (sampled): {'mostly_scanned_images': 7}
- Domains: {'accounting': 1, 'tax': 1, 'audit': 4, 'regulatory_other': 1}
- Priority counts: {'P2_medium': 3, 'P3_low_defer': 4}

## 2. File-by-file assessment

### Doc 12: `raw/Life of Assests_Depreciation_Pg.835-839.pdf`

- Size: **7777397** bytes | PDF pages: **5** | Postgres pages: **5** (empty **5**) | chunks: **0**
- Why `needs_ocr`: chunk_document set needs_ocr because no chunks from empty/near-empty extracted text; all document_pages rows have empty text/char_count=0; sum of page char_count is 0
- Metadata keys present (names only): `creationDate|format|modDate|producer|title` | title field present: True
- Sampled pages: **5** (text-like **0**, image-heavy **5**, blank **0**, mixed **0**)
- Content mix: **mostly_scanned_images**
- Estimated pages needing OCR: **100.0%** (from sample)
- Domain: **accounting**
- Complexity: **medium**
- OCR challenges: image_only_pages_need_ocr_engine
- Priority: **`P2_medium`**
- OCR worthwhile: **yes_selective_pages**
- Notes: —

### Doc 37: `raw/itr_downloads/2007-08/General/TAXPAYERS-CHARTER-hindi.pdf`

- Size: **2302892** bytes | PDF pages: **4** | Postgres pages: **4** (empty **4**) | chunks: **0**
- Why `needs_ocr`: chunk_document set needs_ocr because no chunks from empty/near-empty extracted text; all document_pages rows have empty text/char_count=0; sum of page char_count is 0
- Metadata keys present (names only): `author|creationDate|creator|format|modDate|producer|title` | title field present: True
- Sampled pages: **4** (text-like **0**, image-heavy **4**, blank **0**, mixed **0**)
- Content mix: **mostly_scanned_images**
- Estimated pages needing OCR: **100.0%** (from sample)
- Domain: **tax**
- Complexity: **medium**
- OCR challenges: image_only_pages_need_ocr_engine|possible_indic_script_ocr
- Priority: **`P2_medium`**
- OCR worthwhile: **yes_if_unique_content**
- Notes: —

### Doc 40: `Audit_Tax/Audit_0003_FIXED3.pdf`

- Size: **78276818** bytes | PDF pages: **26** | Postgres pages: **26** (empty **26**) | chunks: **0**
- Why `needs_ocr`: chunk_document set needs_ocr because no chunks from empty/near-empty extracted text; all document_pages rows have empty text/char_count=0; sum of page char_count is 0
- Metadata keys present (names only): `creationDate|format|modDate` | title field present: False
- Sampled pages: **12** (text-like **0**, image-heavy **12**, blank **0**, mixed **0**)
- Content mix: **mostly_scanned_images**
- Estimated pages needing OCR: **100.0%** (from sample)
- Domain: **audit**
- Complexity: **high**
- OCR challenges: image_only_pages_need_ocr_engine|over_size_hash_skipped_at_discovery
- Priority: **`P2_medium`**
- OCR worthwhile: **case_by_case**
- Notes: —

### Doc 41: `Audit_Tax/Audit_0005_FIXED5.pdf`

- Size: **227990816** bytes | PDF pages: **86** | Postgres pages: **86** (empty **86**) | chunks: **0**
- Why `needs_ocr`: chunk_document set needs_ocr because no chunks from empty/near-empty extracted text; all document_pages rows have empty text/char_count=0; sum of page char_count is 0
- Metadata keys present (names only): `creationDate|format|modDate` | title field present: False
- Sampled pages: **12** (text-like **0**, image-heavy **12**, blank **0**, mixed **0**)
- Content mix: **mostly_scanned_images**
- Estimated pages needing OCR: **100.0%** (from sample)
- Domain: **audit**
- Complexity: **very_high**
- OCR challenges: very_large_file|high_page_count|image_only_pages_need_ocr_engine|over_size_hash_skipped_at_discovery
- Priority: **`P3_low_defer`**
- OCR worthwhile: **maybe_later_high_cost**
- Notes: —

### Doc 42: `Audit_Tax/Audit_0006_FIXED6.pdf`

- Size: **373352575** bytes | PDF pages: **126** | Postgres pages: **126** (empty **126**) | chunks: **0**
- Why `needs_ocr`: chunk_document set needs_ocr because no chunks from empty/near-empty extracted text; all document_pages rows have empty text/char_count=0; sum of page char_count is 0
- Metadata keys present (names only): `creationDate|format|modDate` | title field present: False
- Sampled pages: **12** (text-like **0**, image-heavy **12**, blank **0**, mixed **0**)
- Content mix: **mostly_scanned_images**
- Estimated pages needing OCR: **100.0%** (from sample)
- Domain: **audit**
- Complexity: **very_high**
- OCR challenges: very_large_file|high_page_count|image_only_pages_need_ocr_engine|over_size_hash_skipped_at_discovery
- Priority: **`P3_low_defer`**
- OCR worthwhile: **maybe_later_high_cost**
- Notes: —

### Doc 43: `Audit_Tax/Audit_0008_0001_FIXED1.pdf`

- Size: **310093376** bytes | PDF pages: **98** | Postgres pages: **98** (empty **98**) | chunks: **0**
- Why `needs_ocr`: chunk_document set needs_ocr because no chunks from empty/near-empty extracted text; all document_pages rows have empty text/char_count=0; sum of page char_count is 0
- Metadata keys present (names only): `creationDate|format|modDate` | title field present: False
- Sampled pages: **12** (text-like **0**, image-heavy **12**, blank **0**, mixed **0**)
- Content mix: **mostly_scanned_images**
- Estimated pages needing OCR: **100.0%** (from sample)
- Domain: **audit**
- Complexity: **very_high**
- OCR challenges: very_large_file|high_page_count|image_only_pages_need_ocr_engine|over_size_hash_skipped_at_discovery
- Priority: **`P3_low_defer`**
- OCR worthwhile: **maybe_later_high_cost**
- Notes: —

### Doc 326: `raw/rbi_downloads/Legal_Framework/Regulations/Credit Information Companies Regulations, 2006.pdf`

- Size: **1206666** bytes | PDF pages: **85** | Postgres pages: **85** (empty **85**) | chunks: **0**
- Why `needs_ocr`: chunk_document set needs_ocr because no chunks from empty/near-empty extracted text; all document_pages rows have empty text/char_count=0; sum of page char_count is 0
- Metadata keys present (names only): `creationDate|creator|format|producer` | title field present: False
- Sampled pages: **12** (text-like **0**, image-heavy **12**, blank **0**, mixed **0**)
- Content mix: **mostly_scanned_images**
- Estimated pages needing OCR: **100.0%** (from sample)
- Domain: **regulatory_other** (RBI Credit Information Companies Regulations, 2006)
- Complexity: **very_high**
- OCR challenges: high_page_count|image_only_pages_need_ocr_engine
- Priority: **`P3_low_defer`**
- OCR worthwhile: **maybe_later_high_cost**
- Notes: Domain corrected from path false-positive on "Companies"

## 3. Recommendations (do not implement yet)

1. **Do not OCR the multi-hundred-MB Audit PDFs first** — cost/latency dominate; treat as P3 unless a specific audit use case requires them.
2. **Re-check any file where samples show selectable text but Postgres is empty** — may be extractable without OCR (encoding/path/parser edge case).
3. **Prioritize small tax/regulatory scans** only if content is unique vs already-indexed PDFs.
4. If OCR is approved later: page-level OCR → store text in `document_pages` → re-chunk/embed; keep originals under `D:\data` untouched.

## 4. Limitations

- Page sampling (≤12 pages/doc), not full-document OCR simulation.
- Image-heavy heuristic uses image XObject counts + low alphanumeric text — not a full vision classifier.
- Hindi/Indic difficulty flagged by path hints only.
- No comparison against duplicate hashed PDFs already indexed.

CSV: `D:\workspace\CA_AGENT\reports\A16_ocr_assessment.csv`

No OCR, registration, or database/Qdrant writes were performed.
