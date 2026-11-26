# CA_AGENT — Domain Intelligence Architecture Audit (D1)

**Date:** 2026-11-25  
**Project root:** `D:\workspace\INVOICE_RAG` (product name: CA_AGENT)  
**Scope:** Audit and design only — **no Domain Pack code implemented in this assignment.**  
**Verified vs recommended:** Sections 1–2 are verified from the live codebase. Sections 3–11 are design recommendations for D2–D6.

---

## Answers to the five completion questions

| # | Question | Answer (summary) |
|---|---|---|
| 1 | Where is domain-specific logic today? | Concentrated in `topic_checklists.py`, `answer.py` (mandatory facts + ITC scrub), `router.py` (`is_itc_topic` / `is_banking_audit_topic` / embed rewrite), `orchestrate.py` (force firm retrieve / hit filtering / banking passages), and `retrieve.py` (ITC vs bank GN filters, banking boosts). Calc GST/TDS lives in `calc.py`. Multilingual in `language.py`. |
| 2 | How do Domain Packs connect to the router? | **Alongside, not instead of.** `classify_query` still returns a **route**. A new **DomainTopicResolver** runs after (or in parallel with) routing and returns `domain_id` + `topic_id` + pack config used by retrieval, prompts, checklists, and calc hints. |
| 3 | How avoid breaking routes/answers? | Feature flag; dual-path: packs **feed** prompts/checklists while old Python paths remain until GST pilot parity; keep `/chat` response schema; keep Qdrant payload/collection; regression via Round 1–5 + A20-style questions. |
| 4 | Exact files create/modify? | See §11 (D2–D6 file plan). |
| 5 | How prove it works? | Schema tests, resolver unit tests, golden-question parity (same route + checklist themes + no ITC/bank GN regressions), calc unchanged, A20/R5 regression suite green. |

**Pilot domain:** GST (per stakeholder). Migration order: GST → Audit → Income Tax → Company Law → Accounting.

---

## 1. Existing architecture map (verified)

```text
Browser / Vite / Nginx :8080
  → POST /chat  (backend/app/main.py)
       ChatRequest: question, limit, dry_run, history, debug
  → answer_question (backend/app/chat/orchestrate.py)
       1. classify_query (router.py) → route
       2. detect_language + optional translate_query_to_english (language.py)
       3. rewrite_embed_query_for_topic (router.py) — ITC / banking expansions
       4. If ROUTE_CALCULATION → try_calculate (calc.py) [priority]
       5. Else optional search_chunks (retrieve.py) → Qdrant + Postgres hybrid
       6. answer_* (answer.py) + checklists / mandatory facts / legal_verifier / citations
       7. _finalize → usage, latency, route, sources, warnings, …
  → JSON response consumed by frontend (types.ts, SourceReferences, ChatMessage)
```

### 1.1 Chat API

| Item | Location | Notes |
|---|---|---|
| Endpoint | [`backend/app/main.py`](../backend/app/main.py) `POST /chat` | `dry_run=true` → retrieval preview only |
| Request | `ChatRequest` | `question`, `limit` (1–10), `dry_run` (**default True**), `history[]`, `debug` |
| Response (write) | same file | `mode`, `answer`, `grounded`, `model`, `sources`, `web_sources`, `answer_type`, `answer_source`, `route`, `confidence`, `warnings`, `calculation_details`, `usage`, `latency_ms`, `hit_count`, `hits`, optional `debug` |

### 1.2 Routes (existing classifier — must be preserved)

Defined in [`backend/app/chat/router.py`](../backend/app/chat/router.py):

`conversational` | `firm_documents` | `general_knowledge` | `professional` | `web_search` | `hybrid` | `calculation` | `writing`  
`ROUTE_INSUFFICIENT` / `insufficient_evidence` is **defined** in `router.py` but **not returned** by `classify_query` (used as answer-source / abstention labelling, not a classifier output).

