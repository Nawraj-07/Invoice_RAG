# CA_AGENT — D3 Domain & Topic Resolver Report

**Date:** 2026-11-25  
**Scope:** Deterministic domain/topic resolver over D2 packs  
**Not in scope:** RAG / answer-template / checklist pipeline wiring (D4)

---

## 1. Files created

| Path |
|---|
| `backend/app/domain_intelligence/resolution.py` |
| `backend/app/domain_intelligence/resolver.py` |
| `backend/tests/test_domain_resolver.py` |
| `reports/D3_DOMAIN_TOPIC_RESOLVER.md` |

## 2. Files modified

| Path | Change |
|---|---|
| `backend/app/domain_intelligence/__init__.py` | Export resolver models/helpers |
| `backend/app/core/config.py` | `DOMAIN_RESOLVER_*` weights and thresholds |

**Not modified:** chat orchestrate, route classifier logic, retrieve, answer generation, calc formulas, Docker, Qdrant, Postgres, `D:\data`, API response contracts.

## 3. Resolver architecture

```text
DomainRegistry (D2)
        │
        ▼
DomainTopicResolver.resolve(question, history?)
        │
        ├─ detect_language (existing)
        ├─ score all enabled pack topics (aliases / refs / keywords / search terms)
        ├─ optional follow-up boost from prior user turn
        └─ DomainResolution (status, primary match, alternatives)
```

- Reuses D2 `DomainRegistry` / `load_pack` — no second registry.
- Independently callable via `resolve_domain_topic(...)`.
- Route classifier remains authoritative for operation selection.

## 4. Domain matching methodology

1. Score every **enabled** topic in every **enabled** pack.
2. Aggregate best topic score per domain.
3. If top two **domains** are within `DOMAIN_RESOLVER_AMBIGUITY_MARGIN` and both clear the domain floor → `ambiguous` (candidates kept).
4. Else take the top domain. Domain tags used for a small boost only when distinctive (multi-word / long); bare ids like `audit` are not used as soft domain hits (avoids colliding with “tax audit”).

## 5. Topic matching methodology (priority signals)

| Priority | Signal | Default weight |
|---|---|---|
| 1 | Exact topic alias (multi-word bonus) | 40 + length/phrase bonus |
| 2 | Legal reference cues (section/rule/form codes) | 35 |
| 3 | Topic keywords | 12 |
| 4 | Retrieval `search_terms` (multi-word preferred; generic tokens skipped) | 8 |
| 5 | Distinctive domain-tag boost (only if topic already scored) | 5 |
| + | Multi-signal bonus (alias + ref/keyword) | 10 |

Generic vocabulary (`audit`, `tax`, `invoice`, …) is filtered from legal-cue / search-fragment matching. Alias hits are not double-counted as legal references.

## 6. Confidence and ambiguity handling

- `confidence = clamp(score / DOMAIN_RESOLVER_CONFIDENCE_SCALE, 0, 1)` — **heuristic, not a calibrated probability**.
- Statuses: `resolved` | `domain_only` | `ambiguous` | `unknown` | `disabled`.
- Topic floor (`TOPIC_MIN_SCORE`) vs domain floor (`DOMAIN_MIN_SCORE`).
- Within-domain near-ties → `domain_only` with topic candidates; a clear alias winner is allowed to resolve.
- Cross-domain near-ties → `ambiguous` with `alternative_domains`.
- No forced pick from a single broad keyword.

## 7. Hinglish handling

- Uses pack aliases/keywords (e.g. `itc`, `tax audit`, `first auditor`, `bank reconciliation`).
- No hardcoded Hinglish dictionary in the resolver.
- Original question preserved; `detect_language` only labels `query_language`.
- Existing response-language behaviour unchanged.

## 8. Conversation-context behaviour

- Uses the same `history: list[dict]` shape as the route classifier.
- Short follow-ups matching patterns like “what about…” get a **follow-up boost** toward the prior user turn’s top topic.
- Explicit new subjects (e.g. tax audit after ITC) outscore the boost and switch domain/topic.
- No new server-side conversation memory.

## 9. Example resolver outputs (≥15)

Conceptual combined view (route from existing classifier; domain/topic from resolver):

