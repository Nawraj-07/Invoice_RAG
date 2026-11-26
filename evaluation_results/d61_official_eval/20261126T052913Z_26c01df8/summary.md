# CA_AGENT Evaluation Report — 20261126T052913Z_26c01df8

- **Timestamp:** 2026-11-26T05:29:33.815236+00:00
- **Mode:** full
- **Dataset version:** d5_v1
- **Config:** `{"domain": null, "category": "retrieval", "live_answers": false, "live_retrieval": true, "domain_intelligence_enabled": true, "limit": null}`

## Totals

| Total | Passed | Failed | Skipped |
|---:|---:|---:|---:|
| 4 | 3 | 0 | 1 |

## Key metrics

- Domain accuracy: **None**
- Topic accuracy: **None**
- Calculation pass rate: **None**
- Retrieval labelled n: **3**
- Retrieval Hit@3 avg: **1.0**
- Retrieval MRR avg: **1.0**
- Latency (ms): `{'avg': 5832.01, 'median': 5857.08, 'p95': 6057.9, 'n': 3}`

## By category

- **retrieval**: total=4 passed=3 failed=0 skipped=1 pass_rate=1.0

## By domain (resolver)


## Failures (sample)

_None_

## Limitations

- Answer rubric is deterministic concept-coverage heuristic — not expert legal ground truth.
- Retrieval labels are weak path-substrates from A20 where present; else unlabelled.
- Embedding token costs are not included in usage.estimated_cost_usd.
- Legal expected_answer_points are concept tags; expert_review_required where noted.
- Live answer evaluation skipped (use --live-answers).
