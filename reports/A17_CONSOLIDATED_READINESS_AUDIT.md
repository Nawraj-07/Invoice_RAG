# A17 — Consolidated Ingestion Readiness Audit

**Generated (UTC):** 2026-11-23T12:54:46.892506+00:00
**DATA_ROOT:** `D:\data`
**Final verdict:** **READY WITH CONDITIONS**

## 1. Executive summary

CA_AGENT already has a **consistent, fully embedded PDF corpus** for all documents that completed the PDF pipeline. Live counts: **786** embedded docs, **137830** chunks, **137830** Qdrant points (counts equal: **True**). Prior A13 ID-level audit (post A12 repair) found **0** missing/orphan IDs and **0** payload mismatches — **not re-scrolled in A17**; treat ID-level consistency as historical verified fact unless re-run.

Gaps vs full `D:\data` allowlist are **policy/product choices**, not silent pipeline corruption:
- **209** unregistered PDFs = SHA-256 duplicates of registered docs (A14 confirmed).
- **30** unregistered JSON = CBDT ITR MainSchemas (A15); exclude from MVP.
- **11** registered non-PDFs remain `discovered` — **no parser**.
- **7** PDFs are true image scans needing OCR (A16).

Full-corpus ingestion of *every* allowlisted byte is **not** required for a production-ready MVP chatbot on the embedded PDF set. Approve MVP on the current embedded corpus **with the conditions below**.

### Conditions

- MVP scope = currently embedded PDFs only (786 FULLY_PROCESSED)
- Exclude 209 hash-duplicate paths from re-ingest (keep optional alias map)
- Exclude 30 JSON schemas from MVP
- Defer OCR for P3 audit megadocs; optional later for P2 small scans
- Defer non-PDF parsers or explicitly exclude those 11 from 'complete corpus' claims
- Do not claim full D:\data coverage until OCR/non-PDF/alias policy decided

## 2. Verified dataset statistics

| Metric | Value | Evidence |
|---|---:|---|
| Files under DATA_ROOT | 1364 | Live FS walk |
| Allowlisted | 1043 | Live FS + constants |
| Denied | 313 | Live FS |
| Skipped directories | 6 | Live FS |
| Unsupported ext | 2 | Live FS |
| Registered documents | 804 | Live SQL |
| Embedded | 786 | Live SQL |
| Discovered | 11 | Live SQL |
| needs_ocr | 7 | Live SQL |
| document_pages | 27091 | Live SQL |
| document_chunks | 137830 | Live SQL |
| Qdrant points (CA_AGENT_chunks) | 137830 | Live Qdrant count |
| Chunk count == point count | True | Live compare |
| Missing/orphan IDs | 0 (A13 post-repair) | Historical verified; not re-scrolled in A17 |
| Payload mismatches | 0 (A13 post-repair) | Historical verified |
| Unregistered allowlisted | 239 | A14 |
| … duplicate PDFs | 209 | A14 + hash verify |
| … JSON schemas | 30 | A14/A15 |
| A13 FULLY_PROCESSED | 786 | A13 CSV |

Allowlisted by extension (live): `.json`=30, `.pdf`=1002, `.pptx`=2, `.txt`=8, `.xlsx`=1

## 3. Workstream findings

### 3.1 Workstream 1 — 209 duplicate PDFs

- Count: **209**; unique canonical document IDs: **21**.
- SHA-256 matches: confirmed in A14 for all (all under 50MB; hashed).
- Canonical `ingest_status` distribution: `{'embedded': 190, 'needs_ocr': 19}`.
- Canonicals that are `needs_ocr`: **['37', '326']**.
- Canonicals missing from DB: **0**.

**Recommendation:** **Keep excluded** from re-ingest for duplicates whose canonical is `embedded`. Maintain an **optional alias/source-path map** (CSV already in A14) for traceability if users search by alternate filename/year folder. **Do not process separately** (would duplicate vectors). If a canonical is `needs_ocr`, aliases remain blocked until OCR on the canonical — still no separate embedding.

### 3.2 Workstream 2 — 30 JSON schemas

