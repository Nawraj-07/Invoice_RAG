# CA_AGENT — D6 Advanced RAG Quality Optimization

**Date:** 2026-11-25  
**Scope:** In-place hybrid fusion, query rewrite, rerank safety, context diversity, citations, diagnostics  
**Not in scope:** Embedding change, re-index, new Qdrant collection/sparse vectors, Postgres GIN migration, D7

Plan: `reports/D6_TECHNICAL_PLAN.md`

---

## 1. Files created / modified

### Created
| Path |
|---|
| `backend/app/ingest/query_rewrite.py` |
| `backend/tests/test_retrieve_d6.py` |
| `backend/tests/test_citations_d6.py` |
| `backend/scripts/d6_offline_retrieval_bench.py` |
| `evaluation_results/d6_offline_bench/fusion_bench.json` |
| `reports/D6_TECHNICAL_PLAN.md` |
| `reports/D6_RAG_QUALITY_OPTIMIZATION.md` |

### Modified
| Path | Change |
|---|---|
| `backend/app/ingest/retrieve.py` | RRF hybrid fusion, FTS query tokens, base_score rerank, diversity, diagnostics/ContextVar, strategy/fallback |
| `backend/app/core/config.py` | D6 feature flags |
| `backend/app/chat/orchestrate.py` | Pass `topic_id`; align preview rewrite with live path |
| `backend/app/chat/citations.py` | Claim support across all chunks for a path/page |
| `backend/app/evaluation/__main__.py` | `--category` not swallowed by smoke default |
| `backend/tests/test_citations.py` | Hit text includes vendor token for relevance (behaviour-correct) |

---

## 2. Existing retrieval architecture discovered

1. Dense Qdrant cosine search (`invoice_rag_chunks`, 1536-d, no sparse vectors).
2. Optional Postgres FTS (`HYBRID_FTS_ENABLED`) over `document_chunks.text` (no GIN index).
3. Entity/path document injection.
4. Lexical/path/`doc_type` rerank.
5. Sibling expansion + named-doc diversity.
6. D4 soft preferred/excluded doc types and path boost/ban.
7. Payload fields: `document_id`, `chunk_id`, `page_number`, `chunk_index`, `relative_path`, `doc_type`, `text`, `char_count`.

**Limitations found:** first-wins merge ignored stronger FTS ranks; dual rerank compounded bonuses; FTS used full expanded query; dry-run rewrite diverged from live; D5 live retrieval baseline was previously skipped.

---

## 3. Optimization architecture implemented

```text
original question
  → expand_retrieval_query (no LLM; skip greetings/calc)
  → dense Qdrant
  → Postgres FTS (identifier-focused query)
  → RRF fusion (or merge-best if RRF disabled)
  → entity inject (merge-best)
  → single-pass lexical rerank (base_score)
  → per-doc diversity
  → sibling / named-doc / ITC ban / pack filters
  → diagnostics (strategy, timings, ranks)
```

---

## 4. Hybrid search details

- **Dense:** unchanged collection/vector.
- **Keyword:** existing Postgres FTS + ILIKE fallback; query shortened to identifiers + content tokens.
- **Fusion:** Reciprocal Rank Fusion (`HYBRID_RRF_K=60`) — does **not** add uncalibrated dense+ts_rank scores.
- Overlaps deduped by `chunk_id` with provenance (`dense_rank`, `fts_rank`).
- Empty FTS → `dense_fallback` strategy.

---

## 5. Query rewriting approach

`query_rewrite.py`:
- Configurable (`QUERY_REWRITE_ENABLED`).
- Bounded topic expansions + D4 `search_terms` + preserved identifiers (section/rule/GSTR/FY…).
- No LLM.
- Skips greetings and short calculation prompts.
- Original question preserved in diagnostics.

---

## 6. Metadata filters actually supported

| Field | Use |
|---|---|
| `doc_type` | Soft preferred/excluded rerank + post-filter (D4) |
| `relative_path` | Path boost/ban substrings |
| `document_id` | Live Qdrant filter only for entity/sibling scroll (pre-existing) |

Unsupported pack `metadata_filters` remain ignored (diagnostic only). **No payload schema change.**

---

## 7. Reranking method

- **No new cross-encoder / external model** (not justified; would add deps/latency).
- Existing lexical/path/`doc_type` rerank retained.
- Fix: score from `base_score` so bonuses are not double-counted.
- Optional disable: `RETRIEVAL_LEXICAL_RERANK_ENABLED=false`.

---

## 8. Context selection improvements

