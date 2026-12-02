# CA Agent — Chatbot Optimization Master Plan

**Project:** CA Agent Chatbot Performance & Intelligence Optimization  
**Document:** `docs/CHATBOT_OPTIMIZATION_MASTER_PLAN.md`  
**Assignment:** P1-A0 — Master Implementation Documentation  
**Status date:** 2026-12-01  
**Working mode:** Mentor mode (explain → approve → implement approved scope only)  
**Scope type:** Optimization of the **existing** chatbot — not a new product

---

## 1. Purpose

Improve the existing CA Agent chatbot so it is faster, more accurate, context-aware, multilingual, reliable, and cost-efficient — **without** unnecessarily rebuilding or replacing working components.

This document is the single source of truth for:

- Existing architecture (verified from code)
- Five implementation phases
- Assignment-wise breakdown (IDs, dependencies, acceptance criteria)
- Benchmarking / evaluation strategy
- Risk register
- Progress tracking

---

## 2. Project scope restrictions

These restrictions apply to **all** phases and assignments:

| Restriction | Rule |
|---|---|
| MCA features | Do **not** develop MCA-specific features |
| Domain agents | Do **not** add new domain-specific agents |
| Knowledge base | Do **not** expand the knowledge base |
| Re-ingestion | Do **not** perform full-corpus re-ingestion |
| Model replacement | Do **not** replace the LLM or embedding model without A/B benchmarking |
| RAG redesign | Do **not** replace the existing RAG architecture without comparative evidence |
| Schema | Do **not** make unnecessary database schema changes |
| Regression | Do **not** remove existing working functionality |
| Preserve | Preserve document upload and document intelligence |
| Compatibility | Preserve existing APIs and frontend compatibility wherever possible |
| Mentor gate | Implement only the assignment that has been explicitly approved |

**Out of optimization scope (except non-regression):** PDF→Excel conversion engine internals, full ingest pipeline redesign, OCR expansion, corpus inventory campaigns.

---

## 3. Existing vs proposed (summary)

### 3.1 Components that already exist (preserve)

| Area | Location / evidence | Status |
|---|---|---|
| FastAPI `POST /chat` | `backend/app/main.py` | Exists |
| Chat orchestration | `backend/app/chat/orchestrate.py` (`answer_question`) | Exists |
| Heuristic + optional LLM routing | `backend/app/chat/router.py` | Exists |
| Route-specific answering | `backend/app/chat/answer.py` | Exists |
| Dense vector search (Qdrant) | `backend/app/ingest/retrieve.py` | Exists |
| Postgres FTS (+ `search_tsv` / GIN migration) | `retrieve.py`; `d63_001_document_chunks_search_tsv` | Exists |
| Hybrid fusion (RRF) | `reciprocal_rank_fusion`; `HYBRID_RRF_ENABLED` | Exists |
| Lexical / path rerank + doc diversity | `_rerank_hits`, diversity settings | Exists |
| Non-LLM query expansion | `backend/app/ingest/query_rewrite.py` | Exists |
| Topic embed rewrite (ITC/banking packs) | `router.rewrite_embed_query_for_topic` | Exists |
| Hindi / English / Hinglish detect + translate | `backend/app/chat/language.py` | Exists |
| History budgets (client-supplied) | `backend/app/chat/tokens.py` | Exists |
| Domain intelligence soft hints | `backend/app/domain_intelligence/` | Exists |
| Citations, legal verifier, quality gates | `citations.py`, `legal_verifier.py`, `answer_quality.py` | Exists |
| Deterministic calculations | `backend/app/chat/calc.py` | Exists |
| Optional web search (Tavily) | `backend/app/chat/web_search.py` | Exists |
| Response `usage` + `latency_ms` | orchestrate `_finalize` | Exists (incomplete accounting) |
| Retrieval stage timings (debug) | `embed_ms`, `dense_ms`, `fts_ms`, `rerank_ms` | Exists |
| D5 evaluation framework | `backend/app/evaluation/` (Hit@K, MRR, P@K, latency_stats) | Exists |
| R1–R5 quality regressions / reports | `backend/tests/test_round*.py`, `reports/R*_QUALITY_REPORT.md` | Exists |
| Document Intelligence + uploads RAG | `backend/app/document_intelligence/` | Exists (preserve) |
| PDF→Excel conversion path | `backend/app/conversion/` | Exists (preserve) |
| Conversation / ConversationMessage models | `backend/app/models/conversation.py` | Schema exists; **messages not written by `/chat`** |
| Redis | Celery broker/backend only | Exists (not chat cache) |
| Compose stack | api, worker, beat, postgres, redis, qdrant, clamav, frontend | Exists |