- Count: **30**; all valid JSON objects; A15 classification **KNOWLEDGE_DATA**.
- AY directories observed: ['2021-22', '2022-23', '2023-24', '2024-25', '2025-26'].
- ITR form prefixes observed: ['ITR-1', 'ITR-2', 'ITR-3', 'ITR-4', 'ITR-5', 'ITR-6', 'ITR-7'].
- Content: CBDT ITR e-filing **MainSchema** (JSON Schema), not firm accounting records.
- Standalone schema knowledge; no PDF pointers required for MVP.

**Recommendation:** **Exclude from MVP**. Defer to a future schema-specific feature if field-level ITR Q&A is required.

### 3.3 Workstream 3 — 11 registered non-PDF documents

- Count: **11** (live). Extensions: `{'.pptx': 2, '.txt': 8, '.xlsx': 1}`.
- **Disjoint from A15:** A15’s 30 JSON files are **unregistered**; these 11 are **registered** `.txt`/`.pptx`/`.xlsx` stuck at `discovered`. Overlap count: **0**.
- Current parser support: **PDF only** (`parse_service` rejects non-PDF).

| ID | Path | Ext | Status | Domain | Recommendation |
|---:|---|---|---|---|---|
| 10 | `raw/HARYANA MUNICIPAL ACCOUNT CODE, 2025 Rajesh Manocha CAO (2) - Copy.pptx` | .pptx | discovered | accounting | support_later |
| 11 | `raw/haryana_municipal_grants_ch14.txt` | .txt | discovered | accounting | support_later |
| 13 | `raw/mohua_ulb_accounting_framework.txt` | .txt | discovered | accounting | support_later |
| 16 | `raw/official/MCA_section_135_csr.txt` | .txt | discovered | company_law | support_later |
| 17 | `raw/Rag/BANK AUDIT 2026_presentation.pptx` | .pptx | discovered | audit | support_later |
| 18 | `raw/Rag/Bank_Branch_Audit_SA_Checklist_Template.xlsx` | .xlsx | discovered | audit | manual_review |
| 21 | `raw/Rag/company_law.txt` | .txt | discovered | company_law | support_later |
| 22 | `raw/Rag/company_law1.txt` | .txt | discovered | company_law | support_later |
| 23 | `raw/Rag/Compnay_law_V2.txt` | .txt | discovered | other | exclude |
| 28 | `raw/Rag/scraped_content.txt` | .txt | discovered | mixed_scraped | exclude |
| 29 | `raw/Rag/scraped_content_2.txt` | .txt | discovered | mixed_scraped | exclude |

**Recommendation:** Do **not** block MVP on these. Prefer **support later** for high-value `.txt` company-law/accounting notes; manual review for `.xlsx` checklist; defer `.pptx`. Or narrow allowlist to PDF until parsers exist.

### 3.4 Workstream 4 — 7 OCR documents

Live verification: all remain `needs_ocr` with 0 chunks. A16 sampling: mostly scanned images, ~100% OCR page estimate.

| ID | Pages | Domain | Indic OCR | Priority | Action |
|---:|---:|---|---|---|---|
| 12 | 5 | needs_ocr:accounting | no | P2 | ocr_p2_when_needed |
| 37 | 4 | needs_ocr:tax | yes | P2 | ocr_p2_when_needed |
| 40 | 26 | needs_ocr:audit | no | P2 | ocr_p2_case_by_case |
| 41 | 86 | needs_ocr:audit | no | P3 | ocr_p3_defer |
| 42 | 126 | needs_ocr:audit | no | P3 | ocr_p3_defer |
| 43 | 98 | needs_ocr:audit | no | P3 | ocr_p3_defer |
| 326 | 85 | needs_ocr:regulatory_other | no | P3 | ocr_p3_defer |

**OCR policy:** P2 for small useful scans (12, 37, optionally 40). **P3 defer** megadocs 41–43 and 326. Hindi Indic OCR required for doc **37**. No OCR in MVP unless product prioritizes those specific titles.

## 4. Document-level decisions

