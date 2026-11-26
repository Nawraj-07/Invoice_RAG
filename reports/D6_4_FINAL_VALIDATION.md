# CA_AGENT — D6.4 Final Live Retrieval Validation & Stabilization

**Date:** 2026-11-26  
**Role:** Final D6 validation gate before D7  
**Bench artifacts:** `evaluation_results/d64_final_validation/`  
**Recovery assessment:** `reports/D6_4_RECOVERY_ASSESSMENT.md`  
**D7:** Not started

---

## Final readiness decision

### READY WITH LIMITATIONS

Core infrastructure, statutory registration of CGST Act/Rules (807/808), Rule-centric GST retrieval, Form-16 ambiguity handling, five-domain resolver coverage, FTS/performance, citation checks, and regression suites meet the D6.4 gate for proceeding to Structured Document Intelligence.

Known non-blocking limitations remain (Act-vs-Rules ranking precision, dated legal consolidations, incomplete corpus backup coverage). These are documented below and are acceptable for D7 development — not claims of universal legal correctness.

**CA_AGENT has completed D6 retrieval validation and is ready to begin D7 — Structured Document Intelligence.**

---

## 1. Infrastructure health

| Component | Status | Evidence |
|---|---|---|
| FastAPI (`ca_agent_api`) | Healthy | `/health` → `{"status":"ok","service":"ca_agent",...}` |
| Frontend (`:8080`) | Healthy | HTTP 200 |
| PostgreSQL | Healthy | SQLAlchemy + `psql -U rag` queries succeed |
| Redis | Healthy | `PONG`; clients connected |
| Celery worker | Healthy | `celery inspect ping` → `pong` |
| Qdrant | Healthy | Internal `http://qdrant:6333`; collection green |
| Host `:6333` | Unpublished (expected) | Validation used Docker-internal endpoint only |

OpenAPI paths preserved (13): `/chat`, `/health`, ingest family. Calculation/writing remain chat-routed capabilities (no separate calc/write HTTP routes in this build).

`/chat` request fields still supported: `question`, `history`, `limit`, `debug`, `dry_run`.

---

## 2. Document integrity (807 / 808)

| ID | Path | doc_type | ingest_status | Chunks | Pages |
|---:|---|---|---|---:|---:|
| 807 | `statutory_gst/CGST_Act_Updated_31082021.pdf` | **statute** | embedded | 1281 | 236 |
| 808 | `statutory_gst/CGST_Rules_Updated_18042018.pdf` | **rules** | embedded | 2045 | 446 |

Qdrant sample payloads for document_id **807** include `doc_type=statute`, correct `relative_path`, and `page_number`.

### Qdrant point count

| Metric | Value |
|---|---:|
| Current points | **141,156** |
| D6.3 reported | 141,156 |
| Delta | **0** |

No data was modified or deleted during D6.4 validation.

### Legal version warning (mandatory disclosure)

| Source | Stored version | Warning |
|---|---|---|
| CGST Act (807) | CBIC consolidation **as on 31.08.2021** | May omit later Finance Act / notification amendments |
| CGST Rules (808) | CBIC consolidation **as on 18.04.2018** | Later amendments exist; not a fully current consolidated instrument |
| GST Council Part-A (newer) | **Unavailable** | Download URL unresolved in D6.3; still unavailable |

Do **not** treat these PDFs as fully current consolidated legislation without verification against Gazette / taxinformation.cbic.gov.in.

---

## 3. GST statutory retrieval (Objective B)

Suite: 10 queries (exact / NL / Hinglish / alternate) across s.16, s.17, Rule 36, Rule 37, Rule 46.

| Metric | Result |
|---|---:|
| Hit@1 (path substr: Act/Rules/`statutory_gst`) | **1.00** |
| Hit@3 | **1.00** |
| MRR | **1.00** |
| Authoritative statutory top (not Hans sample) | **Yes** for all 10 |
| Citation supported-relevant rate | **1.00** |
| Fabricated citation rejection rate | **1.00** |

### Honest ranking note (Act vs Rules)

Broad `statutory_gst` Hit@k can overstate **Act-specific** precision:

