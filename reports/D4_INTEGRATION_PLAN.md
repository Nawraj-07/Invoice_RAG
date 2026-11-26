# D4 Integration Plan (pre-implementation)

**Prerequisites:** D2 packs + registry OK; D3 `resolve_domain_topic` OK. Proceed.

## Insertion points

1. **`orchestrate.answer_question`** — after route classify + query rewrite; before calc/retrieve.
2. **`ingest.retrieve.search_chunks`** — optional soft hints (preferred/excluded doc_types, path boost/ban, search-term blend). No Qdrant payload/schema changes; ignore unsupported `metadata_filters` with diagnostic.
3. **`chat.answer`** — optional `answer_template` + pack checklist text for professional/firm/general/hybrid (not conversational). Keep existing regex checklists.
4. **`chat.calc.try_calculate`** — optional allowlisted handler preference only; never invent handlers; keep full fallback scan.
5. **`main.chat`** — project optional `domain_context` (backward compatible).
6. **Frontend types** — optional `domain_context` on `ChatResponse` (non-breaking).

## Status policy

| Status | Retrieval hints | Template/checklist | Calc hint |
|---|---|---|---|
| resolved | apply soft | apply | allowlist prefer |
| domain_only | none (observational) | none | none |
| ambiguous / unknown / disabled | none | none | none |
| resolver/pack error | fallback to today | fallback | fallback |

## Safety

- Route classifier unchanged / authoritative.
- No LLM domain classification.
- No re-index / Qdrant / DB / Docker / `D:\data` changes.
- Calc formulas unchanged; explicit ID→function map only.
- Do not remove existing topic_checklists / mandatory facts.

## New modules

- `domain_intelligence/pipeline.py` — resolve + load topic + build safe context / prompt addons / diagnostics.
- `domain_intelligence/calc_handlers.py` — allowlisted handler map.