Heuristics first; optional LLM `_llm_route` fallback. Topic helpers: `is_itc_topic`, `is_banking_audit_topic`, `rewrite_embed_query_for_topic`.

### 1.3 Answer generation

[`backend/app/chat/answer.py`](../backend/app/chat/answer.py):  
`answer_conversational`, `answer_firm_documents`, `answer_general_knowledge`, `answer_professional`, `answer_writing`, `answer_from_web`, `answer_hybrid`, abstention helpers.  
Topic checklists and mandatory facts injected into professional/GK/firm paths. ITC post-scrub `_scrub_itc_section36_slip`. Legal verifier + claim citations.

### 1.4 RAG / Qdrant / Postgres

| Layer | Location | Verified fields |
|---|---|---|
| Retrieval | [`retrieve.py`](../backend/app/ingest/retrieve.py) | Dense embed + hybrid FTS; doc_type ranking; ITC bank-GN filter; banking boosts |
| Embed upsert payload | [`embed_service.py`](../backend/app/ingest/embed_service.py) | `document_id`, `chunk_id`, `page_number`, `chunk_index`, `relative_path`, `doc_type`, `text`, `char_count` |
| Collection | config `QDRANT_COLLECTION` | **`invoice_rag_chunks`** (historical name; do not rename in D2–D6 without migration) |
| Doc types | [`doc_type.py`](../backend/app/ingest/doc_type.py) | `statute`, `rules`, `guidance_note`, `sample`, `template`, `other` |
| Registry | [`models/document.py`](../backend/app/models/document.py) | includes nullable `doc_type` |

### 1.5 Calculations

[`backend/app/chat/calc.py`](../backend/app/chat/calc.py) `try_calculate`: GST %, percentages, SI/CI, EMI, TDS flat, profit, working capital, ratios, % change, sum chain, basic arithmetic. **Deterministic; no OpenAI.** Dispatch today is route=`calculation` in orchestrate — **not** domain-pack driven.

### 1.6 Evaluation / tests (verified file list)

**A20 is scripts + reports, not pytest.** Key artifacts:

- Scripts: `backend/scripts/a20_coverage_integrity.py`, `backend/scripts/a20_question_eval.py`
- Reports: `reports/A20_FINAL_READINESS_REPORT.md`, `A20_QUESTION_TEST_RESULTS.csv`, `A20_DOMAIN_COVERAGE.csv`, etc.
- Path-domain helper (A20/coverage only, not chat packs): `backend/app/ingest/domain_guess.py`

Automated quality gates (GST/ITC/audit-heavy):

- `backend/tests/test_round1_improvements.py` … `test_round5_quality.py`
- `test_router.py`, `test_calc.py`, `test_orchestrate.py`, `test_answer*.py`, `test_legal_verifier.py`, `test_citations.py`, `test_retrieve_rerank.py`, `test_language.py`, `test_doc_type.py`

**Legal registry (cross-cutting, retain outside packs):** `backend/data/legal_registry.json` (CGST 1–174, known sections 16/17/125, 44AB/AD/ADA, Companies 139/141, Rule 36/46 metadata, thresholds).

### 1.7 Frontend dependencies (verified)

[`frontend/src/types.ts`](../frontend/src/types.ts) `ChatResponse` expects the fields listed in §1.1. UI shows answer, sources, route/source labels, token count, warnings. **No domain/topic fields today** — additive metadata later is OK if optional.

**Contract gaps for packs (verified):**

- `/chat` `sources` / `hits` do **not** expose `doc_type` to the UI.
- Qdrant search filters on **`document_id` only** — no `doc_type` filter at query time (ranking uses `doc_type` after fetch).
- FTS hybrid hits may omit `doc_type` (rerank falls back to `classify_doc_type(path)`).
- `repair_qdrant` required payload keys historically omit `doc_type` — pack design must not assume every point has it.
- No Domain Pack JSON exists yet; only `legal_registry.json` under `backend/data/`.