| Query theme | Observation |
|---|---|
| Rule 36 / 37 / 46 | CGST Rules correctly dominate top ranks |
| CGST Act s.16 | Act appears ~ranks **7–9** in top-10; Rules + Audit_Tax often outrank Act in top-3 |
| CGST Act s.17 | Act from rank **4**; Rules dominate top-3 |

Statutory evidence is present and indexed; Rule questions are strong. Act section questions often surface Rules/practice before Act text. Documented in `act_rank_audit.json`. No retrieval-architecture redesign in D6.4.

---

## 4. Form-16 vs CGST Section 16 ambiguity (Objective C)

### Defect found (reproducible)

1. Income-tax pack lacked Form 16 / IT s.16 topic → weak IT signals.  
2. GST `e_way_bills` keywords used bare **“Part A” / “Part B”**, colliding with Form 16 Part A/B.  
3. Bare GST alias **“section 16”** pulled IT salary/Form-16 questions into GST.

### Fix applied (small, pack-based, tested)

- Added `income_tax` topic **`form16_salary`** (aliases, IT Act s.16 / Form 16 refs, path boost `itr_downloads`, path ban `CGST_*` / `statutory_gst`).  
- Narrowed e-way keywords to **`e-way bill part a/b`**.  
- Added GST topic **`gst_registration`**.  
- Added resolver tests in `tests/test_domain_resolver.py`.

No hardcoded per-example string rules in the resolver.

### Ambiguity suite (post-fix)

| Metric | Result |
|---|---:|
| Cases | 7 |
| Pass rate | **1.00** |
| Form 16 / IT s.16 → `income_tax` / `form16_salary` | Pass |
| CGST s.16 ITC → `gst` / `itc` | Pass |
| Cross-domain “difference” question | Acceptable GST/IT framing; no hardcode |

---

## 5. Five-domain evaluation (Objective D)

| Domain | n | Domain accuracy |
|---|---:|---:|
| GST | 3 | 1.00 (incl. registration after pack fix) |
| Income Tax | 3 | 1.00 |
| Audit | 3 | 1.00 |
| Company Law | 2 | 1.00 |
| Accounting | 3 | 1.00 |
| **Overall** | **14** | **1.00** |

Unsupported / thin corpus areas are not marked as perfect answer quality — this suite scores domain resolution + retrieval observability. Citation/grounding checked primarily on GST statute suite.

---

## 6. Performance (Objective E)

Conditions: `ca_agent_api` container; warm-up queries; sequential measured mix (n=18) after warm-up; plus limited concurrency (4 workers, n=10).

### Sequential mix (post warm-up)

| Metric | Avg | Median | P95 | Min | Max |
|---|---:|---:|---:|---:|---:|
| Total retrieval latency (ms) | **1261** | 801 | 2721 | 490 | 3079 |
| FTS (`fts_ms`) | **196** | 9 | 835 | 3 | 849 |
| Dense | 109 | 96 | 151 | 20 | 407 |
| Embed | 465 | 465 | 536 | 375 | 570 |
| Rerank | 4 | 3 | 8 | 1 | 13 |

SQL FTS sample (plainto_tsquery `section 16 ITC` via `search_tsv`): **~66–103 ms** in D6.4 runs (D6.3 EXPLAIN ANALYZE historical ~3 ms; D6.4 wall-clock includes Python/session overhead and cold/warm variance).

### vs D6.3 historical

| Metric | D6.3 reported | D6.4 measured |
|---|---:|---:|
| Avg FTS latency | ~412 ms | **~196 ms** |
| Avg total retrieval | ~1.8 s | **~1.26 s** |
| SQL FTS sample | ~3 ms (EXPLAIN) | ~66–103 ms (app timer) |

No regression requiring index/schema changes. Concurrent 4-worker sample: avg ~1592 ms, median ~829 ms, max ~3707 ms, wall ~4241 ms for 10 tasks.

GIN index `ix_document_chunks_search_tsv` present; `search_tsv` column present.

---

## 7. Citation and answer grounding (Objective F)

