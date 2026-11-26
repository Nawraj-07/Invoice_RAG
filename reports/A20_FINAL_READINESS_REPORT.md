# A20 — Final Dataset Coverage, Capability & Production Readiness Report

**Project:** CA Agent — Professional AI Assistant for Chartered Accountants  
**Dataset root:** `D:\data` (treated READ-ONLY throughout)  
**Collection:** `CA_AGENT_chunks` · **Embeddings:** `text-embedding-3-small` / 1536 dims  
**Audit date:** 2026-11-24  
**Safety:** No original files modified, no ZIP extract, no OCR, no re-embed, no collection recreate, no Postgres deletes, no Docker volume destroy.

---

## Executive summary

CA Agent can answer **firm-document questions that are actually embedded and retrieved**, plus **general knowledge**, **professional explanations**, and **deterministic calculations**. It does **not** make all of `D:\data` searchable.

| Metric | Value |
|--------|------:|
| Files on disk (`D:\data`) | **1,364** |
| Fully searchable (embedded + Qdrant-consistent) | **786 (57.6%)** |
| Searchable chunks / Qdrant points | **137,830 / 137,830** |
| PG↔Qdrant missing / orphan IDs | **0 / 0** |
| Evaluation questions | **110** |
| PASS / PARTIAL / FAIL (post-remediation eval) | **91 / 19 / 0** |
| Firm Top-1 path relevance | **75.5%** |
| Safe remediations shipped | Routing, grounded flags, multi-add calc, absence refusals |

**Deployment recommendation: READY FOR TEAM DEMONSTRATION**  
(Not a full production pilot for unsupervised firm use — see limitations.)

---

## Dataset coverage

Artifacts: `reports/A20_DATASET_COVERAGE.csv`, `A20_DOMAIN_COVERAGE.csv`, `A20_INTEGRITY_AUDIT.json`.

### Classification of all 1,364 inventoried files

| Coverage class | Count | Notes |
|----------------|------:|-------|
| FULLY_SEARCHABLE | 786 | Registered, embedded, chunk/Qdrant counts aligned |
| DUPLICATE_CONTENT | 209 | Unregistered allowlisted PDFs; SHA-256 matches embedded canons (A14) |
| EXCLUDED_BY_POLICY | 319 | Deny paths, ZIPs, oversized, skip dirs, etc. |
| UNSUPPORTED_FORMAT | 43 | Non-PDF / JSON schemas deferred |
| NEEDS_OCR | 7 | Registered but text layer insufficient |
| REGISTERED_BUT_NOT_PROCESSED | 0 | After A14-aligned classification |
| PARSED_BUT_NOT_EMBEDDED | 0 | — |
| UNREADABLE / PROCESSING_ERROR | 0 | — |

**Postgres registry:** 804 documents (786 embedded + 7 needs_ocr + 11 discovered non-PDF).  
**A document is searchable only when chunks and Qdrant points are present** — not merely because it appears in Postgres.

### Domain coverage (path heuristics on searchable docs only)

| Domain | Searchable docs | Searchable chunks |
|--------|----------------:|------------------:|
| Accounting / finance | 555 | 99,459 |
| Taxation | 238 | 39,255 |
| Company law | 11 | 6,171 |
| Audit | 15 | 9,484 |
| Regulatory / other | 540 | 89,975 |
| Firm-specific | 10 | 8,606 |

Domains can overlap (one PDF counted in multiple buckets). **Folder names are not treated as proof of topical depth.** Notable gaps by filename: no standalone Ind AS / IFRS / Companies Act / SEBI / labour / municipal title hits in the embedded registry.

### What is *not* searchable (honest)

- **ZIP contents** (not extracted by policy)
- **OCR-needed scans** (7 registered)
- **JSON / non-PDF allowlisted formats**
- **Hash-duplicate paths** (content reachable via canonical embedded twin)
- **Policy-denied trees**
- Anything never ingested under current limits

---

## Integrity audit (read-only)

| Check | Result |
|-------|--------|
| PG documents / pages / chunks | 804 / 27,091 / 137,830 |
| Qdrant points / unique IDs | 137,830 / 137,830 |
| Missing PG→Qdrant / orphans / duplicate IDs | 0 / 0 / 0 |
| Payload chunk_id mismatches | 0 |
| Embedded docs with zero vectors | 0 |
| Collection vector size / distance | 1536 / Cosine |
| Sample vector dims | All 1536 |

No repair writes were required. Prior A19 repair left the corpus consistent; A20 verified only.

---

## Chatbot capabilities

| Capability | Status | Evidence |
|------------|--------|----------|
| Firm-document RAG | **Working** for embedded, well-named asks | Hans invoice, 246MD, engagement letter smoke + eval |
| General knowledge | **Working** | Science/tech/people questions PASS |
| Professional Q&A | **Working** (non-firm) | GST/TDS/audit concepts |
| Deterministic calculations | **Working** | GST %, SI, ratios, multi-add chain |
| Hindi / Hinglish | **Mostly working** | Named-doc Hinglish OK after R8; short informal asks still sensitive to routing |
| Follow-up questions | **Partial** | Works with history; without history may fall to general |
| Live web / “current” research | **Not configured** | Explicit unavailable message; no fake browse |
| Full `D:\data` Q&A | **No** | Only 786/1364 searchable |

`grounded=true` means firm-document evidence supported the answer after post-checks. General knowledge, calc, web-unavailable, and insufficient refusals are `grounded=false`.

---

## Quality measurements

Artifacts: `A20_QUESTION_TEST_RESULTS.csv`, `A20_RETRIEVAL_QUALITY.csv`, `A20_ANSWER_QUALITY.csv`, `A20_QUESTION_EVAL_SUMMARY.json`.

