# CA_AGENT — D6.2 Initial Audit (Phase 1, read-only)

**Date:** 2026-11-26  
**Inputs:** `reports/D6_1_LIVE_RETRIEVAL_VALIDATION.md`, `evaluation_results/d61_live_bench/d61_live_benchmark.json`, live probes via `docker exec` → `evaluation_results/d62_retrieval_bench/d62_phase1_probe*.json`  
**Collection:** `invoice_rag_chunks` · 137,830 points · green · `http://qdrant:6333`  
**Embedded docs (Postgres):** 786

---

## 1. Problems under investigation

| ID | Symptom (D6.1) | Expected |
|---|---|---|
| P1 | ITC / Section 16 → RBI Master Directions (observability without pack hints) | CGST ITC / Audit_Tax GST material |
| P2 | Rule 46 tax invoice → Bank Guidance Note | CGST Rules r.46 / GST invoice guidance |
| P3 | Postgres FTS ~3–5+ s; total retrieval ~5.8 s | Lower FTS cost without new indexes |
| P4 | Only 3 labelled retrieval cases | 30–50 representative cases with honest labels |

---

## 2. Root-cause analysis (evidence-based)

### 2.1 Corpus coverage (primary)

| Probe | Result |
|---|---:|
| Paths containing `CGST` | **0** |
| Paths `Audit_Tax/*` | 9 |
| Paths Bank Guidance Note | 1 |
| Chunks with `Rule 46` **outside** bank GN | **0** |
| Chunks with CGST-style `Section 16` + ITC outside bank GN | **0** (IT Act s.16 salary noise only) |
| Chunks mentioning Input Tax Credit outside bank GN | Few — notably `Audit_Tax/Audit_Tax_0012.pdf` (s.17(5) blocked ITC) |

**Conclusion:** There is **no dedicated CGST Act / CGST Rules PDF** in the indexed corpus.  
- **Rule 46:** the only literal Rule 46 CGST text found is **inside** `raw/Rag/Guidance Note_Audit of Banks_2026.pdf`. Ban that path → no alternate statute chunks → pack filter **falls back** to original hits (by design).  
- **Section 16 ITC:** no clean CGST s.16 statute chunk outside bank GN; “Section 16” elsewhere is mostly **Income-tax Act s.16**. Best verifiable GST-ITC-adjacent firm evidence: **`Audit_Tax/Audit_Tax_0012.pdf`** (blocked credit / ITC audit discussion).

This is a **coverage gap**, not solely an RRF bug. Missing primary GST statute/rules PDFs cannot be fixed without approved ingest (out of D6.2 scope).

### 2.2 Metadata / classification

- All sampled `Audit_Tax/*` docs have `doc_type=other` (not `statute` / `rules`).
- GST pack ITC hints prefer `preferred_doc_types: [statute, rules]` → **soft boost never fires** on real GST audit PDFs.
- `doc_type` distribution is dominated by `other` / null — pack type filters are weak on this corpus.

### 2.3 Domain pack / filtering behavior

| Query | Domain/topic | path_ban | Observed with hints |
|---|---|---|---|
| ITC s.16 | `gst` / `itc` | Audit of Banks | Top → `Audit_Tax_0012.pdf` (better than RBI) |
| Rule 46 | `gst` / `tax_invoice` | **empty** | Top → Bank GN (contains Rule 46 text) |

- ITC hard filter `_filter_itc_offtopic_banking` does **not** cover Rule 46 / general GST invoice asks.
- D6.1 observability called `search_chunks` **without** domain hints → worse than production orchestrate path for ITC.
- Production still fails Rule 46 because bank GN is the only literal source and `tax_invoice` has no path_ban; samples can illustrate invoices but do not state Rule 46 law.

### 2.4 Query expansion / FTS construction

- Rewrite appends ITC expansions (`Input Tax Credit`, `GSTR-2B`, `Rule 36`, …).
- `_fts_query_text` builds a multi-token string; `plainto_tsquery` **ANDs** terms.
- Live `EXPLAIN ANALYZE`: **Seq Scan** on `document_chunks` computing `to_tsvector(...)` per row; **~3426 ms**; **Actual Rows = 0** for the AND query.
- Indexes on `document_chunks`: PK + `(document_id, page_number, chunk_index)` + `document_id` only — **no GIN/tsvector** (forbidden to add in D6.2).
- When FTS returns empty, code runs **up to 5 sequential `ILIKE %token%` scans** → additional full-table work and **pollution** (RBI/ITR paths with score 0.42).

### 2.5 Ranking

