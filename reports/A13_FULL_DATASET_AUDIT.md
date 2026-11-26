# A13 — Full Dataset Audit (READ-ONLY)

**Generated (UTC):** 2026-11-23T12:38:27.393309+00:00
**DATA_ROOT:** `D:\data`
**Qdrant collection:** `CA_AGENT_chunks`
**Final verdict:** **PARTIALLY PROCESSED**

## 1. Executive summary

Filesystem walk found **1364** regular files. **1043** are allowlisted (1002 PDF, 41 non-PDF). PostgreSQL has **804** registered documents, **27091** pages, **137830** chunks. Qdrant `CA_AGENT_chunks` has **137830** points; missing IDs **0**, orphan IDs **0**, payload mismatches **0**.

Only **PDF** is parseable today. Allowlisted non-PDF and `needs_ocr` PDFs remain incomplete by design/policy.

## 2. Source inventory

| Classification | Count |
|---|---:|
| allow | 1043 |
| deny | 313 |
| skip_dir | 6 |
| unsupported | 2 |

- Eligible (allow): **1043**
- Eligible PDF: **1002**
- Eligible non-PDF: **41**
- Denied: **313**
- Skipped directories: **6**
- Unsupported extension: **2**
- Unreadable: **0**
- Oversized allow (>50MB): **6**
- Allowlisted with no Postgres row: **239** (PDF: **209**)

### Top extensions

| Extension | Count |
|---|---:|
| `.pdf` | 1002 |
| `.zip` | 312 |
| `.json` | 32 |
| `.txt` | 8 |
| `.yaml` | 3 |
| `(none)` | 2 |
| `.pptx` | 2 |
| `.db` | 1 |
| `.sqlite` | 1 |
| `.xlsx` | 1 |

### Unregistered eligible PDFs (sample)

- `raw/ViewUploadFile 2.pdf`
- `raw/itr_downloads/2008-09/General/TAXPAYERS-CHARTER-hindi.pdf`
- `raw/itr_downloads/2008-09/General/Vision-Mission-Document-Hindi.pdf`
- `raw/itr_downloads/2008-09/General/taxpayer-charter-english.pdf`
- `raw/itr_downloads/2008-09/General/vision-mission-values-2020-07012011.pdf`
- `raw/itr_downloads/2009-10/General/TAXPAYERS-CHARTER-hindi.pdf`
- `raw/itr_downloads/2009-10/General/Vision-Mission-Document-Hindi.pdf`
- `raw/itr_downloads/2009-10/General/taxpayer-charter-english.pdf`
- `raw/itr_downloads/2009-10/General/vision-mission-values-2020-07012011.pdf`
- `raw/itr_downloads/2010-11/General/TAXPAYERS-CHARTER-hindi.pdf`
- `raw/itr_downloads/2010-11/General/Vision-Mission-Document-Hindi.pdf`
- `raw/itr_downloads/2010-11/General/taxpayer-charter-english.pdf`
- `raw/itr_downloads/2010-11/General/vision-mission-values-2020-07012011.pdf`
- `raw/itr_downloads/2011-12/General/TAXPAYERS-CHARTER-hindi.pdf`
- `raw/itr_downloads/2011-12/General/Vision-Mission-Document-Hindi.pdf`
- `raw/itr_downloads/2011-12/General/taxpayer-charter-english.pdf`
- `raw/itr_downloads/2011-12/General/vision-mission-values-2020-07012011.pdf`
- `raw/itr_downloads/2012-13/General/TAXPAYERS-CHARTER-hindi.pdf`
- `raw/itr_downloads/2012-13/General/Vision-Mission-Document-Hindi.pdf`
- `raw/itr_downloads/2012-13/General/taxpayer-charter-english.pdf`
- `raw/itr_downloads/2012-13/General/vision-mission-values-2020-07012011.pdf`
- `raw/itr_downloads/2013-14/General/TAXPAYERS-CHARTER-hindi.pdf`
- `raw/itr_downloads/2013-14/General/Vision-Mission-Document-Hindi.pdf`
- `raw/itr_downloads/2013-14/General/taxpayer-charter-english.pdf`
- `raw/itr_downloads/2013-14/General/vision-mission-values-2020-07012011.pdf`
- `raw/itr_downloads/2014-15/General/ITR-1_Schema_AY_2014-15_V1.6_0.pdf`
- `raw/itr_downloads/2014-15/General/TAXPAYERS-CHARTER-hindi.pdf`
- `raw/itr_downloads/2014-15/General/Vision-Mission-Document-Hindi.pdf`
- `raw/itr_downloads/2014-15/General/taxpayer-charter-english.pdf`
- `raw/itr_downloads/2014-15/General/vision-mission-values-2020-07012011.pdf`
- `raw/itr_downloads/2015-16/General/TAXPAYERS-CHARTER-hindi.pdf`
- `raw/itr_downloads/2015-16/General/Vision-Mission-Document-Hindi.pdf`
- `raw/itr_downloads/2015-16/General/taxpayer-charter-english.pdf`
- `raw/itr_downloads/2015-16/General/vision-mission-values-2020-07012011.pdf`
- `raw/itr_downloads/2016-17/General/TAXPAYERS-CHARTER-hindi.pdf`
- `raw/itr_downloads/2016-17/General/Vision-Mission-Document-Hindi.pdf`
- `raw/itr_downloads/2016-17/General/taxpayer-charter-english.pdf`
- `raw/itr_downloads/2016-17/General/vision-mission-values-2020-07012011.pdf`
- `raw/itr_downloads/2017-18/General/TAXPAYERS-CHARTER-hindi.pdf`
- `raw/itr_downloads/2017-18/General/Vision-Mission-Document-Hindi.pdf`
- … and 169 more

