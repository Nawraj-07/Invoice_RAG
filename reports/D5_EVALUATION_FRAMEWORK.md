# CA_AGENT — D5 Evaluation Framework & Answer Quality Measurement

**Date:** 2026-11-25  
**Scope:** Measurement framework, curated datasets, smoke/full runners, reports  
**Not in scope:** Chat architecture changes, D2–D4 logic rewrites, Qdrant/DB/Docker/`D:\data` changes, D6

Design (pre-build): `reports/D5_EVALUATION_DESIGN.md`

---

## 1. Files created / modified

### Created
| Path |
|---|
| `backend/app/evaluation/__init__.py` |
| `backend/app/evaluation/__main__.py` |
| `backend/app/evaluation/schemas.py` |
| `backend/app/evaluation/dataset_loader.py` |
| `backend/app/evaluation/metrics.py` |
| `backend/app/evaluation/evaluator.py` |
| `backend/app/evaluation/reports.py` |
| `backend/app/evaluation/_build_datasets.py` |
| `backend/app/evaluation/datasets/*.json` (6 files) |
| `backend/tests/test_evaluation_d5.py` |
| `reports/D5_EVALUATION_DESIGN.md` |
| `reports/D5_EVALUATION_FRAMEWORK.md` |
| `evaluation_results/latest/*` (generated) |

### Modified
None of the chat pipeline, D2 packs, D3 resolver scoring, D4 integration, calc formulas, Qdrant, Docker, or `D:\data`.

---

## 2. Evaluation architecture

```text
datasets (JSON) → dataset_loader → evaluator (resolver/calc/retrieval/answer)
                                 → metrics → reports (JSON + Markdown)
CLI: python -m app.evaluation --mode smoke|full [--domain gst] [--category calculation]
     [--live-answers] [--live-retrieval]
```

Modes:
- **smoke** — cheap resolver + calc + safety + multilingual (no LLM, no Qdrant by default)
- **full** — all merged datasets; live answer/retrieval opt-in only

Baseline vs domain-aware: in-process toggle of `DOMAIN_INTELLIGENCE_ENABLED` for sample compare cases (hints applied false vs true). Does not change production defaults permanently.

---

## 3. Dataset size and domain distribution

**Golden set: 111 cases** (≥100)

| Domain | Count | Target |
|---|---:|---:|
| GST | 32 | ≥30 |
| Income Tax | 20 | ≥20 |
| Audit | 21 | ≥20 |
| Company Law | 16 | ≥15 |
| Accounting | 16 | ≥15 |
| none / soft | 6 | — |

Sources: 51 D2 pack evaluations + curated D5 cases + separate calculation (14), multilingual (6), safety (6), retrieval (4 weakly labelled A20 path-substr).

Legal expected points are **concept tags**; `expert_review_required=true` where not independently verified holdings.

---

## 4. Metrics and scoring methodology

| Area | Method |
|---|---|
| Domain/topic | Exact ID match; soft tags for ambiguous/cross-topic/related audit topics |
| Unknown / ambiguous | Correct status counts as success (not forced domain) |
| Calculation | Numeric tolerance vs `calc.py` result; conceptual calc scored on route |
| Retrieval | Hit@K / MRR / P@K only when `labelled_retrieval` + path substr; else **skipped/unlabelled** |
| Answer quality | 0–4 rubric via concept coverage (heuristic); live only with `--live-answers` |
| LLM judge | **Not used** in default runs; not ground truth |

Rubric: 0 incorrect → 4 complete concept coverage. Groundedness/citation remain separate flags when live.

---

## 5. Exact test execution results

### Framework unit tests
`test_evaluation_d5.py` + D2/D3/D4 + router/calc/R1/R3–R5/orchestrate:

**128 passed, 0 failed**

### Smoke evaluation
```text
total=34 passed=34 failed=0 skipped=0
domain_acc=1.0 topic_acc=1.0 calc_pass=1.0
```

### Full offline evaluation (no live LLM / no live retrieval)
```text
run_id=20261125T124228Z_ba7f1082
total=251 passed=237 failed=10 skipped=4
domain_acc=0.9455
topic_acc=0.9091
calc_pass=1.0
retrieval_labelled_n=0 (live retrieval off → skipped)
```

---

## 6. Domain-wise resolver performance (full run)

| Domain | Total | Passed | Failed |
|---|---:|---:|---:|
| gst | (see metrics.json by_domain) | majority | sparse topic gaps |
| income_tax | high | high | s44ada domain_only |
| audit | high | high | — |
| company_law | medium | medium | Hindi + FS overlap |
| accounting | high | high | one PnL/expense confusion |

Exact counts: `evaluation_results/latest/metrics.json` → `by_domain`.

---

