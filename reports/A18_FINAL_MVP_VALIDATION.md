# A18 — Final MVP Validation

**Generated (UTC):** 2026-11-23T13:03:30.629646+00:00
**API tested:** `http://127.0.0.1:8001`
**Final verdict:** **READY WITH CONDITIONS**

## 1. Executive summary

Fresh integrity scan: chunks=137830, Qdrant scrolled=137830, exact ID matches=137830, missing=0, orphans=0, payload mismatches=0, fully_consistent=True. Embedded documents live: **786** (A17 baseline 786).

Live `/chat` retrieval tests: **24/24** succeeded; **16** top-hits judged likely relevant by token-overlap heuristic. Answer tests: **20/20** succeeded. Insufficient-evidence weak-grounding risks: **0/5**. General questions mislabeled as firm-grounded: **5/5**.

MVP is usable for exploring the **embedded PDF corpus** with citations, subject to conditions below. It does **not** cover OCR docs, non-PDF files, hash-duplicate paths, or JSON schemas.

### Conditions

- MVP covers only currently embedded PDFs (verify count in integrity summary), not full D:\data
- Exclude OCR docs, non-PDF discovered docs, hash-duplicate paths, and JSON schemas from coverage claims
- Treat answers as assistive — validate citations for high-stakes tax/audit advice
- 5/5 general questions labeled as firm-document grounded

## 2. Final MVP scope

- **In scope:** Live `ingest_status=embedded` PDFs and their Qdrant vectors.
- **Out of scope:** 7 `needs_ocr`, 11 discovered non-PDF, 209 hash-duplicate unregistered PDFs, 30 ITR JSON schemas, denied ZIP/skip dirs.
- Do not claim full `D:\data` coverage.

## 3. PostgreSQL / Qdrant integrity (fresh)

| Metric | Value |
|---|---:|
| Documents | 804 |
| Embedded | 786 |
| Pages | 27091 |
| Postgres chunks | 137830 |
| Qdrant reported / scrolled / unique | 137830 / 137830 / 137830 |
| Exact matching IDs | 137830 |
| Missing IDs | 0 |
| Orphan IDs | 0 |
| Duplicate point IDs | 0 |
| Payload mismatches | 0 |
| Embedded zero-chunk docs | 0 |
| Embedded count mismatches | 0 |
| Vector size (collection) | 1536 (settings 1536) |
| Sampled bad dims / nonfinite | 0 / 0 |
| Fully consistent | True |

Status counts: `{'needs_ocr': 7, 'embedded': 786, 'discovered': 11}`

## 4. Retrieval quality

Executed **24** dry-run `/chat` retrieval tests across accounting, tax, GST, audit, company law, RBI, firm/invoice, and abbreviation variants.

- API success: 24/24
- Top-hit likely_relevant (heuristic): 16
- Weakly_related: 2
- Possibly_irrelevant: 6

Findings:
- Retrieval always returns top-k (default 3) with **no score threshold**.
- Broad/GST/company-law questions may surface weakly related ITR/RBI/audit chunks.
- Hindi OCR corpus is mostly `needs_ocr` and **not** in MVP index; Indic retrieval coverage is limited.
- Full results: `D:\workspace\CA_AGENT\reports\A18_retrieval_test_results.csv`

## 5. Answer grounding and accuracy

Firm-document answer tests: **10** (grounded true: **10**).
Answers include `answer_type` (`firm_documents` / `general_knowledge`) and sources with path/page/score when hits exist.
Answer text in CSV is redacted; paths/pages retained for citation checks.

## 6. Insufficient-evidence tests

Executed **5** tests. Weak-grounding risks (grounded on likely-unrelated hits): **0**.
Root cause: non-empty top-k hits force firm prompt path even when content is irrelevant.

## 7. General-knowledge tests

Executed **5** tests. Mislabeled as firm-grounded: **5**.
General-knowledge branch runs only when **zero** hits are returned — uncommon with a full index.

## 8. API and error handling

