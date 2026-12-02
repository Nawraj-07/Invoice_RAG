# P4 — Pipeline Flow (actual execution order)

Firm write path: `POST /chat` with `dry_run=false`, no PDF-conversion intent, no Document Intelligence `document_ids`/`mode`.

## Mermaid

```mermaid
flowchart TD
  A[POST /chat main.chat] --> B{PDF conversion intent?}
  B -->|yes| B1[Conversion job - no orchestrate]
  B -->|no| C{document_ids / mode?}
  C -->|yes| C1[run_document_mode - no orchestrate]
  C -->|no| D{dry_run?}
  D -->|yes| D1[preview_retrieval]
  D -->|no| E[Auth if conversation_id / AUTH_REQUIRED]
  E --> F[load_persisted_history + ownership]
  F --> G[merge_history server-authoritative]
  G --> H{Redis answer cache hit?}
  H -->|yes| H1[Return cached - skip orchestrate/persist]
  H -->|no| I[answer_question]
  I --> J[summarize_history_if_needed]
  J --> K[classify_query route]
  K --> L[detect_language + normalized_query]
  L --> M[compose_retrieval_query / classify_conversation_turn / antecedent]
  M --> N[rewrite_embed_query_for_topic]
  N --> O[build_domain_context]
  O --> P{legal_ref clarify?}
  P -->|yes| Z[_finalize retrieval_skipped]
  P -->|no| Q{domain should_clarify?}
  Q -->|yes| Z
  Q -->|no| R{calc direct/contextual?}
  R -->|yes| Z
  R -->|no| S[search_chunks / web_search]
  S --> T[answer_* on original_query]
  T --> Z2[_finalize]
  Z --> U[assemble HTTP response]
  Z2 --> U
  U --> V[persist_turn user+assistant + client_turn_id]
  V --> W[set_cached_answer]
  W --> X[Return]
```

## Stage → module map

| # | Stage | Function | File | Query/history object |
|---|--------|----------|------|----------------------|
| 1 | Auth / identity | `resolve_user_from_api_key` / `ensure_local_dev_user` | `document_intelligence/auth.py` | — |
| 2 | Ownership | `require_conversation_access` | `document_intelligence/access.py` | conversation_id |
| 3 | Load history | `load_persisted_history` | `chat/memory.py` | DB turns |
| 4 | Merge | `merge_history` | `chat/memory.py` | client + server |
| 5 | Cache get | `cache_key` / `get_cached_answer` | `chat/cache.py` | q + hist fingerprint + conv |
| 6 | Summarize | `summarize_history_if_needed` | `chat/memory.py` | → `hist` |
| 7 | Route | `classify_query` | `chat/router.py` | `cleaned` + hist |
| 8 | Normalize | `detect_language` / `translate_query_to_english` | `chat/language.py` | → `normalized_query` |
| 9 | Turn classify + rewrite | `compose_retrieval_query` | `chat/followup.py` | → `retrieval_query`, label |
| 10 | Embed expand | `rewrite_embed_query_for_topic` | `chat/router.py` | → `embed_query` |
| 11 | Domain | `build_domain_context` | `domain_intelligence/pipeline.py` | `cleaned` + label/antecedent |
| 12 | Legal clarify | `resolve_legal_reference` | `chat/legal_ref_clarify.py` | `cleaned` + hist — **early exit** |
| 13 | Domain clarify | `should_clarify` | `chat/followup.py` | domain status — early exit |
| 14 | Calc | `try_calculate` / `try_contextual_calculate` | `chat/calc.py`, `calc_context.py` | early exit |
| 15 | Retrieve | `search_chunks` | `ingest/retrieve.py` | query=`cleaned`, embed=`embed_query` |
| 16 | Answer | `answer_*` | `chat/answer.py` | **original** `cleaned` + hist |
| 17 | Finalize | `_finalize` | `chat/orchestrate.py` | usage/latency/domain |
| 18 | Persist | `persist_turn` | `chat/memory.py` | client_turn_id dedupe |
| 19 | Cache set | `set_cached_answer` | `chat/cache.py` | v2 key |

## Parallel entry points (not this flow)

- PDF conversion intent → conversion jobs
- Document Intelligence uploads/mode → `run_document_mode`
- `dry_run=true` (default) → `preview_retrieval` only
- `POST /chat/stream` → `answer_question` with **client history only** (no merge/cache/persist)
