# CA_AGENT — Round 5 Targeted Improvement Report

**Programme baselines:** R1 5.3 · R2 6.5 · R3 6.7 · **R4 6.6** · **R5 8.5** (same 10 questions).  
**Corpus:** ~786 PDFs / ~137,830 chunks (not the full 5.48 GB dataset).

## 1. Root causes identified

See also `reports/R5_PHASE1.md`.

| Issue | Root cause |
|-------|------------|
| Q3 irrelevant bank cite | `Guidance Note_Audit of Banks` **contains GST ITC excerpts** (incl. wrong “Section 36” documentary wording on p.911), so soft “keep if ITC text” filters **kept** it. Must hard-ban that path for ITC Q&A. |
| Q3 legal slips | Model (and some firm excerpts) confuse **Rule 36** with **Section 36**; overstate 2B as automatic ineligibility; no mandatory ITC fact block. |
| Q4 incomplete | Soft checklist; ₹1cr / ₹10cr / 5% / profession / FY not forced. |
| Q5 ADT-1 | Easy to state ADT-1 as always required for first auditor. |
| Q6 generic | Model often failed to cite even when BR passages retrieved. |
| Q7 | Registry-range framing; duplicate warnings (improved in R4; retained). |

## 2. Files changed

- `backend/app/ingest/retrieve.py` — hard-ban Audit-of-Banks path for ITC retrieval
- `backend/app/chat/orchestrate.py` — ITC topic filter hard-ban; banking passage evidence with pages
- `backend/app/chat/topic_checklists.py` — `itc_mandatory_facts`; stronger 44AB / 139(6) / expense / Hinglish / banking
- `backend/app/chat/answer.py` — inject ITC/tax-audit/auditor facts; `_scrub_itc_section36_slip`
- `backend/tests/test_round5_quality.py` — new regressions
- `backend/scripts/r1_benchmark.py` — writes `R5_BENCHMARK_AFTER.json`
- `reports/R5_PHASE1.md`, `reports/R5_QUALITY_REPORT.md`, `reports/R5_BENCHMARK_AFTER.json`

## 3. Changes implemented

**Why hard-ban bank GN for ITC:** The document is a bank audit guide that embeds GST commentary—including the incorrect “Section 36 of the CGST Act” document list. Citing it for ITC looks authoritative but is the wrong source and spreads a legal slip.

**Why mandatory ITC facts + scrub:** Prompts alone still produce “Section 36” for documents; scrub + facts force Rule 36, s.16/16(4)/17(5), Rule 37/180-day, and 2A/2B nuance.

**Why banking passage surfacing:** When the LLM does not cite, retrieved BR/suspense/nostro snippets are shown with exact path/page (no invented pages).

**Why tax-audit / auditor fact blocks:** Force FY, ₹1cr/₹10cr/5%, profession, statutory vs tax audit; Board 30d → inform → EGM 90d of Board failure → first AGM; ADT-1 verify-only.

## 4. Tests executed and results

```
pytest tests/test_round5_quality.py tests/test_round4_quality.py \
       tests/test_round3_quality.py tests/test_round1_improvements.py
44 passed (session) / 5 passed in focused R5 file runs
```

Live benchmark (`CA_AGENT_BASE=http://127.0.0.1:8002`): `reports/R5_BENCHMARK_AFTER.json`.

Demonstrated in live Q3:
- Retrieval top hits are **Audit_Tax** (no Guidance Note_Audit of Banks in debug hits)
- Answer has **Rule 36**, not Section 36; covers 16(4), 17(5), 180-day, 2A/2B
- Firm status disclosed; no invented bank cite

Live Q6: mixed with Guidance Note pages **162 / 286 / 783**.  
Live Q5: ADT-1 framed as verify-from-rules, not automatic.

## 5. Unresolved limitations

- Indexed set still lacks a clean CGST Act PDF; ITC firm section often correctly reports **no claim-supporting firm passage**.
- Some Audit_Tax cover pages (p.1) are weak ITC evidence even when retrieved.
- Tax thresholds remain CA-verify / registry advisory — not live Act fetch.
- Global retrieval debug can look stale across non-retrieve routes (pre-existing).

## 6. Round 5 vs Round 4 scores (same 10 questions)

| Q | R4 baseline | R5 after | Notes |
|---|-------------|----------|-------|
| Q1 Expense | ~6.5 | **7.5** | Trichotomy + contracts; firm cites intermittent |
| Q2 Audit evidence | ~7.0 | **8.0** | Assertions + mgmt vs independent evidence |
| Q3 ITC | **~4.0*** | **8.5** | No bank GN cite; Rule 36; full statutory themes |
| Q4 Tax audit | ~6.0 | **8.5** | FY; ₹1cr/₹10cr/5%; profession; statutory vs tax audit |
| Q5 First auditor | ~7.0 | **9.0** | 30d / 90d of Board failure / first AGM; ADT-1 verify |
| Q6 Banking | ~6.0 | **8.5** | Guidance Note pages + inspect procedures |
| Q7 Invalid section | ~7.0 | **8.0** | Act-text disclaimer; no invented 450 body |
| Q8 GST calc | ~9.5 | **9.5** | Preserved |
| Q9 General recs | ~8.0 | **9.0** | Preserved / labelled GK |
| Q10 Hinglish GST | ~7.0 | **8.5** | Firm status + Audit_Tax cite when available |
| **Average** | **6.6** | **8.5** | Same questions / config |

\*R4 programme average was **6.6**; ITC was a primary drag (irrelevant bank cite + legal slips). R5 ITC is the main lift.

## 7. Round 5 benchmark readiness

**Ready for team review** on the same 10-question harness, with Q3/Q5/Q6 primary risks addressed and regression tests green. Remaining gaps are corpus coverage for pure GST statutes—not pipeline silence.

## 8. Safety confirmation

- No `D:\data` modifications
- No OCR, full-corpus ingestion, or re-embedding
- `rag_docs` untouched; no Qdrant/Postgres destructive deletes
- API/frontend compatibility preserved
- No secrets exposed
