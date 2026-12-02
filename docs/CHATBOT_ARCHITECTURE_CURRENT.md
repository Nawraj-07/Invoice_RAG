# CA Agent — Current Chatbot Architecture (Code-Verified)

**Assignment:** P1-A3  
**Date:** 2026-12-01  
**Source of truth:** repository code (not legacy `ARCHITECTURE.md`)

This document describes the **existing** chatbot. It does not propose a redesign.

---

## Stack

| Layer | Technology |
|---|---|
| Frontend | React + Vite (`frontend/`), Nginx `:8080` |
| API | FastAPI `POST /chat`, `POST /chat/stream`, `POST /chat/feedback`, `GET /health` |
| Worker | Celery + Redis (ingest / uploads / conversion — not chat answer cache by default) |
| Store | PostgreSQL 16, Qdrant (`invoice_rag_chunks`), Redis broker |
| Models | OpenAI `text-embedding-3-small`, `gpt-4o-mini` (SIMPLE/COMPLEX both default mini) |

**Note:** LangChain is **not** used.

---

## Request flow

```text
UI → POST /chat
  → conversion intent? (0 LLM)
  → upload/document mode? (Document Intelligence)
  → dry_run? preview_retrieval
  → answer_question (orchestrate)
       → history normalize / optional summarize
       → classify_query (heuristic; optional LLM router counted in usage)
       → language detect + optional translate
       → optional follow-up rewrite for retrieval
       → domain_intelligence (soft hints; never overrides route)
       → optional clarification (flag; default off)
       → calc | retrieve | web | answer_*
       → citations / legal verifier / quality gates
       → usage + latency_ms
```

Retrieval (`search_chunks`):

1. Non-LLM query expansion  
2. Embed query (shared OpenAI client; usage tracked)  
3. Dense Qdrant ∥ Postgres FTS (parallel when enabled)  
4. RRF (or merge)  
5. Entity path inject (fail-soft)  
6. Lexical/path rerank + diversity  
7. Topic / path filters  

---

## LLM call sites (firm chat)

| Call | Module | In `usage`? |
|---|---|---|
| Optional router | `router._llm_route` | Yes (`kind=router`) |
| Translate | `language.translate_query_to_english` | Yes (`kind=translate`) |
| Embedding | `embed.embed_texts` | Yes (`embed_calls`) |
| Answer | `answer._chat_completion` | Yes (`kind=answer`) |
| Follow-up rewrite LLM | `followup` (optional flag) | Yes when enabled |
| ITC/banking dual answer | `orchestrate._firm_status_then_gk` | Yes (1–2 answer calls) |

---

## Memory

- Client sends `history[]` each request (primary).  
- Optional: persist to `conversation_messages` when `conversation_id` set (`CONVERSATION_PERSIST_ENABLED`).  
- Optional: summarize older turns when over token budget.

---

## Optimization flags (`config.py`)

| Flag | Default | Role |
|---|---|---|
| `RETRIEVAL_PARALLEL_DENSE_FTS` | true | Parallel dense∥FTS |
| `CHAT_CACHE_ENABLED` | false | Redis exact-match cache |
| `SEMANTIC_CACHE_ENABLED` | false | Gated; not active |
| `CROSS_ENCODER_RERANK_ENABLED` | false | Gated; lexical remains |
| `FOLLOWUP_REWRITE_ENABLED` | true | Deterministic follow-up expand |
| `FOLLOWUP_REWRITE_LLM_ENABLED` | false | Optional LLM rewrite |
| `CLARIFICATION_ENABLED` | false | Ambiguity clarify |
| `CONVERSATION_PERSIST_ENABLED` | true | Server message write |
| `HISTORY_SUMMARY_ENABLED` | true | Summarize over-budget history |
| `CHAT_STREAMING_ENABLED` | true | `/chat/stream` SSE |
| `FIRM_STATUS_SINGLE_LLM_ENABLED` | false | Quality-gated single-call path |

---

## Evaluation

- D5: `python -m app.evaluation --mode smoke|full`  
- Baseline: `python -m app.evaluation --mode baseline [--live-answers] [--live-retrieval]`  
- Ablation: `python -m app.evaluation --mode ablation --live-retrieval`  
- Compare: `python -m app.evaluation --mode compare --before ... --after ...`  

Artifacts: `reports/chatbot_opt/`.

---

## Related docs

- Master plan: `docs/CHATBOT_OPTIMIZATION_MASTER_PLAN.md`  
- Legacy stub (outdated): `docs/ARCHITECTURE.md`  
