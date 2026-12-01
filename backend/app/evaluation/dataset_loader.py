"""Load and validate D5 evaluation datasets."""

from __future__ import annotations

import json
from pathlib import Path

from app.evaluation.schemas import EvaluationCase, EvaluationType

DATASETS_DIR = Path(__file__).resolve().parent / "datasets"

DATASET_FILES: dict[str, str] = {
    "golden": "golden_questions.json",
    "retrieval": "retrieval_cases.json",
    "domain": "domain_cases.json",
    "calculation": "calculation_cases.json",
    "multilingual": "multilingual_cases.json",
    "safety": "safety_cases.json",
    "conversational": "conversational_cases.json",
}


class DatasetError(ValueError):
    """Invalid evaluation dataset."""


def default_datasets_root() -> Path:
    return DATASETS_DIR


def _read_cases(path: Path) -> list[dict]:
    if not path.is_file():
        raise DatasetError(f"dataset file not found: {path}")
    raw = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(raw, dict) and "cases" in raw:
        cases = raw["cases"]
    elif isinstance(raw, list):
        cases = raw
    else:
        raise DatasetError(f"{path} must be a list or object with 'cases'")
    if not isinstance(cases, list):
        raise DatasetError(f"{path}.cases must be a list")
    return cases


def load_dataset(
    name: str,
    *,
    root: Path | None = None,
    domain: str | None = None,
    evaluation_type: EvaluationType | str | None = None,
    limit: int | None = None,
) -> list[EvaluationCase]:
    root = root or default_datasets_root()
    filename = DATASET_FILES.get(name, f"{name}.json")
    path = root / filename
    raw_cases = _read_cases(path)
    cases: list[EvaluationCase] = []
    seen: set[str] = set()
    for item in raw_cases:
        case = EvaluationCase.model_validate(item)
        if case.id in seen:
            raise DatasetError(f"duplicate evaluation id: {case.id}")
        seen.add(case.id)
        if domain and (case.expected_domain or "").lower() != domain.lower():
            # Also allow tag match for safety/calc without domain
            if domain.lower() not in {t.lower() for t in case.tags}:
                continue
        if evaluation_type and case.evaluation_type != evaluation_type:
            continue
        cases.append(case)
        if limit is not None and len(cases) >= limit:
            break
    return cases


def load_all_cases(
    *,
    root: Path | None = None,
    domain: str | None = None,
    include: list[str] | None = None,
) -> list[EvaluationCase]:
    """Load and merge datasets; golden is primary, others add non-duplicate IDs."""
    root = root or default_datasets_root()
    names = include or list(DATASET_FILES.keys())
    merged: list[EvaluationCase] = []
    seen: set[str] = set()
    for name in names:
        path = root / DATASET_FILES[name]
        if not path.is_file():
            continue
        for case in load_dataset(name, root=root, domain=domain):
            if case.id in seen:
                continue
            seen.add(case.id)
            merged.append(case)
    return merged


def validate_dataset_file(path: Path) -> dict:
    """Validate a dataset file; return summary stats."""
    raw = _read_cases(path)
    cases = [EvaluationCase.model_validate(item) for item in raw]
    ids = [c.id for c in cases]
    if len(ids) != len(set(ids)):
        raise DatasetError("duplicate ids in dataset")
    by_domain: dict[str, int] = {}
    by_type: dict[str, int] = {}
    for c in cases:
        d = c.expected_domain or "none"
        by_domain[d] = by_domain.get(d, 0) + 1
        by_type[c.evaluation_type] = by_type.get(c.evaluation_type, 0) + 1
    return {
        "path": str(path),
        "count": len(cases),
        "by_domain": by_domain,
        "by_type": by_type,
    }
