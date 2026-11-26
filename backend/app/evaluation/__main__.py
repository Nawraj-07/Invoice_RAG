"""CLI: python -m app.evaluation --mode smoke|full [--domain gst] [--category calculation]"""

from __future__ import annotations

import argparse
import sys

from app.evaluation.evaluator import run_evaluation
from app.evaluation.reports import write_reports


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="CA_AGENT D5 evaluation runner")
    parser.add_argument(
        "--mode",
        choices=["smoke", "full"],
        default="smoke",
        help="smoke = cheap resolver/calc/safety; full = all datasets",
    )
    parser.add_argument("--domain", default=None, help="Filter by expected_domain")
    parser.add_argument(
        "--category",
        default=None,
        help="retrieval|calculation|multilingual|safety|domain|answer",
    )
    parser.add_argument(
        "--live-answers",
        action="store_true",
        help="Call answer_question (costs LLM tokens). Default off.",
    )
    parser.add_argument(
        "--live-retrieval",
        action="store_true",
        help="Call search_chunks against live Qdrant. Default off.",
    )
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument(
        "--out",
        default=None,
        help="Output root (default: <repo>/evaluation_results)",
    )
    args = parser.parse_args(argv)

    # Category-specific runs should not be swallowed by smoke defaults.
    mode = args.mode
    if args.category and mode == "smoke":
        mode = "full"

    result = run_evaluation(
        mode=mode,
        domain=args.domain,
        category=args.category,
        live_answers=args.live_answers,
        live_retrieval=args.live_retrieval,
        limit=args.limit,
    )
    from pathlib import Path

    out = write_reports(result, root=Path(args.out) if args.out else None)
    print(
        f"run_id={result.run_id} mode={result.mode} "
        f"total={result.total} passed={result.passed} "
        f"failed={result.failed} skipped={result.skipped}"
    )
    print(f"reports: {out}")
    print(
        "metrics:",
        {
            "domain_acc": result.metrics.get("resolver_domain_accuracy"),
            "topic_acc": result.metrics.get("resolver_topic_accuracy"),
            "calc_pass": result.metrics.get("calculation_pass_rate"),
        },
    )
    # Non-zero exit if hard failures in smoke calc/resolver (not skips)
    if result.failed > 0 and args.mode == "smoke":
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