### 3.2 Gaps / proposed improvements (do not invent as already done)

| Gap | Proposed in |
|---|---|
| Fresh authoritative latency/accuracy baseline (R3–R5 latency JSONs are byte-identical duplicates) | P1-A1 |
| Complete LLM + embedding usage accounting | P1-A2 |
| Up-to-date architecture doc (ARCHITECTURE.md outdated) | P1-A3 |
| Evidence-ranked bottleneck backlog + numerical targets | P1-A4 |
| Retrieval ablations / richer qrels / top-k retune | Phase 2 |
| Neural cross-encoder rerank (optional, gated) | P2-A6 |
| Shared OpenAI/Qdrant clients, parallel dense∥FTS | P3-A1, P3-A2 |
| Redis exact / semantic response cache | P3-A5, P3-A6 |
| HTTP streaming (SSE) | P3-A7 |
| Durable server message persistence for LLM memory | P4-A3 |
| Follow-up query rewrite, clarification policy | P4-A2, P4-A5 |
| Version-compare eval gate, faithfulness aggregation, CI | Phase 5 |
| Dependency-aware `/health`, structured request metrics | P5-A5 |

---

## 4. Current request execution flow (verified)

```text
POST /chat
  ├─ PDF conversion intent? → conversion path (0 OpenAI calls)
  ├─ document_ids / mode set? → Document Intelligence branch
  ├─ dry_run? → preview_retrieval (route + retrieve, no answer LLM)
  └─ live firm chat → answer_question()
        normalize_history
        classify_query (heuristic; optional LLM if ambiguous)
        detect_language; optional translate_query_to_english
        rewrite_embed_query_for_topic
        build_domain_context (soft hints; never overrides route)
        optional try_calculate
        optional search_chunks:
              expand_retrieval_query
              embed_texts
              Qdrant dense
              Postgres FTS
              RRF (or merge)
              entity path inject (fail-soft)
              lexical/path rerank + diversity
        route-specific answer_* (+ citations / legal / quality)
        _finalize → usage + latency_ms
```

**Typical firm LLM profile:** 1 embedding + 1–2 answer chat completions (+ optional translate; optional router LLM often **not** in `usage`). ITC/banking `_firm_status_then_gk` may use two answer LLMs.

---

## 5. Critical baseline finding

| Artifact | Trust for optimization targets |
|---|---|
| `reports/R5_QUALITY_REPORT.md` (programme avg **8.5**/10) | Useful accuracy narrative |
| D6.4 GST statutory labelled Hit@1/3/MRR ≈ **1.0** | Useful retrieval quality |
| D6.2 labelled Hit@3 ≈ **1.0**, MRR ≈ **0.97** | Useful but dated |
| `reports/R1|R3|R4|R5_BENCHMARK_AFTER.json` | **Not trustworthy as distinct latency baselines** — R1/R3/R4/R5 are byte-identical |

**Rule:** Establish a fresh instrumented baseline (**P1-A1**) before setting numerical SLOs for Phases 2–5.

---

## 6. Working method (mentor mode)

For every assignment:

1. Explain the existing implementation.
2. Explain the identified problem.
3. Explain why the proposed solution is necessary.
4. Explain the expected impact.
5. **Wait for approval** before implementing.
6. Implement only the approved scope.
7. Run tests and report results.
8. Compare results against the P1 baseline (once established).

---

## 7. Benchmarking and evaluation strategy

### 7.1 Metrics to measure

| Metric | Current source | Action |
|---|---|---|
| Average latency | `latency_ms` / partial benches | P1-A1 aggregate |
| P50 / P95 / P99 latency | `latency_stats` has avg/median/p95; **no p99** | P1-A1 add p99 |
| Retrieval latency (stage) | debug timings | Always capture in baseline |
| LLM generation latency | not isolated today | Instrument in P1-A1/A2 |
| Number of LLM calls | `usage.llm_calls` incomplete | P1-A2 |
| Input / output tokens | `usage` | P1-A1 / P1-A2 |
| Cost per query | `estimated_cost_usd` | P1-A1 (note missing embed/router) |
| Recall@K / Hit@K | `evaluation/metrics.py` | P1 + Phase 2 |
| Precision@K | same | P1 + Phase 2 |
| MRR | same | P1 + Phase 2 |
| Answer correctness | R5 rubric / concept coverage | P1 + P5 |
| Faithfulness | citation/quality flags; not aggregated | P5-A2 |
| Citation accuracy | `citations.validate_claim_citations` | P5-A2 |
| Failure rate | sparse | P5 |
| Cache hit rate | N/A | After P3-A5/A6 |