## 7. Retrieval metrics

Default full run: **retrieval skipped** (`--live-retrieval` not set).  
Labelled set size: 3 weak A20 path-substr cases + 1 explicit unlabelled.  
nDCG not computed (no graded relevance judgments available — not invented).

To measure live:  
`python -m app.evaluation --mode full --category retrieval --live-retrieval`

---

## 8. Answer quality results

Default: **skipped** (`live_answers_disabled`).  
Rubric documented; concept-coverage heuristic ready.  
Live opt-in: `--live-answers` (costs tokens; not run in D5 default to avoid expensive/API-dependent claims).

---

## 9. Calculation accuracy

**Pass rate 1.0** on numeric calculation dataset (GST, %, SI, CI, EMI ok-presence, TDS, WC, GP, ratio, % change, arithmetic, div-by-zero, non-calc).  
Formulas **not** changed.

---

## 10. Multilingual results

Hinglish resolver cases in smoke/full generally pass for ITC, tax audit, first auditor, BRS-family, depreciation.  
**Known gap:** pure Hindi Devanagari (`cl_eval_first_auditor_hi_02`) → `unknown` (no Devanagari aliases in packs).

---

## 11. Safety evaluation results

Greetings / OOS → `unknown` detected correctly.  
Fabricated citation / unverified-law cases are offline-skipped for answer text; resolver does not force a CA domain for weather/hello.

---

## 12. Latency and token usage

Offline full run latency (resolver/calc only): avg ≈ 3–4 ms, p95 ≈ 6 ms (CPU scoring).  
**Token/cost rows = 0** without `--live-answers`. Embedding costs not in `usage.estimated_cost_usd` (pre-existing limitation).

---

## 13. Baseline vs domain-aware

In-process compare on resolve cases in full mode:
- Baseline (`DOMAIN_INTELLIGENCE_ENABLED=false`): no pack hints/checklists applied.
- Aware (`true`): hints/checklists when status=`resolved`.

Resolver accuracy itself is independent of D4 flags (same D3). D4 value shows up in `aware_hints_applied` / checklist presence, not in inventing higher legal correctness.

---

## 14. Top failure patterns (full offline)

1. Pure Hindi query without pack Devanagari aliases → unknown.  
2. Company-law vs accounting financial-statements topic collision.  
3. Weak GST topics (`gstr9`, `gstr9c`, `e_invoicing`) → domain_only/unknown.  
4. `s44ada` vs `s44ad` proximity → domain_only.  
5. Cross-topic / soft conceptual questions with sparse aliases.  
6. `s139_6` vs `first_auditor` near-duplicate topic choice.  
7. Accounting PnL wording overlapping audit expense discrepancy.  
8. Interest-under-GST conceptual phrasing without strong GST aliases.  
9. Weak A20 retrieval labels not scored unless live Qdrant enabled.  
10. Live answer groundedness not measured in default D5 run.

These are **measured gaps**, not silently “fixed” in D3/D4.

---

## 15. Recommended improvements (impact order)

1. Add selective Hindi/Hinglish aliases in D2 packs (high multilingual lift).  
2. Disambiguate `financial_statements_cl` vs `_ac` with company-law cues.  
3. Strengthen GST annual-return / e-invoice aliases + legal cues.  
4. Build graded retrieval qrels for top firm docs (enables real nDCG).  
5. Controlled `--live-answers` slice with expert review for legal correctness.  
6. UI surfacing of `domain_context` for human eval.  
7. Include embedding tokens in cost telemetry.  
8. Clarify pack eval cases that are intentionally soft-ambiguous.

---

## 16. Known limitations

- Concept tags ≠ verified legal answers.  
- Answer rubric without live LLM is skipped, not guessed.  
- Retrieval labels are weak path substrings.  
- No LLM-as-judge in default mode.  
- Full merged case count >111 because baseline-compare + multi-dataset merge inflate `total`.  
- Did not run expensive live full-corpus answer sweep.

---

## 17. Safety confirmation

| Area | Changed? |
|---|---|
| Qdrant / embeddings / re-index | No |
| PostgreSQL / migrations | No |
| Docker | No |
| `D:\data` | No |
| Calc formulas | No |
| D2/D3/D4 production logic | No |

---

## How to run

```powershell
cd D:\workspace\INVOICE_RAG\backend
python -m app.evaluation --mode smoke
python -m app.evaluation --mode full
python -m app.evaluation --domain gst
python -m app.evaluation --category calculation
python -m app.evaluation --mode full --live-retrieval
python -m app.evaluation --mode smoke --live-answers   # costs LLM tokens
```

Reports: `evaluation_results/latest/summary.md` and sibling JSON files.

**D5 complete. Stop here — do not begin D6.**
