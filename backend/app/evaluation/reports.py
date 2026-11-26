"""Write D5 evaluation reports (JSON + Markdown)."""

from __future__ import annotations

import json
from pathlib import Path

from app.evaluation.schemas import EvaluationRunResult

DEFAULT_OUT = Path(__file__).resolve().parents[3] / "evaluation_results"


def output_dirs(root: Path | None = None) -> tuple[Path, Path]:
    base = root or DEFAULT_OUT
    latest = base / "latest"
    latest.mkdir(parents=True, exist_ok=True)
    return base, latest


def write_reports(result: EvaluationRunResult, *, root: Path | None = None) -> Path:
    _, latest = output_dirs(root)
    run_dir = (root or DEFAULT_OUT) / result.run_id
    run_dir.mkdir(parents=True, exist_ok=True)

    payload = result.model_dump()

    def _dump(path: Path, data: object) -> None:
        path.write_text(
            json.dumps(data, indent=2, ensure_ascii=False, default=str) + "\n",
            encoding="utf-8",
        )

    # Full + sliced JSON
    for target in (latest, run_dir):
        _dump(target / "metrics.json", {
            "run_id": result.run_id,
            "timestamp": result.timestamp,
            "mode": result.mode,
            "dataset_version": result.dataset_version,
            "config": result.config,
            "totals": {
                "total": result.total,
                "passed": result.passed,
                "failed": result.failed,
                "skipped": result.skipped,
            },
            "metrics": result.metrics,
            "by_domain": result.by_domain,
            "by_category": result.by_category,
            "limitations": result.limitations,
        })
        _dump(target / "domain_results.json", result.by_domain)
        _dump(
            target / "retrieval_results.json",
            [c.model_dump() for c in result.case_results if c.category == "retrieval"],
        )
        _dump(
            target / "answer_quality.json",
            [c.model_dump() for c in result.case_results if c.category == "answer_quality"],
        )
        _dump(
            target / "calculation_results.json",
            [c.model_dump() for c in result.case_results if c.category == "calculation"],
        )
        _dump(
            target / "multilingual_results.json",
            [
                c.model_dump()
                for c in result.case_results
                if "multilingual" in (c.details.get("detected_language") or "")
                or c.case_id.startswith("d5_ml_")
                or c.case_id.endswith("_hinglish_02")
                or "hinglish" in c.case_id
            ],
        )
        _dump(
            target / "performance.json",
            {
                "latency_ms": result.metrics.get("latency_ms"),
                "live_answer_token_rows": result.metrics.get("live_answer_token_rows"),
                "note": "Token/cost rows only populated when --live-answers is used.",
            },
        )
        _dump(target / "failures.json", result.failures)
        _dump(target / "full_results.json", payload)

        summary_md = render_summary_markdown(result)
        (target / "summary.md").write_text(summary_md, encoding="utf-8")

    return latest


def render_summary_markdown(result: EvaluationRunResult) -> str:
    lines = [
        f"# CA_AGENT Evaluation Report — {result.run_id}",
        "",
        f"- **Timestamp:** {result.timestamp}",
        f"- **Mode:** {result.mode}",
        f"- **Dataset version:** {result.dataset_version}",
        f"- **Config:** `{json.dumps(result.config)}`",
        "",
        "## Totals",
        "",
        f"| Total | Passed | Failed | Skipped |",
        f"|---:|---:|---:|---:|",
        f"| {result.total} | {result.passed} | {result.failed} | {result.skipped} |",
        "",
        "## Key metrics",
        "",
        f"- Domain accuracy: **{result.metrics.get('resolver_domain_accuracy')}**",
        f"- Topic accuracy: **{result.metrics.get('resolver_topic_accuracy')}**",
        f"- Calculation pass rate: **{result.metrics.get('calculation_pass_rate')}**",
        f"- Retrieval labelled n: **{result.metrics.get('retrieval_labelled_n')}**",
        f"- Retrieval Hit@3 avg: **{result.metrics.get('retrieval_hit@3_avg')}**",
        f"- Retrieval MRR avg: **{result.metrics.get('retrieval_mrr_avg')}**",
        f"- Latency (ms): `{result.metrics.get('latency_ms')}`",
        "",
        "## By category",
        "",
    ]
    for cat, stats in sorted(result.by_category.items()):
        lines.append(
            f"- **{cat}**: total={stats.get('total')} passed={stats.get('passed')} "
            f"failed={stats.get('failed')} skipped={stats.get('skipped')} "
            f"pass_rate={stats.get('pass_rate')}"
        )
    lines.extend(["", "## By domain (resolver)", ""])
    for domain, stats in sorted(result.by_domain.items()):
        lines.append(
            f"- **{domain}**: total={stats.get('total')} "
            f"passed={stats.get('passed')} failed={stats.get('failed')}"
        )
    lines.extend(["", "## Failures (sample)", ""])
    if not result.failures:
        lines.append("_None_")
    else:
        for f in result.failures[:15]:
            lines.append(
                f"- `{f.get('case_id')}` [{f.get('category')}] {f.get('errors')}"
            )
    lines.extend(["", "## Limitations", ""])
    for lim in result.limitations:
        lines.append(f"- {lim}")
    lines.append("")
    return "\n".join(lines)