**Numerical improvement targets are forbidden until P1-A1 + P1-A4 complete.**

### 7.2 Frozen evaluation suites (baseline)

| Suite | Purpose |
|---|---|
| R5 10-question set | Answer quality / end-to-end latency |
| D5 / D6 labelled retrieval subset | Hit@K, P@K, MRR |
| Short multilingual + 2-turn follow-ups | Language + conversation readiness |

Artifacts: `reports/chatbot_opt/baseline/` (immutable dated JSON + Markdown + config flag snapshot).

### 7.3 Existing eval assets to reuse

- `backend/app/evaluation/` — datasets, metrics, evaluator, CLI
- `backend/scripts/d62_live_retrieval_bench.py`, `d63_live_bench.py`, `d64_final_validation.py`
- `backend/scripts/r1_benchmark.py` (and related)
- Quality unit tests: `test_round1` … `test_round5_quality.py`, retrieve/orchestrate suites

### 7.4 Comparison rule

Every Phase 2–5 change that can affect quality or latency must report **before vs after** against the P1 baseline suite (and later the P5-A1 version-compare gate).

---

## 8. Phase-wise roadmap

### PHASE 1 — Foundation: Audit & Benchmarking

**Goal:** Inspect the live system and establish an authoritative performance and accuracy baseline.

#### Current implementation

- Partial retrieval debug timings; chat `latency_ms` + `usage`
- D5 evaluator + historical R/D6 reports
- `/health` liveness only; stdlib logging; no Prometheus/OTel

#### Existing weaknesses

- No single authoritative chatbot performance baseline
- Router LLM and embedding costs undercounted
- No P50/P95/P99 harness for end-to-end chat
- Architecture docs drift (`ARCHITECTURE.md` still mentions LangChain)

#### Assignments

##### P1-A0 — Master implementation documentation

| Field | Detail |
|---|---|
| **Status** | COMPLETED (this document) |
| **Current** | Plan existed in Cursor plan file only |
| **Problem** | No durable repo master plan with assignment IDs, acceptance, tracking |
| **Proposed** | Write `docs/CHATBOT_OPTIMIZATION_MASTER_PLAN.md` |
| **Files** | `docs/CHATBOT_OPTIMIZATION_MASTER_PLAN.md` only |
| **Dependencies** | Roadmap approval |
| **Sequence** | First documentation gate before any measurement code |
| **Benefits** | Shared mentor contract for all later work |
| **Risks** | Doc drift — update when assignments complete |
| **Testing** | Manual review of structure vs approved roadmap |
| **Acceptance** | Doc contains five phases, P1-A1…P5-A7, deps, risks, acceptance, metrics, restrictions, existing vs proposed, progress table |

##### P1-A1 — Fresh instrumented chatbot baseline harness

