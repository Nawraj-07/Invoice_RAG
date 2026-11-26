# D5 Evaluation Design (pre-implementation)

## Prerequisites

| Component | Status | Eval approach |
|---|---|---|
| D2 packs + 51 eval cases | Complete | Seed domain/topic labels |
| D3 resolver | Complete | Independent accuracy suite |
| D4 pipeline flags | Complete | Baseline = `DOMAIN_INTELLIGENCE_ENABLED=false` |
| A20 harness | Historical | Reuse path-substr firm labels (weak) |
| Live LLM answers | Costly | Smoke = no LLM; controlled = opt-in |

## Architecture

```text
backend/app/evaluation/
  schemas.py, dataset_loader.py, metrics.py, evaluator.py, reports.py, cli.py
  datasets/*.json
evaluation_results/latest/   # generated outputs
```

## Modes

| Mode | Calls | Cost |
|---|---|---|
| smoke | resolver + calc + metric unit checks | ~0 LLM |
| domain | resolver (+ optional calc) for one domain | ~0 |
| full | all categories; live answer only if `--live-answers` | controlled |

## Dataset target

≥100 golden cases: GST 30 / IT 20 / Audit 20 / CL 15 / Accounting 15, plus safety/calc/multilingual tags. Legal expected answers marked `expert_review` where not independently verified.

## Metrics

- Resolver: domain/topic accuracy, unknown/ambiguous success
- Retrieval: Hit@K / MRR only when path labels exist; else `unlabelled`
- Answer: concept coverage + refusal/uncertainty heuristics (0–4 rubric documented); optional LLM judge out of scope for default
- Calc: exact/tolerance pass rate
- Perf: latency/tokens only when live responses available

## Safety

No Qdrant/DB/Docker/`D:\data` changes. No formula or D2–D4 logic changes to chase scores.