| Check | Result |
|---|---|
| Supported claim with cited path/page | Pass (GST suite rate 1.00) |
| Fabricated citation rejection | Pass (rate 1.00) |
| Statutory vs sample distinction | Hans/sample not treated as statute; Audit_Tax remains `other` |
| Historical version warnings | Disclosed for Act 31.08.2021 / Rules 18.04.2018 |
| No newer Part-A source | Documented limitation |

CA_AGENT must continue to avoid presenting unsupported legal claims as verified facts; answers should disclose dated consolidations.

---

## 8. Regression and compatibility (Objective G)

| Suite | Result |
|---|---|
| `test_retrieve_d6` + `test_retrieve_d62` + citations + domain packs/resolver + D5 eval + calc + D4 pipeline | **86 passed**, 0 failed, 0 skipped |
| Host pytest | Skipped — missing local deps; container run authoritative |
| `/chat` compatibility | Route + request fields preserved |
| Frontend | `:8080` OK |
| Routes deleted? | No |

---

## 9. Small application-level changes in D6.4

Only correctness fixes (Domain Packs + tests):

- `backend/app/domain_intelligence/packs/income_tax/topics.json` (+ Form 16 topic)  
- `backend/app/domain_intelligence/packs/income_tax/evaluations.json`  
- `backend/app/domain_intelligence/packs/gst/topics.json` (e-way keyword tighten; registration topic)  
- `backend/app/domain_intelligence/packs/gst/evaluations.json`  
- `backend/tests/test_domain_resolver.py`  
- Validation script: `backend/scripts/d64_final_validation.py`

**Not done:** re-ingest, re-embed, schema/index migrations, Qdrant recreate, Docker volume changes, `D:\data` mutation, D7 features.

---

## 10. Comparison to D6.3 baseline

| Metric | D6.2 | D6.3 | D6.4 |
|---|---:|---:|---:|
| SQL FTS sample | ~3426 ms | ~3 ms | ~66–103 ms app / GIN present |
| Avg FTS latency | ~5–8 s | ~412 ms | **~196 ms** |
| Avg retrieval latency | ~5.8 s | ~1.8 s | **~1.26 s** |
| Labelled / suite Hit@3 (GST statute) | — | 1.00 (new GST) | **1.00** (10/10 suite) |
| Form16 vs CGST s.16 | miss documented | miss remains | **resolved via packs** |
| Qdrant points | 137,830 → | 141,156 | **141,156** |

---

## 11. Known limitations

1. CGST Act text often ranks below Rules/practice for Act section wording (Act still in top-10).  
2. Legal sources are dated consolidations; not latest amendments.  
3. Newer GST Council Part-A PDF still unavailable.  
4. No full `document_chunks` dump; Qdrant snapshot missing — see recovery assessment.  
5. Benchmark suites are representative, not exhaustive legal coverage.  
6. Pack files were hot-copied into running containers for validation; image rebuild recommended so packs persist across recreates.

---

## 12. Acceptance criteria checklist

| # | Criterion | Status |
|---|---|---|
| 1 | Infrastructure healthy | Pass |
| 2 | Docs 807/808 registered & indexed | Pass |
| 3 | s.16 / s.17 / R36 / R37 / R46 statutory evidence | Pass with Act-rank limitation |
| 4 | Form-16 vs CGST s.16 ambiguity | Pass (after pack fix) |
| 5 | Five domains evaluated | Pass |
| 6 | FTS + total latency measured | Pass |
| 7 | Citation/grounding checks | Pass |
| 8 | Regression tests | Pass (86) |
| 9 | API/frontend compatibility | Pass |
| 10 | Data integrity confirmed | Pass |
| 11 | Recovery limitations documented | Pass |
| 12 | Final readiness report | Pass |

---

## 13. Engineering handoff

CA_AGENT’s hybrid retrieval stack is stable enough for D7. Preserve volumes `rag_bot_postgres_storage` and `rag_bot_qdrant_storage`. Rebuild API/worker images so Domain Pack fixes ship permanently. Before production, schedule targeted chunk/Qdrant backups and plan refreshed statutory consolidations.

**Do not start D7 in this assignment** — readiness only.

### Status: READY WITH LIMITATIONS
