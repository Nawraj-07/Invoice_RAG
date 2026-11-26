# CA_AGENT — D2 Domain Pack Foundation Report

**Date:** 2026-11-25  
**Scope:** Schemas, JSON packs, loader, registry, tests  
**Not in scope:** Chat resolver / pipeline integration (D3/D4)

## 1. Files created

| Path |
|---|
| `backend/app/domain_intelligence/__init__.py` |
| `backend/app/domain_intelligence/schemas.py` |
| `backend/app/domain_intelligence/loader.py` |
| `backend/app/domain_intelligence/registry.py` |
| `backend/app/domain_intelligence/packs/gst/{pack,topics,checklists,evaluations}.json` |
| `backend/app/domain_intelligence/packs/income_tax/...` |
| `backend/app/domain_intelligence/packs/audit/...` |
| `backend/app/domain_intelligence/packs/company_law/...` |
| `backend/app/domain_intelligence/packs/accounting/...` |
| `backend/tests/test_domain_packs.py` |
| `reports/D2_DOMAIN_PACK_FOUNDATION.md` |

## 2. Files modified

**None** of the chat pipeline, router, retrieve, calc, Docker, Qdrant, or DB files were modified.

(Adapted D1’s single-file `app/domains/` idea to D2’s multi-file `app/domain_intelligence/` layout.)

## 3. Final architecture

```text
backend/app/domain_intelligence/
  schemas.py      # Pydantic models + cross-ref validation
  loader.py       # Safe path load + UTF-8 JSON + cache helper
  registry.py     # List / get pack / topic / checklist / evaluations
  packs/<id>/
    pack.json
    topics.json
    checklists.json
    evaluations.json
```

## 4. Domains and topics

| Domain | Topics |
|---|---|
| **gst** (pilot) | `itc`, `tax_invoice`, `gstr1`, `gstr3b`, `gstr9`, `gstr9c`, `e_invoicing`, `e_way_bills` |
| **income_tax** | `tax_audit`, `s44ad`, `s44ada`, `tds`, `advance_tax`, `deductions`, `itr_concepts` |
| **audit** | `audit_evidence`, `audit_assertions`, `audit_planning`, `audit_documentation`, `banking_audit`, `brs`, `suspense_accounts`, `inter_branch`, `expense_discrepancy` |
| **company_law** | `first_auditor`, `s139_6`, `board_meetings`, `board_powers`, `related_party`, `financial_statements_cl`, `roc_compliance` |
| **accounting** | `financial_statements_ac`, `depreciation`, `journal_entries`, `accounting_standards`, `ratios`, `working_capital`, `pnl_concepts` |

GST evaluations: **17** (≥15). Others: ≥5 each.

## 5. Schema overview

`DomainPack`, `DomainTopic`, `LegalReference`, `RetrievalHints`, `Checklist` (+ items), `EvaluationCase`, `PackMetadata`.

- IDs: lowercase snake_case  
- `preferred_doc_types` ⊆ existing `DOC_TYPES`  
- Cross-refs: checklist/evaluation/related_topic must exist  
- Legal date ranges validated; `verification_status` defaults to `unverified` / `needs_review`  
- `metadata_filters` stored for future use — **not** claimed as live Qdrant filters  

## 6. Usage examples

```python
from app.domain_intelligence import get_registry, load_pack

reg = get_registry(reload=True)
print(reg.list_available())          # ['accounting', 'audit', ...]

gst = load_pack("gst")
itc = reg.get_topic("gst", "itc")
checklist = reg.get_checklist("gst", itc.checklist_ids[0])
cases = reg.evaluations_for_topic("gst", "itc")
```

## 7. Validation rules

Duplicate topic/checklist/evaluation IDs; missing refs; invalid doc types; malformed JSON; missing files; pack id ≠ folder; path traversal (`../`); unknown pack/topic; disabled pack topic lookup; bad legal date ranges.

## 8. Unit test results

```text
.venv: pytest tests/test_domain_packs.py → 21 passed
```

## 9. Regression

```text
.venv: pytest tests/test_domain_packs.py tests/test_router.py tests/test_calc.py
       tests/test_doc_type.py tests/test_orchestrate.py
→ 49 passed
```

Docker Desktop was not running at validation time; no container rebuild required for D2 (packs are not wired into runtime yet). Rebuild api/worker images before D3/D4 runtime use.

## 10. Known limitations

- No chat/resolver integration (by design).  
- Packs are configuration — **not** verified legal advice; many refs `unverified`/`needs_review`.  
- No Redis cache; `lru_cache` on loader only.  
- Topic ids are unique per domain; same short id across domains is allowed (noted in registry).  
- Existing `topic_checklists.py` prompts remain the live behaviour until D4.

## 11. Safety confirmation

| Constraint | Status |
|---|---|
| No router / orchestrate / answer / retrieve / calc changes | Confirmed |
| No API contract changes | Confirmed |
| No DB / Qdrant / D:\\data / Docker changes | Confirmed |
| No new pip dependencies | Confirmed |
| Existing prompts untouched | Confirmed |

**D2 complete. Stop here — await D3 (resolver).**
