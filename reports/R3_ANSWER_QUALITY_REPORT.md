# Round 3 — Answer Quality Root Cause & Improvements

**Date:** 2026-11-24  
**Constraints honored:** No D:\data changes; no Qdrant collection recreate/re-embed; no Postgres destructive deletes; no full-corpus ingest/OCR; FastAPI `/chat` shape preserved (additive labels only).

---

## 1. Root-cause findings (traced in code)

| # | Observed failure | Actual cause |
|---|------------------|--------------|
| 1 | Headings with no explanation | Firm prompt allowed structure without completeness checks; `validate_claim_citations` **dropped all uncited bullets**, leaving e.g. “GST invoice mein mandatory details…” + Sources footer only ([citations.py](backend/app/chat/citations.py) R2 behaviour; confirmed in `R2_BENCHMARK_AFTER.json` Q5). |
| 2 | Retrieved docs but empty/incomplete answer | Same over-aggressive citation filter + no post-check for thin/header-only answers before `grounded=true`. |
| 3 | Irrelevant documents cited | `_firm_sources(hits)` attached **all** retrieved hits as sources regardless of whether the answer used them ([answer.py](backend/app/chat/answer.py)). |
| 4 | Legal answers without qualifications | Partially mitigated by R2 registry; still needed clearer prompt rules + thin-answer refusal. |
| 5 | Incomplete comparisons | No “answer every sub-question” enforcement; empty sections not detected. |
| 6 | Incomplete Hinglish | Citation stripping + language prompts; calc route missed Hinglish GST phrasing. |
| 7 | GK labelled firm-grounded | `answer_firm_documents` set `grounded=True` whenever hits existed and answer wasn’t an exact refusal string. |
| 8 | Refusals marked grounded | Soft refusals improved in R2; thin “Sources-only” answers could still exit as firm_documents. |
| 9 | Citation without claim support | Sources list ≠ claims; no rebuild from citations actually present in text. |
| 10 | Follow-up loses firm vs general | History passed to LLM, but router did not force **general** for “market average” after firm asks. |

---

## 2. Files changed and why

| File | Why |
|------|-----|
| `backend/app/chat/answer_quality.py` | NEW — empty-heading/thin-answer detection; source classification helper |
| `backend/app/chat/citations.py` | Soften: keep uncited bullets; drop only invalid citations; build sources from used cites |
| `backend/app/chat/answer.py` | Stronger firm prompt; thin→insufficient; grounded only with citeable support; hybrid classification |
| `backend/app/chat/tokens.py` | Per-document cap + near-dupe text dedupe in context budget |
| `backend/app/chat/router.py` | Hinglish GST calc cues; market follow-up → general_knowledge |
| `backend/app/chat/orchestrate.py` | Pass history into `classify_query` |
| `backend/app/core/config.py` | `ANSWER_QUALITY_VALIDATION_ENABLED` |
| `frontend/src/types.ts` | Labels: Mixed, Insufficient Evidence, Current External Source |
| `backend/tests/test_answer_quality_r3.py` | NEW regression suite |
| `backend/tests/test_citations.py` / `test_answer.py` | Align with softened citation + grounding rules |
| `reports/R3_ANSWER_QUALITY_REPORT.md` | This report |

---

## 3. Retrieval improvements

- Context builder now **caps 3 chunks per document** and dedupes near-identical text prefixes so one PDF cannot fill the whole window.
- Existing dense + FTS hybrid + `doc_type` ranking (R2) retained; no re-embed / no collection changes.
- Metadata (`document_id`, `relative_path`, `page_number`, `chunk_id`, `score`, `doc_type`) still flows through hits → answer sources.

## 4. Answer-generation improvements

- Firm system prompt: direct answer, no empty headings/bullets, cover all sub-questions, partial-evidence honesty, cite only supporting docs.
- Post-generation: thin/header-only → **insufficient_evidence**, `grounded=false`.
- Legal verifier (R2) still blocks invented sections (e.g. CGST 450).

## 5. Citation & source classification

**API `answer_source` values (backward compatible + new):**

| Value | Meaning |
|-------|---------|
| `firm_documents` | Claims supported by retrieved firm cites |
| `general_knowledge` | Conceptual / professional knowledge |
| `web` | Current external (only when web results used) |
| `mixed` | Firm + general/external in one answer |
| `insufficient_evidence` | Cannot establish answer from firm evidence |
| `calculated` / `conversational` | Unchanged |

Rules enforced: retrieval alone ≠ grounded; refusals never `grounded=true`; sources list rebuilt from citations/paths **actually used** in the answer text.

Frontend `SOURCE_LABELS` updated for Mixed / Insufficient Evidence / Current External Source.

## 6. Automated test results (executed)

```
59 passed
```

Suites: `test_answer_quality_r3.py`, `test_citations.py`, `test_answer.py`, `test_orchestrate.py`, `test_router.py`, `test_legal_verifier.py`, `test_calc.py`.

Coverage includes: sufficient firm + cite, insufficient, bad citation drop, thin answer, GK not grounded, mixed classification, market follow-up routing, multiturn labels, GST 50k@18% calc, invalid legal section (R2 verifier).

## 7. Before / after (same question patterns)

| Question pattern | Before (R2 evidence) | After (R3 behaviour) |
|------------------|----------------------|----------------------|
| GST invoice mandatory (Hinglish) | Firm + Sources footer, bullets dropped → hollow answer, still grounded risk | Thin/header-only → `insufficient_evidence`, `grounded=false` OR complete cited bullets kept |
| Firm ask with hits but no real support | `firm_documents` + all hit sources | Sources only if cited; else insufficient |
| “What about the market average?” after firm fee ask | Could stay on firm route | Forced `general_knowledge` |
| CGST Section 450 | Blocked by verifier | Still blocked |
| ₹50,000 + 18% GST | Correct maths via LLM/calc | Calc regex expanded for Hinglish; unit test 9000.00 |

## 8. Remaining limitations / risks

- No live web → cannot claim CURRENT_EXTERNAL_SOURCE for “current law” without Tavily configured.
- Corpus still lacks dedicated CGST Act / Rule 46 PDFs; firm answers on ITC/invoice fields may honestly be insufficient.
- Softened citations may keep uncited explanatory bullets — preferred over empty answers; watch for unsupported prose.
- Qdrant `doc_type` payload backfill may still be incomplete for huge docs (path-based ranking fallback remains).
- Comparison completeness is prompt + thin-check based, not a structured schema validator.

## 9–10. Data safety confirmation

- **No** destructive PostgreSQL deletes or table resets (optional prior `doc_type` column already additive).
- **No** Qdrant collection recreate, point wipe, or re-embedding in Round 3.
- **No** D:\data modifications, OCR, or full-corpus ingestion.
- Legacy `rag_docs` untouched.

---

**Flag:** `ANSWER_QUALITY_VALIDATION_ENABLED=true` (default).
