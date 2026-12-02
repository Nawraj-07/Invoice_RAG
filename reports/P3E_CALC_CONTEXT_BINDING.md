# P3-E: Safe multi-turn calculation context binding

Status: **complete** (stop before P3-F). Offline only — no OpenAI, migrations, or Qdrant changes.

## 1. Supported calculation types (audit)

Handlers in `backend/app/chat/calc.py` (`try_calculate`):

| Type | Key inputs | Notes |
|------|------------|--------|
| GST | `base`, `rate_percent` | Rate + base required |
| percentage_of | `percent`, `base` | |
| simple_interest | `principal`, `rate_percent`, `time_years` | |
| compound_interest | `principal`, `rate_percent`, `time_years` | |
| EMI | `principal`, `annual_rate_percent`, `months` | All three required |
| TDS flat | `amount`, `rate_percent` | |
| gross/net profit, working capital, ratio, % change, sum chain, arithmetic | type-specific | Not bound in P3-E (no override follow-up contract) |

**Input extraction:** regex parse per handler; incomplete phrases return `None` (no invented defaults).

**Missing inputs:** handler returns `None` or `_fail`; orchestrate falls through to professional explanation when routed as calculation.

**History:** prior values are **not** stored as structured fields on messages. P3-E re-parses the latest successful user calc turn via `try_calculate`.

**Order:** calculation runs **before** retrieval when `route == calculation`, or when an override follow-up binds successfully (retrieval skipped).

## 2. Context schema and provenance

`CalculationContext` (`backend/app/chat/calc_context.py`):

- `calc_type`: one of `gst` | `simple_interest` | `compound_interest` | `emi` | `tds` | `percentage_of`
- `values`: only keys produced by a successful prior `try_calculate` `inputs`
- `source_question`: user text that established the values
- `provenance`: `history_user`

**Rules:** same-type only; current override wins; no cross-topic carry; no inventing missing required fields; original user question preserved for answers (`original_query` / `original_question`).

## 3. Files modified

| File | Change |
|------|--------|
| `backend/app/chat/calc_context.py` | **New** — extract / override / bind / synthesize |
| `backend/app/chat/orchestrate.py` | Contextual bind after failed direct calc; override-cue path when route ≠ calculation |
| `backend/tests/test_calc_context_p3e.py` | **New** offline suite |
| `reports/P3E_CALC_CONTEXT_BINDING.md` | This deliverable |

Unchanged: P0/P1/P2 security & memory, P3-B/C scoring/labels, answer prompts/models, PDF/DI.

## 4. Before / after (examples A–F)

| Ex | Turns | Before | After |
|----|-------|--------|-------|
| A | GST 18% on 50000 → “amount 75000 instead?” | No calc / wrong path | GST on **75000** @ **18%** → 13500 |
| B | … → “rate 12% instead?” | No calc | GST on **50000** @ **12%** → 6000 |
| C | SI 1e5 @ 10% / 2y → “period 3 years?” | No calc | SI with **3** years → 30000 |
| D | GST on 50000 (**no rate**) → “amount 75000?” | N/A | **No** calc; rate not invented |
| E | GST 18%… → “Calculate EMI on 10 lakh” | N/A | **No** GST→EMI bind |
| F | GST 18%… → “What about that amount?” | N/A | **No** calc (ambiguous) |

## 5. Hindi / Hinglish regression

| Utterance | Result |
|-----------|--------|
| Amount 75000 kar dein toh? | base 75000, rate 18 → 13500 |
| Agar rate 12% ho toh? | base 50000, rate 12 → 6000 |
| Ab period 3 years kar do. | SI time 3 → 30000 |
| अगर रकम 75,000 हो तो? | base 75000, rate 18 → 13500 |
| इसमें rate 12% कर दो। | base 50000, rate 12 → 6000 |

## 6. Proof: missing values never invented

- Context only from successful `try_calculate` on prior **user** turns.
- Merge refuses when required keys absent (`_REQUIRED`).
- Incomplete prior GST (no rate) → `extract_calculation_context` is `None` → bind returns `None`.
- Cross-type (GST→EMI) refused when `requested != prior.calc_type`.
- Vague “that amount” has no override cues → no execution.

## 7. Regression results

```
pytest tests/test_firm_chat_conversation_ownership.py \
  tests/test_conversation_memory_p1.py \
  tests/test_conversation_history_merge_p2.py \
  tests/test_multiturn_conversational_p3a.py \
  tests/test_followup_antecedent_p3b.py \
  tests/test_topic_shift_classification_p3c.py \
  tests/test_orchestrate_query_composition_p3d.py \
  tests/test_calc_context_p3e.py \
  tests/test_calc.py \
  tests/test_orchestrate.py -q
```

**133 passed** (includes P0, P1, P2, P3-A/B/C/D, P3-E, baseline calc + orchestrate).

Bound override path: `llm_calls=0`, `embed_calls=0`, `retrieval_skipped=True`.

## 8. Remaining limitations

- No binding for profit/WC/ratio/arithmetic handlers.
- Prior context re-parsed from user text only (assistant-only result text not used).
- Indian comma / `₹` formats still weak in base `calc.py` parsers (tests use plain digits; overrides strip commas).
- Override follow-ups that never match cues and never hit the calc route remain non-calc.
- Does not start P3-F.