Deep-dive corroboration: [chat orchestration audit](4f0126a7-3c47-4f33-8572-a4d83f0ab556), [RAG/doc_type audit](fcb5e134-5fcd-4744-965e-4cedc40ad56d).

---

## 2. Domain-specific logic inventory (verified)

| Topic / behaviour | Where | Type | Proposed Domain Pack owner | Migrate / reuse / retain |
|---|---|---|---|---|
| ITC / s.16 / GSTR-2B / Rule 37 / 180-day | `router.is_itc_topic`, `rewrite_embed_query_for_topic`; `topic_checklists` ITC + `itc_mandatory_facts`; `answer_professional` facts inject + `_scrub_itc_section36_slip`; `orchestrate` force firm + hit filter; `retrieve` `_filter_itc_offtopic_banking` + rerank | condition + prompt + retrieval | **GST** pack topic `itc` | **Migrate** prompts/keywords/retrieval hints into pack; keep scrub as pack post-processor or shared safety |
| Rule 36 documentary (anti–“Section 36”) | checklists + mandatory facts + scrub | prompt + post-process | GST `itc` | Migrate text; retain scrub until model stable |
| GST tax invoice / Rule 46 | `_INVOICE_RE` + `_INVOICE_CHECKLIST` | checklist/prompt | GST `tax_invoice` | Migrate |
| Tax audit 44AB / 44AD / 44ADA | `topic_checklists` + `tax_audit_mandatory_facts` + `answer_professional`; router statutory→professional | prompt + route heuristic | **Income Tax** `tax_audit` | Migrate after GST pilot |
| First auditor s.139(6) | same pattern + Hindi keywords | prompt | **Company Law** `first_auditor` | Migrate later |
| Banking audit / BRS / suspense / inter-branch | `is_banking_audit_topic`, embed rewrite, orchestrate banking passages, retrieve boosts, `_BANKING_CHECKLIST` | condition + retrieval + prompt | **Audit** `banking_audit` | Migrate in Audit wave |
| Audit evidence / assertions | `_AUDIT_EVIDENCE_*` checklist | prompt | Audit `audit_evidence` | Migrate |
| Expense discrepancy / misclassification | `_EXPENSE_*` + retrieve down-rank banking | prompt + retrieval | Accounting `expense_discrepancy` (or Audit) | Migrate; prefer Accounting pack with Audit cross-ref |
| Hinglish / multilingual | `language.detect_language`, translate for embed; reply-language instructions; `_HINGLISH_GST_*` | language + checklist | **Cross-cutting** + GST hinglish topic hints | **Retain** language module outside packs; pack may add aliases |
| Legal registry / verifier | `legal_verifier.py` + `legal_registry.json` | post-answer validation | Cross-cutting safety | **Retain outside** packs; packs may list `legal_refs` for prompts only |
| Claim citations | `citations.py` | post-answer | Cross-cutting | Retain outside |
| Answer quality / banners | `answer_quality.py` | post-answer | Cross-cutting | Retain outside |
| GST % calc / TDS calc | `calc.py` | deterministic calc | Pack may **reference** calc kind ids; engine stays | **Retain engine**; packs only declare `calculation_refs` |
| Doc type ranking | `doc_type.py` + retrieve | retrieval metadata | Packs declare `preferred_doc_types` using existing enum | Reuse enum; no schema change |
| Threshold inject | `legal_verifier.threshold_prompt_block` | prompt | Income Tax / GST packs may absorb later | Retain until migrated carefully |

---

## 3. Recommended Domain Pack Architecture

### 3.1 Folder structure (recommended)

```text
backend/app/domains/
  __init__.py
  schema.py          # Pydantic models
  loader.py          # load + validate packs from disk
  resolver.py        # domain/topic resolution (does NOT replace router)
  registry.py        # in-memory index by domain_id / topic_id / aliases
  packs/
    gst/
      pack.json
    audit/
      pack.json      # introduced after GST pilot
    income_tax/
      pack.json
    company_law/
      pack.json
    accounting/
      pack.json
```

