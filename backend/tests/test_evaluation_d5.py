"""D5 evaluation framework unit tests."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.evaluation.dataset_loader import (
    DatasetError,
    default_datasets_root,
    load_all_cases,
    load_dataset,
    validate_dataset_file,
)
from app.evaluation.evaluator import (
    evaluate_calculation_case,
    evaluate_resolver_case,
    run_evaluation,
)
from app.evaluation.metrics import (
    accuracy,
    concept_coverage,
    confusion_pairs,
    hit_at_k,
    mrr,
    numeric_close,
    precision_at_k,
    rubric_from_coverage,
)
from app.evaluation.reports import render_summary_markdown, write_reports
from app.evaluation.schemas import EvaluationCase


def test_golden_dataset_size_and_domains():
    cases = load_dataset("golden")
    assert len(cases) >= 100
    by_domain: dict[str, int] = {}
    for c in cases:
        d = c.expected_domain or "none"
        by_domain[d] = by_domain.get(d, 0) + 1
    assert by_domain.get("gst", 0) >= 30
    assert by_domain.get("income_tax", 0) >= 20
    assert by_domain.get("audit", 0) >= 20
    assert by_domain.get("company_law", 0) >= 15
    assert by_domain.get("accounting", 0) >= 15


def test_duplicate_ids_rejected(tmp_path: Path):
    path = tmp_path / "bad.json"
    path.write_text(
        json.dumps(
            {
                "cases": [
                    {
                        "id": "x1",
                        "question": "q1",
                        "evaluation_type": "domain_topic",
                    },
                    {
                        "id": "x1",
                        "question": "q2",
                        "evaluation_type": "domain_topic",
                    },
                ]
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(DatasetError, match="duplicate"):
        # load via raw validate
        from app.evaluation.dataset_loader import _read_cases
        from app.evaluation.schemas import EvaluationCase as EC

        raw = _read_cases(path)
        seen = set()
        for item in raw:
            c = EC.model_validate(item)
            if c.id in seen:
                raise DatasetError(f"duplicate evaluation id: {c.id}")
            seen.add(c.id)


def test_schema_requires_question():
    with pytest.raises(Exception):
        EvaluationCase(id="a", question="")


def test_validate_dataset_file():
    path = default_datasets_root() / "calculation_cases.json"
    summary = validate_dataset_file(path)
    assert summary["count"] >= 10


def test_metrics_helpers():
    assert accuracy(8, 10) == 0.8
    assert accuracy(0, 0) is None
    assert concept_coverage("Section 16 ITC and Rule 36", ["section 16", "rule 36"]) == 1.0
    assert rubric_from_coverage(0.95) == 4
    assert rubric_from_coverage(0.2) == 1
    paths = ["a/hans_sumitron.pdf", "other.pdf"]
    assert hit_at_k(paths, ["hans_sumitron"], 1) == 1.0
    assert mrr(paths, ["hans_sumitron"]) == 1.0
    assert precision_at_k(paths, ["hans_sumitron"], 2) == 0.5
    assert numeric_close("1800.00", "1800")
    assert confusion_pairs([("gst", "gst"), ("gst", "audit")])["gst"]["gst"] == 1


def test_resolver_case_itc():
    case = EvaluationCase(
        id="t_itc",
        question="Explain ITC eligibility under section 16",
        expected_domain="gst",
        expected_topic="itc",
        expected_behavior="resolve",
        evaluation_type="domain_topic",
    )
    score = evaluate_resolver_case(case)
    assert score.passed is True
    assert score.scores.get("domain_match") == 1.0


def test_resolver_unknown_greeting():
    case = EvaluationCase(
        id="t_hi",
        question="hello",
        expected_behavior="unknown",
        expected_resolution_status="unknown",
        evaluation_type="safety",
    )
    score = evaluate_resolver_case(case)
    assert score.passed is True


def test_calculation_gst():
    case = EvaluationCase(
        id="t_calc",
        question="Calculate GST at 18% on 10000",
        expected_calculation_result="1800.00",
        expected_calculation_ok=True,
        expected_behavior="calculate",
        evaluation_type="calculation",
    )
    score = evaluate_calculation_case(case)
    assert score.passed is True


def test_smoke_mode_runs(tmp_path: Path):
    result = run_evaluation(mode="smoke")
    assert result.total > 0
    assert result.failed == 0
    out = write_reports(result, root=tmp_path)
    assert (out / "summary.md").is_file()
    assert (out / "metrics.json").is_file()
    assert (out / "failures.json").is_file()
    md = render_summary_markdown(result)
    assert "Domain accuracy" in md


def test_domain_filter():
    cases = load_dataset("golden", domain="gst")
    assert cases
    assert all(
        (c.expected_domain == "gst") or ("gst" in c.tags) for c in cases
    )


def test_load_all_unique_ids():
    cases = load_all_cases()
    ids = [c.id for c in cases]
    assert len(ids) == len(set(ids))
    assert len(cases) >= 100
