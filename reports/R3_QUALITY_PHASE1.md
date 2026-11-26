# Round 3 Quality — Phase 1 Root Causes & Proposed Changes

**Corpus (do not overstate):** ~786 embedded PDFs / ~137,830 chunks (not the full 5.48 GB dataset).

**Benchmark context:** Round 1 avg 5.3 → prior local improvement ~8.1 on the 10 thematic questions. Round 2 script (`r2_benchmark.py`) scored ~6.5 on a *different* 10-question set (ITC, Hinglish tax audit, Hindi auditor, GST vs IT audit, invoice fields, Hinglish GST calc, invoice types, SLM/WDV, CGST 450, fees). This Round 3 brief maps to the **thematic** weaknesses (expense, audit evidence, ITC, 44AB, s.139(6), banking, invalid section, calc, general recs, Hinglish GST) — same question set as `scripts/r1_benchmark.py` for fair before/after.

## Files inspected

| Area | Files |
|------|--------|
| Routing | `backend/app/chat/router.py`, `orchestrate.py` |
| Generation | `backend/app/chat/answer.py`, `topic_checklists.py`, `language.py` |
| Legal | `legal_verifier.py`, `data/legal_registry.json` |
| Citations / quality | `citations.py`, `answer_quality.py` |
| Retrieval | `backend/app/ingest/retrieve.py`, `doc_type.py` |
| Calc | `backend/app/chat/calc.py` |
| Frontend labels | `frontend/src/types.ts` |
| Benchmarks / tests | `scripts/r1_benchmark.py`, `scripts/r2_benchmark.py`, `tests/test_round1_improvements.py`, `tests/test_answer_quality_r3.py` |
| Prior reports | `R1_IMPROVEMENT_REPORT.md`, `R2_BENCHMARK_AFTER.json` |

## Exact reasons for Round 2 / thematic failures

### 1. Accounting expense mismatch
- Dense retrieval + weak domain boost still surfaces **Guidance Note / banking** pages for “expense / voucher / evidence” queries.
- Model cites retrieved pages without claim↔chunk support (partially mitigated by `claim_supports_hit`, but firm path then **abstains** instead of explaining misclassification vs unsupported expense with labeled GK).
- Checklist lacks explicit trichotomy: misclassification / bad documentation / fictitious-unsupported.

### 2. Audit evidence & reconciliations
- Assertion checklist exists but omits **presentation/disclosure**, **mgmt representations vs independent evidence**, and risk-based procedure selection by balance type.

### 3. GST ITC (priority)
- “Prefer firm documents” forces `firm_documents`; empty/unsupported hits → “I do not know from indexed firm documents” (mitigated by mixed fallback, but ITC statutory content must be first-class, not afterthought).
- Checklist soft on **reversal / interest / re-availment** for Rule 37 / 180-day and **FY-specific s.16(4)** framing.
- R2 Q1 routed **professional** and skipped retrieval entirely despite “Prefer firm documents” (routing race / LLM override historically).

### 4. Income-tax tax audit (44AB)
- Historic bug: `44AB` truncated to `44A` in verifier (fixed earlier); still risk of **stating thresholds as current** without FY assumption / “needs CA verification”.
- Checklist weak on **business vs profession**, **statutory company audit vs tax audit**, enhanced cash-threshold conditions.

### 5. First statutory auditor — **critical checklist error**
- Current checklist says members appoint within **30 days** of Board deadline.
- Authoritative workflow required by this Round 3 brief: Board within **30 days** of registration; if Board fails → **inform members**; members appoint at **EGM within 90 days**.
- Prior “fix” taught the model the wrong day-count.

### 6. Banking reconciliation
- Lexical boosts exist but firm answers often **uncited** → insufficient → GK fallback without page cites.
- Checklist lists topics but does not force **what to inspect** (BRS ageing, subsequent clearance, unusual JEs, IFC) or citation discipline when Guidance Note chunks match.

### 7. Legal provision verification
- Still partly range-based (`1–174`); soft 450 handling improved, but answers can still **mention** s.125 in the correction note without enough “facts-needed / no automatic general penalty” framing for all invalid cites.
- Registry alone ≠ authoritative verification — must say so.

### 8. Calculations
- Quality is strong (9000.00).
- `format_calculation_answer` adds **long legal-ish assumptions / source footer** — Round 3 asks to avoid unnecessary legal disclaimers on straightforward arithmetic (keep CGST/SGST vs IGST assumption, trim verbosity).

### 9. General business recommendations
- Routing to professional + GK banner largely fixed; guard against firm-mandatory phrasing colliding with “general recommendations”.

### 10. Hindi / Hinglish GST
- Language detection + checklist present; need stronger **records checklist**, explicit “firm evidence found? yes/no”, and no auto-“violation” language.

### Cross-cutting
- Source labels can **duplicate** (`**General Knowledge**` twice on mixed fallback).
- No forced answer skeleton for complex professional asks (direct → reasoning → provisions → checklist → firm evidence → limits).
- Firm grounding still “retrieved ≠ supported”.

## Proposed changes (no architecture rewrite)

1. **topic_checklists.py** — Fix s.139(6) to Board 30d → inform members → EGM **90 days**; expand expense / ITC / audit / tax-audit / banking / Hinglish checklists per Phase 2.
2. **legal_registry.json** — Add s.141 eligibility note; keep 450 soft; mark thresholds `needs_ca_verification`.
3. **answer.py** — Structured professional prompt for complex topics; ITC prefer-firm → retrieve then **mixed** statutory GK if firm thin; trim duplicate banners.
4. **orchestrate.py** — Prefer-firm ITC/expense/banking: always attempt retrieval; on unsupported hits return **mixed** with clear firm vs GK sections (already partial).
5. **citations.py / retrieve.py** — Tighten expense vs banking downrank; banking inspect-terms boost.
6. **calc.py** — Keep formula/steps/CGST-SGST-IGST assumption; remove heavy “legal applicability” disclaimer tone.
7. **answer_quality.py** — Dedupe source labels; completeness for multipart ITC.
8. **Tests + `r1_benchmark.py`** — Same 10 questions; new Round 3 regression file; score before/after.

## Risks

- Correcting 90-day EGM will change answers vs prior 30-day checklist — intentional per brief.
- Softening calc disclaimers must not remove place-of-supply assumption.
- No re-embed: banking/expense firm cites may remain sparse → honest MIXED, not fake firm grounding.

## Safety

No `D:\data` changes, no OCR, no full ingest, no re-embed, no Qdrant/Postgres destructive ops.
