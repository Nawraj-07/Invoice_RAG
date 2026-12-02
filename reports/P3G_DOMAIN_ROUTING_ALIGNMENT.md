# P3-G: Align conversation classification, legal resolution, and domain routing

Status: **complete**. Offline only — no OpenAI, migrations, Qdrant, frontend, or ranking changes.

## 1. Initial routing audit

### How domain was selected
`build_domain_context` → `resolve_domain_topic` scored the **original** question against domain packs. History contributed only a weak follow-up boost from the **latest user** turn when `_followup_boost_eligible` matched — **not** P3-B antecedents or P3-C labels.

### Original vs rewritten query
| Stage | Query |
|-------|--------|
| Route (`classify_query`) | original |
| Conversation classify / rewrite | original → retrieval may use antecedent + normalized |
| Domain resolve | **original only** (+ latest-user boost) |
| Legal clarify (P3-F) | original |
| Retrieval embed | retrieval_query / embed_query |
| Answers | original |

### Explicit domain switches
No dedicated switch signal. Strong current aliases usually won; short “What about 44AB?” after GST was mis-classified as **high GST follow-up** and rewritten with ITC context while domain correctly preferred income tax.

### Antecedent vs new domain
Yes — linguistic follow-up + high latest-user antecedent could override an explicit new domain in **retrieval rewrite** (concrete P3-C bug for Rule A).

### Legal vs domain disagreement
Yes — separate taxonomies. P3-F could clarify while domain looked “resolved” (or vice versa). Legal already ran **before** `search_chunks`; domain clarify (when enabled) could preempt legal.

### Required-behavior gaps (pre-fix)
| Rule | Gap |
|------|-----|
| A Explicit switch | Short cross-domain “what about …” rewrote history |
| B High follow-up inherit | Boost used latest user, not P3-B antecedent |
| C Topic return domain | Rewrite OK; boost ignored older antecedent |
| D related_independent | Retrieval OK; boost could still apply if eligible |
| E Legal before retrieval | Mostly OK; unique IT/company cues under-recognized |
| F General / writing | Writing “meeting” email could apply company_law firm hints |

## 2. Before / after routing flow

**Before:**  
classify route → translate → compose retrieval (P3-C) → domain(original + latest boost) → [domain clarify] → legal clarify → calc → retrieve(embed + domain hints)

**After:**  
classify route → translate → compose retrieval (P3-C, with **domain-switch → new**) → domain(original + **classification-gated antecedent boost**; writing/conversational **suppress hints**) → [domain clarify] → legal clarify → calc → retrieve

Inheritance policy:
- `followup` / `topic_return` + **high** → boost from **antecedent** text
- `related_independent` / `new` → **no** history boost
- Unlabeled legacy callers → previous eligibility heuristic

## 3. Files modified

| File | Change |
|------|--------|
| `backend/app/chat/followup.py` | `_explicit_domain_switch`; classify as `new` / `explicit_domain_switch` |
| `backend/app/domain_intelligence/resolver.py` | Classification-gated inheritance prior |
| `backend/app/domain_intelligence/pipeline.py` | Pass conversation context; `suppress_retrieval_hints` |
| `backend/app/chat/orchestrate.py` | Wire turn classification into domain; suppress hints on writing/conversational |
| `backend/app/chat/legal_ref_clarify.py` | Unique cues: 44AB/tax audit → IT; 139/auditor → Companies |
| `backend/tests/test_domain_routing_alignment_p3g.py` | **New** cross-domain suite |
| `reports/P3G_DOMAIN_ROUTING_ALIGNMENT.md` | This deliverable |

P3-B scoring formulas unchanged. P3-C gained one narrow switch guard with demonstrated bug.

## 4. Cross-domain test results

| # | Scenario | Result |
|---|----------|--------|
| 1 | GST → IT / “What about 44AB?” | `new` + income_tax; no ITC rewrite |
| 2 | IT → GST | `new` + gst |
| 3 | GST → EMI calc | calculation route intact |
| 4 | GST → company law | `new` + company_law |
| 5 | Return to older IT | `topic_return` + income_tax antecedent |
| 6 | related_independent GSTR-3B | no history in retrieval |
| 7 | GST+IT → bare Section 16 | legal clarification; no retrieval |
| 8 | Empty → CGST Section 16 | resolved gst; no clarify |
| 9 | GST → writing email | retrieval hints suppressed |
| 10 | Hinglish Form 16 switch | `new` + income_tax |

## 5. Proof: explicit-domain precedence
`test_1b_short_what_about_44ab_is_domain_switch`: label `new`, reason `explicit_domain_switch`, retrieval == question, domain `income_tax`.

## 6. Proof: topic-return domain
`test_5_topic_return_to_income_tax`: antecedent is 44AB turn; retrieval excludes EMI; domain `income_tax`.

## 7. Proof: legal clarification precedence
`test_orchestrate_legal_clarify_before_retrieval`: `search_chunks` / answer generators not called; `answer_source=clarification`.

## 8. Full regression

```
pytest tests/test_domain_routing_alignment_p3g.py \
  tests/test_legal_ref_clarify_p3f.py \
  tests/test_firm_chat_conversation_ownership.py \
  tests/test_conversation_memory_p1.py \
  tests/test_conversation_history_merge_p2.py \
  tests/test_multiturn_conversational_p3a.py \
  tests/test_followup_antecedent_p3b.py \
  tests/test_topic_shift_classification_p3c.py \
  tests/test_orchestrate_query_composition_p3d.py \
  tests/test_calc_context_p3e.py \
  tests/test_calc.py \
  tests/test_orchestrate.py \
  tests/test_domain_resolver.py \
  tests/test_domain_pipeline_d4.py -q
```

**197 passed.**

## 9. Remaining limitations

- Domain still scores the original question, not `retrieval_query` (by design to preserve original signals).
- Writing route may still *resolve* a pack id for metadata; soft retrieval hints are suppressed.
- Follow-up domain maps and pack taxonomies remain separate (no duplicated taxonomy; not fully unified).
- Accidental keyword hits on general_knowledge routes are only partially mitigated.
- No further optimization phase started.
