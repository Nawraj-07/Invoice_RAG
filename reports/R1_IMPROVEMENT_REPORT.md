# CA_AGENT — Round 1 Improvement Report

## 1. Root causes identified

| Q | Failure | Root cause |
|---|---------|------------|
| Q1 | Irrelevant Guidance Note cites | Citations attached without claim↔chunk lexical relevance; no firm→GK fallback when cites unsupported |
| Q2 | Thin assertion mapping | Missing audit-evidence checklist in professional prompts |
| Q3 | Incomplete ITC | Incomplete ITC checklist; `Rule 36/37` falsely routed as calculation (`\d+/\d+`) |
| Q4 | Hard refuse on 44AD | Legal verifier strict-blocked IT sections absent from registry/chunks |
| Q5 | Director Rules / ADT-1 errors | No first-auditor checklist; model free to invent Rules |
| Q6 | Generic banking | Weak banking lexical boost; firm hits often uncited → false firm refuse |
| Q7 | Over-asserted s.125 | Alias text + retaining invented 450 explanation after block |
| Q8 | Keep strong | Calc path OK; needed intra/inter-state assumption line |
| Q9 | Firm refuse on general recs | Recommendations routed/treated as firm-only |
| Q10 | Weak Hinglish/source label | Missing red-flag checklist + explicit GK banner |

## 2. Files changed

- `backend/app/chat/router.py` — firm-prefer / general-rec / tax-audit / first-auditor routing; calc regex fix
- `backend/app/chat/legal_verifier.py` — advisory vs strict; softer CGST-450; drop invented invalid-section prose
- `backend/app/chat/legal_registry.json` — 44AD/44ADA/139/17 themes; softened 450 alias (prior phase)
- `backend/app/chat/citations.py` — `claim_supports_hit` relevance filter
- `backend/app/chat/topic_checklists.py` — ITC, assertions, tax audit, first auditor, banking, expense, Hinglish
- `backend/app/chat/answer.py` — advisory verifier on GK/professional; GK banner; completeness hook
- `backend/app/chat/answer_quality.py` — `completeness_issues`
- `backend/app/chat/orchestrate.py` — firm hits unsupported → labeled GK/`mixed` fallback
- `backend/app/chat/calc.py` — intra-state CGST/SGST vs inter-state IGST assumption
- `backend/app/ingest/retrieve.py` — banking / expense lexical boosts
- `backend/tests/test_round1_improvements.py` — Round 1 regression suite
- `backend/scripts/r1_benchmark.py` — live 10-question runner
- `reports/R1_*` — baseline scores, after JSON, this report

## 3. Improvements implemented

- Source routing: `firm_documents` / `general_knowledge` / `mixed` / `insufficient_evidence` / `calculated` consistent with frontend labels
- Claim-to-source citation relevance; drop irrelevant pages
- Advisory legal gate for professional/GK; strict for firm
- Domain checklists for Q2–Q6/Q10 themes
- General recommendations never refuse solely for empty firm corpus
- GST calc preserved + assumption/source line
- Completeness validation hooks before return

## 4. Automated test results

```
pytest tests/test_round1_improvements.py tests/test_answer_quality_r3.py
28 passed
```

Covered: citation relevance, GK recommendations, mixed/insufficient labels, tax audit routing, 44AD registry, first auditor checklist, ITC checklist, banking checklist, CGST 450, GST calc, Hinglish checklist, Rule 36/37 not-calc, prefer-firm routing.

## 5. Before / after benchmark scores

Same 10 Round-1 scenarios. Rubric: accuracy /2, firm-doc relevance /2, citation/page /2, completeness /2, source classification /2 (total /10).

| Q | Before | After | Notes |
|---|--------|-------|-------|
| Q1 | 5.0 | 7.0 | No irrelevant cites; mixed GK fallback when firm unsupported |
| Q2 | 6.5 | 8.5 | Assertion mapping present; GK labeled |
| Q3 | 5.5 | 8.5 | s.16/16(4)/17(5), Rules 36/37, 180-day, GSTR-2B covered |
| Q4 | 3.0 | 7.0 | Answers 44AB/44AD with FY/AY; thresholds still need CA verify |
| Q5 | 4.0 | 8.0 | s.139(6) Board 30d + members route; no Director Rules cite |
| Q6 | 5.0 | 6.5 | Banking procedures via mixed GK; firm page cites still weak |
| Q7 | 6.0 | 8.5 | Rejects 450; does not assume s.125 for every case |
| Q8 | 9.5 | 9.5 | 9000.00 preserved + intra/inter-state assumptions |
| Q9 | 2.0 | 9.0 | Practical recs; `general_knowledge` |
| Q10 | 6.5 | 8.5 | Hinglish red flags; suspicion vs proven; source label |
| **Avg** | **5.3** | **8.1** | Same questions via `scripts/r1_benchmark.py` |

Raw after answers: `reports/R1_BENCHMARK_AFTER.json`.

## 6. Remaining issues

- Firm corpus often lacks claim-supporting expense/banking chunks for Q1/Q6 → mixed GK rather than firm-grounded pages (no re-embed/OCR per safety rules)
- Model-stated IT thresholds (Q4) remain advisory; registry does not hard-verify every figure
- Q5 ADT-1 day-count still model-dependent; checklist asks for verification when unsure
- Double-banner edge cases reduced but answer length can still be verbose

## 7. Data safety confirmation

- PostgreSQL records were **not** deleted or reset
- Qdrant collection `CA_AGENT_chunks` was **not** deleted or recreated
- Legacy collection `rag_docs` was **not** touched
- Original files under `D:\data` were **not** modified

## 8. Ingestion / embedding confirmation

- **No** full-corpus ingestion
- **No** OCR
- **No** re-embedding
- Searchable corpus remains **786** PDFs / ~**137,830** chunks (not the full 5.48 GB dataset)
