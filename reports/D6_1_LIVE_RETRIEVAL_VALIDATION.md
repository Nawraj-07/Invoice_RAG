# CA_AGENT — D6.1 Controlled Live Retrieval Validation

**Date:** 2026-11-26  
**Run ID:** `d61_live_20261126T053153Z`  
**Official eval:** `20261126T052913Z_26c01df8`  
**Scope:** Live corpus validation of D6 fusion/ranking on existing `invoice_rag_chunks`  
**D7:** Not started

Artifacts:
- `evaluation_results/d61_live_bench/d61_live_benchmark.json`
- `evaluation_results/d61_live_bench/D6_1_LIVE_RETRIEVAL_VALIDATION.md`
- `evaluation_results/d61_official_eval/latest/`
- Runner: `backend/scripts/d61_live_retrieval_validation.py` (read-only; executed via `docker exec`)

---

## 1. Constraints honored

| Constraint | Status |
|---|---|
| No re-index / re-embed | **Honored** |
| No Qdrant collection / payload schema change | **Honored** |
| No sparse vectors | **Honored** |
| No Postgres GIN / tsvector migration | **Honored** |
| No DB schema / Docker architecture / source-doc change | **Honored** |
| No D7 | **Honored** |

Validation ran **inside** `ca_agent_api` on the Compose network. No host port publishing and no compose edits.

---

## 2. Qdrant connection refusal — diagnosis

| Probe | Result |
|---|---|
| Host `http://127.0.0.1:6333` | **Connection refused** (`curl` failed to connect) |
| In-network `http://qdrant:6333` (from `ca_agent_api`) | **OK** |
| Collection `invoice_rag_chunks` | **green**, **137,830** points |
| OpenAI key in API container | Set |
| Postgres (FTS leg) | Reachable as `postgres:5432/invoice_rag` |

**Root cause of prior D6 skipped live tests:** Compose intentionally does **not** publish Qdrant (or Postgres) to the host. Host-side `python -m app.evaluation --live-retrieval` used `QDRANT_URL=http://localhost:6333` → `WinError 10061`. The stack and corpus were healthy; the evaluator was pointed at an unpublished host port.

**Fix used for D6.1 (non-destructive):** run validation via `docker exec` into `ca_agent_api`, which already uses `QDRANT_URL=http://qdrant:6333`.

---

## 3. Pipelines compared

| Pipeline | Config |
|---|---|
| **baseline_dense_fts_merge** | `HYBRID_FTS_ENABLED=true`, `HYBRID_RRF_ENABLED=false`, `QUERY_REWRITE_ENABLED=false` |
| **d6_rrf_query_rewrite** | `HYBRID_FTS_ENABLED=true`, `HYBRID_RRF_ENABLED=true`, `QUERY_REWRITE_ENABLED=true` |

Same collection, same embeddings, same FTS table. Flags toggled in-process only.

---

## 4. Labelled live metrics (D5 path-substr qrels)

Labels: 3 cases with `expected_path_substr=["hans_sumitron"]` from `retrieval_cases.json`.  
**Caveat:** weak path-substr labels (not graded multi-doc qrels). Ceiling effects expected on this tiny set.

| Pipeline | n | Hit@1 | Hit@3 | Hit@5 | MRR | P@3 | Hit@3 pass | Avg latency ms |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| baseline_dense_fts_merge | 3 | **1.00** | **1.00** | **1.00** | **1.00** | 1.00 | 1.00 | 6199 |
| d6_rrf_query_rewrite | 3 | **1.00** | **1.00** | **1.00** | **1.00** | 1.00 | 1.00 | 5766 |

**Official D5 runner** (`--category retrieval --live-retrieval` inside API):  
`total=4 passed=3 failed=0 skipped=1` (1 unlabelled).  
`retrieval_hit@3_avg=1.0`, `retrieval_mrr_avg=1.0`, latency avg ≈ **5832 ms**.

**Labelled Hit@K / MRR:** no regression vs baseline on this set; both pipelines perfect.  
**Latency:** D6 slightly faster on this run (~6.2s → ~5.8s avg); dominated by **Postgres FTS** (~3.5–5+ s), not dense search (~40–140 ms after warm embed).

---

## 5. Citation accuracy (synthetic claims on live hits)

No `--live-answers` (cost control). Citation module checked against retrieved chunks:

| Pipeline | Supported relevant cite | Reject fabricated cite | Cross-chunk support | Path matches label |
|---|---:|---:|---:|---:|
| baseline | **1.00** | **1.00** | **1.00** | **1.00** |
| d6_rrf | **1.00** | **1.00** | **1.00** | **1.00** |

D6 multi-chunk path/page claim checking behaves correctly on live Hans invoice hits; fabricated paths are rejected.

---

## 6. Controlled CA observability queries (unlabelled)

Hit@K **not** claimed (no documented relevance labels). Top paths recorded for failure analysis:

| Query | D6 strategy | Top-1 path (D6) | Assessment |
|---|---|---|---|
| Hans vendor | `hybrid_rrf` | `sample_dl_format_hans_sumitron.pdf` | On-label / good |
| Hans taxable amount | `hybrid_rrf` | `sample_dl_format_hans_sumitron.pdf` | On-label / good |
| ITC s.16 firm support | `hybrid_rrf` | RBI Master Directions PDF | **Off-topic** (not CGST/ITC statute) |
| Tax audit 44AB | `hybrid_rrf` | `Audit_Tax/Audit_Tax_0002.pdf` | Plausible corpus hit |
| GST invoice Rule 46 | `hybrid_rrf` | `Guidance Note_Audit of Banks_2026.pdf` | **Off-topic** (bank GN) |

Baseline merge showed the **same** off-topic tops for ITC and Rule 46. D6 RRF did not invent these failures; they pre-exist under dense+FTS fusion on this corpus/ranking stack.

---

## 7. Retrieval failures summary

| Class | Labelled Hans (n=3) | Unlabelled CA probes |
|---|---|---|
| Hit@3 miss | **None** | N/A (unlabelled) |
| Off-topic top-1 | None | ITC s.16 → RBI MD; Rule 46 → Bank Guidance Note |
| Latency risk | FTS leg dominates (~3–8s) | Same |

---

## 8. Conclusions

1. **Prior “Qdrant refused” was an evaluator networking issue**, not a dead index. Live collection is healthy (137,830 points).
2. On **documented D5 labelled cases**, live D6 RRF matches baseline: **Hit@1/3/5 = 1.0, MRR = 1.0**, 0 failures; official eval **3/3 labelled passed**.
3. **Citation claim checks** on live hits: support relevant cites, reject fabrications, cross-chunk OK (1.0 rates).
4. **RRF vs merge** cannot be differentiated on this 3-case ceiling set; offline synthetic bench remains the evidence for RRF ranking gains (Hit@1 0.33→0.67).
5. **Real live gaps** are topical: ITC / Rule 46 probes still surface wrong doc families — needs better labels, filters, or approved indexing work (**D7 approval**), not silent schema changes here.
6. **Latency** bottleneck is unindexed Postgres FTS table scan — candidate for approved GIN/tsvector later; not implemented in D6.1.

---

## 9. Recommended next steps (approval required — not started)

1. Expand graded retrieval qrels beyond Hans path-substr (especially ITC / Rule 46 / tax-audit).
2. Optional approved Postgres FTS GIN/tsvector (latency).
3. Optional sparse / payload-index work only with explicit approval.
4. Then D7 structured document intelligence.

**D6.1 complete. Stop before D7.**
