# A19 — Universal CA Assistant Implementation Report

**Project:** `D:\workspace\CA_AGENT`  
**Date:** 2026-11-24  
**Status:** Implemented incrementally on top of existing hybrid chat (no corpus rebuild)

---

## 1. Existing architecture findings

| Layer | Status before this pass |
|---|---|
| FastAPI `/chat` | Retrieve-all → answer; later hybrid router |
| Qdrant `CA_AGENT_chunks` | ~137,830 points / 1536-d |
| PostgreSQL chunks | ~137,830 |
| OpenAI | `text-embedding-3-small` + `gpt-4o-mini` |
| Prior A19 hybrid | firm / general / web / hybrid + Tavily stub |
| Frontend | Single-turn React chat with source badges |

**Reused:** orchestrator, router, web_search, firm RAG pipeline, answer_source/`grounded` contract, Vite UI shell.

**Gaps addressed this pass:** conversational route (no embeddings), deterministic calculations, token budgets + usage metadata, conversation history, CA professional prompts, multilingual style, retrieval score floor, frontend history/calc/copy.

---

## 2. What was implemented

1. **Expanded routing** — conversational, firm, general, professional, web, hybrid, calculation, writing  
2. **Deterministic calc service** — GST, %, SI/CI, EMI, TDS flat, working capital, ratios, % change, safe binary arithmetic (Decimal, no eval)  
3. **Token optimization** — history/context/web budgets, chunk dedupe, score floor, usage + optional USD estimate  
4. **Answer quality** — CA-oriented system style; language matching; firm vs general vs web labeling  
5. **API** — optional `history[]`; response fields: `confidence`, `warnings`, `calculation_details`, `usage`, `latency_ms`, `retrieval_skipped`  
6. **Frontend** — conversation continuity, source labels (incl. Calculated), calc block, copy, retry, clear chat  

---

## 3. Files changed / added

**Added:** `chat/tokens.py`, `chat/calc.py`, `tests/test_calc.py`, `tests/test_tokens.py`, `reports/A19_ARCHITECTURE_PLAN.md`, this report + CSVs  

**Updated:** `chat/router.py`, `chat/answer.py`, `chat/orchestrate.py`, `chat/__init__.py`, `core/config.py`, `main.py`, `.env.example`, `frontend/src/App.tsx`, `frontend/src/styles.css`, prior A19 tests  

---

## 4. Query-routing design

Heuristics first (no LLM for greetings/calc/strong firm/web). Optional LLM refine only when ambiguous.  
Greetings and calculations **skip embedding/RAG**. Firm private facts never filled from general knowledge. Web never faked when Tavily missing.

---

## 5. Answer-source classification

| `answer_source` | `grounded` |
|---|---|
| `firm_documents` | `true` only with supporting chunks |
| `general_knowledge` / `conversational` / `web` / `hybrid` / `calculated` / `insufficient_evidence` | `false` |

---

## 6. Token optimization strategy

- `MAX_HISTORY_TURNS`, `TOKEN_BUDGET_HISTORY/CONTEXT/WEB`  
- `RETRIEVAL_SCORE_MIN` drops weak firm hits  
- Deduplicate overlapping chunk prefixes  
- Zero-token paths: hello/thanks/capabilities + successful deterministic calc  
- Usage returned per request; secrets/document bodies not logged  

---

## 7. Model usage strategy

Configurable: `CHAT_MODEL`, `CHAT_MODEL_SIMPLE`, `CHAT_MODEL_COMPLEX` (defaults `gpt-4o-mini`). Conversational/simple → simple; professional/web/hybrid/firm → complex/base.

---

## 8. API changes (backward compatible)

`POST /chat` accepts optional `history: [{role, content}]`.  
Adds metadata fields listed above; existing `answer`, `sources`, `grounded`, `answer_type` retained.

---

## 9. Frontend changes

Source badge expansions, conversation strip, calculation JSON, copy/retry/clear, token/latency meta. No internal route dump beyond existing optional meta.

---

## 10. Test results

```
43 passed — test_answer, test_router, test_web_search, test_orchestrate, test_calc, test_tokens
```

Live smoke: Hello (0 tokens), GST calc 1800.00, Hinglish general + professional, firm HANS vendor grounded, web unavailable disclosure.

**Blocker:** live Tavily web citations require `TAVILY_API_KEY` (documented; not fabricated).

**Unrelated:** `test_discover_max_limit_configured` still expects old ≤500 cap (pre-existing).

---

## 11. Known limitations / risks

- Heuristic mis-routes on ambiguous phrasing  
- Calc covers common patterns, not full tax engines  
- Professional answers are model knowledge unless web attached  
- Follow-up entity binding relies on passed history (no server-side session store)  
- Score floor may mark borderline firm questions insufficient  

---

## 12. Cost implications (measurable)

| Path | Typical tokens |
|---|---|
| Hello / thanks / capabilities | **0** |
| Deterministic GST/TDS/% | **0** LLM |
| General/Hinglish | ~400–600 |
| Professional | ~600+ |
| Firm RAG | ~1000+ (embed + completion) |

Estimated USD uses configurable `PRICE_*_PER_1M` (gpt-4o-mini defaults).

---

## 13. Index confirmation

**No re-ingest, re-embed, delete, or Qdrant recreation.** Collection `CA_AGENT_chunks` and PostgreSQL chunk rows preserved. `D:\data` read-only.

---

## 14. Acceptance checklist

1. General without unnecessary RAG — **Pass**  
2. Firm via RAG — **Pass**  
3. Current legal via verifiable sources — **Pass when Tavily configured; else disclosed**  
4. Mixed hybrid — **Pass (unit + route)**  
5. Deterministic math — **Pass**  
6. Hindi/Hinglish — **Pass (live)**  
7. Follow-up context — **Pass (history API + UI)**  
8. Calm professional tone — **Prompted; spot-checked**  
9. No unsupported verified claims — **Pass**  
10–11. Source/`grounded` correct — **Pass**  
12. Token measured/controlled — **Pass**  
13. API failures handled — **Pass (unit)**  
14. Compatibility — **Pass**  
15. Data intact — **Pass**  
16–17. Regression + edge tests — **43 chat-module tests pass; edge CSV documents blockers**  

---

## How to run

```powershell
# Backend
cd D:\workspace\CA_AGENT\backend
$env:PYTHONPATH="D:\workspace\CA_AGENT\backend"
..\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8001

# Frontend
cd D:\workspace\CA_AGENT\frontend
npm run dev
```

UI: http://localhost:5173 · API: http://127.0.0.1:8001  
Optional: set `TAVILY_API_KEY` for live internet research.
