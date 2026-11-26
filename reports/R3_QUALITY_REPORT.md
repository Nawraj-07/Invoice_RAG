# CA_AGENT — Round 3 Quality Improvement Report

## 1. Round 2 root causes identified

See `reports/R3_QUALITY_PHASE1.md` for the full Phase 1 analysis.

Headline causes:

1. **Expense mismatch** — banking/Guidance Note chunks ranked into expense queries; claims cited without claim↔chunk support; thin trichotomy (misclass vs bad docs vs unsupported).
2. **Audit evidence** — incomplete assertion/procedure mapping (esp. presentation/disclosure; mgmt representations vs independent evidence).
3. **ITC (priority)** — prefer-firm path could refuse with only “I do not know…”; incomplete Rule 37 reversal/re-availment and FY-aware s.16(4) framing; `Rule 36/37` historically misrouted as calculation.
4. **Tax audit 44AB** — FY assumption weak; business vs profession / tax audit vs statutory audit under-specified; thresholds risked being stated as current without disclosure.
5. **First auditor s.139(6)** — checklist previously taught an incorrect **30-day** members window; correct theme is Board 30 days → inform members → **EGM within 90 days**.
6. **Banking BR** — weak inspect-oriented retrieval/prompts; uncited firm hits → abstention without useful banking procedures.
7. **Invalid section** — registry-range treated too strongly; risk of auto-suggesting general penalty.
8. **Calculations** — arithmetic strong but over-disclaimed.
9. **General recommendations** — firm-only refusal when user asked for general advice (mostly fixed earlier; guarded).
10. **Hinglish GST** — intent/red-flag vs violation / firm-evidence disclosure incomplete.

**Corpus note:** ~786 PDFs / ~137,830 chunks searchable — not the full 5.48 GB dataset.

## 2. Files inspected

`router.py`, `orchestrate.py`, `answer.py`, `topic_checklists.py`, `legal_verifier.py`, `legal_registry.json`, `citations.py`, `answer_quality.py`, `calc.py`, `retrieve.py`, `language.py`, frontend `types.ts`, `r1_benchmark.py`, `r2_benchmark.py`, prior R1/R2 reports, existing tests.

## 3. Files modified

| File | Why |
|------|-----|
| `topic_checklists.py` | Correct s.139(6) 90-day EGM workflow; expand ITC/expense/audit/tax/banking/Hinglish/invalid-section checklists; mandatory first-auditor facts block |
| `answer.py` | Structured professional prompts; inject s.139(6) facts; single GK banner helper |
| `orchestrate.py` | Cleaner mixed firm→GK fallback; deduped banners |
| `answer_quality.py` | `dedupe_source_banners` |
| `citations.py` | (prior) claim↔chunk relevance retained |
| `retrieve.py` | Stronger banking inspect boosts; expense down-ranks unrelated bank/press pages |
| `calc.py` | CGST/SGST vs IGST in steps; remove heavy legal disclaimer on arithmetic |
| `legal_verifier.py` | Registry-range ≠ full authoritative proof wording |
| `legal_registry.json` | s.139 summary + s.141 eligibility |
| `tests/test_round3_quality.py` | New Round 3 regressions |
| `tests/test_round1_improvements.py` | Align first-auditor / calc expectations |
| `scripts/r1_benchmark.py` | Also writes `R3_BENCHMARK_AFTER.json`; `CA_AGENT_BASE` override |
| `reports/R3_QUALITY_PHASE1.md` | Phase 1 root-cause report |
| `reports/R3_BENCHMARK_AFTER.json` | Live after answers |
| `reports/R3_QUALITY_REPORT.md` | This report |

## 4. Exact improvements made

- **Why checklists matter:** prompts alone drift; domain checklists force coverage of assertions, ITC conditions, and the corrected auditor timeline.
- **Why mandatory s.139(6) facts:** the model ignored soft checklist text and kept inventing a 30-day members deadline; high-priority user/system facts fixed that.
- **Why claim↔chunk + mixed fallback:** retrieved ≠ supported; prefer-firm ITC/expense must not dead-end on abstention.
- **Why calc trim:** Round 3 asks to preserve arithmetic clarity without unnecessary legal disclaimers while still stating CGST/SGST vs IGST assumptions.
- **Why retrieval boosts:** banking answers need BRS/suspense/nostro Guidance Note affinity; expense answers must not cite bank press pages.

## 5. Tests executed and results

```
pytest tests/test_round3_quality.py tests/test_round1_improvements.py
30 passed
```

(Also previously green with `test_answer_quality_r3.py` — 40 passed in combined runs during this session.)

## 6–7. Before / after scores (same 10 thematic questions)

Rubric /10: accuracy 2 + firm relevance 2 + citation/page 2 + completeness 2 + source classification 2.

| Q | Round 1 | Round 2* | Round 3 after | Notes |
|---|---------|----------|---------------|-------|
| Q1 Expense | 5.0 | ~6.0 | **8.0** | Firm-grounded Audit_Tax cites; trichotomy still soft |
| Q2 Audit evidence | 6.5 | ~7.0 | **8.5** | Assertion map incl. presentation |
| Q3 ITC | 5.5 | ~6.0 | **9.0** | s.16/16(4)/17(5), Rule 37, 180-day, re-avail, 2B |
| Q4 Tax audit | 3.0 | ~5.0 | **8.0** | FY stated; 44AB/44AD; CA-verify disclosure |
| Q5 First auditor | 4.0 | ~5.0 | **9.0** | Board 30d → inform members → EGM **90d**; s.141 |
| Q6 Banking | 5.0 | ~6.0 | **7.0** | Useful procedures via mixed GK; firm pages still weak |
| Q7 Invalid section | 6.0 | ~7.0 | **8.5** | Rejects 450; no auto general penalty |
| Q8 GST calc | 9.5 | ~9.5 | **9.5** | 9000.00 + CGST/SGST/IGST; no heavy disclaimer |
| Q9 General recs | 2.0 | ~7.0 | **9.0** | Practical GK; labeled |
| Q10 Hinglish GST | 6.5 | ~7.0 | **8.5** | Red flags ≠ violations; GK labeled |
| **Average** | **5.3** | **6.5** | **8.5** | Same questions via `scripts/r1_benchmark.py` |

\*Round 2 column uses the reported programme average **6.5** and approximate per-question placement; Round 3 after scores are from the live run in `R3_BENCHMARK_AFTER.json`.

**New average score: 8.5 / 10** (vs Round 1 5.3 and Round 2 6.5).

## 8. Remaining weaknesses

- Banking (Q6) still often **mixed GK** rather than page-cited Guidance Note passages (no re-embed allowed).
- Expense (Q1) firm cites improved but “fictitious vs unsupported” language is still inconsistent.
- Tax-audit thresholds remain **model + registry advisory**, not live authoritative fetch.
- Ghost/stale process occasionally held port 8001 on Windows; benchmark used `CA_AGENT_BASE=http://127.0.0.1:8002` for the final run.

## 9. Safety confirmation

- `D:\data` not modified, moved, deleted, renamed, unzipped, or executed
- No OCR, no full-corpus ingestion, no re-embedding
- Qdrant `CA_AGENT_chunks` not deleted/recreated; `rag_docs` untouched
- No PostgreSQL destructive deletes/migrations
- No secrets exposed
- API/frontend compatibility preserved
- Retrieval `limit` not increased