## 3. PostgreSQL registry

- Registered documents: **804**
- Duplicate relative_path groups: **0**

| ingest_status | Count |
|---|---:|
| `discovered` | 11 |
| `embedded` | 786 |
| `needs_ocr` | 7 |

- Registered but source missing on disk: **0**

## 4. Pages / chunks / vectors

- document_pages: **27091**
- document_chunks: **137830**
- Qdrant points scrolled: **137830** (reported 137830)
- EMBEDDING_DIMS setting: **1536**; collection size: **1536**
- Vector sample bad dims: **0** (sampled every 500 points)
- Vector sample non-finite: **0**

## 5. PostgreSQL ↔ Qdrant consistency

| Metric | Count |
|---|---:|
| Exact matching IDs | 137830 |
| Missing chunk IDs | 0 |
| Orphan point IDs | 0 |
| Duplicate point IDs | 0 |
| Payload mismatches | 0 |

## 6. Per-document audit classification

| final_audit_status | Count |
|---|---:|
| `FULLY_PROCESSED` | 786 |
| `NEEDS_REVIEW` | 7 |
| `UNSUPPORTED` | 11 |

CSV: `A13_per_document_reconciliation.csv`

- PDF FULLY_PROCESSED: **786**
- PDF NEEDS_REVIEW (OCR): **7**
- PDF other incomplete: **0**

### Incomplete / excluded registered docs (samples)

#### NEEDS_REVIEW (7)
- id=12 `raw/Life of Assests_Depreciation_Pg.835-839.pdf` db=needs_ocr pages=5 chunks=0 q=0 issues=empty_pages=5; needs_ocr
- id=37 `raw/itr_downloads/2007-08/General/TAXPAYERS-CHARTER-hindi.pdf` db=needs_ocr pages=4 chunks=0 q=0 issues=empty_pages=4; needs_ocr
- id=40 `Audit_Tax/Audit_0003_FIXED3.pdf` db=needs_ocr pages=26 chunks=0 q=0 issues=empty_pages=26; needs_ocr
- id=41 `Audit_Tax/Audit_0005_FIXED5.pdf` db=needs_ocr pages=86 chunks=0 q=0 issues=empty_pages=86; needs_ocr
- id=42 `Audit_Tax/Audit_0006_FIXED6.pdf` db=needs_ocr pages=126 chunks=0 q=0 issues=empty_pages=126; needs_ocr
- id=43 `Audit_Tax/Audit_0008_0001_FIXED1.pdf` db=needs_ocr pages=98 chunks=0 q=0 issues=empty_pages=98; needs_ocr
- id=326 `raw/rbi_downloads/Legal_Framework/Regulations/Credit Information Companies Regulations, 2006.pdf` db=needs_ocr pages=85 chunks=0 q=0 issues=empty_pages=85; needs_ocr

#### UNSUPPORTED (11)
- id=10 `raw/HARYANA MUNICIPAL ACCOUNT CODE, 2025 Rajesh Manocha CAO (2) - Copy.pptx` db=discovered pages=0 chunks=0 q=0 issues=allowlisted_but_no_parser
- id=11 `raw/haryana_municipal_grants_ch14.txt` db=discovered pages=0 chunks=0 q=0 issues=allowlisted_but_no_parser
- id=13 `raw/mohua_ulb_accounting_framework.txt` db=discovered pages=0 chunks=0 q=0 issues=allowlisted_but_no_parser
- id=16 `raw/official/MCA_section_135_csr.txt` db=discovered pages=0 chunks=0 q=0 issues=allowlisted_but_no_parser
- id=17 `raw/Rag/BANK AUDIT 2026_presentation.pptx` db=discovered pages=0 chunks=0 q=0 issues=allowlisted_but_no_parser
- id=18 `raw/Rag/Bank_Branch_Audit_SA_Checklist_Template.xlsx` db=discovered pages=0 chunks=0 q=0 issues=allowlisted_but_no_parser
- id=21 `raw/Rag/company_law.txt` db=discovered pages=0 chunks=0 q=0 issues=allowlisted_but_no_parser
- id=22 `raw/Rag/company_law1.txt` db=discovered pages=0 chunks=0 q=0 issues=allowlisted_but_no_parser
- id=23 `raw/Rag/Compnay_law_V2.txt` db=discovered pages=0 chunks=0 q=0 issues=allowlisted_but_no_parser
- id=28 `raw/Rag/scraped_content.txt` db=discovered pages=0 chunks=0 q=0 issues=allowlisted_but_no_parser
- id=29 `raw/Rag/scraped_content_2.txt` db=discovered pages=0 chunks=0 q=0 issues=allowlisted_but_no_parser

## 7. Methodology and limitations

- Recursive read-only walk of DATA_ROOT; allow/deny/skip from `constants.py`.
- **No hashing** performed; oversized = allowlisted size > 50MB.
- PostgreSQL: SELECT only.
- Qdrant: scroll/retrieve `CA_AGENT_chunks` only; never `rag_docs`.
- Vector dimension/finiteness: **sampled**, not every point — mark remaining as NOT VERIFIED for unsampled vectors.
- Empty extracted pages noted; do not alone fail FULLY_PROCESSED if chunks/vectors consistent.
- Unregistered allowlisted PDFs may be hash-deduped during ingest (path not in registry).
- Limited `/ingest/discover` API was **not** used as coverage proof.

## 8. Final verdict

**PARTIALLY PROCESSED**

No repairs were executed. Await approval before any remediation.
