# Chatbot Optimization Baseline — 20261201T062406Z

- live_answers: `True`
- live_retrieval: `False`

## Latency (answer suite)
- n=1 avg=6.77 p50=6.77 p95=6.77 p99=6.77

## Usage
- {'n': 1, 'avg_llm_calls': 0.0, 'avg_embed_calls': 0.0, 'avg_total_tokens': 0.0}

## Retrieval labelled
- {'n': 0}

## Config snapshot
```json
{
  "CHAT_MODEL": "gpt-4o-mini",
  "CHAT_MODEL_SIMPLE": "gpt-4o-mini",
  "CHAT_MODEL_COMPLEX": "gpt-4o-mini",
  "EMBEDDING_MODEL": "text-embedding-3-small",
  "HYBRID_FTS_ENABLED": true,
  "HYBRID_RRF_ENABLED": true,
  "QUERY_REWRITE_ENABLED": true,
  "QUERY_TRANSLATE_ENABLED": true,
  "RETRIEVAL_PARALLEL_DENSE_FTS": true,
  "CHAT_CACHE_ENABLED": false,
  "FOLLOWUP_REWRITE_ENABLED": true,
  "CLARIFICATION_ENABLED": false,
  "DOMAIN_INTELLIGENCE_ENABLED": true,
  "OPENAI_MAX_RETRIES": 2
}
```

## Notes
- R3/R4/R5_BENCHMARK_AFTER.json files were byte-identical historically; this harness is the authoritative chatbot_opt baseline.
- Numerical Phase 2–5 targets should be set only after a live run (--live-answers / --live-retrieval).
