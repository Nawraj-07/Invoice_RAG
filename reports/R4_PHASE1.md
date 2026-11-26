# Round 4 — Phase 1 Root Causes (before code changes)

**Corpus:** ~786 PDFs / ~137,830 chunks (not the full 5.48 GB set).  
**Programme scores used as baseline:** R1 5.3 · R2 6.5 · R3 **6.7** (Q3 ITC **2.5/10**).

## Files inspected

`router.py`, `orchestrate.py`, `answer.py`, `topic_checklists.py`, `legal_verifier.py`, `legal_registry.json`, `citations.py`, `answer_quality.py`, `calc.py`, `language.py`, `retrieve.py`, `doc_type.py`, `r1_benchmark.py`, `R3_BENCHMARK_AFTER.json`, Round 3 tests/reports.

## Root causes of Round 3 failures

### Priority A — GST ITC (2.5/10)
1. ITC questions without “prefer firm” route to **professional** and **skip retrieval**, so firm evidence is never searched.
2. When prefer-firm *does* apply, unsupported hits fall back to a **mixed** answer that still **leads with** `I do not know from the indexed firm documents.` — evaluators treat that as a refusal even if GK follows.
3. No dedicated ITC firm-query rewrite (Section 16 / 17(5) / Rule 37 / GSTR-2B terms) to surface GST compliance PDFs when present.
4. Red-flag vs confirmed violation discipline is prompt-only; structure does not force “firm evidence status” as a first-class section.

### Priority B — s.139(6) wording
1. Mandatory facts say “EGM within 90 days” but **omit** “of the Board’s failure” and **omit** tenure until first AGM.
2. ADT-1 is still framed as if always required without “verify for this fact pattern” caution.

### Priority C — Banking (generic)
1. Firm hits often fail claim↔citation support → abstention-first mixed answer; Guidance Note is **mentioned** without a supporting passage.
2. Lexical boosts exist but there is no **hard path inject** for `Guidance Note_Audit of Banks` when the query is banking/BRS/suspense.
3. Embed query is the raw user question — not rewritten toward BR / suspense / inter-branch audit procedures.

### Priority D — 44AB incomplete
1. Checklist soft on statutory-vs-tax-audit and “do not invent prior-year audit carry-forward rules”.
2. Thresholds still model-stated; FY assumption not always explicit enough for graders.

### Priority E — Invalid section (Q7)
1. Legal verifier + closer **repeat** the same “do not assume s.125 / facts needed” paragraphs.
2. Validity still framed primarily as **registry range 1–174**, not “authoritative Act text not consulted”.

### Cross-cutting
- Duplicate source banners / repeated legal notes.
- Retrieved ≠ supporting; expense/banking down-rank incomplete.
- Management confirmation vs independent evidence not forced in audit checklist strongly enough.

## Proposed changes (no architecture rewrite)

1. **ITC always retrieves** + compose **Firm status → General Knowledge** (never bare abstention-only).
2. **ITC embed rewrite** + checklist coverage for 16 / 17(5) / 180-day / time limits.
3. **s.139(6) facts** — 90 days from Board’s failure; tenure to first AGM; ADT-1 verify-only.
4. **Banking path inject + embed rewrite**; require cite-or-disclose for Guidance Note.
5. **Tax-audit checklist** tighten; strip unsupported prior-year claims.
6. **Legal verifier** — dedupe notes; authoritative-verification wording; no auto s.125.
7. **Tests + same 10-Q benchmark**; score vs R3 6.7.

## Safety

No `D:\data` changes, OCR, full ingest, re-embed, or destructive DB/Qdrant ops.