See `A17_document_decision_matrix.csv` — **257** rows covering duplicates, JSON, registered non-PDF, and OCR docs. The **786** FULLY_PROCESSED PDFs are the approved MVP retrieval corpus (not repeated as CSV rows).

## 5. Parser and OCR requirements

| Capability | MVP need | Status |
|---|---|---|
| PDF text parse | Required | Implemented |
| PDF OCR | Optional | Not implemented — defer P3; optional P2 |
| TXT parser | Optional later | Missing |
| PPTX parser | Optional later | Missing |
| XLSX parser | Optional later | Missing |
| JSON Schema chunker | Optional later | Missing — exclude MVP |

## 6. Ingestion architecture assessment

| Area | Assessment |
|---|---|
| discovery | OK — discover_files(limit=None) covers allowlist; API default limit=1 is not full inventory |
| duplicate_handling | OK for MVP — hash dedupe intentional; aliases unregistered |
| registration | OK — relative_path unique; register_file idempotent |
| pdf_parsing | OK — streamed PyMuPDF; NUL strip; fails empty→needs_ocr |
| non_pdf_parsers | GAP — only PDF parse_service; 11 discovered non-PDF stuck |
| ocr | GAP — no OCR pipeline; 7 docs blocked |
| chunking | OK — 500/100; empty→needs_ocr |
| embedding | OK — embed-before-delete; batched upsert; retries/timeouts |
| qdrant_consistency | OK — live counts match; A13 ID audit fully consistent after A12 |
| batch_limits | OK — DISCOVER_MAX=2000, INGEST_RUN_MAX=2000 >= allowlist |
| failure_retry | PARTIAL — embed retries; repair script exists; no auto OCR retry |
| status_transitions | OK — discovered→parsed→chunked→embedded|needs_ocr |
| idempotency | OK — path idempotent; hash skip prevents re-index of same bytes |
| large_pdf | PARTIAL — streamed parse OK; embedding large docs needs long timeout; OCR not handled |
| logging | PARTIAL — scripts print; limited structured ingest failure catalog |
| citations | OK — relative_path/page/chunk_id/score in chat sources |

## 7. Production risks and blockers

- No OCR pipeline for 7 image-only PDFs (non-blocking for MVP if deferred)
- No non-PDF parsers for 11 registered allowlisted files (non-blocking if excluded from MVP scope)
- 209 duplicate paths unregistered — OK if alias map documented; blocker only if path-level citation required
- 30 JSON schemas unregistered — OK if excluded from MVP
- Chat retrieval has no score threshold (quality risk, not ingestion blocker)

Additional risks:
- Claiming “full corpus” while 209 aliases / 30 JSON / 11 non-PDF / 7 OCR remain out of index.
- Re-running full ingest without hash-dedupe would either skip dups again or, if dedupe removed, balloon duplicates.
- Crash between Qdrant delete and upsert still a brief consistency window (documented in embed_service).

## 8. Recommended MVP ingestion scope

**In scope:** Existing **embedded** PDFs only (no new bulk ingest required for readiness).

**Out of scope for MVP approval:**
- 209 hash-duplicate PDF paths (optional alias table only).
- 30 ITR JSON schemas.
- 11 non-PDF registered docs (until parsers).
- 7 `needs_ocr` PDFs (until OCR policy + implementation).
- Denied ZIP/binaries and skip_dir trees.

## 9. Deferred features

- OCR pipeline (start with P2 docs 12/37).
- TXT/PPTX/XLSX parsers.
- JSON Schema ingestion + AY versioning.
- Alias registry for duplicate paths.
- Retrieval score threshold / better general-vs-firm gating.

## 10. Final verdict

**READY WITH CONDITIONS**

The system is ready to operate a production chatbot on the **already-embedded PDF corpus** with Qdrant/Postgres consistency. It is **not** ready to claim complete allowlisted `D:\data` coverage without OCR, non-PDF parsers, and an explicit duplicate-path policy.

No ingestion, OCR, registration, code changes, or database/Qdrant writes were performed in A17.
