# CA_AGENT Evaluation Report — 20261125T130635Z_a45e29ba

- **Timestamp:** 2026-11-25T13:07:00.451205+00:00
- **Mode:** full
- **Dataset version:** d5_v1
- **Config:** `{"domain": null, "category": "retrieval", "live_answers": false, "live_retrieval": true, "domain_intelligence_enabled": true, "limit": null}`

## Totals

| Total | Passed | Failed | Skipped |
|---:|---:|---:|---:|
| 4 | 0 | 0 | 4 |

## Key metrics

- Domain accuracy: **None**
- Topic accuracy: **None**
- Calculation pass rate: **None**
- Retrieval labelled n: **0**
- Retrieval Hit@3 avg: **None**
- Retrieval MRR avg: **None**
- Latency (ms): `{'avg': None, 'median': None, 'p95': None, 'n': 0}`

## By category

- **retrieval**: total=4 passed=0 failed=0 skipped=4 pass_rate=None

## By domain (resolver)


## Failures (sample)

_None_

## Limitations

- Answer rubric is deterministic concept-coverage heuristic — not expert legal ground truth.
- Retrieval labels are weak path-substrates from A20 where present; else unlabelled.
- Embedding token costs are not included in usage.estimated_cost_usd.
- Legal expected_answer_points are concept tags; expert_review_required where noted.
- Live answer evaluation skipped (use --live-answers).