Note: `POST /chat` empty question → **400**; `limit=0`/`limit=99` → **422**. These are **expected validation rejections**, not service outages (counted as `ok=False` in the CSV because HTTP status was non-2xx).

- `GET /health`: ok=True status=200 latency_ms=8 notes={"status": "ok", "service": "CA_AGENT", "data_root_exists": true} error=—
- `GET /docs`: ok=True status=200 latency_ms=29 notes=content_prefix=b'\n    <!DOCTYPE html>\n    <html>\n    <hea' error=—
- `POST /chat empty question`: ok=False status=400 latency_ms=46 notes=expect 422 validation error=HTTP 400
- `POST /chat limit=0`: ok=False status=422 latency_ms=16 notes=expect 422 error=HTTP 422
- `POST /chat limit=99`: ok=False status=422 latency_ms=27 notes=expect 422 le=10 error=HTTP 422
- `POST /chat dry_run=true`: ok=True status=200 latency_ms=1079 notes=hit_count=3 mode=dry_run error=—
- `POST /chat dry_run=false`: ok=True status=200 latency_ms=4036 notes=mode=write grounded=True answer_type=firm_documents has_answer=True error=—
- `frontend VITE_API_URL configured`: ok=True status= latency_ms= notes=VITE_API_URL=http://127.0.0.1:8001 error=—
- `frontend apiConfig requires VITE_API_URL`: ok=True status= latency_ms= notes=apiConfig throws if unset; documents Docker :8000 vs local :8001 error=—
- `frontend App renders answer/sources/errors`: ok=True status= latency_ms= notes=static inspection of App.tsx error=—
- `frontend no hardcoded API host in App.tsx`: ok=True status= latency_ms= notes=uses API_URL from apiConfig error=—
- `pytest test_answer.py (incl OpenAI failure mock)`: ok=True status=0 latency_ms= notes=........                                                                 [100%]
8 passed in 1.23s error=—
- `live Qdrant/Postgres failure injection`: ok=None status= latency_ms= notes=SKIPPED — would disrupt live infra; covered partially by unit mocks only error=not_executed

## 9. Frontend / backend integration

- Backend `/health` OK on `:8001` (also Docker `:8000` observed).
- Frontend `.env.development` sets `VITE_API_URL=http://127.0.0.1:8001`.
- `apiConfig.ts` requires env var (no silent hardcoded fallback in App).
- App renders answer, sources (path/page/score), grounded meta, errors, dry-run hit preview, loading disable.
- **Browser E2E start of Vite not executed in this run** (static + API validation performed). Mark as partial.

## 10. Production readiness risks

### Critical
- None found in executed tests.

### High
- 5/5 general questions labeled as firm-document grounded

### Medium
- No retrieval score threshold — off-topic questions still get top-k chunks and may be treated as grounded
- General-knowledge fallback only runs when hits list is empty (rare with full index)

### Future
- Hybrid/rerank retrieval; Indic OCR for needs_ocr docs; non-PDF parsers; alias map for 209 dups

## 11. Known limitations

- MVP ≠ full disk corpus.
- No OCR / non-PDF parsers in MVP.
- No score threshold / reranker.
- Vector dim/finiteness sampled every 500 points (not every vector).
- Live DB/Qdrant outage injection skipped.
- Frontend runtime smoke (npm run dev + browser) not fully automated here.

## 12. Recommended fixes (do not implement in A18)

1. **High:** Add retrieval score threshold and/or insufficient-evidence branch when top scores are weak.
2. **High:** Ensure general questions are not forced into firm-grounded mode solely because top-k always returns hits.
3. **Medium:** Surface `answer_type` in the UI (firm vs general).
4. **Medium:** Latency SLOs / timeouts documentation for chat under load.
5. **Future:** OCR P2 docs, alias map, non-PDF parsers, hybrid search.

## 13. Final verdict

**READY WITH CONDITIONS**

Subject to fresh verification: embedded PDFs = **786**, index integrity **PASSED**. Usable for practical MVP Q&A on the embedded corpus with citation review; not a claim of complete `D:\data` coverage.

No code, config, ingestion, OCR, or database/Qdrant writes were performed.
