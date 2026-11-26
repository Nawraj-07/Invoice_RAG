# CA_AGENT — D4 Domain Intelligence Integration Report

**Date:** 2026-11-25  
**Scope:** Wire D2 packs + D3 resolver into chat orchestration (retrieval hints, answer templates, checklists, calc allowlist, response metadata)  
**Not in scope:** D5 evaluation/tuning, re-indexing, formula changes, route-classifier rewrite

Plan recorded before edits: `reports/D4_INTEGRATION_PLAN.md`

---

## 1. Files created / modified

### Created
| Path |
|---|
| `backend/app/domain_intelligence/pipeline.py` |
| `backend/app/domain_intelligence/calc_handlers.py` |
| `backend/tests/test_domain_pipeline_d4.py` |
| `reports/D4_INTEGRATION_PLAN.md` |
| `reports/D4_DOMAIN_INTELLIGENCE_INTEGRATION.md` |

### Modified
| Path | Change |
|---|---|
| `backend/app/chat/orchestrate.py` | Resolve domain after route; apply hints/templates/checklists/calc preference; attach `domain_context` |
| `backend/app/chat/answer.py` | Optional `domain_prompt_addon` on firm/GK/professional/hybrid |
| `backend/app/chat/calc.py` | Optional preferred allowlisted handler reorder |
| `backend/app/ingest/retrieve.py` | Soft pack hints (doc_type/path/search terms); never empty result set |
| `backend/app/main.py` | Project optional `domain_context` |
| `backend/app/core/config.py` | `DOMAIN_INTELLIGENCE_*` feature flags |
| `backend/app/domain_intelligence/__init__.py` | Lazy D4 exports (circular-import safe) |
| `backend/app/chat/__init__.py` | Lazy exports (circular-import safe) |
| `frontend/src/types.ts` | Optional `DomainContext` on `ChatResponse` |

**Unchanged:** Qdrant collections/payloads, embeddings, Postgres schemas, Docker, `D:\data`, calculation formulas, route-selection rules, request schema fields.

---

## 2. Chat pipeline integration points

```text
ChatRequest
  → classify_query (authoritative route)
  → language / embed rewrite (existing)
  → build_domain_context (D3 resolver + D2 pack load)   ← D4
  → if calculation: try_calculate(preferred allowlist)
  → if firm/hybrid/force_firm: search_chunks(**soft hints)
  → answer_* (... domain_prompt_addon=template+checklist)
  → _finalize(+ domain_context)
  → main.py projects domain_context optionally
```

---

## 3. Resolver → orchestration flow

1. `build_domain_context(question, history=hist)` calls existing `resolve_domain_topic` (no second resolver, no LLM classifier).
2. Status policy:
   - **resolved** → load topic; apply retrieval hints, template, checklists, calc preference.
   - **domain_only / ambiguous / unknown / disabled** → observational metadata only; existing retrieval/prompts.
   - **resolver/pack exception** → `fallback=True`, chat continues unchanged.
3. Conversational / writing routes never force pack templates/checklists.
4. Pack `force_firm_retrieve` ORs with existing ITC/banking force flags.

---

## 4. How retrieval hints are applied

Soft only (no Qdrant schema change):

| Hint | Behaviour |
|---|---|
| `search_terms` | Append up to 2 terms to embed query |
| `preferred_doc_types` | Bounded rerank bonus (+0.12) |
| `path_boost_substrings` | Bounded path bonus |
| `excluded_doc_types` / `path_ban_substrings` | Post-filter after merge/expand; **if empty → keep originals** |
| `metadata_filters` | **Ignored**; diagnostic `unsupported_metadata_filter:*` |
| Invalid doc_types | Ignored with diagnostic |

Existing ITC bank-GN hard ban preserved.

---

## 5. How answer templates are used

Topic `answer_template` is injected as structural guidance into firm / professional / general / hybrid system prompts via `domain_prompt_addon`.  
It does **not** replace the answer engine or invent legal facts. Existing regex checklists + mandatory fact blocks remain.

---

## 6. How checklists are selected

On `resolved` topics only: load each `checklist_ids` entry through `DomainRegistry.get_checklist`.  
Rendered as “suggested professional checklist — guidance only, not exhaustive statutory requirements”.  
Missing IDs → diagnostic; no arbitrary checklist on ambiguous topics.

---

## 7. Calculation handler mapping (allowlist)