No new third-party dependencies. JSON on disk + existing Pydantic (already used in FastAPI).

### 3.2 Domain Pack JSON schema proposal

```json
{
  "domain_id": "gst",
  "display_name": "GST",
  "version": "1.0.0",
  "enabled": true,
  "description": "Goods and Services Tax — CGST/SGST/IGST themes",
  "topics": [
    {
      "topic_id": "itc",
      "display_name": "Input Tax Credit",
      "description": "s.16 conditions, Rule 36/37, GSTR-2A/2B controls",
      "aliases": ["itc", "input tax credit", "section 16", "gstr-2b", "rule 37", "180 day"],
      "keywords": ["blocked credit", "debit note", "rule 36"],
      "legal_references": [
        {"act": "CGST Act", "section": "16", "note": "verify FY"},
        {"act": "CGST Rules", "rule": "36"},
        {"act": "CGST Rules", "rule": "37"}
      ],
      "applicability": {
        "jurisdiction": "IN",
        "needs_fy_disclosure": true
      },
      "retrieval": {
        "embed_query_expand": "CGST Act Section 16 …",
        "preferred_doc_types": ["statute", "rules"],
        "path_boost_substrings": ["Audit_Tax", "GST", "CGST"],
        "path_ban_substrings": ["Guidance Note on Audit of Banks"],
        "force_firm_retrieve": true
      },
      "answer": {
        "structure_hint_id": "professional_default",
        "checklist_markdown": "…",
        "mandatory_facts_markdown": "…",
        "post_processors": ["scrub_itc_section36"]
      },
      "calculation_refs": ["gst_percent"],
      "evaluation_refs": ["R5_Q3", "R5_Q4", "A20_GST_*"],
      "enabled": true
    }
  ]
}
```

**Pydantic validation (recommended):**  
`DomainPack`, `TopicPack`, `LegalReference`, `RetrievalHints`, `AnswerHints` in `schema.py` — reject duplicate `topic_id` globally, empty aliases, unknown `preferred_doc_types` (must ⊆ existing `DOC_TYPES`), unknown `post_processors` / `calculation_refs` against allowlists.

---

## 4. Resolver design (recommended)

### 4.1 Separation of concerns

| Layer | Responsibility | Owner |
|---|---|---|
| **Route** | How to answer (calc vs firm vs GK vs web…) | Existing `classify_query` |
| **Domain** | Which professional domain | New resolver |
| **Topic** | Which pack topic config | New resolver |

### 4.2 Algorithm (high level)

1. Input: cleaned question, optional history, `detect_language` result.  
2. Normalize (lowercase Latin; keep Devanagari).  
3. Score each **enabled** topic: alias/keyword hits (word-boundary), optional language aliases.  
4. Domain score = best topic score in that domain (or sum with cap).  
5. Outcomes:
   - **Unique clear winner** → `domain_id`, `topic_id`, `confidence=high|medium`.  
   - **Ambiguous** (top two within margin, different domains) → `domain_id=null` or `ambiguous`, attach both candidate ids; **do not** force wrong checklist; fall back to generic professional structure.  
   - **Unknown topic** (scores below threshold) → no pack overlay; existing answer path unchanged.  
   - **Disabled pack** → treat as absent; log warning once.  
6. **Never override** `ROUTE_CALCULATION` success path; if calc fails and falls through, pack may still enrich professional explanation.  
7. Multilingual: run alias match on original + English `embed_query` when translation ran.

### 4.3 Integration with router

```text
route = classify_query(question)           # UNCHANGED ownership
resolution = resolve_domain_topic(question, embed_query=…)
# orchestration uses BOTH:
#   route → which answer_* / retrieval branch
#   resolution.pack_topic → extras, retrieval hints, post-processors
```

