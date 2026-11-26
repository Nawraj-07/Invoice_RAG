# A20 Remediation Log

Read-only audit completed first. Code changes below are safe (no D:\data mutation, no re-embed, no collection rebuild, no OCR, no Docker volume destroy).

## Issues found

| ID | Severity | Issue | Root cause | Fixed? |
|----|----------|-------|------------|--------|
| R1 | Critical | Named firm PDFs (246MD, engagement letter, Media Interactions) routed to `web_search` / `writing` / `general_knowledge`, skipping retrieval | Router heuristics under-matched corpus names; `circular`/`draft` keywords hijacked route; stale uvicorn worker served old code during first eval | Yes — expanded `_FIRM_RE` / `_NAMED_CORPUS_RE`; named corpus beats web unless live-web intent; restarted API |
| R2 | Critical | Soft firm refusals returned `grounded=true` with sources (WhatsApp notes, fake §999ZZZ) | Insufficient-answer detector required exact canned phrases | Yes — soft denial + firm-scope detection; clears sources |
| R3 | Critical | Hybrid path forced `grounded=false` even when firm evidence answered | Orchestrator always cleared grounded when web was not configured | Yes — preserve firm `grounded` |
| R4 | High | Multi-add `12500 + 8750 + 3200` answered incorrectly via LLM (23450/24050) | Deterministic calc only handled binary ops | Yes — `_sum_chain` for 3+ terms |
| R5 | High | First 110-question eval understated retrieval quality (many 0-hit dry-runs) | Orphan uvicorn multiprocessing worker on :8001 served stale router | Yes — killed orphan worker; restarted single uvicorn without reload |
| R6 | Medium | UI can show “Grounded in firm docs” on refusals | Same as R2 | Yes (backend flag) |
| R7 | Medium | General-knowledge answers for firm asks that keyword-matched expected text (false PASS) | Misrouting (R1) + keyword scorer | Partially — routing fixed; re-eval required |
| L1 | Limitation | 7 PDFs `needs_ocr` (incl. some CIC material) | Policy forbids OCR this phase | Not fixed — needs approval |
| L2 | Limitation | 209 unregistered allowlisted PDFs are content-hash duplicates | Ingest dedupe by design | Not fixed — intentional |
| L3 | Limitation | 319 excluded (deny/zip/oversized/etc.), 43 unsupported (json/non-PDF) | Ingestion policy | Not fixed — needs approval to expand |
| L4 | Limitation | Live web search not configured | No Tavily key / provider | Documented |
| L5 | Limitation | Domain tags are path heuristics, not topic classifiers | Inventory design | Documented |
| L6 | Limitation | No Ind AS/IFRS/Companies Act standalone titles by path keyword | Corpus composition | Documented |
| R8 | High | Short Hinglish `Hans invoice ka total…` routed conversational/general | Firm regex required `hans sumitron` / `invoice mein` only | Yes — `hans invoice`, `invoice ka`, `in our files` |
| R9 | Critical | Model asserted “no Ind AS 116 in our files” from unrelated hits with `grounded=true` | Soft refusal detector missed absence claims | Yes — absence + provided-files detection; firmer firm prompt |

## Code changes

- `backend/app/chat/router.py` — firm / named-corpus routing priority
- `backend/app/chat/answer.py` — soft insufficient detection
- `backend/app/chat/orchestrate.py` — preserve firm grounded on hybrid/web-unavailable
- `backend/app/chat/calc.py` — multi-term sum chain
- Tests: `test_router.py`, `test_answer.py`, `test_calc.py`

## Regression evidence

- `pytest backend/tests/test_router.py backend/tests/test_calc.py backend/tests/test_answer.py` — pass after remediations
- Broader suite re-run as part of A20 close-out

## Operations note

Port **8001** retained. A stuck orphan multiprocessing child briefly made the API look healthy while serving stale code; process was terminated and a single non-reload uvicorn was started. Do not treat a healthy `/health` alone as proof the latest router is loaded — spot-check a named-PDF dry-run route.
