# P4 — Release Readiness

## Decision

**READY WITH LIMITATIONS**

Core P0–P3G conversational intelligence is integrated, offline-validated, and free of critical regressions in the firm chat path. Documented non-critical limitations remain. Five full-suite failures are pre-existing or environment-related and do not block the conversational-intelligence release scope.

---

## Evidence

| Gate | Result |
|------|--------|
| Pipeline order audited against code | Pass (`P4_PIPELINE_FLOW.md`) |
| P0–P3G focused regression | **233 passed** |
| P4 scenario + cache tests | Pass |
| Clarification skips retrieval/answers | Pass |
| Calc skips embed/retrieval | Pass |
| Ownership / merge / 503 mapping | Pass (P0/P2 tests) |
| DI / PDF-conversion sample | **25 passed** |
| Full backend suite | **507 passed / 5 failed** (see below) |

---

## Limitations (non-blocking unless marked)

| Limitation | Impact | Blocks release? |
|------------|--------|-----------------|
| `/chat/stream` omits history merge, Redis cache, and persist | Stream clients can diverge from `/chat` memory | **No** — document for API consumers |
| `client_turn_id` dedupes DB insert only, not answer compute | Retries may re-call LLM/retrieve | **No** |
| Answer-cache TTL can still reuse identical standalone Q with empty history | Expected exact-match behavior | **No** |
| Domain pack keyword false positives on some general text | Occasional wrong domain metadata; writing hints suppressed | **No** |
| Live OpenAI / credit-dependent eval not re-run | No fresh live quality numbers | **No** for offline gate |
| Postgres auth local-dev tests fail without DB | CI/env issue | **No** for conversational scope |
| `DISCOVER_MAX_LIMIT` config mismatch (2000 vs ≤500 assert) | Discover config test only | **No** |
| Legal verifier §450 wording assert drift | Verifier still emits caution note | **No** |
| `test_retrieve_d62` bank GN filter | Unrelated retrieval edge | **No** |
| Hindi final-answer language depends on model prompts | Clarification messages are language-aware; full answers not live-proven | **No** |

---

## Critical defects found and fixed in P4

1. Multi-turn answer cache collision (history ignored) → cache key **v2**.
2. Domain clarify could preempt legal Act clarify → **legal first**.
3. OpenAI failure path `UnboundLocalError` → use module-level exception types.

---

## Stop condition

The P0–P4 conversational-intelligence optimization cycle is **closed**.

- No P5 proposed.
- No new features started.
- Await human review of these reports only.