---

## 5. Integration flow (recommended)

Insert resolver in [`orchestrate.answer_question`](../backend/app/chat/orchestrate.py) **immediately after** language/embed rewrite and **before** retrieval:

| Pipeline stage | Domain Pack influence |
|---|---|
| Query preparation | `retrieval.embed_query_expand` replaces hard-coded `rewrite_embed_query_for_topic` (call shared helper fed by pack) |
| Retrieval | path boost/ban, preferred `doc_type`, `force_firm_retrieve` |
| Metadata filtering | use existing payload fields only — **no Qdrant schema change** |
| Answer generation | inject checklist + mandatory facts from pack instead of/alongside `topic_checklists` |
| Checklist selection | pack topic wins when enabled; else legacy function |
| Calculation dispatch | still `try_calculate`; pack `calculation_refs` only for documentation / future hints |
| Response metadata | **additive optional** `domain_id`, `topic_id`, `domain_pack_version` — frontend ignores until UI added |

**API contract:** preserve all existing `/chat` fields. New fields optional and additive only.

---

## 6. Migration strategy (recommended)

| Phase | Action | Gate |
|---|---|---|
| D2 | Loader + schema + empty GST pack skeleton + flag `DOMAIN_PACKS_ENABLED=false` | Unit tests; no behaviour change |
| D3 | Resolver + orchestrate hook behind flag; dual-write debug metadata | Flag off in prod compose until ready |
| D4 | Migrate GST topics (ITC, tax_invoice, hinglish_gst) from `topic_checklists` / router / retrieve into `packs/gst/pack.json`; keep Python fallback if pack miss | R5 ITC/banking tests + router tests |
| D5 | Migrate Audit (banking, evidence); then Income Tax tax_audit | Round tests for those topics |
| D6 | Company Law + Accounting initial packs; remove dead duplicated strings only after parity | Full regression |

**Rule:** Do not delete `topic_checklists.py` content until the corresponding pack topic passes golden tests with flag on.

**Stakeholder migration order:**  
1 GST (pilot) → 2 Audit → 3 Income Tax → 4 Company Law → 5 Accounting.

---

## 7. Testing strategy (recommended)

| Area | Tests | Acceptance |
|---|---|---|
| Pack load | Valid GST pack loads | `DomainPack` model validates |
| Invalid config | Missing domain_id, bad doc_type | Raises clear error; app can refuse pack |
| Duplicate topic IDs | Two topics same id | Load fails |
| Domain/topic resolution | ITC query → gst/itc | Deterministic |
| Ambiguous | “audit of GST invoice banks…” style | `ambiguous` or null; no crash |
| Hinglish | Hinglish ITC phrase | Still resolves gst/itc when aliases cover terms |
| Unknown | “hello” | No topic; route conversational unchanged |
| Disabled pack | `enabled:false` | No match from that pack |
| Route compatibility | Same fixtures as `test_router.py` | Routes unchanged with flag on/off |
| Calc | `test_calc.py` | 100% still pass; packs ignored on ok calc |
| Regression | R1–R5 + orchestrate/answer/retrieve ITC-bank tests | No new failures |
| A20 | Reuse documented A20 / report question sets where scripted | No worse PASS/PARTIAL profile for GST subset |

---

## 8. Risks and compatibility

| Risk | Mitigation |
|---|---|
| Behaviour drift when moving prompt text | Golden string/theme assertions; flag rollout |
| Over-matching aliases | Score thresholds + ambiguous band |
| Breaking frontend | Additive metadata only |
| Accidental Qdrant/DB change | D1–D6 forbid payload/collection/schema changes |
| Calc regressions | Packs never bypass `try_calculate` |
| Duplicate logic during dual-run | Single “compose extras” helper with pack-first, legacy-fallback |
| Collection rename confusion | Keep `invoice_rag_chunks` name in config |

