"""P2-A1: retrieval ablation harness (flag toggles; restores settings)."""

from __future__ import annotations

import json
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.core.config import settings
from app.evaluation.baseline import (
    _retrieval_summary,
    _run_retrieval_labelled,
    live_benchmark_exit,
)
from app.evaluation.metrics import latency_stats

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_OUT = REPO_ROOT / "reports" / "chatbot_opt" / "ablation"

# Named pipelines — mutate settings briefly then restore.
PIPELINES: list[dict[str, Any]] = [
    {
        "name": "dense_only",
        "flags": {
            "HYBRID_FTS_ENABLED": False,
            "HYBRID_RRF_ENABLED": False,
            "RETRIEVAL_LEXICAL_RERANK_ENABLED": False,
            "QUERY_REWRITE_ENABLED": False,
        },
    },
    {
        "name": "dense_fts_merge",
        "flags": {
            "HYBRID_FTS_ENABLED": True,
            "HYBRID_RRF_ENABLED": False,
            "RETRIEVAL_LEXICAL_RERANK_ENABLED": True,
            "QUERY_REWRITE_ENABLED": True,
        },
    },
    {
        "name": "hybrid_rrf",
        "flags": {
            "HYBRID_FTS_ENABLED": True,
            "HYBRID_RRF_ENABLED": True,
            "RETRIEVAL_LEXICAL_RERANK_ENABLED": True,
            "QUERY_REWRITE_ENABLED": True,
        },
    },
    {
        "name": "rrf_no_rerank",
        "flags": {
            "HYBRID_FTS_ENABLED": True,
            "HYBRID_RRF_ENABLED": True,
            "RETRIEVAL_LEXICAL_RERANK_ENABLED": False,
            "QUERY_REWRITE_ENABLED": True,
        },
    },
]


def run_retrieval_ablation(
    *,
    live: bool = False,
    limit: int = 16,
    out_dir: Path | None = None,
) -> dict[str, Any]:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    root = out_dir or DEFAULT_OUT
    root.mkdir(parents=True, exist_ok=True)

    if not live:
        report = {
            "run_id": stamp,
            "live": False,
            "summary": {
                "skipped": True,
                "reason": "pass --live-retrieval",
                "eligible": 0,
                "executed": 0,
                "succeeded": 0,
                "failed": 0,
            },
            "pipelines": [],
            "notes": [
                "Ablation requires live Qdrant/Postgres. Defaults unchanged.",
            ],
        }
        path = root / f"ABLATION_{stamp}.json"
        path.write_text(json.dumps(report, indent=2), encoding="utf-8")
        report["paths"] = {"json": str(path)}
        return report

    saved = {
        k: getattr(settings, k)
        for pipe in PIPELINES
        for k in pipe["flags"].keys()
    }
    results = []
    try:
        for pipe in PIPELINES:
            for k, v in pipe["flags"].items():
                setattr(settings, k, v)
            cases, eligible = _run_retrieval_labelled(limit_cases=limit)
            summary = _retrieval_summary(cases, eligible=eligible)
            summary["name"] = pipe["name"]
            summary["flags"] = pipe["flags"]
            # Success-only latency (explicit); executed count lives in summary.
            summary["latency"] = latency_stats(
                [c.latency_ms for c in cases if c.error is None]
            )
            summary["latency_success_only"] = True
            # Persist per-case results so failures are inspectable.
            summary["cases"] = [asdict(c) for c in cases]
            # Compact error samples for quick scanning.
            summary["error_samples"] = [
                {"case_id": c.case_id, "error": c.error}
                for c in cases
                if c.error
            ][:20]
            results.append(summary)
    finally:
        for k, v in saved.items():
            setattr(settings, k, v)

    # Aggregate across pipelines for CLI exit helper.
    total_succeeded = sum(int(r.get("succeeded") or 0) for r in results)
    total_executed = sum(int(r.get("executed") or 0) for r in results)
    total_eligible = sum(int(r.get("eligible") or 0) for r in results)
    total_failed = sum(int(r.get("failed") or 0) for r in results)

    report = {
        "run_id": stamp,
        "live": True,
        "summary": results,
        "pipelines": results,
        "aggregate": {
            "eligible": total_eligible,
            "executed": total_executed,
            "succeeded": total_succeeded,
            "failed": total_failed,
            "pipelines": len(results),
        },
        # Shape compatible with live_benchmark_exit for retrieval gate.
        "retrieval_summary": {
            "eligible": total_eligible,
            "executed": total_executed,
            "succeeded": total_succeeded,
            "failed": total_failed,
            "skipped": 0,
            "error_buckets": {},
            "n": total_succeeded,
        },
        "notes": [
            "Default production flags restored after run.",
            "Do not promote a pipeline without mentor review of Hit@K/MRR/latency.",
            "Failed cases are retained under each pipeline's cases[] / error_samples[].",
        ],
    }
    path = root / f"ABLATION_{stamp}.json"
    path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    (root / "ABLATION_LATEST.json").write_text(
        json.dumps(report, indent=2), encoding="utf-8"
    )
    report["paths"] = {"json": str(path)}
    return report


def ablation_live_exit(report: dict[str, Any]) -> tuple[int, str | None]:
    """Non-zero when live ablation was requested and zero cases succeeded."""
    if not report.get("live"):
        return 0, None
    return live_benchmark_exit(
        report, live_answers=False, live_retrieval=True
    )