- RRF alone cannot invent missing CGST statute chunks.
- Bank GN ranks for Rule 46 because it **is** the lexical/semantic match for “Rule 46” + “tax invoice” in this corpus.
- Preferred-type soft rerank ineffective due to `doc_type=other`.

---

## 3. Files inspected

| Area | Paths |
|---|---|
| D6.1 | `reports/D6_1_LIVE_RETRIEVAL_VALIDATION.md`, `evaluation_results/d61_live_bench/*` |
| Retrieve / FTS / RRF | `backend/app/ingest/retrieve.py` |
| Query rewrite | `backend/app/ingest/query_rewrite.py` |
| Domain packs | `backend/app/domain_intelligence/packs/gst/*`, `pipeline.py`, `resolver.py` |
| Orchestration | `backend/app/chat/orchestrate.py` |
| Config flags | `backend/app/core/config.py` |
| Eval | `backend/app/evaluation/*`, `datasets/retrieval_cases.json` |
| Citations | `backend/app/chat/citations.py` |
| Probes | `backend/scripts/d62_phase1_probe.py`, `d62_phase1_probe2.py` |

---

## 4. Existing behavior (keep)

- Dense Qdrant + optional FTS + RRF + lexical rerank + diversity.
- Soft pack filters that **never empty** the hit list.
- ITC-specific bank-GN hard filter.
- Domain resolver independent of chat routes.
- No sparse vectors / no re-embed / no schema migration.

---

## 5. Proposed changes (Phase 2 gate)

### Safe to implement in D6.2 (application-level only)

| # | Change | Risk | Why |
|---|---|---|---|
| S1 | GST `tax_invoice` pack: add `path_ban_substrings` for Audit of Banks (mirror ITC) | Low | Pack config; not per-query hardcode |
| S2 | Generalize bank-GN demotion for GST statutory patterns (Rule 46 / CGST Rules / tax invoice+GST) using existing filter style | Low–Med | Pattern-based, like current ITC filter |
| S3 | FTS: identifier-first query; if empty, identifier-only retry; **cap ILIKE to ≤1 identifier token** (or skip) | Low | Cuts multi-scan latency + pollution |
| S4 | When preferred `doc_type`s absent in candidates, increase weight of existing `path_boost_substrings` | Low | Compensates `doc_type=other` without schema change |
| S5 | Expand retrieval benchmark JSON to 40 cases; mark `coverage_gap` / `unlabelled` honestly | Low | Eval only |
| S6 | Regression tests for S1–S4 + FTS query builder | Low | Unit tests, no live Qdrant required where mocked |
| S7 | D6.2 live bench script (A/B/C) via `docker exec` | Low | Read-only against live corpus |

### Requires explicit approval — **do not implement in D6.2**

| # | Change | Why blocked |
|---|---|---|
| A1 | GIN index / generated `tsvector` column | Postgres schema / new index |
| A2 | Ingest dedicated CGST Act / CGST Rules PDFs | Full/partial ingest; may need embed |
| A3 | Reclassify `doc_type` for Audit_Tax → statute/rules via re-embed/payload update | Payload / DB semantics |
| A4 | Qdrant sparse vectors / new collection | Forbidden |
| A5 | Publish Qdrant host ports / compose redesign | Docker architecture |
| A6 | Redis result cache for FTS | Needs invalidation design first |

---

## 6. Risk summary

| Item | Level | Notes |
|---|---|---|
| Ban bank GN for Rule 46 | Med | May leave only samples; statute coverage gap must be reported, not hidden |
| FTS query softening | Low | Must not break Hans / identifier retrieval |
| Path boost when types missing | Low | Soft ranking only |
| Claiming “Rule 46 fixed” without CGST Rules PDF | **High (integrity)** | Forbidden — report coverage_gap |

---

## 7. Approval gate decision

**Proceed with S1–S7 only.**  
**Do not** implement A1–A6.  
**Do not** start D7 / invoice extraction / OCR / re-index.

---

## 8. Success criteria for implementation phase

1. Documented root causes for Section 16 and Rule 46 (this audit).
2. Where evidence exists (`Audit_Tax_0012` for ITC themes), labelled Hit@K improves or holds vs baseline under fair domain-hint conditions.
3. Rule 46: bank GN demoted when safer alternatives (samples) exist; **coverage_gap** recorded for primary CGST Rules text.
4. FTS latency reduced via fewer/zero ILIKE seq-scans and tighter queries — measured with EXPLAIN / timings_ms (no new index).
5. ≥40 benchmark cases prepared; labelled vs unlabelled vs coverage_gap separated.
6. D5/D6 tests still pass or failures documented.
7. Final report + JSON under `reports/` and `evaluation_results/d62_retrieval_bench/`.
