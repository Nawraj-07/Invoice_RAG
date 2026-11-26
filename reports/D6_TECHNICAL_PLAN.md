# D6 Technical Plan (pre-implementation)

## Discovered baseline

- Dense Qdrant cosine search + **Postgres FTS** hybrid already exist (`HYBRID_FTS_ENABLED`).
- Lexical/path/doc_type **rerank**, entity inject, sibling expand, D4 soft hints already exist.
- **No** Qdrant sparse vectors / named vectors / payload indexes.
- D5 live retrieval baseline was skipped (`retrieval_disabled`); offline labelled set is small (3 path-substr cases).

## In scope (no migration)

1. Reciprocal Rank Fusion (RRF) for dense + FTS legs (uncalibrated scores not added raw).
2. Strongest-hit dedupe with provenance (`dense_rank` / `fts_rank`).
3. Safer FTS query tokenization (identifiers, section/rule cues).
4. Configurable domain query expansion; skip greetings/calc.
5. Fix double-counted dual-pass rerank bonuses (use base_score).
6. Context diversity selection (per-doc cap already exists; strengthen before answer budget).
7. Richer retrieval diagnostics + strategy/fallback fields.
8. Align `preview_retrieval` with production rewrite.
9. Citation: check all hits sharing path/page for claim support.
10. Feature flags in `config.py`.

## Out of scope / stop for approval

- Sparse vectors, new collections, re-embed, payload schema changes, Postgres GIN/tsvector migration, embedding model change.

## Measurement

- Unit tests with mocked dense/FTS lists for RRF/dedupe/rerank.
- Offline D5 retrieval category (live only if Qdrant reachable; otherwise document skip).
- Do not invent live Hit@K improvements without a successful live run.
