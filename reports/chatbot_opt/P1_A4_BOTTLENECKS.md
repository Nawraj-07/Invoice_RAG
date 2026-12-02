# P1-A4 — Bottleneck Ranking (Provisional)

**Date:** 2026-12-01  
**Status:** Provisional until a **live** `python -m app.evaluation --mode baseline --live-answers --live-retrieval` run updates numerical targets.

Offline baseline scaffold written to `reports/chatbot_opt/baseline/BASELINE_LATEST.*` (no live LLM/Qdrant in that run).

## Evidence used

| Source | Finding |
|---|---|
| Code audit | Firm path: embed + dense + FTS + RRF + rerank + 1–2 answer LLMs |
| D6.2/D6.4 reports | Retrieval often multi-second; FTS historically dominant before GIN |
| R5 quality report | Answer quality ~8.5/10 on 10Q; latency JSONs **not** trustworthy (byte-identical dupes) |
| Usage gaps (P1-A2) | Router/embed now counted in `usage` |

## Ranked bottlenecks (expected; confirm with live stage timings)

1. **Answer LLM generation** — wall-clock dominant on firm/professional routes  
2. **Query embedding** — every firm retrieve  
3. **Postgres FTS** — still material vs dense on large corpora (measure `fts_ms`)  
4. **Optional second answer LLM** — ITC/banking `_firm_status_then_gk` (`FIRM_STATUS_SINGLE_LLM_ENABLED` remains off)  
5. **Sequential client setup** — mitigated via shared Qdrant/OpenAI clients for embed/router/translate  
6. **No response cache** — `CHAT_CACHE_ENABLED` default false (enable after live proof)

## Provisional targets (activate after live baseline)

| Metric | Provisional aim | Gate |
|---|---|---|
| P50 end-to-end firm chat | ≤ baseline_p50 × 0.85 | No Hit@3/MRR drop > 0.05 |
| P95 end-to-end | ≤ baseline_p95 × 0.90 | Same |
| Avg llm_calls (firm) | ≤ baseline − 0.2 where dual-call paths exist | R5 suite non-regress |
| Labelled Hit@3 / MRR | ≥ baseline − 0.02 | Ablation before flag changes |
| Cache hit rate | Report only when cache enabled | Legal TTL safety |

## Next measurement command

```powershell
cd D:\workspace\INVOICE_RAG\backend
python -m app.evaluation --mode baseline --live-retrieval
python -m app.evaluation --mode baseline --live-answers --limit 10
python -m app.evaluation --mode ablation --live-retrieval
```
