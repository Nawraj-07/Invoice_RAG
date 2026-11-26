# Round 5 — Phase 1 Root Causes (inspect-only)

**Programme baseline:** R1 5.3 · R2 6.5 · R3 6.7 · **R4 6.6**.  
**Corpus:** ~786 PDFs / ~137,830 chunks (not the full 5.48 GB set).

## Evidence from Round 4 live Q3

- Dense+FTS still ranked `Guidance Note_Audit of Banks_2026.pdf` pp. 870–911 **above** Audit_Tax GST-ish chunks for an ITC query.
- Post-answer filter correctly **rejected** bank GN as ITC evidence (`rejected_offtopic_bank_guidance_for_itc`), but retrieval waste + model confusion remain.
- GK content had **legal framing risks**: overstating Rule 36 as a GSTR-2B claim ceiling; risk of saying “Section 36” for documentary rules (must be **Rule 36**); 2B mismatch treated too strongly as ineligibility.

## Root causes by question

| Q | R4 failure mode | Root cause in code |
|---|-----------------|-------------------|
| Q3 ITC | Irrelevant bank cites + legal slips | Soft path penalty insufficient; no hard drop of bank GN for ITC; no mandatory ITC fact block forbidding Section-36 / auto-2B ineligibility |
| Q4 44AB | Incomplete / year risks | Soft checklist; thresholds not forced with FY assumption + profession verify |
| Q5 139(6) | ADT-1 / wording | Facts improved but ADT-1 still easy to over-assert as always required |
| Q6 Banking | Generic / weak cite quality | Hits exist but claim relevance uneven; procedures not forced to inspect BRS/stale/JE |
| Q7 Invalid section | Registry-heavy | Still screens via range; need clearer “Act text not consulted” + no dup |
| Q1/Q2 | Soft reasoning | Expense trichotomy / assertion→procedure not strong enough in prompts |
| Q10 Hinglish | Weak firm GST first | ITC path helps but red-flag vs violation + 2B nuance need mandatory facts |

## Proposed targeted changes (no rewrite)

1. **Hard-exclude** `Guidance Note_Audit of Banks` from ITC retrieval candidates (unless chunk is clearly about ITC).
2. **`itc_mandatory_facts()`** — s.16 elements, Rule 36 ≠ Section 36, Rule 37/180-day, 16(4) FY, 17(5), 2A/2B nuance, no invent cites.
3. Prefer **Audit_Tax / GST** paths for ITC; require GST tokens in kept firm hits.
4. Strengthen tax-audit / first-auditor / banking / expense / Hinglish facts.
5. Tests proving bank GN not cited for ITC; Section 36 forbidden; 30/90-day timelines.
6. Same 10-Q benchmark vs R4 **6.6**.

## Safety

No `D:\data` changes, OCR, full ingest, re-embed, or destructive DB/Qdrant ops.
