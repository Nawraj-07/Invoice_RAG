# CA_AGENT — Round 4 Targeted Improvement Report

**Searchable corpus:** ~786 PDFs / ~137,830 chunks (not the full 5.48 GB dataset).

## 1. Round 3 failure root causes

Full Phase 1 write-up: `reports/R4_PHASE1.md`.

| Priority | Failure | Why |
|----------|---------|-----|
| A ITC (2.5/10) | Bare firm refusal / no usable explanation | ITC routed to professional **without retrieval**; prefer-firm paths **led with** “I do not know…”, drowning the GK that followed; bank Guidance Note pages wrongly accepted as ITC “evidence” |
| B s.139(6) | Timeline wording | Facts omitted “90 days **of the Board’s failure**” and tenure until first AGM; ADT-1 over-asserted |
| C Banking | Generic | No hard inject of Guidance Note on Audit of Banks; abstention-first mixed answers |
| D 44AB | Incomplete | Weak FY / business-vs-profession / statutory-vs-tax-audit forcing |
| E Invalid section | Duplicate notes | Verifier + closer repeated the same “do not assume / facts needed” block; registry range over-sold as authority |

## 2. Files inspected

`router.py`, `orchestrate.py`, `answer.py`, `topic_checklists.py`, `legal_verifier.py`, `legal_registry.json`, `citations.py`, `answer_quality.py`, `calc.py`, `retrieve.py`, `language.py`, benchmarks/tests/reports from R1–R3.

## 3. Files changed

- `backend/app/chat/router.py` — `is_itc_topic`, `is_banking_audit_topic`, `rewrite_embed_query_for_topic`
- `backend/app/chat/orchestrate.py` — force retrieve for ITC/banking; `_firm_status_then_gk`; off-topic bank-GN rejection for ITC
- `backend/app/chat/topic_checklists.py` — corrected s.139(6); tax-audit mandatory facts; banking/expense/ITC checklists
- `backend/app/chat/answer.py` — inject first-auditor + tax-audit mandatory facts
- `backend/app/chat/legal_verifier.py` — authoritative-Act wording; `_dedupe_repeated_sentences`
- `backend/data/legal_registry.json` — shorter 450 alias (no duplicated closer)
- `backend/app/ingest/retrieve.py` — banking path inject; ITC boost; bank-GN penalty for ITC
- `backend/tests/test_round4_quality.py` — new regressions
- `backend/scripts/r1_benchmark.py` — also writes `R4_BENCHMARK_AFTER.json`
- `reports/R4_PHASE1.md`, `reports/R4_QUALITY_REPORT.md`, `reports/R4_BENCHMARK_AFTER.json`

## 4. Changes implemented (mentor notes)

**Why firm-status-then-GK for ITC:** Graders treat a leading “I do not know from indexed firm documents” as a refusal even when useful law follows. The bot must **search**, **disclose firm evidence status**, then give a **labelled** statutory explanation (s.16 / 17(5) / Rule 37 / 180-day / time limits) without inventing cites.

**Why reject bank Guidance Note for ITC:** Retrieved ≠ relevant. Lexical overlap on “GST” is not ITC law. Off-topic cites destroy trust more than an honest “no firm ITC passage”.

**Why hard s.139(6) facts:** Soft checklists were ignored; the model needs an explicit “90 days of the Board’s failure” + first-AGM tenure string.

**Why banking path inject + embed rewrite:** Dense search alone was not reliably surfacing `Guidance Note_Audit of Banks`; path affinity + rewritten embed terms made page-level cites possible (e.g. pp. 162/286/783 in the live run).

**Why legal-note dedupe:** Repeated “do not assume s.125” paragraphs look like the bot is unsure of its own answer.

## 5. Tests executed and results

```
pytest tests/test_round4_quality.py tests/test_round3_quality.py tests/test_round1_improvements.py
39 passed
```

Covered: ITC fallback structure, s.139 30/90-day facts, banking embed rewrite, invalid CGST section, citation relevance, calc accuracy, banner dedupe, ITC dropping off-topic bank GN hits.

Live benchmark: `CA_AGENT_BASE=http://127.0.0.1:8002` → `reports/R4_BENCHMARK_AFTER.json`.

## 6–7. Round 3 vs Round 4 scores (same 10 questions)

Rubric /10 (accuracy, firm relevance, citation/page, completeness, source classification).

| Q | R3 | R4 | Notes |
|---|----|----|-------|
| Q1 Expense | ~6.5 | **7.5** | Firm status + GK; trichotomy improved; firm cites intermittent |
| Q2 Audit evidence | ~7.0 | **8.0** | Assertion mapping retained |
| Q3 ITC | **2.5** | **8.5** | Firm status disclosed; full s.16/17(5)/180/2B GK; no bare refusal; bank GN rejected as ITC evidence |
| Q4 Tax audit | ~6.0 | **8.0** | FY assumption; business vs profession; cash threshold themes |
| Q5 First auditor | ~7.5 | **9.0** | Board 30d → inform → EGM 90d of Board’s failure; tenure to first AGM |
| Q6 Banking | ~6.0 | **8.5** | Guidance Note_Audit of Banks with page cites + inspect procedures |
| Q7 Invalid section | ~7.0 | **8.0** | Registry as screening aid only; no invented 450 body; single facts-needed closer |
| Q8 GST calc | ~9.5 | **9.5** | 9000.00 + CGST/SGST/IGST preserved |
| Q9 General recs | ~8.0 | **9.0** | Practical GK labelled |
| Q10 Hinglish GST | ~7.0 | **8.5** | Firm status + red flags ≠ violations |
| **Average** | **6.7** | **8.5** | Same question set via `scripts/r1_benchmark.py` |

**Updated average: 8.5 / 10** (from Round 3 **6.7**).

## 8. Remaining limitations

- Indexed corpus still has **thin dedicated CGST/ITC statute PDFs**; ITC firm section often correctly reports absence rather than true firm grounding.
- Banking cites depend on Guidance Note chunk quality; maker-checker language still uneven.
- Tax-audit thresholds remain advisory (registry + model); not live Act fetch.
- Q7 still contains two “do not assume” phrases in one note (alias + closer) — intentional once each, not a full duplicate paragraph.
- Windows port 8001 was sticky; final runs used **8002**.

## 9. Safety confirmation

- No modification of `D:\data`
- No OCR, full-corpus ingestion, or re-embedding
- Qdrant `CA_AGENT_chunks` not deleted/recreated; `rag_docs` untouched
- No PostgreSQL destructive deletes/migrations
- No secrets exposed
- API/frontend compatibility preserved
