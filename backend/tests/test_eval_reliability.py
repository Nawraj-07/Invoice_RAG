"""P1 evaluation reliability: reporting + CLI exit for live benchmarks."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import patch

from app.evaluation import __main__ as eval_main
from app.evaluation.ablation import ablation_live_exit, run_retrieval_ablation
from app.evaluation.baseline import (
    CaseResult,
    live_benchmark_exit,
    run_baseline,
    summarize_case_runs,
)


CREDIT_ERR = (
    "ValueError: OpenAI embedding credits are exhausted. "
    "Add credits at https://platform.openai.com/settings/organization/billing/"
)


def _labelled_case(i: int) -> SimpleNamespace:
    return SimpleNamespace(
        id=f"ret_{i}",
        question=f"labelled question {i}",
        labelled_retrieval=True,
        expected_path_substr=["audit"],
    )


def test_summarize_case_runs_counts_failed_and_skipped():
    cases = [
        CaseResult("a", "q", 1.0, error=None),
        CaseResult("b", "q", 2.0, error=CREDIT_ERR),
        CaseResult("c", "q", 0.0, error="skipped_live_answers"),
    ]
    s = summarize_case_runs(cases, eligible=3)
    assert s["eligible"] == 3
    assert s["executed"] == 2
    assert s["succeeded"] == 1
    assert s["failed"] == 1
    assert s["skipped"] == 1
    assert CREDIT_ERR[:40] in next(iter(s["error_buckets"]))


def test_all_retrieval_cases_fail_credit_exhaustion(tmp_path):
    labelled = [_labelled_case(i) for i in range(4)]

    def _boom(*_a, **_k):
        raise ValueError(
            "OpenAI embedding credits are exhausted. "
            "Add credits at https://platform.openai.com/settings/organization/billing/"
        )

    with patch(
        "app.evaluation.dataset_loader.load_dataset", return_value=labelled
    ), patch("app.ingest.retrieve.search_chunks", side_effect=_boom):
        report = run_baseline(
            live_answers=False,
            live_retrieval=True,
            out_dir=tmp_path,
            r5_limit=2,
        )

    rs = report["retrieval_summary"]
    assert rs["eligible"] == 4
    assert rs["executed"] == 4
    assert rs["succeeded"] == 0
    assert rs["failed"] == 4
    assert rs["n"] == 0
    assert len(report["retrieval_cases"]) == 4
    assert all(c.get("error") for c in report["retrieval_cases"])
    assert any("credits" in k.lower() for k in rs["error_buckets"])
    code, warning = live_benchmark_exit(
        report, live_answers=False, live_retrieval=True
    )
    assert code == 1
    assert warning and "0/4" in warning


def test_nine_answers_fail_one_calc_succeeds(tmp_path):
    def fake_answer(question, **_kwargs):
        if "Calculate GST at 18% on 50000" in question:
            return {
                "answer": "**Result:** 9000.00",
                "route": "calculation",
                "grounded": False,
                "usage": {"llm_calls": 0},
                "debug": {},
            }
        raise ValueError(
            "Chat model request failed: Error code: 429 - "
            "{'error': {'code': 'credit_balance_exhausted'}}"
        )

    with patch(
        "app.chat.orchestrate.answer_question", side_effect=fake_answer
    ):
        report = run_baseline(
            live_answers=True,
            live_retrieval=False,
            out_dir=tmp_path,
            r5_limit=10,
        )

    ans = report["answer_summary"]
    assert ans["eligible"] == 10
    assert ans["executed"] == 10
    assert ans["succeeded"] == 1
    assert ans["failed"] == 9
    assert report["latency"]["n"] == 1
    assert report["latency"]["executed_answers"] == 10
    assert report["latency"]["success_only"] is True
    # Failed cases retained
    assert sum(1 for c in report["answer_cases"] if c.get("error")) == 9
    code, warning = live_benchmark_exit(
        report, live_answers=True, live_retrieval=False
    )
    assert code == 0  # partial success
    assert warning and "PARTIAL" in warning


def test_empty_labelled_retrieval_dataset(tmp_path):
    with patch(
        "app.evaluation.dataset_loader.load_dataset", return_value=[]
    ):
        report = run_baseline(
            live_answers=False,
            live_retrieval=True,
            out_dir=tmp_path,
            r5_limit=1,
        )
    rs = report["retrieval_summary"]
    assert rs["eligible"] == 0
    assert rs["executed"] == 0
    assert rs["succeeded"] == 0
    code, warning = live_benchmark_exit(
        report, live_answers=False, live_retrieval=True
    )
    assert code == 1
    assert warning and "0 eligible" in warning


def test_all_four_ablation_pipelines_fail(tmp_path):
    labelled = [_labelled_case(i) for i in range(3)]

    def _boom(*_a, **_k):
        raise ValueError("OpenAI embedding credits are exhausted.")

    with patch(
        "app.evaluation.dataset_loader.load_dataset", return_value=labelled
    ), patch("app.ingest.retrieve.search_chunks", side_effect=_boom):
        report = run_retrieval_ablation(
            live=True, limit=3, out_dir=tmp_path
        )

    assert report["live"] is True
    assert len(report["pipelines"]) == 4
    for pipe in report["pipelines"]:
        assert pipe["eligible"] == 3
        assert pipe["executed"] == 3
        assert pipe["succeeded"] == 0
        assert pipe["failed"] == 3
        assert len(pipe["cases"]) == 3
        assert pipe["error_samples"]
    assert report["aggregate"]["succeeded"] == 0
    code, warning = ablation_live_exit(report)
    assert code == 1
    assert warning and "succeeded" in warning.lower()


def test_partial_benchmark_success_keeps_both_counts(tmp_path):
    labelled = [_labelled_case(i) for i in range(4)]
    calls = {"n": 0}

    def flaky_search(question, limit=5):
        calls["n"] += 1
        if calls["n"] % 2 == 0:
            raise ValueError("transient fail")
        return [
            {"relative_path": "audit/sample.pdf", "score": 0.9, "text": "x"}
        ]

    with patch(
        "app.evaluation.dataset_loader.load_dataset", return_value=labelled
    ), patch("app.ingest.retrieve.search_chunks", side_effect=flaky_search):
        report = run_baseline(
            live_answers=False,
            live_retrieval=True,
            out_dir=tmp_path,
        )
    rs = report["retrieval_summary"]
    assert rs["executed"] == 4
    assert rs["succeeded"] + rs["failed"] == 4
    assert rs["succeeded"] >= 1
    assert rs["failed"] >= 1
    assert len(report["retrieval_cases"]) == 4
    code, warning = live_benchmark_exit(
        report, live_answers=False, live_retrieval=True
    )
    assert code == 0
    assert warning and "PARTIAL" in warning


def test_cli_nonzero_when_zero_cases_succeed(tmp_path):
    labelled = [_labelled_case(i) for i in range(2)]

    def _boom(*_a, **_k):
        raise ValueError("OpenAI embedding credits are exhausted.")

    with patch(
        "app.evaluation.dataset_loader.load_dataset", return_value=labelled
    ), patch("app.ingest.retrieve.search_chunks", side_effect=_boom):
        code = eval_main.main(
            [
                "--mode",
                "baseline",
                "--live-retrieval",
                "--out",
                str(tmp_path),
                "--limit",
                "2",
            ]
        )
    assert code == 1


def test_cli_ablation_nonzero_when_all_fail(tmp_path):
    labelled = [_labelled_case(i) for i in range(2)]

    def _boom(*_a, **_k):
        raise ValueError("OpenAI embedding credits are exhausted.")

    with patch(
        "app.evaluation.dataset_loader.load_dataset", return_value=labelled
    ), patch("app.ingest.retrieve.search_chunks", side_effect=_boom):
        code = eval_main.main(
            [
                "--mode",
                "ablation",
                "--live-retrieval",
                "--limit",
                "2",
                "--out",
                str(tmp_path),
            ]
        )
    assert code == 1


def test_offline_baseline_still_exit_zero(tmp_path):
    code = eval_main.main(
        ["--mode", "baseline", "--out", str(tmp_path), "--limit", "2"]
    )
    assert code == 0
    report_path = tmp_path / "BASELINE_LATEST.json"
    import json

    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert report["answer_summary"]["skipped"] == 2
    assert report["answer_summary"]["executed"] == 0
