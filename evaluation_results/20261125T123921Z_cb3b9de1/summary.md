# CA_AGENT Evaluation Report — 20261125T123921Z_cb3b9de1

- **Timestamp:** 2026-11-25T12:39:22.287030+00:00
- **Mode:** full
- **Dataset version:** d5_v1
- **Config:** `{"domain": null, "category": null, "live_answers": false, "live_retrieval": false, "domain_intelligence_enabled": true, "limit": null}`

## Totals

| Total | Passed | Failed | Skipped |
|---:|---:|---:|---:|
| 251 | 229 | 18 | 4 |

## Key metrics

- Domain accuracy: **0.9273**
- Topic accuracy: **0.8636**
- Calculation pass rate: **0.9412**
- Retrieval labelled n: **0**
- Retrieval Hit@3 avg: **None**
- Retrieval MRR avg: **None**
- Latency (ms): `{'avg': 3.49, 'median': 3.23, 'p95': 6.31, 'n': 137}`

## By category

- **baseline_compare**: total=110 passed=110 failed=0 skipped=0 pass_rate=1.0
- **calculation**: total=17 passed=16 failed=1 skipped=0 pass_rate=0.9412
- **resolver**: total=120 passed=103 failed=17 skipped=0 pass_rate=0.8583
- **retrieval**: total=4 passed=0 failed=0 skipped=4 pass_rate=None

## By domain (resolver)

- **accounting**: total=16 passed=15 failed=1
- **audit**: total=22 passed=20 failed=2
- **company_law**: total=17 passed=13 failed=4
- **gst**: total=33 passed=26 failed=7
- **income_tax**: total=22 passed=21 failed=1
- **none**: total=10 passed=8 failed=2

## Failures (sample)

- `d2_au_eval_banking_05` [resolver] ['topic expected=banking_audit got=brs']
- `d2_au_eval_banking_hinglish_06` [resolver] ['topic expected=banking_audit got=suspense_accounts']
- `d2_cl_eval_first_auditor_hi_02` [resolver] ['domain expected=company_law got=None', 'topic expected=first_auditor got=None']
- `d2_cl_eval_fs_07` [resolver] ['domain expected=company_law got=accounting', 'topic expected=financial_statements_cl got=financial_statements_ac']
- `d2_gst_eval_gstr9c_12` [resolver] ['topic expected=gstr9c got=None']
- `d2_gst_eval_ambiguous_15` [resolver] ['domain expected=gst got=None', 'topic expected=gstr1 got=None']
- `d2_gst_eval_cross_16` [resolver] ['topic expected=itc got=tax_invoice']
- `d2_gst_eval_negative_17` [resolver] ['domain expected=gst got=None', 'topic expected=gstr3b got=None']
- `d2_it_eval_44ada_04` [resolver] ['topic expected=s44ada got=None']
- `d5_gst_06` [resolver] ['domain expected=gst got=None', 'topic expected=gstr3b got=None']
- `d5_gst_07` [resolver] ['domain expected=gst got=None', 'topic expected=e_invoicing got=None']
- `d5_gst_09` [resolver] ['topic expected=gstr9 got=None']
- `d5_it_11` [resolver] []
- `d5_cl_07` [resolver] ['topic expected=s139_6 got=first_auditor']
- `d5_cl_08` [resolver] ['domain expected=company_law got=None', 'topic expected=financial_statements_cl got=None']

## Limitations

- Answer rubric is deterministic concept-coverage heuristic — not expert legal ground truth.
- Retrieval labels are weak path-substrates from A20 where present; else unlabelled.
- Embedding token costs are not included in usage.estimated_cost_usd.
- Legal expected_answer_points are concept tags; expert_review_required where noted.
- Live answer evaluation skipped (use --live-answers).
- Live retrieval evaluation skipped (use --live-retrieval).