---

## 9. Implementation sequence D2–D6

| Assignment | Goal | Create | Modify (carefully) |
|---|---|---|---|
| **D2** Pack foundation | Schema, loader, GST pack JSON (content may mirror current ITC checklist), feature flag default **off** | `app/domains/{schema,loader,registry,__init__}.py`, `packs/gst/pack.json`, `tests/test_domain_packs_schema.py` | `config.py` (flag + packs path only) |
| **D3** Resolver | Resolve domain/topic; unit tests; optional debug on `/chat` when `debug=true` | `app/domains/resolver.py`, `tests/test_domain_resolver.py` | `orchestrate.py` (call resolver; stash on result if debug) |
| **D4** GST pilot wiring | Pack-driven checklist/facts/retrieval hints for GST when flag on | Maybe `app/domains/compose.py` (build prompt extras) | `answer.py`, `router.py` (delegate rewrite to pack), `retrieve.py` / `orchestrate.py` filters fed by pack hints; keep legacy fallback |
| **D5** Audit + Income Tax packs | Migrate banking + tax audit | `packs/audit/pack.json`, `packs/income_tax/pack.json` | Same dual-path; expand tests |
| **D6** Company Law + Accounting + cleanup | Initial packs; remove duplicated hardcoding only after green | `packs/company_law/pack.json`, `packs/accounting/pack.json` | Delete obsolete checklist strings **only** when covered; docs update |

**Out of scope for D2–D6 (safety):** Docker changes, Qdrant recreate, Postgres migrations, `D:\data` writes, replacing `calc.py`, changing route enum, new pip dependencies.

---

## 10. Compatibility constraints (restated)

- No code changes in **this** D1 deliverable beyond this report file.  
- Future D2+ must not change DB schemas, Qdrant collections/payloads, or API required fields.  
- Route classifier remains authoritative for **route**.  
- Calculation engine remains authoritative for **numeric** answers.

---

## 11. Files expected per assignment (checklist)

### D2
- Create: `backend/app/domains/schema.py`, `loader.py`, `registry.py`, `__init__.py`, `packs/gst/pack.json`, `backend/tests/test_domain_packs_schema.py`
- Modify: `backend/app/core/config.py` (flags only)

### D3
- Create: `backend/app/domains/resolver.py`, `tests/test_domain_resolver.py`
- Modify: `orchestrate.py` (non-behavioural when flag off)

### D4
- Create: `backend/app/domains/compose.py` (optional helper)
- Modify: `answer.py`, `router.py`, `orchestrate.py`, `retrieve.py` (pack-aware paths behind flag)
- Tests: GST-focused extensions to round/router/retrieve tests

### D5–D6
- Create remaining `packs/*/pack.json`
- Modify: gradually shrink `topic_checklists.py` surface
- Update: `docs/` architecture note when stable

---

## Appendix A — Current chat pipeline (mermaid)

```mermaid
flowchart TD
  req[POST /chat] --> orch[answer_question]
  orch --> route[classify_query route]
  orch --> lang[language + translate]
  orch --> rewrite[rewrite_embed_query_for_topic]
  rewrite --> calc{route calculation?}
  calc -->|ok| doneCalc[deterministic calc response]
  calc -->|no| retr[search_chunks]
  retr --> ans[answer_* + checklists + verifier]
  ans --> fin[_finalize + usage]
  fin --> resp[JSON to frontend]
```

**Recommended D3+ insertion:** after `rewrite`, before `calc`/`retr` → `resolve_domain_topic` → enrich rewrite/retrieval/answer.

---

## Appendix B — Verified vs recommendation legend

- **Verified:** §1, §2, existing routes, payload fields, test file paths, API/frontend fields.  
- **Recommended:** §3–§11 Domain Pack format, resolver rules, migration order, D2–D6 file plan.

**D1 complete.** Ready for D2 (GST pack foundation, flag off) when approved.
