# Data Inventory — `D:\data`

**Scan mode:** read-only  
**Script:** `backend/scripts/inventory_scan.py`  
**Machine report:** `docs/inventory_scan_raw.json`  
**Scanned at (UTC):** 2026-11-19T11:03:23Z  

No files under `D:\data` were moved, renamed, deleted, or written by this scan.

---

## 1. Totals

| Metric | Value |
|--------|-------|
| Total files | 1,364 |
| Total size | **5.48 GB** (5,879,550,661 bytes) |
| Ingestible (allowlist extensions) | **1,048** |
| Non-ingestible (zip/exe/…) | **312** (~**2.60 GB**) |
| Hashed (files ≤ 50 MB) | 1,338 |
| Duplicate hash groups (≤ 50 MB files) | **30** |

### Global extensions

| Extension | Count | Notes |
|-----------|------:|-------|
| `.pdf` | 1,002 | Primary ingest target |
| `.zip` | 312 | **Do not ingest** (ITD e-Filing installers) |
| `.json` | 32 | Mostly ITR metadata; ingest carefully |
| `.txt` | 8 | Company law / municipal / scraped |
| `.yaml` | 3 | Manifests |
| `.pptx` | 2 | Presentations |
| `.xlsx` | 1 | Bank audit checklist |
| `.db` | 1 | `invoices.readonly.db` — out of scope for v1 ingest |
| `.sqlite` | 1 | Qdrant storage — not a document source |
| `(no_ext)` | 2 | Includes Qdrant lock file |

---

## 2. Directory structure (top level)

```text
D:\data\
  Audit_Tax\          13 PDFs, 1.28 GB     ← mega audit/tax PDFs
  raw\                1341 files, 3.27 GB  ← ITR, RBI, Rag, municipal, loose
  qdrant_db\          legacy local Qdrant, 942.78 MB
  manifests\          company_law.yaml, municipal.yaml
  processed\          processed_chunks.json (1 sample chunk)
  audit_manifest.yaml
  invoices.readonly.db
  sample_bot_hans_sumitron.pdf
  sample_dl_format_hans_sumitron.pdf
```

### By top-level bucket

| Bucket | Files | Size | Dominant types |
|--------|------:|------|----------------|
| `raw` | 1,341 | 3.27 GB | pdf 987, zip 312, json 30, txt 8 |
| `Audit_Tax` | 13 | 1.28 GB | pdf only |
| `qdrant_db` | 3 | 942.78 MB | sqlite + meta |
| `(root_files)` | 4 | 5.49 MB | pdf, yaml, db |
| `manifests` | 2 | 1.29 KB | yaml |
| `processed` | 1 | 2.63 KB | json |

### Notable `raw\` subtrees (from earlier exploration; still present)

- `raw\itr_downloads\` — AY folders 2007–08 … 2025–26 (PDFs + ZIPs)
- `raw\rbi_downloads\` — RBI PDFs (Legal_Framework, Notifications, …)
- `raw\Rag\` — company law texts, bank audit PDFs/PPTX/XLSX, scraped content
- Loose municipal / MoHUA files at `raw\` root

---

## 3. Top largest files (first 20)

1. `qdrant_db\...\storage.sqlite` — **942.78 MB** (index, not a source doc)
2. `Audit_Tax\Audit_0006_FIXED6.pdf` — **356 MB**
3. `Audit_Tax\Audit_0008_0001_FIXED1.pdf` — **296 MB**
4. `Audit_Tax\Audit_0005_FIXED5.pdf` — **217 MB**
5–20. Mostly `raw\itr_downloads\...\ITDe-Filing*.zip` — **96–119 MB** each

**Implication:** Audit PDFs need page-streamed ingest. ZIPs must be excluded from the pipeline.

---

## 4. Non-ingestible / quarantine candidates

- **312 × `.zip`** totaling **~2.60 GB**, almost entirely ITD e-Filing setup archives under `raw\itr_downloads\`.
- **Rule:** never parse, unzip-for-RAG, or execute these as part of ingestion.
- **Proposed (needs explicit approval before any move):** `D:\data\quarantine\installers\`

Also not treated as RAG source docs in v1:

- `invoices.readonly.db`
- `qdrant_db\**`
- lock / no-extension utility files

---

## 5. Duplicates (hash groups, files ≤ 50 MB)

30 duplicate groups found. Patterns:

- Same taxpayer-charter / vision-mission PDFs repeated across many ITR year folders (e.g. 19 copies).
- Duplicate municipal upload aliases (`ViewUploadFile.pdf` / `(1)` / `2`).
- Some ZIP hashes also collide across years (installers) — still non-ingestible.

**Implication for ingest:** content-hash dedupe in Postgres registry; index one canonical path per hash.

---

## 6. Existing manifests & processed

| Path | Status |
|------|--------|
| `D:\data\audit_manifest.yaml` | Present — tags a few audit sources; relative paths stale vs current layout |
| `D:\data\manifests\company_law.yaml` | Present — references paths that may not match disk |
| `D:\data\manifests\municipal.yaml` | Present — municipal / MoHUA tags + aliases |
| `D:\data\processed\processed_chunks.json` | Present — **1 sample chunk** only (MoHUA summary) |

Processed corpus is **not** ready for production retrieval; full rebuild required later (with approval).

---

## 7. Existing Qdrant (`D:\data\qdrant_db`)

From `meta.json` (read-only):

| Field | Value |
|-------|-------|
| Collection | `rag_docs` |
| Vector size | **768** |
| Distance | Cosine |
| Sparse vectors | `null` (not configured) |

Earlier separate probe: ~**99,219** points in `storage.sqlite`.

**Policy:** preserve this collection; do not overwrite. New work uses a versioned collection (e.g. `firm_rag_v1`) after embedding benchmark. Prefer Qdrant **server mode** with a separate volume; never open this local path from multiple processes.

---

## 8. Proposed domain layout (proposal only — no moves yet)

```text
D:\data\raw\
  audit\
  gst\              # when GST corpus is added
  direct_tax\       # ITR/CBDT PDFs (no zips)
  company_law\
  rbi_banking\
  municipal\
  firm\
D:\data\quarantine\installers\   # zips after approval
D:\data\processed\{domain}\
D:\data\manifests\
```

Current folders (`Audit_Tax`, `raw\itr_downloads`, etc.) remain as-is until an explicit reorganisation approval.

---

## 9. Ingest allowlist (v1)

**Allow:** `.pdf` `.txt` `.docx` `.xlsx` `.pptx` `.json`  
**Deny:** `.zip` `.exe` `.msi` and other executables/archives  

Estimated indexable document payload after excluding ZIPs and Qdrant DB: on the order of **~2 GB** of PDFs/text (dominated by `Audit_Tax`).

---

## 10. Next steps (gated)

1. Mentorship review of this inventory.
2. Approve or adjust domain taxonomy.
3. **Do not** move files or start full ingest until explicitly approved.
4. Phase 1: FastAPI + Docker Compose skeleton (`/health`) as Assignment 1.