- `_diversify_by_document` caps early slots per document (`RETRIEVAL_MAX_CHUNKS_PER_DOC`, default 3).
- Existing token budget dedupe in `budget_hit_texts` unchanged.
- Pack filters still never empty the result set silently (fallback keep prior).

---

## 9. Citation improvements

- Claim relevance now checks **all** retrieved chunks sharing the cited path/page.
- Still refuses fabricated path/page cites.
- `sources[]` contract unchanged.

---

## 10. Fallback behaviour

| Condition | Strategy |
|---|---|
| FTS empty | `dense_fallback` |
| Pack filters empty set | keep pre-filter hits |
| RRF disabled | `hybrid_merge` / dense |

Recorded in `retrieval_debug.retrieval_strategy` / `fallback_reason`.

---

## 11. Configuration options

| Setting | Default |
|---|---|
| `HYBRID_RRF_ENABLED` | true |
| `HYBRID_RRF_K` | 60 |
| `QUERY_REWRITE_ENABLED` | true |
| `QUERY_REWRITE_MAX_TERMS` | 4 |
| `RETRIEVAL_CANDIDATE_MULTIPLIER` | 10 |
| `RETRIEVAL_MIN/MAX_CANDIDATES` | 30 / 64 |
| `RETRIEVAL_LEXICAL_RERANK_ENABLED` | true |
| `RETRIEVAL_CONTEXT_DIVERSITY_ENABLED` | true |
| `RETRIEVAL_MAX_CHUNKS_PER_DOC` | 3 |
| `RETRIEVAL_FALLBACK_DENSE_ONLY` | true |

---

## 12. Before/after retrieval metrics

### Offline synthetic fusion bench (executed)

| Method | Hit@1 | Hit@3 | MRR |
|---|---:|---:|---:|
| First-wins merge | 0.333 | 1.000 | 0.611 |
| **RRF** | **0.667** | **1.000** | **0.833** |

Source: `evaluation_results/d6_offline_bench/fusion_bench.json`  
**Not** live corpus scores — synthetic cases where FTS ranks the relevant doc higher than dense.

### Live D5 retrieval category

```text
--category retrieval --live-retrieval
total=4 passed=0 failed=0 skipped=4
```

All labelled cases skipped: Qdrant connection refused (`WinError 10061`). One case unlabelled. **No live Hit@K claim is made.**

D5 historical note: prior full offline run also had `retrieval_labelled_n=0` when live retrieval was off.

---

## 13. Before/after answer quality metrics

Not re-run with `--live-answers` (cost control). Citation unit behaviour improved for multi-chunk pages; no fabricated answer-quality %.

---

## 14. Latency and token-cost comparison

- Offline unit/bench: no LLM tokens.
- Live retrieval timings not available (skipped).
- Diagnostics now record `timings_ms.embed/dense/fts/rerank/total` when search runs.

---

## 15. Tests executed

| Suite | Result |
|---|---|
| D6 retrieve + citations + legacy rerank + D2–D5 + router/calc/orchestrate/R1/R3–R5 | **143 passed** |
| D5 smoke evaluation | **34/34 passed** |
| Live retrieval eval | **4 skipped** (infra) |

---

## 16. Known limitations

1. No Qdrant sparse/BM25 index — keyword leg is Postgres FTS without GIN (table-scan risk on large tables).
2. Live labelled retrieval set remains tiny (3 weak path-substr cases).
3. No cross-encoder reranker (explicitly deferred).
4. Clause-level citations still not guaranteed.
5. RRF nudge uses small score add-on after base_score; ranking order is RRF-primary among fused candidates before lexical rerank.

---

## 17. Migration proposals (require approval — not implemented)

1. Postgres generated `tsvector` + GIN index on `document_chunks.text`.
2. Qdrant sparse/named vectors + dual-vector hybrid (new collection or recreate).
3. Payload indexes on `doc_type` / `document_id` for filtered search.
4. Embedding model / dimension change + full re-embed.

---

## 18. Safety confirmation

| Area | Changed? |
|---|---|
| Re-index / re-embed | **No** |
| Qdrant collection / payload schema | **No** |
| PostgreSQL schema / migrations | **No** |
| Docker / volumes | **No** |
| `D:\data` | **No** |
| Calc formulas / route classifier | **No** |
| API response contracts | **Preserved** (debug fields additive) |

---

## 19. Recommended D7 scope

1. Approved Postgres FTS indexing migration.
2. Expand graded retrieval qrels beyond Hans invoice path-substr.
3. Optional local cross-encoder rerank with measured latency budget.
4. Live before/after Hit@K on expanded labels.
5. UI surfacing of retrieval strategy / domain context.

**D6 complete. Stop here — do not begin D7.**