| # | Question | route | status | domain | topic | conf |
|---|---|---|---|---|---|---|
| 1 | Can we claim ITC if the supplier has not filed GSTR-1? | professional | resolved | gst | itc | 0.58 |
| 2 | When should the first statutory auditor be appointed? | professional | resolved | company_law | first_auditor | 0.74 |
| 3 | Explain audit assertions related to completeness. | professional | resolved | audit | audit_assertions | 0.62 |
| 4 | Calculate depreciation using the straight-line method. | **calculation** | resolved | accounting | depreciation | 0.45 |
| 5 | What is the applicability of tax audit under Section 44AB? | professional | resolved | income_tax | tax_audit | 1.00 |
| 6 | Mandatory fields on a GST tax invoice under Rule 46 | professional | resolved | gst | tax_invoice | 1.00 |
| 7 | What should I check before filing GSTR-1? | professional | resolved | gst | gstr1 | 0.42 |
| 8 | TDS compliance checks for a professional firm | professional | resolved | income_tax | tds | 0.40 |
| 9 | What is sufficient appropriate audit evidence? | professional | resolved | audit | audit_evidence | 0.70 |
| 10 | How do you review a bank reconciliation statement? | general_knowledge | resolved | audit | brs | 1.00 |
| 11 | Board meeting notice and quorum compliance | professional | resolved | company_law | board_meetings | 1.00 |
| 12 | Define working capital | professional | resolved | accounting | working_capital | 1.00 |
| 13 | ITC claim kar sakte hain kya? | professional | resolved | gst | itc | 0.40 |
| 14 | Tax audit kab applicable hota hai? | professional | resolved | income_tax | tax_audit | 0.49 |
| 15 | First auditor appoint karne ki time limit kya hai? | professional | resolved | company_law | first_auditor | 0.69 |
| 16 | hello | conversational | **unknown** | — | — | 0.00 |
| 17 | Audit of GST ITC claims (cross-domain) | professional | resolved* | gst | itc | 0.53 |

\*Strong ITC alias currently dominates weaker audit-only signals; secondary domain candidates may be sparse. Cross-domain near-ties still return `ambiguous` when scores are within margin.

Topic id note: D2 pack uses `first_auditor` (not `first_statutory_auditor`).

## 10. Unit test results

```text
backend/tests/test_domain_resolver.py  — 13 passed
backend/tests/test_domain_packs.py     — included in regression below
```

Coverage: five domains, topic matrix, aliases, Hinglish, ambiguity, unknown/greetings, disabled packs, route parity, calculation+domain coexistence, follow-up / subject change.

**Do not claim 100% real-world accuracy** — suite validates configured pack signals and deterministic policy.

## 11. Existing A20 / application regression

Ran (mocked LLM where applicable):

```text
test_domain_packs + test_domain_resolver + test_router + test_language +
test_calc + test_round1/3/4/5_quality + test_answer_quality_r3 + test_orchestrate
→ 116 passed, 0 failed
```

No new failures introduced by D3. Chat modules do not import the resolver yet.

## 12. Known limitations

1. Deterministic alias/keyword scoring — no LLM classifier; rare phrasings may miss.
2. Cross-domain questions with one strong alias may resolve to that topic rather than `ambiguous`.
3. Confidence is not calibrated probability.
4. Follow-up boost is heuristic (short / “what about” patterns only).
5. Hinglish depends on English aliases/keywords present in packs.
6. Resolver is **not** yet wired into retrieve/answer (D4).

## 13. Confirmation — routes & answer generation unchanged

- No imports of `domain_intelligence` under `app/chat/`.
- `classify_query` behaviour preserved (parity tests + full router suite green).
- Calculation formulas, retrieval, prompts, Qdrant, DB, Docker untouched.

## 14. Proposed D4 integration points (do not implement in D3)

1. After `classify_query` in `orchestrate`, call `resolve_domain_topic(question, history=…)`.
2. Attach `domain_id` / `topic_id` to internal orchestration context (optional API metadata later — avoid breaking contracts).
3. Pass topic `retrieval_hints` into retrieve/rerank only when route is professional / firm / hybrid.
4. Inject checklist + answer_template for the resolved topic into answer generation.
5. Keep route authoritative: never remap `calculation` → `professional` because a domain matched.

---

## Python usage examples

```python
from app.domain_intelligence import resolve_domain_topic, DomainTopicResolver
from app.domain_intelligence.registry import DomainRegistry

# Resolve domain + topic
result = resolve_domain_topic(
    "Can we claim ITC if the supplier has not filed GSTR-1?"
)
assert result.domain_id == "gst"
assert result.topic_id == "itc"
assert result.resolution_status == "resolved"

# Topic-only view after domain is known
resolver = DomainTopicResolver(registry=DomainRegistry())
resolver._registry.reload()
r2 = resolver.resolve("Explain audit assertions related to completeness.")
print(r2.domain_id, r2.topic_id, r2.matched_aliases)

# Ambiguous / cross-domain — inspect candidates
amb = resolve_domain_topic(
    "Income-tax treatment of GST ITC accounting entries and audit implications"
)
print(amb.resolution_status, amb.alternative_domains)

# Unknown
unk = resolve_domain_topic("hello")
assert unk.resolution_status == "unknown"

# Secondary candidates on a resolved hit
hit = resolve_domain_topic("What is the applicability of tax audit under Section 44AB?")
for c in hit.alternative_domains:
    print(c.domain_id, c.topic_id, c.score)
```

**D3 complete. Stop here — do not proceed to D4.**
