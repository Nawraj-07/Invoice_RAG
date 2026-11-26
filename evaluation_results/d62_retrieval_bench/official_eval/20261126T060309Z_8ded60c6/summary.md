# CA_AGENT Evaluation Report — 20261126T060309Z_8ded60c6

- **Timestamp:** 2026-11-26T06:04:55.868482+00:00
- **Mode:** full
- **Dataset version:** d5_v1
- **Config:** `{"domain": null, "category": "retrieval", "live_answers": false, "live_retrieval": true, "domain_intelligence_enabled": true, "limit": null}`

## Totals

| Total | Passed | Failed | Skipped |
|---:|---:|---:|---:|
| 43 | 19 | 0 | 24 |

## Key metrics

- Domain accuracy: **None**
- Topic accuracy: **None**
- Calculation pass rate: **None**
- Retrieval labelled n: **16**
- Retrieval Hit@3 avg: **1.0**
- Retrieval MRR avg: **0.9688**
- Latency (ms): `{'avg': 5432.62, 'median': 5086.6, 'p95': 8892.17, 'n': 19}`

## By category

- **resolver**: total=3 passed=3 failed=0 skipped=0 pass_rate=1.0
- **retrieval**: total=40 passed=16 failed=0 skipped=24 pass_rate=1.0

## By domain (resolver)

- **accounting**: total=3 passed=3 failed=0

## Failures (sample)

_None_

## Limitations

- Answer rubric is deterministic concept-coverage heuristic — not expert legal ground truth.
- Retrieval labels are weak path-substrates from A20 where present; else unlabelled.
- Embedding token costs are not included in usage.estimated_cost_usd.
- Legal expected_answer_points are concept tags; expert_review_required where noted.
- Live answer evaluation skipped (use --live-answers).
