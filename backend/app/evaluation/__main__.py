"""CLI: python -m app.evaluation --mode smoke|full|baseline|compare ..."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from app.evaluation.evaluator import run_evaluation
from app.evaluation.reports import write_reports


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="CA_AGENT evaluation runner")
    parser.add_argument(
        "--mode",
        choices=["smoke", "full", "baseline", "compare", "ablation"],
        default="smoke",
        help="smoke/full D5; baseline chatbot_opt; compare two baselines; ablation",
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
        help="Output root (default: evaluation_results or reports/chatbot_opt)",
    )
    parser.add_argument("--before", default=None, help="Baseline JSON for compare")
    parser.add_argument("--after", default=None, help="Baseline JSON for compare")
    args = parser.parse_args(argv)

    if args.mode == "baseline":
        from app.evaluation.baseline import live_benchmark_exit, run_baseline

        report = run_baseline(
            live_answers=args.live_answers,
            live_retrieval=args.live_retrieval,
            out_dir=Path(args.out) if args.out else None,
            r5_limit=args.limit,
        )
        print(f"baseline run_id={report.get('run_id')}")
        print(f"paths={report.get('paths')}")
        print(f"answer_summary={report.get('answer_summary')}")
        print(f"latency={report.get('latency')}")
        print(f"retrieval={report.get('retrieval_summary')}")
        code, warning = live_benchmark_exit(
            report,
            live_answers=args.live_answers,
            live_retrieval=args.live_retrieval,
        )
        if warning:
            print(warning, file=sys.stderr)
        return code

    if args.mode == "compare":
        from app.evaluation.baseline import compare_baselines

        if not args.before or not args.after:
            print("--before and --after JSON paths required for compare", file=sys.stderr)
            return 2
        delta = compare_baselines(Path(args.before), Path(args.after))
        print(json.dumps(delta, indent=2))
        return 0 if delta.get("passed") else 1

    if args.mode == "ablation":
        from app.evaluation.ablation import ablation_live_exit, run_retrieval_ablation

        report = run_retrieval_ablation(
            live=args.live_retrieval,
            limit=args.limit or 16,
            out_dir=Path(args.out) if args.out else None,
        )
        print(json.dumps(report.get("summary"), indent=2))
        print(f"aggregate={report.get('aggregate')}")
        print(f"paths={report.get('paths')}")
        if args.live_retrieval:
            code, warning = ablation_live_exit(report)
            if warning:
                print(warning, file=sys.stderr)
            return code
        return 0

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
