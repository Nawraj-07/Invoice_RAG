# Conversation Intelligence — Offline Audit

**Date:** 2026-12-01  
**Scope:** Conversation memory, follow-up rewrite, ownership/access, token budget  
**Constraints honored:** No live OpenAI calls; no prompt/model/schema/Qdrant/ingest/DI changes; no fixes implemented  

**Offline runner:** `backend/scripts/_audit_conversation_intelligence_offline.py`  
**Related unit tests:** 14 passed (`test_chatbot_opt`, `test_tokens`, `test_multiturn_labels`, follow-up routing slices)

---

## 1. Current conversation-memory flow

```
Client POST /chat
  ├─ history[] (optional client turns)
  └─ conversation_id (optional UUID)
        │
        ▼
main.py (firm path)
  if conversation_id:
      load_persisted_history(session, conversation_id)   # by id only
      history = merge_history(client, server)            # longer list wins
        │
        ▼
orchestrate.answer_question
  hist = summarize_history_if_needed(normalize_history(history))
  route / translate / domain…
  if FOLLOWUP_REWRITE_ENABLED:
      embed_query = rewrite_followup_for_retrieval(q, hist)
  retrieve → answer
        │
        ▼
main.py
  if conversation_id:
      persist_turn(user) + persist_turn(assistant)       # INSERT, no owner check
```

| Layer | File | Role |
|-------|------|------|
| HTTP merge/persist | `backend/app/main.py` | Firm `/chat` loads/merges/persists when `conversation_id` set |
| Orchestration | `backend/app/chat/orchestrate.py` | Normalize → optional summarize → follow-up rewrite for retrieval |
| Follow-up | `backend/app/chat/followup.py` | Heuristic `looks_like_followup` + deterministic join; optional LLM rewrite |
| Memory | `backend/app/chat/memory.py` | `persist_turn`, `load_persisted_history`, `merge_history`, `summarize_history_if_needed` |
| Token budget | `backend/app/chat/tokens.py` | `normalize_history` trims by turns + token budget |
| Models | `backend/app/models/conversation.py` | `Conversation.user_id`; `ConversationMessage` keyed by `conversation_id` only |
| Ownership (DI only) | `backend/app/document_intelligence/access.py` | `require_conversation_access` — **not** called on firm chat path |

---

## 2. Existing functionality that works

| Scenario | Status | Evidence |
|----------|--------|----------|
| Follow-up references prior question | Pass | Deterministic rewrite: `{last_user} — follow-up: {q}` |
| Long unrelated question does not rewrite | Pass | `looks_like_followup` false when long / no pronouns |
| Hindi → English follow-up | Pass | Prior Hindi user turn joined into rewrite |
| English → Hinglish follow-up | Pass | Hinglish follow-up joined to prior EN/hinglish user turn |
| Multiple consecutive follow-ups | Pass (partial) | Uses **last** prior user turn only (by design) |
| Token budget trim | Pass | `normalize_history` shrinks over-budget history |
| Missing `conversation_id` | Pass | Server load/persist skipped; client history only |
| DI conversation list/rename ownership | Pass | `require_conversation_access` / `user_id` filter |
| Multilingual eval cases exist | Pass | `conversational_cases.json` (6 cases, hinglish/multilingual tags) |
| Unit coverage of rewrite/merge/summarize-noop | Pass | `tests/test_chatbot_opt.py` |

---

## 3. Missing or failing scenarios

| Scenario | Result | Notes |
|----------|--------|-------|
| Short unrelated topic change | **Gap** | e.g. `"Show EMI formula steps"` with GST history → classified follow-up (`≤8` words) |
| Multi-turn “use full chain” | **Gap** | Only last user turn in rewrite; earlier turns ignored for retrieval query |
| History over budget → LLM summarize | **Design dead path** | `orchestrate` calls `normalize_history` first (via summarize’s own normalize, and double-normalize), so budget is already met → summarize rarely runs |
| Invalid / unknown `conversation_id` | **Soft** | Load returns `[]`; persist may fail FK or create orphan messages depending on DB constraints — no explicit 404 on firm path |
| Cross-user / cross-conversation access | **Fail (security)** | See §4 |
| Duplicate / retried requests | **Gap** | `persist_turn` always INSERTs; no idempotency key |
| Server vs client history compatibility | **Risky** | `merge_history` prefers **longer** list, not authenticated/server-of-record; longer foreign server history can override short client history |
| Firm-chat IDOR automated test | **Missing** | No test asserting ownership on `/chat` memory |
| Live multilingual answer quality | **Blocked** | OpenAI credits exhausted; offline rewrite only |

