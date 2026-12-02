# P4 — Final Integration Audit (P0–P3G)

**Mode:** mentor / audit-first. Minimal justified fixes only. Cycle closed after this report.

## Executive summary

The firm `POST /chat` path correctly sequences ownership → history merge → summarize → route → multilingual normalize → conversation classify/antecedent → domain → **legal clarify** → domain clarify → calc → retrieve → answer on the **original** question. P0–P3G behaviors were validated offline. Three consolidation defects were fixed (cache history collision, legal-before-domain clarify order, OpenAI error UnboundLocalError). Conversational suite: **233/233**. Full backend: **507 passed / 5 failed** (failures are pre-existing/env, not conversational regressions).

**Release status:** see `P4_RELEASE_READINESS.md` → **READY WITH LIMITATIONS**.

---

## 1. Actual pipeline execution order

See `reports/P4_PIPELINE_FLOW.md` for the diagram and stage→function map.

Critical invariants confirmed in code:

1. Answers always use `cleaned` / `original_query`, never the retrieval rewrite.
2. `hist` is summarized once per `answer_question`.
3. `classify_conversation_turn` runs once per `compose_retrieval_query` (rewrite reuses classification).
4. Legal clarify returns before retrieval and answer generators.
5. Deterministic calc / contextual calc skip embed + retrieval when successful.
6. Writing/conversational routes suppress specialist retrieval hints (P3-G).

---

## 2. Phase coverage (implementation inspected)

| Phase | Primary modules | Status |
|-------|-----------------|--------|
| P0 Ownership | `main.py`, `access.require_conversation_access`, ownership tests | Pass |
| P1 Memory / summarize / client_turn_id | `chat/memory.py` | Pass |
| P2 Merge + API errors | `merge_history`, 403/404/503 mapping | Pass |
| P3-A Suite | `test_multiturn_conversational_p3a.py` | Pass |
| P3-B Antecedent | `followup.select_antecedent` | Pass |
| P3-C Labels | `classify_conversation_turn` + domain-switch guard | Pass |
| P3-D Query trio | original / normalized / retrieval in orchestrate debug | Pass |
| P3-E Calc context | `calc_context.py` | Pass |
| P3-F Legal clarify | `legal_ref_clarify.py` | Pass |
| P3-G Domain align | resolver inheritance + hint suppress | Pass |

---

## 3. Duplicate logic and consistency

| Finding | Verdict | Action |
|---------|---------|--------|
| Two classifiers (`classify_query` vs `classify_conversation_turn`) | Intentional (route vs topic-shift) | None |
| Antecedent selected twice | Rare only if rewrite lacks antecedent | Acceptable |
| Summarize twice | No — once per request | None |
| Domain vs conversation conflict | Mitigated by P3-G inheritance + switch | None |
| Domain clarify before legal | **Defect** when `CLARIFICATION_ENABLED` | **Fixed:** legal first |
| Cache key ignored history | **Defect** — cross-turn collision | **Fixed:** v2 fingerprint |
| Original query overwritten | No | None |
| Specialist filters on writing | Mitigated by `suppress_retrieval_hints` | Confirmed |
| OpenAI except UnboundLocalError | **Defect** in answer error path | **Fixed** |

---

## 4. Critical scenario validation (offline)

### Continuity
| Scenario | Result |
|----------|--------|
| GST → ITC → blocked credits | high followup; gst domain; antecedent rewrite |
| GST → EMI → return to ITC | topic_return; EMI excluded from retrieval |
| IT ↔ GST explicit switches | `new` / `explicit_domain_switch`; correct domain |
| GST → independent GSTR-3B | related_independent; no history rewrite |
| GST → Company Law §139(6) | `new`; company_law |

### Legal
| Scenario | Result |
|----------|--------|
| Form 16 → Section 16 | clarify; Form ≠ Section |
| CGST §16 → Section 16 | resolved CGST |
| GST+IT → bare Section 16 | clarify; no retrieval |
| Empty → CGST Act §16 | resolved; proceed |
| Bare Rule 37 / Form 16 | clarify |

### Multilingual
| Scenario | Result |
|----------|--------|
| Hindi follow-up after EN GST | followup + antecedent in retrieval |
| Hinglish IT switch after GST | `new` + income_tax |
| Hindi legal clarify | Devanagari clarification message |
| Original query preserved | debug `original_query` unchanged |

### Calculations
| Scenario | Result |
|----------|--------|
| GST amount/rate continuity | reuse/override correct |
| SI period continuity | ok |
| EMI after GST | no GST rate carry |
| Ambiguous “that amount” | no calc |
| Missing GST rate | no invent |

### Writing / general
| Scenario | Result |
|----------|--------|
| Email after GST | writing route; hints not applied; force_firm false |

Instrumentation (`test_p4_integration_scenarios.py`): clarification and calc paths → `search_chunks` / answer_* / web **not called**; `embed_calls=0`, `llm_calls=0`. Conversation classify invoked **once** per compose.

---

## 5. Security and reliability

| Check | Result |
|-------|--------|
| Cross-user conversation access | 403 via `require_conversation_access` (P0 tests) |
| Missing conversation | 404 |
| DB failure on load/persist | 503 — not converted to 404 (P2) |
| `client_turn_id` dedupe | skips duplicate insert; answer may recompute |
| Redis cache unavailable | soft-disable (`_redis_failed`); chat continues |
| History leak via cache | mitigated by v2 hist+conv fingerprint |
| Credentials in logs | ownership/cache use ids; no API keys logged in inspected paths |

---

## 6. API / retrieval call-count analysis (mocked)

| Path | classify_conversation | search_chunks | embed | answer LLM |
|------|----------------------:|--------------:|------:|-----------:|
| Legal clarification | 1 (compose) | 0 | 0 | 0 |
| Contextual GST calc | 1 | 0 | 0 | 0 |
| Standalone deterministic GST | 0–1 | 0 | 0 | 0 |
| Writing after GST | 1 | 0* | 0* | 1 (writing) |

\*With route=writing and hints suppressed; firm force flags off. Not measured as production wall-clock latency.

---

## 7. P4 code changes (minimal)

1. `chat/cache.py` + `main.py` — cache key v2 includes history fingerprint + conversation_id.
2. `chat/orchestrate.py` — legal clarify before domain clarify.
3. `chat/answer.py` — remove local openai re-import causing UnboundLocalError.
4. Tests: `test_chat_cache_history_p4.py`, `test_p4_integration_scenarios.py`; answer failure match updated.

---

## 8. Remaining known limitations

See readiness report. Non-blocking unless noted.

---

## 9. Risks for future attention (do not start now)

- `/chat/stream` skips merge/cache/persist — behavioral divergence from `/chat`.
- `client_turn_id` does not short-circuit answer recomputation.
- Cache still ignores personalized upload answers correctly, but TTL reuse across similar standalone questions remains by design.
- Pack keyword false positives on some general texts (partially mitigated for writing).
- Live multilingual answer-language preservation depends on answer prompts + model (not re-audited live).