### 110-question bank (post-remediation run)

| Result | Count |
|--------|------:|
| PASS | 91 |
| PARTIAL | 19 |
| FAIL | 0 |

Category mix includes exact document, multi-chunk, professional, multilingual, general, math, and difficult/unsupported asks. Expected answers for firm items were built from indexed chunk text (e.g. Hans totals ₹2,95,000; 246MD = Local Area Banks – Miscellaneous Directions, 2025).

### Retrieval (firm questions with expected path)

| Metric | Value |
|--------|------:|
| Top-1 relevance | 75.5% |
| Top-3 / Top-5 | 77.6% / 77.6% |
| No-relevant-result (firm path miss) | 11 questions |
| Avg dry-run retrieval latency | ~724 ms (when search runs) |
| Avg answer latency | ~4.6 s |

Remaining retrieval misses are mostly ambiguous Hinglish, weak titles (`Draft MRL`, `Beyond the Balancesheet`), or LLM route still preferring general for a few phrasings.

### Answer / hallucination controls

- Unsupported private asks (WhatsApp notes, passwords, fake §999ZZZ) → refusal / insufficient; **not** firm-grounded after R2/R9.
- Soft “absence” claims from unrelated hits → `grounded=false` after R9.
- First audit pass exposed **stale uvicorn worker** serving old router (looked healthy on `/health`) — operational risk documented.

---

## API & frontend regression

| Check | Result |
|-------|--------|
| `GET /health` | 200 OK · `data_root=D:\data` |
| `GET /docs` | 200 |
| `POST /chat` dry-run | Routes + hits |
| `POST /chat` live | Firm / general / calc OK |
| Frontend `http://127.0.0.1:5173` | 200 · `VITE_API_URL=http://127.0.0.1:8001` |
| Unit tests | Router/calc/answer/orchestrate/web — **pass** after remediations |
| Port | **8001** retained (orphan worker cleared; no intentional port change) |

UI behaviours (sidebar scroll, Enter / Shift+Enter, source chips) rely on existing frontend; backend source payloads verified in chat responses.

---

## Known limitations (firm-facing)

1. **~42% of disk files are not independently searchable** (dupes/exclusions/unsupported/OCR).
2. **OCR-dependent PDFs** cannot be answered from text (approval needed to OCR).
3. **No live web** without configuring search provider keys.
4. **Domain coverage ≠ depth** — large regulatory PDF volume does not guarantee every tax/company-law clause.
5. **Ambiguous / ultra-short questions** (“that invoice amount?”) remain weak.
6. **Follow-ups** need conversation history; otherwise retrieval may miss.
7. **Hinglish routing** improved but not exhaustive for every informal spelling.
8. **Retrieval ≠ correctness** — good chunks can still be poorly summarised; cite pages and verify.
9. **General AI answers** are not firm-grounded and must not be presented as firm policy.
10. **Stale API workers** can silently serve old routing — spot-check named-PDF dry-run after deploys.

---

## Remediation summary

See `reports/A20_REMEDIATION_LOG.md`.

| Priority | Fixed in A20 |
|----------|--------------|
| P1 Critical | Named-PDF routing; grounded on soft refusals; hybrid grounded preserve; absence hallucinations |
| P2 High | Multi-term arithmetic; Hinglish Hans invoice routing; eval validity after worker restart |
| P3 Medium | Ops note on reload/orphan workers |
| Needs approval | OCR, new parsers, re-ingest, expanding allowlist, web provider keys |

---

## Deployment recommendation

### READY FOR TEAM DEMONSTRATION

**Why not controlled pilot yet**

- Searchable coverage is partial (~58% of files).
- Multilingual and follow-up reliability still PARTIAL on ~17% of the eval set.
- Live current-affairs research is unavailable.
- Firm users must be briefed: answers require verification against cited pages; unsupported client facts must be refused.

**Demo script (safe)**

1. Hans Sumitron invoice vendor / total / GST (firm, grounded).  
2. RBI 246MD title / circular id (firm).  
3. Draft Audit Engagement Letter FY / SA 210.  
4. `Calculate 18% GST on 250000` (calc).  
5. Photosynthesis / “what is ITC” (general / professional, not grounded).  
6. Fake client WhatsApp / §999ZZZ / Ind AS 116 for ABC → refusal, not grounded.  
7. Show coverage CSV: searchable vs excluded vs OCR vs duplicates.

---

## Distinctions (acceptance)

| Concept | A20 finding |
|---------|-------------|
| Dataset coverage | 786/1364 fully searchable |
| Retrieval capability | Strong on named embedded docs; weaker on vague asks |
| Answer correctness | High on eval PASSes; PARTIAL where routing/retrieval thin |
| General AI capability | Available; separately labelled |
| Current external research | Not configured |

**Do not claim the chatbot can answer every question in `D:\data`.**

---

## Deliverables checklist

1. `reports/A20_FINAL_READINESS_REPORT.md` — this file  
2. `reports/A20_DATASET_COVERAGE.csv`  
3. `reports/A20_DOMAIN_COVERAGE.csv`  
4. `reports/A20_QUESTION_TEST_RESULTS.csv`  
5. `reports/A20_RETRIEVAL_QUALITY.csv`  
6. `reports/A20_ANSWER_QUALITY.csv`  
7. `reports/A20_INTEGRITY_AUDIT.json`  
8. `reports/A20_REMEDIATION_LOG.md`  

Supporting: `backend/scripts/a20_coverage_integrity.py`, `backend/scripts/a20_question_eval.py`, `reports/A20_QUESTION_EVAL_SUMMARY.json`.
