# CA_AGENT Evaluation Report — 20261125T124228Z_ba7f1082

- **Timestamp:** 2026-11-25T12:42:29.821335+00:00
- **Mode:** full
- **Dataset version:** d5_v1
- **Config:** `{"domain": null, "category": null, "live_answers": false, "live_retrieval": false, "domain_intelligence_enabled": true, "limit": null}`

## Totals

| Total | Passed | Failed | Skipped |
|---:|---:|---:|---:|
| 251 | 237 | 10 | 4 |

## Key metrics

- Domain accuracy: **0.9455**
- Topic accuracy: **0.9091**
- Calculation pass rate: **1.0**
- Retrieval labelled n: **0**
- Retrieval Hit@3 avg: **None**
- Retrieval MRR avg: **None**
- Latency (ms): `{'avg': 4.01, 'median': 4.11, 'p95': 6.28, 'n': 137}`

## By category

- **baseline_compare**: total=110 passed=110 failed=0 skipped=0 pass_rate=1.0
- **calculation**: total=14 passed=14 failed=0 skipped=0 pass_rate=1.0
- **resolver**: total=123 passed=113 failed=10 skipped=0 pass_rate=0.9187
- **retrieval**: total=4 passed=0 failed=0 skipped=4 pass_rate=None

## By domain (resolver)

- **accounting**: total=18 passed=17 failed=1
- **audit**: total=22 passed=22 failed=0
- **company_law**: total=17 passed=13 failed=4
- **gst**: total=33 passed=29 failed=4
- **income_tax**: total=23 passed=22 failed=1
- **none**: total=10 passed=10 failed=0

## Failures (sample)

- `d2_cl_eval_first_auditor_hi_02` [resolver] ['domain expected=company_law got=None', 'topic expected=first_auditor got=None']
- `d2_cl_eval_fs_07` [resolver] ['domain expected=company_law got=accounting', 'topic expected=financial_statements_cl got=financial_statements_ac']
- `d2_gst_eval_gstr9c_12` [resolver] ['topic expected=gstr9c got=None']
- `d2_it_eval_44ada_04` [resolver] ['topic expected=s44ada got=None']
- `d5_gst_06` [resolver] ['domain expected=gst got=None', 'topic expected=gstr3b got=None']
- `d5_gst_07` [resolver] ['domain expected=gst got=None', 'topic expected=e_invoicing got=None']
- `d5_gst_09` [resolver] ['topic expected=gstr9 got=None']
- `d5_cl_07` [resolver] ['topic expected=s139_6 got=first_auditor']
- `d5_cl_08` [resolver] ['domain expected=company_law got=None', 'topic expected=financial_statements_cl got=None']
- `d5_ac_08` [resolver] ['domain expected=accounting got=audit', 'topic expected=pnl_concepts got=expense_discrepancy']

## Limitations

- Answer rubric is deterministic concept-coverage heuristic — not expert legal ground truth.
- Retrieval labels are weak path-substrates from A20 where present; else unlabelled.
- Embedding token costs are not included in usage.estimated_cost_usd.
- Legal expected_answer_points are concept tags; expert_review_required where noted.
- Live answer evaluation skipped (use --live-answers).
- Live retrieval evaluation skipped (use --live-retrieval).