---

## 4. Security concerns

**Critical — firm `/chat` IDOR on conversation messages**

1. `Conversation` has `user_id`, but firm path never calls `require_conversation_access`.
2. `load_persisted_history` filters only by `conversation_id`.
3. `persist_turn` writes only by `conversation_id`.
4. When `AUTH_REQUIRED=false` and no uploads, `/chat` may run **without** resolving a user at all — possession of a UUID is enough to read/append memory.
5. Even with auth enabled for uploads, firm memory path still does not bind `auth_user.id` to `Conversation.user_id`.

**Implication:** Knowledge of (or guessing/leaking) a `conversation_id` can leak prior Q&A into another client’s retrieval/answer context via `merge_history`, and can append attacker messages into the victim conversation.

**Secondary**

- Merge-by-length can inject longer unauthorized server history over a short client history.
- No rate/idempotency guard on persist → history pollution / storage growth under retry storms.
- DI routes are correctly gated; asymmetry increases risk of “we thought chat was protected because DI is.”

---

## 5. Offline test results

### Audit script (`_audit_conversation_intelligence_offline.py`)

- **20 checks executed** (mocked; `FOLLOWUP_REWRITE_LLM_ENABLED=False`)
- Documented gaps (still `ok: true` as “behavior observed”):
  - short topic-change false positive
  - summarize effectively dead after normalize
  - merge can inject longer server history
  - persist/load without owner filter
  - firm chat missing `require_conversation_access`
  - non-idempotent persist
  - no firm-chat IDOR test

### Existing pytest (no live OpenAI)

```
14 passed in ~5s
```

Covered: deterministic follow-up rewrite, merge prefers longer client, summarize noop when short, tokens/multiturn labels, related routing.

**Not covered offline:** unauthorized cross-user `/chat` memory load/persist, invalid conversation FK behavior, duplicate persist under retry.

---

## 6. Prioritized improvements

| Prio | Item | Why |
|------|------|-----|
| **P0** | Gate firm `/chat` load+persist with ownership (`require_conversation_access` or equivalent) when `conversation_id` present | Stops IDOR; possession of UUID ≠ ownership |
| **P0** | Pass authenticated `user_id` into `load_persisted_history` / `persist_turn`; refuse or ignore foreign conversations | Defense in depth at memory layer |
| **P0** | Add offline IDOR tests: user A cannot load/persist user B’s `conversation_id` | Prevents regression |
| **P1** | Tighten `looks_like_followup` (short topic-change false positives) | Stops wrong retrieval context on subject change |
| **P1** | Fix summarize vs normalize ordering (summarize before hard trim, or summarize on pre-normalize hist) | Restores intended token-budget intelligence |
| **P1** | Idempotent persist (request/hash key or dedupe recent identical user turn) | Duplicate/retry safety |
| **P2** | Safer merge policy (prefer owned server history only after auth; don’t let foreign longer history win) | Client/server compatibility |
| **P2** | Explicit 404/403 for missing/foreign `conversation_id` on firm path | Clearer security semantics |
| **P2** | Expand conversational suite + offline rewrite assertions for HI↔EN / multi-follow-up | Eval depth without OpenAI |
| **P3** | Optional: include last N user turns (not only last 1) in deterministic rewrite | Multi-follow-up quality |

---

## 7. Exact files that would need changes

| File | Likely change |
|------|----------------|
| `backend/app/main.py` | Auth + `require_conversation_access` before load/persist on firm path |
| `backend/app/chat/memory.py` | Owner-aware load/persist; optional idempotency; safer merge |
| `backend/app/chat/followup.py` | Heuristic false-positive reduction (no prompt/model change required) |
| `backend/app/chat/orchestrate.py` | Summarize/normalize order so summarization can fire |
| `backend/app/document_intelligence/access.py` | Reuse existing gate (call sites only; logic may stay) |
| `backend/tests/test_chatbot_opt.py` and/or new `test_conversation_access_chat.py` | IDOR, merge, false-positive, budget/summarize tests |
| `backend/app/evaluation/datasets/conversational_cases.json` | Extra offline-evaluable cases if desired |
| `backend/scripts/_audit_conversation_intelligence_offline.py` | Keep as regression smoke (optional) |

**Out of scope for fixes (per assignment):** prompts, models, DB migrations, Qdrant, full ingest, PDF/DI pipelines.

---

## Approval gate

No fixes have been implemented. Awaiting approval before applying P0–P1 changes.
