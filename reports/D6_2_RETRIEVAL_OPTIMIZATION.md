# CA_AGENT — D6.2 Retrieval Precision & Latency Optimization

**Date:** 2026-11-26  
**Prior audit:** `reports/D6_2_INITIAL_AUDIT.md`  
**Artifacts:** `evaluation_results/d62_retrieval_bench/`  
**D7:** Not started

---

## 1. Initial problems

1. **GST ITC / Section 16** retrieved unrelated RBI / off-topic docs (D6.1 observability; worse without pack hints).
2. **GST Rule 46** retrieved Bank Guidance Note as top hit under both baseline and D6.
3. **Postgres FTS** ~3–5+ seconds (seq scan + `to_tsvector` per row; multi-ILIKE fallback).
4. **Benchmark too small** (3 labelled Hans cases).

---

## 2. Root-cause analysis

| Issue | Root cause | Evidence |
|---|---|---|
| Rule 46 → Bank GN | **Corpus coverage gap:** 0 chunks with Rule 46 outside bank GN; bank GN literally embeds CGST Rule 46 | `d62_phase1_probe2.json` |
| ITC s.16 → noise | No CGST Act PDF (`paths_cgst=0`); IT Act “Section 16” pollution; preferred `statute/rules` unused because `Audit_Tax` is `doc_type=other`; FTS AND-query often empty → ILIKE pollution | Phase-1 probes |
| Best ITC firm evidence | `Audit_Tax/Audit_Tax_0012.pdf` (s.17(5) / ITC themes) | Live probe after D6.2 |
| FTS latency | Seq scan; no GIN; up to 5 ILIKE full scans after empty FTS | `EXPLAIN ANALYZE` ~3.4s+; timings_ms.fts_ms |
| D6.1 ITC→RBI in script | Observability called `search_chunks` **without** domain pack hints | D6.1 vs Phase-1 with hints |

**Not** primarily an RRF failure. Ranking cannot invent missing CGST Rules/Act PDFs.

---

## 3. Files inspected

See `D6_2_INITIAL_AUDIT.md` §3. Key: `retrieve.py`, `query_rewrite.py`, GST packs, evaluation datasets, D6.1 reports.

---

## 4. Files modified

| Path | Change |
|---|---|
| `backend/app/ingest/retrieve.py` | GST statutory bank-GN filter (extend ITC); FTS identifier-first + ID retry; single ILIKE; path_boost amplify when preferred types absent; GST/RBI soft penalties; banking cross-domain keep |
| `backend/app/domain_intelligence/packs/gst/topics.json` | `tax_invoice` path_ban / path_boost (mirror ITC) |
| `backend/app/evaluation/datasets/retrieval_cases.json` | Expanded to **43** cases (`d62_v1`); 16 labelled / 27 unlabelled or coverage_gap |
| `backend/tests/test_retrieve_d62.py` | New regression tests |
| `backend/scripts/d62_phase1_probe*.py` | Read-only probes |
| `backend/scripts/d62_live_retrieval_bench.py` | A/B/C live bench |
| `reports/D6_2_INITIAL_AUDIT.md` | Phase-1 audit |
| `reports/D6_2_RETRIEVAL_OPTIMIZATION.md` | This report |

**Not modified:** Qdrant collection/payload, Postgres schema/indexes, Docker compose/volumes, `D:\data`, embedding model, API contracts.

---

## 5. Improvements implemented (safe only)

1. **Pack-level** Rule 46 / tax_invoice path bans for Audit of Banks + Audit_Tax/sample boosts.
2. **Generalized GST statutory filter** demotes bank GN for ITC / Rule 46 / GST invoice asks; **preserves** bank GN when query is banking / “for a bank” + Guidance Note (cross-domain).
3. **FTS query builder** prefers identifiers; strips prose that AND-bombed `plainto_tsquery`; identifier-only retry before ILIKE; **≤1** ILIKE identifier probe.
4. **Rerank:** stronger `path_boost` when preferred doc_types missing in candidates; soft-penalize `rbi_downloads` / `itr_downloads` on GST statute asks.
5. **Expanded benchmark** with honest `coverage_gap` / `unlabelled` tags (not counted as Hit@K success).

---

## 6. GST Section 16 results

| Condition | Top paths |
|---|---|
| Before (D6.1 obs, no pack hints) | RBI Master Directions |
| After D6.2 + pack hints | **`Audit_Tax/Audit_Tax_0012.pdf`** (×3 in top-3) |

**Caveat:** Primary CGST Act s.16 PDF is **absent**. Labelled Hit@K uses adjacent `Audit_Tax` evidence (grade 2–3), not a full statute match.

---

## 7. GST Rule 46 results

| Condition | Top paths |
|---|---|
| Before | Bank Guidance Note (only literal Rule 46 text in corpus) |
| After D6.2 | **`sample_*_hans_sumitron.pdf`** (illustration); bank GN demoted |

**coverage_gap:** No CGST Rules PDF / Rule 46 chunks outside bank GN. Sample invoices illustrate fields; they are **not** statutory Rule 46 text. Case `d62_gst_rule46_gap_04` remains **unlabelled**.

Cross-domain check (post-fix):  
`For a bank, how does GST Rule 46 interact… Guidance Note?` → **Bank GN** (correct keep).

---

## 8. PostgreSQL FTS profiling

