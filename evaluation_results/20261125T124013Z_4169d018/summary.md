# CA_AGENT Evaluation Report — 20261125T124013Z_4169d018

- **Timestamp:** 2026-11-25T12:40:13.216949+00:00
- **Mode:** smoke
- **Dataset version:** d5_v1
- **Config:** `{"domain": null, "category": null, "live_answers": false, "live_retrieval": false, "domain_intelligence_enabled": true, "limit": null}`

## Totals

| Total | Passed | Failed | Skipped |
|---:|---:|---:|---:|
| 34 | 34 | 0 | 0 |

## Key metrics

- Domain accuracy: **1.0**
- Topic accuracy: **1.0**
- Calculation pass rate: **1.0**
- Retrieval labelled n: **0**
- Retrieval Hit@3 avg: **None**
- Retrieval MRR avg: **None**
- Latency (ms): `{'avg': 2.73, 'median': 2.36, 'p95': 3.99, 'n': 34}`

## By category

- **calculation**: total=14 passed=14 failed=0 skipped=0 pass_rate=1.0
- **resolver**: total=20 passed=20 failed=0 skipped=0 pass_rate=1.0

## By domain (resolver)

- **accounting**: total=8 passed=8 failed=0
- **audit**: total=2 passed=2 failed=0
- **company_law**: total=1 passed=1 failed=0
- **gst**: total=1 passed=1 failed=0
- **income_tax**: total=2 passed=2 failed=0
- **none**: total=6 passed=6 failed=0

## Failures (sample)

_None_

## Limitations

- Answer rubric is deterministic concept-coverage heuristic — not expert legal ground truth.
- Retrieval labels are weak path-substrates from A20 where present; else unlabelled.
- Embedding token costs are not included in usage.estimated_cost_usd.
- Legal expected_answer_points are concept tags; expert_review_required where noted.
- Live answer evaluation skipped (use --live-answers).
- Live retrieval evaluation skipped (use --live-retrieval).
