# P3-F: Safe clarification for ambiguous legal references

Status: **complete** (stop before P3-G). Offline only — no OpenAI, migrations, Qdrant, or frontend changes.

## 1. Ambiguity detection rules

Gate runs in `resolve_legal_reference` (`backend/app/chat/legal_ref_clarify.py`) **before retrieval and answer generation**.

Triggers on bare **Section / Rule / Form / धारा** references without an Act in the current question.

| Condition | Status | Action |
|-----------|--------|--------|
| Explicit Act in question (CGST, GST wale, Income Tax Act, Companies Act, …) | `resolved` | Proceed |
| Exactly one history-grounded Act for the same section id (e.g. prior CGST Section 16) | `resolved` | Proceed |
| Same section id as Section (not Form) under a single history domain | `resolved` | Proceed |
| ≥2 competing history domains (e.g. GST + Income Tax) | `ambiguous` | Clarify with grounded choices only |
| ≥2 distinct Acts co-mentioned with that section | `ambiguous` | Clarify |
| Empty history / no Act | `insufficient` | Ask which Act/law |
| Form N history + bare Section N | `insufficient` | Clarify; note Form ≠ Section; **never** assume GST |
| calculation / conversational / writing routes | `not_applicable` | Skip gate |

**Never invent** Acts absent from the question or conversation. Form 16 ≠ Section 16.

## 2. Clarification response contract

`LegalRefResolution`: `status`, `ref_kind`, `ref_id`, `resolved_act`, `candidate_acts`, `message`, `reason`.

API payload (existing clarification shape — **backward compatible**):

```json
{
  "answer": "<one short clarification question>",
  "answer_type": "clarification",
  "answer_source": "clarification",
  "grounded": false,
  "model": "clarification",
  "confidence": "low",
  "warnings": ["legal_reference_clarification_required"],
  "legal_ref_resolution": { "...": "structured fields" },
  "retrieval_skipped": true
}
```

Frontend already reads `answer_type` / `answer_source`; **no frontend change required** (not marked as calculated or final legal answer).

## 3. Before / after (A–E)

| Ex | Scenario | Before | After |
|----|----------|--------|-------|
| A | Form 16 hist → `Section 16?` | Could answer without Act | Clarifies; no GST assumption |
| B | CGST Section 16 hist → `Section 16?` | Follow-up rewrite | **Resolved** CGST; proceeds |
| C | Empty → `Section 16?` | Answered without Act | Clarifies which Act/law |
| D | GST + IT hist → `What does Section 16 say?` | Bare retrieval | Clarifies CGST Act vs Income Tax |
| E | `Explain Section 16 of the CGST Act.` | Normal | No clarification |

## 4. Files modified

| File | Change |
|------|--------|
| `backend/app/chat/legal_ref_clarify.py` | **New** detection + messages |
| `backend/app/chat/orchestrate.py` | Gate after domain clarify, before calc/retrieval |
| `backend/tests/test_legal_ref_clarify_p3f.py` | **New** offline suite |
| `reports/P3F_LEGAL_REF_CLARIFICATION.md` | This deliverable |

Unchanged: P3-B/C rules, P3-E calc, P0–P2, prompts/models, frontend.

## 5. Proof: ambiguous cases skip retrieval / answers

`test_orchestrate_ambiguous_skips_retrieval_and_answers` asserts:

- `search_chunks` / `answer_professional` / `answer_firm_documents` / `answer_general_knowledge` / `web_search` **not called**
- `retrieval_skipped=True`, `llm_calls=0`, `embed_calls=0`
- `answer_source=clarification`

## 6. Multilingual results

| Utterance | Result |
|-----------|--------|
| Section 16 kis Act ka hai? | Clarifies (Hinglish) |
| Section 16 ka provision batao. + GST hist | Resolved CGST |
| धारा 16 किस कानून की है? | Clarifies (Hindi) |
| Form 16 ke context mein Section 16? | Clarifies; Form ≠ Section |
| GST wale Section 16 ko explain karo. | Resolved; no clarify |

Original query preserved in debug (`original_query`).

## 7. Regression

```
pytest tests/test_legal_ref_clarify_p3f.py \
  tests/test_firm_chat_conversation_ownership.py \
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

**152 passed** (P0–P3-E + P3-F).

## 8. Remaining limitations

- Rule/Form ambiguity coverage is narrower than Section (primary Section 16 cases).
- Domain labels (e.g. “Income Tax”) are topic-grounded, not a claim that “Section 16 of the IT Act” was previously cited.
- Does not expand the legal knowledge base or change retrieval ranking after resolve.
- Domain-pack `CLARIFICATION_ENABLED` remains separate (default off); legal-ref gate is independent.
- No P3-G work.