| Measurement | Result |
|---|---|
| Plan | Parallel **Seq Scan** + `to_tsvector` per row; **no GIN** |
| `EXPLAIN ANALYZE` (Phase-1 ITC query) | **~3426 ms**, often **0 rows** when AND-heavy |
| Indexes on `document_chunks` | PK, `(document_id,page,chunk_index)`, `document_id` only |
| D6.2 change | Fewer empty AND queries; at most one ILIKE |
| Live `fts_ms` after D6.2 | Still **~5–8 s** on many queries (seq scan bound) |

**Conclusion:** App-level FTS hygiene reduces pollution and multi-ILIKE waste. **Material latency cut requires approved GIN/tsvector (not done).**

---

## 9. Before/after benchmark

### Dataset
- **43** retrieval cases · **16 labelled** · **27** unlabelled / coverage_gap / insufficient-evidence  
- Official live eval (`20261126T060309Z_8ded60c6`): total=43, **passed=19**, failed=0, skipped=24  
  - `retrieval_labelled_n=16`, **Hit@3 avg=1.0**, **MRR avg=0.9688**, latency avg≈**5433 ms**

### A/B/C live labelled (n=16) — `d62_live_benchmark.json`

> Note: A/B toggle RRF/rewrite **flags on the D6.2 build** (not a frozen pre-D6.2 binary). One cross-domain miss on C was fixed after the run (banking keep); official eval afterward shows Hit@3=1.0.

| Pipeline | Hit@1 | Hit@3 | MRR | Avg lat ms | Avg fts_ms |
|---|---:|---:|---:|---:|---:|
| A merge flags | 0.9375 | 0.9375 | 0.9375 | 6792 | 5270 |
| B D6 RRF flags | 0.9375 | 0.9375 | 0.9375 | 7414 | 6052 |
| C D6.2 (same run) | 0.9375 | 0.9375 | 0.9375 | 8233* | 6739* |

\*Loaded/cold multi-pass noise; post-fix official single pass ~5.4s avg. **Do not claim FTS latency victory without GIN.**

### Targeted qualitative (post-fix)
| Query | Result |
|---|---|
| ITC s.16 | Audit_Tax_0012 |
| Rule 46 | sample Hans invoices (statute gap disclosed) |
| Bank + Rule 46 Guidance Note | Bank GN retained |

Citation unit tests (D6): unchanged; D6.2 unit suite **16 passed**.

nDCG@5: not computed (grades are sparse path-substr, not full graded lists).

---

## 10. Test results

| Suite | Result |
|---|---|
| `tests/test_retrieve_d62.py` + D6 retrieve | **16 passed** |
| Official `--category retrieval --live-retrieval` | **0 failed**; 16 labelled scored; skips documented |
| D5 smoke full suite | Not re-run end-to-end in this pass (retrieval category focused); no intentional test deletions |

---

## 11. Remaining failures / gaps

1. **No CGST Act / CGST Rules PDFs** in index — Rule 46 statute and true s.16 eligibility text unavailable as primary firm sources.
2. **FTS still multi-second** without GIN.
3. **`doc_type=other`** on Audit_Tax weakens preferred-type hints.
4. Many GST return / registration / TDS cases remain **unlabelled**.
5. A/B/C latency numbers are noisy under triple full passes.

---

## 12. Known limitations

- Soft filters never invent missing law PDFs.
- Sample invoices ≠ Rule 46 legal text.
- Path-substr labels are weak qrels.
- Host `localhost:6333` still unpublished (by design).

---

## 13. Approval-required improvements (not done)

1. Ingest/embed official **CGST Act + CGST Rules** (or equivalent) into the existing collection (no recreate).
2. Postgres **generated tsvector + GIN** on `document_chunks.text`.
3. Reclassify / backfill `doc_type` for Audit_Tax → statute/rules (payload/DB update policy).
4. Optional sparse vectors / payload indexes — only with approval.
5. Expand graded qrels with human review.

---

## 14. Recommendation for next assignment

**Not D7 yet** until:
1. Stakeholder decides on **GST statute ingest** (coverage) and/or **GIN** (latency), and  
2. Labelled GST statute cases exist beyond Audit_Tax adjacency.

If proceeding without those approvals, next work should be **evaluation deepening + pack tuning only**, not structured invoice extraction.

---

## Engineering handoff

| Question | Answer |
|---|---|
| What was wrong? | GST statute queries hit bank GN / RBI; FTS slow; tiny bench |
| What caused it? | Missing CGST PDFs; weak doc_types; FTS AND+ILIKE scans; Rule 46 path_ban absent |
| What was improved? | Pack bans/boosts; GST vs banking filters; FTS hygiene; path boost; 43-case bench |
| Metrics? | Labelled Hit@3 ≈ **1.0** / MRR ≈ **0.97** (official); ITC→Audit_Tax; Rule 46→samples; FTS still ~5–8s |
| Tests? | D6.2 units **16 passed**; live retrieval **0 failed** |
| Unresolved? | Coverage gap for CGST Rules/Act; GIN; doc_type quality |
| Approval needed? | **Yes** for GIN, CGST ingest, doc_type backfill, sparse/Qdrant changes |
| Ready for D7? | **No** — close coverage/latency approvals first; D7 structured intelligence not started |

**Priority honored:** correctness first (GST routing of evidence), latency second (profiled; GIN gated), architecture last (no redesign).
