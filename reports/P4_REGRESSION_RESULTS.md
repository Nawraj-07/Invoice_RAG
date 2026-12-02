# P4 — Regression Results

Date: 2026-05-01 (session). Environment: local Windows, offline mocks for OpenAI where applicable. **No live OpenAI calls** for conversational validation.

## Complete backend suite

```
pytest tests --tb=no -q
```

| Metric | Count |
|--------|------:|
| **Passed** | **507** |
| **Failed** | **5** |
| Skipped | 0 |
| XFailed | 0 |

### Failures (pre-existing / environment — not introduced by P0–P4 conversational work)

| Test | Cause | Blocks conversational release? |
|------|--------|--------------------------------|
| `test_auth_local_dev.py::test_ensure_local_dev_user_is_stable` | PostgreSQL not reachable at localhost:5432 | No (env) |
| `test_auth_local_dev.py::test_require_user_falls_back_when_auth_not_required` | Same DB connectivity | No (env) |
| `test_discover_limit.py::test_discover_max_limit_configured` | `DISCOVER_MAX_LIMIT` config expects ≤500, env has 2000 | No |
| `test_legal_verifier.py::test_section_450_cgst_blocked` | Assertion wording vs current verifier note text | No (pre-existing wording drift) |
| `test_retrieve_d62.py::test_bank_gn_filter_never_empties` | Bank GN filter empty-result expectation | No (retrieval D6.2, unrelated to P0–P3G) |

## Conversational-intelligence + P4 focused suite

```
pytest tests/test_firm_chat_conversation_ownership.py \
  tests/test_conversation_memory_p1.py \
  tests/test_conversation_history_merge_p2.py \
  tests/test_multiturn_conversational_p3a.py \
  tests/test_followup_antecedent_p3b.py \
  tests/test_topic_shift_classification_p3c.py \
  tests/test_orchestrate_query_composition_p3d.py \
  tests/test_calc_context_p3e.py \
  tests/test_legal_ref_clarify_p3f.py \
  tests/test_domain_routing_alignment_p3g.py \
  tests/test_p4_integration_scenarios.py \
  tests/test_chat_cache_history_p4.py \
  tests/test_chatbot_opt.py \
  tests/test_orchestrate.py \
  tests/test_calc.py \
  tests/test_domain_resolver.py \
  tests/test_domain_pipeline_d4.py \
  tests/test_language.py \
  tests/test_router.py -q
```

**233 passed**, 0 failed.

## Document Intelligence / PDF-to-Excel sample

```
pytest tests/test_document_intelligence_auth.py \
  tests/test_document_intelligence_access.py \
  tests/test_document_intelligence_validation.py \
  tests/test_conversion_intent.py \
  tests/test_conversion_engine.py \
  tests/test_hdfc_fixture_regression.py -q
```

**25 passed**, 0 failed.

## P4 consolidation fixes verified

| Fix | Test |
|-----|------|
| Cache key includes history/conversation (`v2`) | `test_chat_cache_history_p4.py` |
| Legal clarify before domain clarify | `test_p4_integration_scenarios.py` |
| OpenAI error UnboundLocalError | `test_answer.py::test_openai_failure_raises_value_error` |

## Could not execute / caveats

- Live OpenAI evaluation datasets were **not** run (assignment forbids live API; prior credit exhaustion).
- Auth local-dev tests need a live Postgres instance; marked as environment failures above.
- Timings in call-count tests are **mocked/offline** — not production latency.
