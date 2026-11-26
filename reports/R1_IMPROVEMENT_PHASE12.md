# Round 1 Improvement — Phase 1–2 (Root causes & proposed changes)

## Root causes (mapped to Q1–Q10)

| Q | Failure | Root cause in code |
|---|---------|-------------------|
| Q1 | Irrelevant Guidance Note cites | Sources attached from retrieval hits / model cites without claim↔chunk lexical relevance |
| Q2 | Thin audit-assertion mapping | Professional prompt lacks assertion→procedure checklist |
| Q3 | Incomplete ITC | ITC checklist incomplete (missing 17(5), 16(4), 2B, Rule 37 nuance) |
| Q4 | Refused on 44AD | Legal verifier hard-blocks IT sections not in `known_sections` (no `section_range` for IT Act) |
| Q5 | Director Rules / ADT-1 confusion | No Companies Act auditor-appointment checklist; model free to invent Rules |
| Q6 | Generic banking | Weak retrieval boost for BR/nostro/suspense terms |
| Q7 | Over-asserts s.125 | Alias `suggest_reason` asserts general penalty applies |
| Q8 | Keep strong | Preserve calc; add assumption/intra-vs-interstate note |
| Q9 | Firm refusal on general recs | Router/LLM sends “recommendations” to firm; empty hits → insufficient only |
| Q10 | Hinglish GST, weak label | Needs professional route + expanded red-flag checklist + explicit source label |

## Proposed file changes

- `router.py` — general-recommendation / tax-audit / auditor-appointment routing
- `legal_registry.json` + `legal_verifier.py` — expand known sections; soften CGST-450 response; don’t nuke whole GK answers for unknown-but-plausible IT sections on non-firm routes
- `citations.py` — claim↔chunk relevance filter
- `topic_checklists.py` — ITC, audit assertions, first auditor, banking, Hinglish GST red flags
- `retrieve.py` — banking/expense lexical boosts
- `calc.py` — CGST/SGST vs IGST assumption line
- `answer.py` / `orchestrate.py` — wire checklists; ensure GK labelling
- Tests + benchmark runner + report

## Risks

- Softening IT verifier could allow invented IT sections on GK path → mitigate with registry expansion + “needs CA verification” prompts
- Relevance filter may drop weak-but-valid cites → keep low token threshold
- No D:\data / Qdrant / re-embed changes