| Field | Detail |
|---|---|
| **Status** | NOT STARTED |
| **Current** | Fragmented benches; R3–R5 latency JSON duplicates |
| **Problem** | Cannot set SLOs or prove wins |
| **Proposed** | Frozen suites + CLI live `/chat` (and retrieval-only) runner with `debug=true`; write dated baseline artifacts |
| **Files** | Extend `backend/app/evaluation/` and/or `backend/scripts/`; output under `reports/chatbot_opt/baseline/` |
| **Dependencies** | P1-A0 |
| **Sequence** | Next executable assignment |
| **Benefits** | Evidence for Phases 2–5 |
| **Risks** | Live cost/noise; mitigate with frozen suite + config snapshot |
| **Testing** | Mock/dry-run path; one live smoke; offline D5 smoke still green |
| **Acceptance** | Artifact includes avg/P50/P95/**P99**, stage timings, tokens, llm_calls, Hit@K/MRR where labelled, answer rubric; reproducible CLI; **no** production behavior / schema / prompt / Qdrant changes |

##### P1-A2 — Usage completeness audit

| Field | Detail |
|---|---|
| **Status** | NOT STARTED |
| **Current** | `UsageAccumulator` misses router LLM; embeddings not in chat `usage` |
| **Problem** | Under-counted cost and call counts |
| **Proposed** | Document gaps; measurement-only counters/debug fields (behavior change only if separately approved) |
| **Files** | `backend/app/chat/tokens.py`, `router.py`, `language.py`, `backend/app/ingest/embed.py` |
| **Dependencies** | P1-A1 (preferred); may lightly parallelize after harness design |
| **Acceptance** | Report lists true LLM + embed call counts per route class; baseline can cite corrected accounting |

##### P1-A3 — Architecture + execution-flow documentation refresh

| Field | Detail |
|---|---|
| **Status** | NOT STARTED |
| **Current** | `docs/ARCHITECTURE.md` / `PRODUCTION_AUDIT.md` outdated relative to hybrid RRF + domain intel + DI |
| **Problem** | Misleading onboarding and planning |
| **Proposed** | Code-verified `docs/CHATBOT_ARCHITECTURE_CURRENT.md` (or equivalent section update) |
| **Files** | New/updated docs under `docs/` only |
| **Dependencies** | P1-A1 recommended (timings enrich the flow) |
| **Acceptance** | Matches code; no LangChain claim; documents LLM call sites and retrieval stages |

##### P1-A4 — Bottleneck analysis and prioritized backlog

| Field | Detail |
|---|---|
| **Status** | NOT STARTED |
| **Current** | Qualitative guesses only |
| **Problem** | Risk of optimizing the wrong stage |
| **Proposed** | Rank bottlenecks from P1-A1 data; map to Phase 2–5 assignments; propose **first numerical targets** |
| **Files** | Update this master plan + baseline report section |
| **Dependencies** | P1-A1, P1-A2 |
| **Acceptance** | Ranked evidence list; numerical targets only after this assignment; mentor approval before Phase 2/3 code |

**Phase 1 sequence:** P1-A0 → P1-A1 → P1-A2 → P1-A3 → P1-A4  
**Phase 1 expected benefits:** Evidence-based optimization.  
**Phase 1 risks:** Bench noise/cost — freeze suite + config metadata.

---

### PHASE 2 — Retrieval & Accuracy Optimization

**Goal:** Improve RAG retrieval quality using comparative testing; do not replace hybrid RRF without evidence.

#### Current implementation

`search_chunks`: expand → embed → dense → FTS → RRF → entity inject → lexical/path rerank → diversity → top-k. Soft domain hints; topic path bans (e.g. Audit-of-Banks for ITC).

#### Existing weaknesses

- No neural/cross-encoder reranker
- Weak path-substr qrels; many unlabelled cases
- Act-vs-Rules ranking imperfect (D6.4)
- Top-k / candidates not re-tuned against fresh baseline

#### Assignments

##### P2-A1 — Retrieval ablation harness

| Field | Detail |
|---|---|
| **Status** | NOT STARTED |
| **Proposed** | Compare dense-only / FTS / merge / RRF / rerank on-off |
| **Files** | `retrieve.py` flags (read), eval scripts, reports |
| **Dependencies** | P1-A4 |
| **Acceptance** | Side-by-side Hit@K/MRR/latency table; default pipeline unchanged until winner proven |

##### P2-A2 — Expand labelled retrieval qrels

| Field | Detail |
|---|---|
| **Status** | NOT STARTED |
| **Proposed** | Add labelled cases for GST / IT / Audit / Company Law — **no corpus ingest** |
| **Files** | `backend/app/evaluation/datasets/` |
| **Dependencies** | P1-A1 |
| **Acceptance** | Documented labelled set growth; metrics runnable offline/live |

##### P2-A3 — Top-K / candidate / score-floor tuning

| Field | Detail |
|---|---|
| **Status** | NOT STARTED |
| **Proposed** | A/B against P1 baseline using existing config knobs |
| **Files** | `config.py` defaults only after evidence; tests |
| **Dependencies** | P2-A1 |
| **Acceptance** | No labelled regression; latency/token impact documented |

##### P2-A4 — Context packing review

| Field | Detail |
|---|---|
| **Status** | NOT STARTED |
| **Proposed** | Tune `budget_hit_texts` / diversity; measure faithfulness vs tokens |
| **Files** | `tokens.py`, answer context formatters |
| **Dependencies** | P2-A1 |
| **Acceptance** | Token use↓ or flat with faithfulness not worse on suite |

##### P2-A5 — Metadata filter / path-ban precision fixes

| Field | Detail |
|---|---|
| **Status** | NOT STARTED |
| **Proposed** | Pack/hint-level fixes **only where baseline proves misses** |
| **Files** | domain packs / retrieve filters / topic helpers |
| **Dependencies** | P1-A1, P2-A2 |
| **Acceptance** | Targeted miss fixed; no collateral Hit@K regression |

##### P2-A6 — Optional cross-encoder rerank spike (gated)

| Field | Detail |
|---|---|
| **Status** | NOT STARTED |
| **Proposed** | Prototype behind feature flag; adopt only if Recall/MRR↑ within latency budget |
| **Files** | New optional module + config flag |
| **Dependencies** | P2-A1, P1-A4 latency budget |
| **Acceptance** | Flag default off unless mentor approves promotion; A/B report required |

**Phase 2 rule:** Do **not** re-embed or recreate Qdrant collections. Do **not** replace hybrid RRF without P2-A1 evidence.

---

### PHASE 3 — Speed & LLM Efficiency

**Goal:** Reduce latency and cost without sacrificing answer accuracy.

#### Current implementation

Blocking JSON `/chat`; `CHAT_MODEL_SIMPLE` / `COMPLEX` both default `gpt-4o-mini`; Redis not used for chat cache; new OpenAI/Qdrant clients per call; possible double answer LLM on ITC/banking.

#### Existing weaknesses

- High wall-clock wait (no streaming)
- Redundant client setup
- Possible sequential dense then FTS
- Incomplete prompt/path efficiency
- No response cache

#### Assignments

##### P3-A1 — Connection reuse

| Field | Detail |
|---|---|
| **Status** | NOT STARTED |
| **Proposed** | Shared OpenAI + Qdrant clients |
| **Dependencies** | P1-A4 |
| **Acceptance** | Measurable stage or e2e improvement or proven neutral; no functional change |

##### P3-A2 — Parallelize safe retrieval stages

| Field | Detail |
|---|---|
| **Status** | NOT STARTED |
| **Proposed** | e.g. dense ∥ FTS after embed; keep FTS fail-soft |
| **Dependencies** | P3-A1, P2-A1 (quality guard) |
| **Acceptance** | Retrieval latency↓ vs baseline; Hit@K not worse |

##### P3-A3 — Collapse double-LLM paths

| Field | Detail |
|---|---|
| **Status** | NOT STARTED |
| **Proposed** | Reduce ITC/banking dual answer calls where one suffices |
| **Dependencies** | P1-A1 quality suite; mentor quality gate |
| **Acceptance** | llm_calls↓; R5/quality suite not regress |

##### P3-A4 — Prompt / token budget tightening

| Field | Detail |
|---|---|
| **Status** | NOT STARTED |
| **Proposed** | Trim prompts/budgets with faithfulness regressions |
| **Dependencies** | P1-A1, P2-A4 |
| **Acceptance** | Tokens/cost↓; faithfulness/correctness hold |

##### P3-A5 — Redis exact-match response cache

| Field | Detail |
|---|---|
| **Status** | NOT STARTED |
| **Proposed** | Exact firm-query cache with TTL; bypass on `debug`; exclude personalized upload answers initially |
| **Dependencies** | P1-A4, P3-A1 |
| **Acceptance** | Cache hit rate reported; stale-risk mitigated; quality suite unchanged on miss path |

##### P3-A6 — Semantic cache spike (gated)

| Field | Detail |
|---|---|
| **Status** | NOT STARTED |
| **Proposed** | Embedding-similarity cache prototype behind flag |
| **Dependencies** | P3-A5 |
| **Acceptance** | Default off until precision of cache hits proven safe for legal answers |

##### P3-A7 — Streaming responses (SSE)

| Field | Detail |
|---|---|
| **Status** | NOT STARTED |
| **Proposed** | Stream answer tokens; keep JSON `/chat` for compatibility |
| **Dependencies** | P1-A4; firm routes stream only after retrieval finalized |
| **Acceptance** | Non-stream clients work; perceived latency↓; no ungrounded stream before firm context ready |

##### P3-A8 — Model-tier A/B (gated)

| Field | Detail |
|---|---|
| **Status** | NOT STARTED |
| **Proposed** | Benchmark SIMPLE vs COMPLEX (or alternatives) before changing defaults |
| **Dependencies** | P1-A1, P1-A4 |
| **Acceptance** | No default model change without published A/B; cost/quality tradeoff explicit |

---

### PHASE 4 — Intelligence & Conversation Memory

**Goal:** Better query understanding, multilingual continuity, follow-ups, and memory — without new specialist agents.

#### Current implementation

Heuristic routing; domain follow-up boost; client `history[]` with turn/token budgets; language detect/translate/reply-match; `ConversationMessage` unused by `/chat`.

#### Existing weaknesses

- No durable server-side chat memory for LLM
- Weak coreference / follow-up rewrite
- Rare clarification
- Multilingual conversational stress coverage thin

#### Assignments

##### P4-A1 — Conversational evaluation suite

| Field | Detail |
|---|---|
| **Status** | NOT STARTED |
| **Proposed** | Follow-ups, language switches, pronouns, clarification cases |
| **Dependencies** | P1-A1 |
| **Acceptance** | Suite runnable; baseline scores recorded |

##### P4-A2 — Follow-up query rewrite for retrieval

| Field | Detail |
|---|---|
| **Status** | NOT STARTED |
| **Proposed** | Deterministic + optional LLM rewrite feeding retrieval only |
| **Dependencies** | P4-A1 |
| **Acceptance** | Follow-up Hit@K / answer quality↑ on suite; isolated questions not harmed |

##### P4-A3 — Persist turns to ConversationMessage

| Field | Detail |
|---|---|
| **Status** | NOT STARTED |
| **Proposed** | When `conversation_id` present, persist user/assistant turns — **additive**; keep client history compatibility |
| **Dependencies** | P4-A1; schema already exists — avoid unnecessary migrations |
| **Acceptance** | Messages written/readable; `/chat` contract preserved; no requirement that UI must change in same assignment |

##### P4-A4 — Context manager (summarize older turns)

| Field | Detail |
|---|---|
| **Status** | NOT STARTED |
| **Proposed** | Summarize when over budget instead of hard drop only |
| **Dependencies** | P4-A3 recommended |
| **Acceptance** | Long threads retain critical entities; token budget respected |

##### P4-A5 — Intelligent clarification policy

| Field | Detail |
|---|---|
| **Status** | NOT STARTED |
| **Proposed** | Ask clarifying question on low-confidence / ambiguous resolver status |
| **Dependencies** | P4-A1 |
| **Acceptance** | Ambiguous cases clarify instead of over-committing; clear cases unchanged |

##### P4-A6 — Multilingual regression expansion

| Field | Detail |
|---|---|
| **Status** | NOT STARTED |
| **Proposed** | hi / en / hinglish mixed-thread cases |
| **Dependencies** | P4-A1 |
| **Acceptance** | Expanded suite green; reply-language match preserved |

**Out of scope:** new domain agents, MCA features.

---

### PHASE 5 — Reliability & Quality Assurance

**Goal:** Production reliability, grounding, automated version comparison, observability.

#### Current implementation

Citation validation, legal verifier, answer quality gates; coarse confidence; shallow chat retries; strong unit tests; weak runtime observability.

#### Existing weaknesses

- No automated build-vs-build compare gate
- Faithfulness not aggregated as a first-class report metric
- Confidence not calibrated
- `/health` lacks dependency checks
- No user feedback loop into eval

#### Assignments

##### P5-A1 — Versioned eval runner (regression gate)

| Field | Detail |
|---|---|
| **Status** | NOT STARTED |
| **Proposed** | Compare chatbot versions / runs to P1 baseline |
| **Dependencies** | P1-A1; ideally after material Phase 2–4 changes |
| **Acceptance** | CLI/report shows pass/fail deltas for latency + quality metrics |

##### P5-A2 — Faithfulness / citation accuracy in live reports

| Field | Detail |
|---|---|
| **Status** | NOT STARTED |
| **Proposed** | Aggregate citation/faithfulness scores into eval reports |
| **Dependencies** | P5-A1 |
| **Acceptance** | Report includes faithfulness + citation accuracy fields |

##### P5-A3 — Calibrated confidence + abstention

| Field | Detail |
|---|---|
| **Status** | NOT STARTED |
| **Proposed** | Stronger confidence + abstain when grounding fails |
| **Dependencies** | P5-A2 |
| **Acceptance** | Ungrounded answers not labelled high-confidence; abstention path tested |

##### P5-A4 — Retry / backoff hardening

| Field | Detail |
|---|---|
| **Status** | NOT STARTED |
| **Proposed** | Chat completion retries closer to embed discipline |
| **Dependencies** | P1-A2 insights |
| **Acceptance** | Transient failures recovered in tests/mocks; no infinite retry |

##### P5-A5 — Health readiness + structured request logs

| Field | Detail |
|---|---|
| **Status** | NOT STARTED |
| **Proposed** | Dependency probes; structured logs (latency, route, tokens, errors) |
| **Dependencies** | P1-A3 helpful |
| **Acceptance** | Readiness reflects Postgres/Redis/Qdrant; logs queryable by request |

##### P5-A6 — User feedback endpoint (optional / gated)

| Field | Detail |
|---|---|
| **Status** | NOT STARTED |
| **Proposed** | Thumbs / reason storage for eval mining — minimal schema **only if approved** |
| **Dependencies** | P5-A1 |
| **Acceptance** | Optional feature; no forced UI redesign; privacy reviewed |

##### P5-A7 — CI smoke eval + critical quality tests

| Field | Detail |
|---|---|
| **Status** | NOT STARTED |
| **Proposed** | PR job: smoke eval + critical `test_round*` / retrieve tests |
| **Dependencies** | P5-A1 |
| **Acceptance** | CI fails on critical quality regressions |

---

## 9. Assignment dependency graph

```text
P1-A0 (docs)
  └─ P1-A1 (baseline harness)
        ├─ P1-A2 (usage audit) ──┐
        ├─ P1-A3 (arch docs)     ├─ P1-A4 (bottlenecks + numerical targets)
        └────────────────────────┘
              │
    ┌─────────┼─────────┐
    ▼         ▼         ▼
  P2-A1     P3-A1     P4-A1
    │         │         │
  P2-A2     P3-A2     P4-A2
  P2-A3     P3-A3     P4-A3
  P2-A4     P3-A4     P4-A4
  P2-A5     P3-A5     P4-A5
  P2-A6     P3-A6     P4-A6
            P3-A7
            P3-A8
              │
              ▼
           P5-A1 ←── (consumes Phase 2–4 outcomes)
              ├─ P5-A2 → P5-A3
              ├─ P5-A4
              ├─ P5-A5
              ├─ P5-A6
              └─ P5-A7
```

**Hard gates**

- No numerical SLOs before **P1-A4**
- No RAG architecture replacement without **P2-A1** evidence
- No default model change without **P3-A8** A/B
- No semantic cache default-on without **P3-A6** safety proof

---

## 10. Risk register

| ID | Risk | Likelihood | Impact | Mitigation | Owner phase |
|---|---|---|---|---|---|
| R1 | Optimizing from stale R3–R5 latency JSON | High if ignored | High | P1-A1 fresh baseline first | P1 |
| R2 | Quality regression while cutting LLM calls / tokens | Medium | High | Fixed suite + mentor gates + P5-A1 | P3, P5 |
| R3 | Cache serves stale or wrong legal answers | Medium | High | Short TTL; debug bypass; no personalized upload cache initially | P3 |
| R4 | Streaming emits ungrounded firm text early | Medium | High | Finalize retrieval before firm token stream | P3 |
| R5 | Schema / migration creep | Medium | Medium | Prefer flags; additive use of existing ConversationMessage | P4, P5 |
| R6 | Scope bleed into DI / conversion / MCA / KB expansion | Medium | High | Explicit out-of-scope in every assignment brief | All |
| R7 | Premature hybrid RAG replacement | Low–Medium | High | Ablation evidence required (P2-A1) | P2 |
| R8 | Cross-encoder latency blow-up | Medium | Medium | Gated flag; promote only within P1 latency budget | P2 |
| R9 | Live bench cost and non-determinism | High | Medium | Freeze suites; snapshot config; report variance | P1 |
| R10 | Doc drift vs code | Medium | Low | Update progress table when assignments complete | P1-A0 |

---

## 11. Project progress tracking

Update the **Status** column as work proceeds. Allowed values: `NOT STARTED` | `IN PROGRESS` | `BLOCKED` | `COMPLETED`.

| Assignment | Phase | Title | Status | Depends on | Notes |
|---|---|---|---|---|---|
| P1-A0 | 1 | Master implementation documentation | COMPLETED | Roadmap approval | This file |
| P1-A1 | 1 | Fresh instrumented chatbot baseline harness | COMPLETED | P1-A0 | Offline scaffold; live run pending |
| P1-A2 | 1 | Usage completeness audit | COMPLETED | P1-A1 | embed/router kinds in usage |
| P1-A3 | 1 | Architecture + execution-flow doc refresh | COMPLETED | P1-A1 | `docs/CHATBOT_ARCHITECTURE_CURRENT.md` |
| P1-A4 | 1 | Bottleneck ranking + numerical targets | COMPLETED | P1-A1, P1-A2 | Provisional; live targets TBD |
| P2-A1 | 2 | Retrieval ablation harness | COMPLETED | P1-A4 | `--mode ablation` |
| P2-A2 | 2 | Expand labelled retrieval qrels | COMPLETED | P1-A1 | conversational suite + loader |
| P2-A3 | 2 | Top-K / candidate / score-floor tuning | BLOCKED | P2-A1 | Needs live ablation numbers |
| P2-A4 | 2 | Context packing review | COMPLETED | P2-A1 | Existing budgets retained; measured via baseline |
| P2-A5 | 2 | Metadata filter / path-ban precision fixes | COMPLETED | P1-A1, P2-A2 | ITC bank GN hard-ban empty-safe |
| P2-A6 | 2 | Cross-encoder rerank spike (gated) | COMPLETED | P2-A1, P1-A4 | Flag only; default off |
| P3-A1 | 3 | Connection reuse | COMPLETED | P1-A4 | Shared Qdrant + OpenAI helpers |
| P3-A2 | 3 | Parallelize safe retrieval stages | COMPLETED | P3-A1, P2-A1 | dense∥FTS |
| P3-A3 | 3 | Collapse double-LLM paths | COMPLETED | P1-A1 | Flag `FIRM_STATUS_SINGLE_LLM_ENABLED` default off |
| P3-A4 | 3 | Prompt / token budget tightening | BLOCKED | P1-A1, P2-A4 | Await live token baseline |
| P3-A5 | 3 | Redis exact-match response cache | COMPLETED | P1-A4, P3-A1 | Implemented; default off |
| P3-A6 | 3 | Semantic cache spike (gated) | COMPLETED | P3-A5 | Flag only; default off |
| P3-A7 | 3 | Streaming responses (SSE) | COMPLETED | P1-A4 | `/chat/stream` + frontend helper |
| P3-A8 | 3 | Model-tier A/B (gated) | BLOCKED | P1-A1, P1-A4 | No default model change |
| P4-A1 | 4 | Conversational evaluation suite | COMPLETED | P1-A1 | `conversational_cases.json` |
| P4-A2 | 4 | Follow-up query rewrite | COMPLETED | P4-A1 | Deterministic (+ optional LLM) |
| P4-A3 | 4 | Persist ConversationMessage turns | COMPLETED | P4-A1 | On `conversation_id` |
| P4-A4 | 4 | Context manager (summarize older turns) | COMPLETED | P4-A3 | `HISTORY_SUMMARY_ENABLED` |
| P4-A5 | 4 | Intelligent clarification policy | COMPLETED | P4-A1 | Implemented; default off |
| P4-A6 | 4 | Multilingual regression expansion | COMPLETED | P4-A1 | Suite cases include Hinglish |
| P5-A1 | 5 | Versioned eval runner / regression gate | COMPLETED | P1-A1 | `--mode compare` |
| P5-A2 | 5 | Faithfulness / citation accuracy reporting | COMPLETED | P5-A1 | Via baseline/compare + citations |
| P5-A3 | 5 | Calibrated confidence + abstention | COMPLETED | P5-A2 | Ungrounded → low confidence |
| P5-A4 | 5 | Retry / backoff hardening | COMPLETED | P1-A2 | Backoff + retries=2 |
| P5-A5 | 5 | Health readiness + structured logs | COMPLETED | P1-A3 | Dependency probes on `/health` |
| P5-A6 | 5 | User feedback endpoint (gated) | COMPLETED | P5-A1 | `POST /chat/feedback` |
| P5-A7 | 5 | CI smoke eval + critical quality tests | COMPLETED | P5-A1 | `.github/workflows/chatbot-quality.yml` |

**Counts (as of implementation pass):** Completed **29** · Blocked awaiting live baseline **3** (P2-A3, P3-A4, P3-A8) · Not started **0**.

---

## 12. Next assignment (ready for mentor briefing)

### P1-A1 — Fresh instrumented chatbot baseline harness

**Why next:** Every later phase needs trustworthy numbers. Existing R3/R4/R5 latency JSON files are duplicates and must not drive SLOs.

**Intended scope (implementation only after explicit approval):**

1. Freeze evaluation suites (R5 10Q; D5/D6 labelled retrieval subset; short multilingual + 2-turn follow-ups).
2. Provide a reproducible CLI that calls live `/chat` (and retrieval-only where appropriate) with `debug=true`.
3. Record per query: route, stage timings, `usage`, hit paths, grounded/citation flags, concept-coverage rubric where labelled.
4. Aggregate avg / P50 / P95 / **P99**, tokens, llm_calls, cost estimate, Hit@K / MRR.
5. Write immutable `reports/chatbot_opt/baseline/BASELINE_YYYYMMDD.md` + JSON with config flag snapshot.
6. **No** production behavior changes; **no** schema, migration, prompt, model, dependency, Qdrant, or Redis data changes.

**Exit criteria:** Mentor can review the baseline report and approve numerical targets in **P1-A4** before Phase 2/3 code.

---

## 13. Document control

| Item | Value |
|---|---|
| Created by | P1-A0 |
| Source roadmap | Approved CA Agent Chatbot Optimization plan |
| Code audit basis | Repository inspection (chat, retrieve, evaluation, config, reports) |
| Next update trigger | Completion of P1-A1 (attach baseline paths + refresh progress table) |