```text
gst_percent      → _gst
tds_flat         → _tds_flat
working_capital  → _working_capital
ratio            → _ratio
gross_net_profit → _gross_net_profit
```

- Explicit map in `calc_handlers.py` — never `exec` JSON.
- Preferred handlers tried first; full existing handler set remains fallback.
- Unsupported pack IDs → diagnostic; formulas unchanged.

---

## 8. Example domain_context (five domains)

| Question | route | domain | topic | checklist | hints |
|---|---|---|---|---|---|
| Explain ITC eligibility under section 16 | professional | gst | itc | itc_eligibility_review | yes |
| Tax audit under Section 44AB | professional | income_tax | tax_audit | tax_audit_applicability | yes |
| Explain audit evidence requirements | professional | audit | audit_evidence | audit_evidence_checklist | yes |
| First statutory auditor appointment | professional | company_law | first_auditor | first_auditor_appointment_review | yes |
| Depreciation straight-line concept | professional | accounting | depreciation | depreciation_verification | yes |
| hello | conversational | — | — | — | no |

---

## 9. Before / after API response

**Before (fields unchanged):** `mode`, `question`, `route`, `answer`, `sources`, `warnings`, …

**After (additive only):**

```json
{
  "route": "professional",
  "answer": "...",
  "domain_context": {
    "domain_id": "gst",
    "domain_name": "GST",
    "topic_id": "itc",
    "topic_name": "Input Tax Credit (ITC)",
    "confidence": 0.58,
    "resolution_status": "resolved",
    "resolution_reason": "Selected gst/itc ...",
    "matched_aliases": ["itc"],
    "matched_keywords": [],
    "matched_references": ["CGST Act s.16"],
    "applied_retrieval_hints": {
      "applied": true,
      "preferred_doc_types": ["statute", "rules"],
      "excluded_doc_types": ["sample"],
      "search_terms": ["..."],
      "ignored_metadata_filters": []
    },
    "checklist_ids": ["itc_eligibility_review"],
    "calculation_handler_id": null
  }
}
```

Older clients ignore `domain_context`. Request schema unchanged.

---

## 10. Tests executed

| Suite | Result |
|---|---|
| `test_domain_pipeline_d4.py` | **15 passed** |
| `test_domain_resolver.py` (D3) | **13 passed** |
| `test_domain_packs.py` (D2) | **17 passed** |
| Router / language / calc / R1 / R3–R5 / answer_quality_r3 / orchestrate / retrieve_rerank | **included** |
| **Combined A20-related + D2/D3/D4** | **134 passed, 0 failed** |

---

## 11. A20 regression status

Representative A20 quality + router + orchestrate + calc suites: **all green**.  
No existing tests were rewritten to force green. Behavioural change is additive (`domain_context` + soft prompt/retrieval hints).

---

## 12. Performance observations

- Registry reused via `get_registry()` (cached pack load) — packs not re-read from disk every request after warm load.
- One resolver pass per question (no extra LLM domain call).
- Soft retrieval hints add negligible local rerank work; no extra Qdrant round-trips.
- No formal latency benchmark harness was re-run; expected overhead is milliseconds of CPU scoring vs baseline network/LLM cost.

---

## 13. Known limitations

1. Templates/checklists only apply on **resolved** status (by design).
2. `metadata_filters` still unsupported by live Qdrant query API.
3. Strong alias can resolve a cross-domain question without `ambiguous`.
4. Pack calc handler preference only reorders; it cannot invent new formulas.
5. Frontend types updated; UI does not yet surface `domain_context` visually.
6. Existing regex `topic_checklists` still run alongside pack checklists (intentional compatibility).

---

## 14. Safety confirmation

| Area | Changed? |
|---|---|
| PostgreSQL schemas / migrations | No |
| Qdrant collections / payload / re-index | No |
| Embeddings / full-corpus ingest | No |
| `D:\data` | No |
| Docker architecture / volumes | No |
| Calculation formulas | No |
| Route classifier rules | No |
| Chat request fields | No |
| Existing response fields | Preserved (additive `domain_context` only) |

---

## 15. Recommended D5 scope

1. Offline evaluation harness using pack `evaluations.json` against live answers.
2. UI surfacing of domain/topic chips from `domain_context`.
3. Tunable retrieval hint strength + optional supported metadata filters after payload audit.
4. Gradual migration from regex `topic_checklists` → pack-only checklists.
5. Calibrated ambiguity UX (ask clarifying question when `ambiguous`).

**D4 complete. Stop here — do not begin D5.**
