# A19 Universal CA Assistant — Architecture Plan (Stage 1)

## Current architecture (reuse)

- `/chat` → `classify_query` → `answer_question` (orchestrator)
- Routes today: `firm_documents`, `general_knowledge`, `web_search`, `hybrid`
- Firm RAG: Qdrant `CA_AGENT_chunks` + `answer_firm_documents`
- General / web / hybrid synthesizers already set `answer_source` + `grounded`
- Tavily optional; frontend shows firm/web source labels
- Corpus intact: ~786 PDFs / ~137,830 vectors (do not re-ingest)

## Gaps vs this A19 brief

| Gap | Plan |
|---|---|
| Greetings still may hit LLM / wrong path | Add `conversational` route; no embeddings |
| Math uses LLM arithmetic | Deterministic `calc` service (Decimal) |
| No token budgets / usage | Budget trims + usage metadata |
| No conversation history | Optional `history` on `/chat` |
| CA professional tone uneven | Dedicated professional prompt path |
| Weak RAG scores still used | Soft score floor before firm synthesis |
| Frontend single-turn | Keep history + calc/usage display |

## Implementation stages (this delivery)

2–4 Router + conversational / professional / web  
5 Calculation service  
6 Token budgets + tracking + model selection  
7–8 Answer quality + multilingual + history  
9 Frontend  
10 Tests + CSV/MD reports  

## Risks

- Over-routing firm keywords (`invoice`) into RAG for casual talk — tighten firm heuristics  
- Extra LLM classifier calls raise cost — heuristics first, LLM only when ambiguous  
- Web/legal claims without Tavily key — disclose limitation (already)  

## Token / cost approach

- Cap history turns and chars  
- Cap retrieved chunk chars; drop below score floor  
- Cheap model for conversational / simple; existing `CHAT_MODEL` for reasoning  
- Return `usage` (prompt/completion/total + optional estimated USD) without logging full docs  
