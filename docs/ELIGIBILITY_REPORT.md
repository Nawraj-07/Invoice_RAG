# Assignment 12 — Eligibility Report (read-only)

**Scanned at (UTC):** 2026-11-23T04:55:06Z  
**DATA_ROOT:** `D:\data`  
**Source:** [`inventory_scan_raw.json`](inventory_scan_raw.json)  
**Rule:** No writes under `D:\data`. No ZIP extract. No legacy `rag_docs` / `qdrant_db` ingest.

---

## Status taxonomy (for pipeline)

| Status / reason | Meaning |
|-----------------|--------|
| `eligible_hashed` | Allowlisted ext, size ≤ 50 MB, SHA-256 available → Wave 1 |
| `over_size` | Allowlisted but > 50 MB (no hash) → Wave 2 after streamed parse |
| `skipped_zip` | `.zip` / installers — never ingest |
| `skipped_dir` | Under `qdrant_db`, `processed`, `manifests` |
| `denied_ext` | `.exe`, `.db`, `.sqlite`, etc. |
| `duplicate_hash` | Same SHA-256 as another path — index canonical once |
| `needs_ocr` | Parsed page with empty text (flag later; no OCR this wave) |
| `parse_failed` | Unreadable/corrupt document |

---

## Corpus totals

| Metric | Value |
|--------|------:|
| Total files | 1,364 |
| Total size | 5.48 GB |
| Ingestible (scan allowlist) | 1,048 |
| Non-ingestible (zip/exe/…) | 312 (~2.60 GB) |
| Hashed (≤ 50 MB) | 1,338 |
| Duplicate hash groups | 30 |

### By extension (global)

| Ext | Count | Pipeline |
|-----|------:|----------|
| `.pdf` | 1,002 | Primary — Wave 1 if ≤50MB; Wave 2 if mega |
| `.zip` | 312 | `skipped_zip` |
| `.json` | 32 | Allowlisted; parse not implemented yet → register only / skip parse |
| `.txt` | 8 | Allowlisted; parse not implemented yet |
| `.pptx` / `.xlsx` | 3 | Allowlisted; parse not implemented yet |
| `.yaml` | 3 | Manifests — skip dir / not app allowlist |
| `.db` / `.sqlite` | 2 | Denied |

### App allowlist (discover) approx

`.pdf` + `.txt` + `.docx` + `.xlsx` + `.pptx` + `.json` ≈ **1,045** files.

### Mega PDFs (Wave 2 — need Assignment 13)

| Size | Path |
|------|------|
| 356 MB | `Audit_Tax\Audit_0006_FIXED6.pdf` |
| 296 MB | `Audit_Tax\Audit_0008_0001_FIXED1.pdf` |
| 217 MB | `Audit_Tax\Audit_0005_FIXED5.pdf` |
| (+ other Audit_Tax PDFs may be large) | `Audit_Tax\` (13 PDFs, 1.28 GB total) |

### Wave 1 target (small hashed PDFs)

- Prefer `.pdf` with size ≤ 50 MB and successful hash.
- Skip `qdrant_db`, `processed`, `manifests`.
- Deduplicate by `content_hash` (30 groups): keep one canonical `relative_path`.
- Rough order of magnitude: **hundreds** of small PDFs under `raw\` (not the full 1,002 if many Audit are huge).

### Explicitly out of Wave 1–3 without separate approval

- OCR for empty/scanned pages  
- ZIP extraction / quarantine moves  
- Indexing legacy `D:\data\qdrant_db`  

---

## Recommended processing waves

1. **Wave 1:** register/parse/chunk/embed small hashed PDFs in batches (10 → 50 → 100).  
2. **Wave 2:** streamed parse of Audit mega PDFs after Assignment 13.  
3. **Wave 3:** optional non-PDF parsers (txt/json/…) — later.

Dry-run must show eligible / skipped / failed before each write wave.
